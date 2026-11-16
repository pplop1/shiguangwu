/**
 * ============================================================
 *  登录 / 提交频率限制  server/ratelimit.js
 *  目的：防止有人用脚本反复猜密码（后台密码、协助管理员、前台用户）
 *       以及刷「链接失效」反馈。
 *
 *  做法（纯内存，不落文件、不引依赖）：
 *    - 每个「范围 + IP」记一个桶：{ count, firstAt, blockedUntil }
 *    - 只统计**失败**次数：登录成功会清零，正常用户不会被误伤
 *    - 窗口内失败超过 limit 次 → 封禁 blockMs；封禁到期自动放行
 *    - 桶会定时清理，内存不会一直涨
 *
 *  ⚠️ 服务重启后计数归零，这是可以接受的（本项目的定位是单机小站）；
 *     真要多机部署，应该换成 Redis 之类的共享存储。
 * ============================================================
 */

const LIMITS = {
  // 站长后台密码：5 次 / 10 分钟，封 5 分钟
  ownerLogin: { limit: 5, windowMs: 10 * 60 * 1000, blockMs: 5 * 60 * 1000 },
  // 协助管理员登录：同上
  staffLogin: { limit: 5, windowMs: 10 * 60 * 1000, blockMs: 5 * 60 * 1000 },
  // 前台用户登录：放宽一点（家里多人共用一个出口 IP 的情况不少）
  userLogin: { limit: 10, windowMs: 10 * 60 * 1000, blockMs: 5 * 60 * 1000 },
  // 注册：20 次 / 小时，封 30 分钟（本地自测一轮会注册好几个账号，别卡太死）
  register: { limit: 20, windowMs: 60 * 60 * 1000, blockMs: 30 * 60 * 1000 },
  // 访问密码：5 次 / 10 分钟，封 10 分钟（防止暴力猜口令）
  gate: { limit: 5, windowMs: 10 * 60 * 1000, blockMs: 10 * 60 * 1000 },
  // 失效反馈提交：15 次 / 10 分钟（正常用户不会点这么多次）
  report: { limit: 15, windowMs: 10 * 60 * 1000, blockMs: 10 * 60 * 1000 }
};

// key -> { count, firstAt, blockedUntil, limit, windowMs, blockMs }
const buckets = new Map();

/**
 * 取客户端 IP。
 * ⚠️ 默认**不信任** X-Forwarded-For：直连部署时这个头是客户端随便写的，
 *    信它等于给攻击者一个「每次换 IP」的开关，限流直接失效。
 *    只有确认自己跑在 Nginx / 云负载均衡后面，才设环境变量 TRUST_PROXY=1 打开。
 */
function clientIp(req) {
  if (process.env.TRUST_PROXY === '1') {
    // ⚠️ 只信任「最后一跳」（代理自己追加的那条）。
    //    X-Forwarded-For 是逐跳追加的：客户端可以伪造最左边任意条，
    //    取最左值等于把限流键交给攻击者 —— 每次换一个值就能无限爆破密码。
    const real = String((req.headers && req.headers['x-real-ip']) || '').trim();
    if (real) return real;
    const parts = String((req.headers && req.headers['x-forwarded-for']) || '')
      .split(',').map(s => s.trim()).filter(Boolean);
    if (parts.length) return parts[parts.length - 1];
  }
  return (req.socket && (req.socket.remoteAddress || req.socket.address)) || 'unknown';
}

function keyOf(scope, req, extra) {
  return scope + '|' + clientIp(req) + (extra ? '|' + String(extra).toLowerCase() : '');
}

/** 拿桶；窗口过期就重置（封禁期内保持原样） */
function bucket(scope, key) {
  const cfg = LIMITS[scope];
  if (!cfg) return null;
  const now = Date.now();
  let b = buckets.get(key);
  if (!b) {
    b = { count: 0, firstAt: now, blockedUntil: 0, limit: cfg.limit, windowMs: cfg.windowMs, blockMs: cfg.blockMs };
    buckets.set(key, b);
    return b;
  }
  // 封禁已到期 → 整个桶清空重新计数
  if (b.blockedUntil && b.blockedUntil <= now) {
    b.count = 0; b.firstAt = now; b.blockedUntil = 0;
    return b;
  }
  // 统计窗口过期 → 重新计数（封禁中的不动）
  if (!b.blockedUntil && now - b.firstAt > b.windowMs) {
    b.count = 0; b.firstAt = now;
  }
  return b;
}

/**
 * 请求进来先问一句：现在还能试吗？
 * @returns {number} 0 = 可以；>0 = 还要等多少秒
 */
function check(scope, req, extra) {
  const key = keyOf(scope, req, extra);
  const b = bucket(scope, key);
  if (!b || !b.blockedUntil) return 0;
  const now = Date.now();
  return b.blockedUntil > now ? Math.ceil((b.blockedUntil - now) / 1000) : 0;
}

/**
 * 记一次失败。达到上限就开始封禁。
 * @returns {number} 0 = 还没封；>0 = 刚被封，等多少秒
 */
function fail(scope, req, extra) {
  const key = keyOf(scope, req, extra);
  const b = bucket(scope, key);
  if (!b) return 0;
  b.count += 1;
  if (b.count >= b.limit) {
    b.blockedUntil = Date.now() + b.blockMs;
    return Math.ceil(b.blockMs / 1000);
  }
  return 0;
}

/** 成功了就把这个桶清掉（不让正常用户背着失败次数） */
function pass(scope, req, extra) {
  buckets.delete(keyOf(scope, req, extra));
}

/** 当前失败了几次（调试 / 测试用） */
function failures(scope, req, extra) {
  const b = buckets.get(keyOf(scope, req, extra));
  return b ? b.count : 0;
}

// 定时清理：已过期且没在封禁中的桶直接删掉，避免内存无限增长
const cleaner = setInterval(() => {
  const now = Date.now();
  for (const [key, b] of buckets) {
    if (b.blockedUntil && b.blockedUntil > now) continue;
    if (now - b.firstAt > Math.max(b.windowMs, b.blockMs)) buckets.delete(key);
  }
}, 5 * 60 * 1000);
if (cleaner.unref) cleaner.unref();     // 别让这个定时器拖住进程退出

module.exports = { LIMITS, clientIp, check, fail, pass, failures };
