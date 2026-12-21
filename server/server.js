/**
 * ============================================================
 *  后端服务入口  server/server.js
 *  纯 Node 原生 http 模块，零依赖 —— 不需要 npm install
 *  启动： node server/server.js   然后浏览器打开 http://localhost:4000
 * ============================================================
 */

// ⚠️ 必须第一行：先把 .env 读进 process.env，
//    否则 config.js 里 require 时就求值的 PORT / ADMIN_PASSWORD 会读不到。
require('./env');

const http = require('http');
const fs = require('fs');
const path = require('path');
const url = require('url');
const crypto = require('crypto');
const zlib = require('zlib');

const config = require('./config');
const db = require('./db');
const marks = require('./marks');   // 用户点赞 / 收藏（每个账号对每条资源只记一次）
const categories = require('./categories');
const groups = require('./groups');   // 分组：分类的上层（分组 → 分类 → 资源）
const netdisks = require('./netdisks');
const announcements = require('./announcements');
const users = require('./users');
const avatars = require('./avatars');
const upload = require('./upload');
const settings = require('./settings');
const admins = require('./admins');
const audit = require('./audit');
const sync = require('./sync');
const reports = require('./reports');     // 失效链接反馈
const metrics = require('./metrics');     // 每日指标（看板趋势图的数据源）
const minify = require('./minify');       // 前端 JS/CSS 去注释压缩（降低源码可读性）
const assets = require('./assets');       // 资源令牌路由（/a/3f9a2b1c，不暴露目录与后缀）
const update = require('./update');       // 版本检查与更新（基于 git，data/ 不在版本控制内）
const logger = require('./logger');       // 运行日志（data/logs/，按天分文件）
const gate = require('./gate');           // 访问密码闸门（站点级口令）
const backup = require('./backup');       // 一键备份 / 恢复
const ratelimit = require('./ratelimit'); // 登录与提交频率限制

// 前端静态文件目录
const PUBLIC_DIR = path.join(__dirname, '..', 'public');

/**
 * 「干净网址」对照表：对外只暴露不带 .html 后缀的地址。
 * 左边是浏览器地址栏里看到的（好看、好记、好分享），
 * 右边是磁盘上真正的文件名。
 *
 * 想再加一个页面？在 public/ 下建好 xxx.html，然后在这里加一行 'xxx': 'xxx.html' 即可。
 *
 * ⚠️ 后台地址不写死在这里，而是读 config.js 的 adminPath ——
 *    默认给了一串随机后缀，别人猜不到就打不开后台登录页。
 *    想换地址：改 config.js 的 adminPath 一行，然后重启服务。
 */
const PAGES = {
  '/list': 'list.html',
  '/featured': 'featured.html',          // 精选：独立页面（和「全部资源」同一套骨架，数据限定 featured）
  '/login': 'login.html',
  '/my': 'my.html',                      // 我的中心：账号信息 / 改密码 / 我点赞的 / 我收藏的
  // ⚠️ 协助管理员改为「一人一地址」（/staff-<随机>），不再有固定入口；
  //    动态匹配在 serveStatic 里处理，见 staffEntryMatch
  [config.adminPath]: 'admin.html'
};

/**
 * 老网址（带 .html）→ 干净网址 的跳转表。
 * ⚠️ 只登记前台页面：后台绝不能出现在这里！
 *    否则访问 /admin.html 会被跳到新后台地址上，等于把后台地址主动告诉别人。
 *    没登记的老 .html 地址会当成普通文件去找，找不到就是 404。
 */
const LEGACY_HTML = {
  '/list.html': '/list',
  '/featured.html': '/featured',
};

/**
 * 后台的「废弃地址」：这些地址一律当不存在（404）。
 * ⚠️ 必须显式拦住 /admin.html —— 它是 public/ 下真实存在的文件，
 *    不拦的话静态查找会把它直接发出去，换地址就白换了。
 */
const ADMIN_BLOCKED = ['/admin', '/admin.html'];

// 常见文件的类型对照表（浏览器靠它决定怎么显示文件）
const MIME_TYPES = {
  '.html': 'text/html; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.gif': 'image/gif',
  '.webp': 'image/webp',
  '.ico': 'image/x-icon',
  '.woff2': 'font/woff2',
  '.txt': 'text/plain; charset=utf-8'
};

/* ---------------------------- 小工具 ---------------------------- */

/** 统一返回 JSON */
function sendJson(res, status, data) {
  // 响应头已经发出去了就别再写（否则抛 ERR_HTTP_HEADERS_SENT，反而盖住真正的错误）
  if (res.headersSent) { try { res.end(); } catch (e) { /* ignore */ } return; }
  const body = JSON.stringify(data);
  res.writeHead(status, {
    'Content-Type': 'application/json; charset=utf-8',
    // 接口一律不缓存：避免浏览器拿到旧数据（改了内容页面却没变）
    'Cache-Control': 'no-store'
    // ⚠️ 不再发 Access-Control-Allow-Origin: *
    //    本站接口只给本站页面用；通配 CORS + 允许 X-Admin-Token 等于给恶意站点
    //    一个在访客浏览器里跨源试后台密码的通道。同源请求不需要任何 CORS 头。
  });
  res.end(body);
}

/**
 * 频率超限的统一回应（429 + Retry-After）
 * @param {number} seconds 还要等多少秒
 */
function sendTooMany(res, seconds, message) {
  const body = JSON.stringify({
    ok: false,
    message: message || ('尝试太频繁了，请 ' + Math.ceil(seconds / 60) + ' 分钟后再试'),
    retryAfter: seconds
  });
  res.writeHead(429, {
    'Content-Type': 'application/json; charset=utf-8',
    'Cache-Control': 'no-store',
    'Retry-After': String(seconds)
  });
  res.end(body);
}

/** XML 转义（sitemap 的 loc） */
function escXml(str) {
  return String(str == null ? '' : str)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&apos;');
}

/** HTML 转义：拼进 <title>/og:description 的文本必须先过这一层 */
function escHtml(str) {
  return String(str == null ? '' : str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

/* ---------------------------- 代码版本指纹 ----------------------------
   ⚠️ 这个站「改后端必须重启、改前端强刷就行」，两种节奏不一样。
      如果只强刷了页面、没重启进程，就会出现「前端是新的、后端是旧的」：
      表现为「接口不存在：/api/xxx」或者页面某个功能凭空消失，极难自己看出来。
      所以这里给服务端代码算一个指纹：
        · BUILD_ID  = 进程启动时加载的那份代码
        · diskBuild = 磁盘上现在的代码
      两者不一致 = 忘了重启；前端拿到 __BUILD__ 和 /api/site 的 build 一比就能发现。 */
const SERVER_DIR = __dirname;

function buildOf(dir) {
  try {
    const names = fs.readdirSync(dir).filter(n => n.endsWith('.js')).sort();
    const sig = names.map(n => {
      const st = fs.statSync(path.join(dir, n));
      return n + ':' + Math.round(st.mtimeMs) + ':' + st.size;
    }).join('|');
    return crypto.createHash('sha1').update(sig).digest('hex').slice(0, 10);
  } catch (err) {
    return 'unknown';
  }
}

// 进程里正在跑的这份代码的版本
const BUILD_ID = buildOf(SERVER_DIR);
// 磁盘上的版本（1 秒缓存，避免每个请求都 stat 一堆文件）
let diskBuildCache = { at: 0, id: '' };
function diskBuild() {
  if (Date.now() - diskBuildCache.at < 1000) return diskBuildCache.id;
  diskBuildCache = { at: Date.now(), id: buildOf(SERVER_DIR) };
  return diskBuildCache.id;
}

/**
 * 全局安全响应头：页面、静态资源、接口全部生效。
 * - nosniff：不让浏览器猜 MIME 类型（防止把上传的图片当脚本执行）
 * - X-Frame-Options / frame-ancestors：禁止别人用 iframe 套本站（防点击劫持）
 * - Referrer-Policy：跨站时不把完整地址带过去（后台地址不泄露）
 * - CSP：只允许加载本站资源；因为页面里有内联脚本 / 内联样式 / onerror 兜底，
 *        脚本与样式必须带 'unsafe-inline'（这是本项目的取舍，换来零依赖单文件页面）
 */
function applySecurityHeaders(res) {
  res.setHeader('X-Content-Type-Options', 'nosniff');
  res.setHeader('X-Frame-Options', 'SAMEORIGIN');
  res.setHeader('Referrer-Policy', 'strict-origin-when-cross-origin');
  res.setHeader('Permissions-Policy', 'geolocation=(), microphone=(), camera=(), payment=(), usb=()');
  // 不把本页暴露给跨域窗口/资源，进一步压缩被嵌入利用的空间
  res.setHeader('Cross-Origin-Opener-Policy', 'same-origin');
  res.setHeader('Cross-Origin-Resource-Policy', 'same-origin');
  res.setHeader('X-Permitted-Cross-Domain-Policies', 'none');
  res.setHeader('Content-Security-Policy', [
    "default-src 'self'",
    "img-src 'self' data: blob: https: http:",
    "style-src 'self' 'unsafe-inline'",
    "script-src 'self' 'unsafe-inline'",
    "connect-src 'self'",
    "font-src 'self' data:",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'self'"
  ].join('; '));
}

/**
 * 老分享链接 /r/:id → 列表页弹窗
 *
 * 详情曾经是一个独立页面（有自己的模板和 OG 卡片），后来按用户要求
 * 「不要独立页面」改回弹窗：点卡片看详情，保持一个入口。
 * 但 /r/:id 不能直接 404 —— 之前分享出去的链接、后台「打开资源」
 * 都还指着它，所以这里做 302：落到 /list?open=<id>，由列表页自动弹开。
 */
function redirectResourcePage(res, pathname) {
  const id = pathname.slice('/r/'.length).replace(/\/+$/, '');
  const item = id ? db.getById(id) : null;
  if (!item) return sendNotFoundPage(res, '这条资源不存在，可能已经被删除了');
  res.writeHead(302, {
    Location: '/list?open=' + encodeURIComponent(item.id),
    'Cache-Control': 'no-store'
  });
  res.end();
}

/** 带一点样式的 404 页（资源不存在 / 地址敲错时用） */
function sendNotFoundPage(res, message) {
  const html = `<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>页面不存在 · ${escHtml(siteMeta().siteName)}</title>
<link rel="icon" type="image/svg+xml" href="/favicon.svg" />
<link rel="stylesheet" href="/css/base.css" />
<link rel="stylesheet" href="/css/components.css" />
</head><body class="sky-bg">
<main style="max-width:34rem;margin:16vh auto 0;padding:0 1.4rem;text-align:center">
  <p style="font-size:3.2rem;font-weight:700;color:var(--border-strong);line-height:1">404</p>
  <h1 style="font-size:1.3rem;margin:.6rem 0 .5rem">${escHtml(message || '页面不存在')}</h1>
  <p style="color:var(--text-3);font-size:.9rem;line-height:1.8">地址可能敲错了，或者这条资源已经被站长下架。</p>
  <p style="margin-top:1.6rem">
    <a class="btn btn-primary btn-sm" href="/list">去全部资源看看</a>
    <a class="btn btn-ghost btn-sm" href="/" style="margin-left:.5rem">回首页</a>
  </p>
</main></body></html>`;
  res.writeHead(404, { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store' });
  res.end(html);
}

/**
 * 读取 POST/PUT 提交过来的数据（JSON 格式）
 * @param {number} limit 允许的最大字节数；默认 2MB（数据恢复要传整份备份，单独放宽）
 */
function readBody(req, limit = 2 * 1024 * 1024) {
  return new Promise((resolve, reject) => {
    // ⚠️ 按**字节**累计，不能按字符串长度：
    //    中文明明只有 1 个字符却占 3 字节，按 length 计会把实际体积放大数倍，
    //    80MB 的恢复接口最坏能拼出 240MB 字符串，再 JSON.parse 一次就 OOM 了。
    const chunks = [];
    let size = 0;
    let done = false;
    // ⚠️ 这类错误是「客户端提交得不对」，不是服务器故障：
    //    必须带上 status=400，否则会被当成 500 记进错误日志，排查时被假故障淹没。
    const fail = message => {
      if (done) return;
      done = true;
      // ⚠️ 超限后必须断开连接：否则客户端可以一直往这个 socket 里灌数据
      //    （慢速攻击会长期占住连接）。destroy 之前先把响应发出去，让客户端知道原因。
      try { req.destroy(); } catch (e) { /* ignore */ }
      const err = new Error(message);
      err.status = 400;
      reject(err);
    };
    req.on('data', chunk => {
      if (done) return;
      size += chunk.length;
      if (size > limit) return fail('提交的数据太大了（上限 ' + Math.round(limit / 1024 / 1024) + 'MB）');
      chunks.push(chunk);
    });
    req.on('end', () => {
      if (done) return;
      if (!size) { done = true; return resolve({}); }
      try {
        const parsed = JSON.parse(Buffer.concat(chunks).toString('utf8'));
        done = true;
        resolve(parsed);
      } catch { fail('提交的数据不是合法的 JSON'); }
    });
    req.on('error', err => { done = true; reject(err); });
  });
}

/** 校验管理员身份：请求头里带上正确的 token 才算登录 */

/**
 * 链接特征：域名 + 末两段路径（如 pan.quark.cn/s/1a2b3c）。
 * 用于「失效反馈」里定位到具体哪一条链接 —— 同一个资源可能挂了同一网盘的两条链接。
 * 只取路径片段，不碰提取码等敏感信息。
 */
function linkSignature(url) {
  const raw = String(url || '').trim();
  if (!raw) return '';
  try {
    const u = new URL(raw);
    const segs = u.pathname.split('/').filter(Boolean).slice(-2);
    const tail = segs.join('/');
    return (u.hostname + (tail ? '/' + tail : '')).slice(0, 60);
  } catch (e) {
    return raw.slice(0, 60);
  }
}

/* ---------------- 身份与权限 ----------------
   两类后台身份：
   - 站长（owner）：拿「后台密码」来的，拥有全部权限，不可被限制
   - 协助管理员（staff）：拿站长分配的「名字/邮箱 + 密码」来的，权限由站长用开关逐项给
   ⚠️ 每个接口都要用 can(req, '<权限点>') 校验 —— 前端隐藏按钮不算数，后端才是真正的闸门。 */
const API_PERMS = { resources: 'resource', categories: 'resource',
                    users: 'user', notices: 'notice', settings: 'footer' };

/* ---------------- 站长身份：会话令牌 + 旧「密码当令牌」兼容 ----------------
   以前后台密码本身就是令牌，每个请求都把它带在 X-Admin-Token 里。
   现在登录成功后发一个随机令牌（内存里存，7 天有效），请求只带令牌。

   ⚠️ 2026-10-28 审计：原来的「密码当令牌」兼容分支已删除。原因是它会在
      每次未命中的请求上跑一次同步 scrypt（约 50-100ms，阻塞事件循环），
      任何人拿一个随机串当 X-Admin-Token 请求鉴权接口就能把整站拖死，
      而且这条路径不受登录限流保护。前端早已改用登录返回的随机令牌，
      老脚本请走 POST /api/login 换令牌。 */
const OWNER_TOKEN_TTL = 7 * 24 * 60 * 60 * 1000;
const ownerSessions = new Map();     // token -> expireAt

function issueOwnerToken() {
  const token = crypto.randomBytes(24).toString('hex');
  ownerSessions.set(token, Date.now() + OWNER_TOKEN_TTL);
  // 顺手清理过期的，避免 Map 无限增长
  const now = Date.now();
  for (const [t, exp] of ownerSessions) if (exp <= now) ownerSessions.delete(t);
  return token;
}

function isOwnerCredential(token) {
  const t = String(token || '');
  if (!t) return false;
  const exp = ownerSessions.get(t);
  if (!exp) return false;
  if (exp > Date.now()) return true;
  ownerSessions.delete(t);
  return false;
}

/** 改密后让所有旧令牌立即失效 */
function revokeOwnerSessions() {
  ownerSessions.clear();
}

/**
 * 当前请求的身份。
 * ⚠️ 结果缓存在 req 上：一次请求里 can() / isOwner() / denied() / logAction()
 *    会反复调用它，不缓存就要重复读文件、重复比对令牌。
 *    缓存的是「请求级」的，不会跨请求造成越权。
 */
/* ---------------------------- 会话 Cookie ----------------------------
 * 令牌以前放在 localStorage 里：一旦页面被注入脚本（XSS），
 * 一行 localStorage.getItem('adminToken') 就能把后台令牌读走。
 * 现在改成 httpOnly Cookie —— JS 读不到，浏览器自动携带，XSS 偷不走。
 * ⚠️ 请求头仍然保留：自测脚本、curl、第三方客户端都靠它，属于"兼容通道"。
 *    服务端取值顺序：请求头优先 → Cookie 兜底。
 */
function readCookie(req, name) {
  const raw = String(req.headers.cookie || '');
  if (!raw) return '';
  const parts = raw.split(';');
  for (let i = 0; i < parts.length; i += 1) {
    const s = parts[i];
    const eq = s.indexOf('=');
    if (eq < 0) continue;
    if (s.slice(0, eq).trim() !== name) continue;
    const v = s.slice(eq + 1).trim();
    try { return decodeURIComponent(v); } catch (e) { return v; }
  }
  return '';
}

/** 读会话令牌：请求头优先，Cookie 兜底（kind: admin / staff / user） */
function sessionToken(req, kind) {
  const head = req.headers['x-' + kind + '-token'] || '';
  if (head) return String(head);
  return readCookie(req, 'sg_' + kind);
}

/**
 * 写入会话 Cookie。
 * HttpOnly：JS 读不到（防 XSS 窃取）
 * SameSite=Strict：跨站请求不带 Cookie（防 CSRF，和现有的 Origin 校验是双保险）
 * Secure：只有 HTTPS 才能加，否则本地 http 会登录不上 → 用 COOKIE_SECURE=1 显式开启
 */
function setSessionCookie(res, kind, token, maxAgeMs) {
  const parts = ['sg_' + kind + '=' + encodeURIComponent(token || ''), 'Path=/', 'HttpOnly', 'SameSite=Strict'];
  if (token) parts.push('Max-Age=' + Math.floor((maxAgeMs || 7 * 86400000) / 1000));
  else parts.push('Max-Age=0');
  if (process.env.COOKIE_SECURE === '1') parts.push('Secure');
  res.setHeader('Set-Cookie', parts.join('; '));
}

/** 清掉某个会话 Cookie（退出登录时用） */
function clearSessionCookie(res, kind) {
  setSessionCookie(res, kind, '', 0);
}

/**
 * 兼容通道升级：请求头里带**有效**令牌的请求，顺手把令牌同步成 httpOnly Cookie。
 *
 * 为什么需要：令牌改 Cookie 后，靠"手写 localStorage / 请求头"的旧客户端
 * （自测脚本、curl、第三方工具）在页面刷新后会掉登录 —— 它们没有 Cookie。
 * 这里让两个通道互认：你只要带一次有效令牌，后续就自动拥有 Cookie。
 *
 * 开销控制：浏览器正常请求不带这些头，直接 return；
 *          带头的令牌用 Set 记一下，同一个令牌只验证一次。
 */
const syncedTokens = new Set();
function syncTokenCookie(req, res) {
  const h = req.headers;
  const map = { admin: h['x-admin-token'], staff: h['x-staff-token'], user: h['x-user-token'] };
  const kind = Object.keys(map).find(k => map[k]);
  if (!kind) return;
  const token = String(map[kind]);
  if (!token || syncedTokens.has(kind + ':' + token)) return;
  let ok = false;
  try {
    if (kind === 'admin') ok = isOwnerCredential(token);
    else if (kind === 'staff') ok = !!admins.byToken(token);
    else ok = !!users.byToken(token);
  } catch (e) { ok = false; }
  if (!ok) return;
  syncedTokens.add(kind + ':' + token);
  if (syncedTokens.size > 500) syncedTokens.clear();     // 防止无限增长
  setSessionCookie(res, kind, token, kind === 'staff' ? 30 * 86400000 : 7 * 86400000);
}

function currentActor(req) {
  if (req._actorCache !== undefined) return req._actorCache;
  let actor = null;
  const adminToken = sessionToken(req, 'admin');
  if (adminToken && isOwnerCredential(adminToken)) {
    actor = { role: 'owner', perms: null };
  } else {
    const staff = admins.byToken(sessionToken(req, 'staff'));
    if (staff) actor = { role: 'staff', admin: staff, perms: staff.perms || {} };
  }
  req._actorCache = actor;
  return actor;
}

function can(req, permKey) {
  const actor = currentActor(req);
  if (!actor) return false;
  if (actor.role === 'owner') return true;         // 站长全部权限
  return !!actor.perms[permKey];                   // 协助管理员按开关来
}

/** 401 的提示文案：没登录就说去登录；已登录但没权限就别再让人家"去登录"（人家明明登录着） */
function denied(req) {
  return currentActor(req) ? '你没有这项操作权限，请联系站长开通' : '请先登录后台';
}

/** 只有站长能做的操作（管理协助管理员、改后台密码、看操作日志） */
function isOwner(req) {
  const actor = currentActor(req);
  return !!actor && actor.role === 'owner';
}

/** 资源内容只给登录用户 / 后台人员看（页面层一直要求登录，接口层以前漏了） */
function canReadResources(req) {
  // 后台关闭了「用户登录开关」：游客也可以直接浏览资源
  if (!settings.authFlags().loginRequired) return true;
  if (currentUser(req)) return true;
  const actor = currentActor(req);
  if (!actor) return false;
  if (actor.role === 'owner') return true;
  return !!actor.perms['resource'];
}

/**
 * 记一条操作日志：自动认出"是谁在操作"（站长 / 哪个协助管理员 / 系统）。
 * @param {string} action 操作类型，如「新增资源」
 * @param {Object} target 操作对象 { type, id, name }
 * @param {Object} before 变更前的关键字段（会自动脱敏）
 * @param {Object} after  变更后的关键字段
 */
function logAction(req, action, target, before, after) {
  const actor = currentActor(req);
  const name = actor
    ? (actor.role === 'owner' ? '站长' : ((actor.admin && actor.admin.name) || '管理员'))
    : '系统';
  audit.add({
    actor: name,
    role: actor ? actor.role : 'system',
    action,
    target: target || null,
    before: before || null,
    after: after || null,
    req
  });
}


/** 取当前登录的普通用户（请求头 X-User-Token），没登录返回 null */
function currentUser(req) {
  return users.byToken(sessionToken(req, 'user'));
}

/**
 * 把静态文件发给浏览器
 * @param {string} pathname 网址里的路径部分，如 /list
 * @param {string} search   网址里 ? 后面的部分（含 ?），跳转时要原样带上，
 *                          否则 /list.html?category=movie 跳过去会把筛选条件弄丢
 */
/** 站点对外地址（sitemap / robots 用；只信任反向代理传来的 https 标记） */
/** 写请求是否来自同源页面（没有 Origin 的 curl / 脚本放行） */
function sameOriginRequest(req, allowCookieOnly) {
  const origin = String(req.headers.origin || '');
  if (origin) {
    try {
      return new URL(origin).host === String(req.headers.host || '');
    } catch (e) {
      return false;
    }
  }

  // 没有 Origin 头。浏览器对跨站的 POST/PUT/DELETE **一定**会带 Origin，
  // 所以走到这里只可能是非浏览器客户端（curl / 脚本 / 自测）。
  // 但有个必须堵的口子：如果它同时带了会话 Cookie 却不带任何令牌头，
  // 说明是在"借用"浏览器里那份 Cookie —— 等于给 CSRF 留了后门。
  const hasToken = !!(
    req.headers['x-admin-token'] || req.headers['x-staff-token'] || req.headers['x-user-token']
  );
  const hasSessionCookie = /(?:^|;\s*)(sg_admin|sg_staff|sg_user)=/.test(String(req.headers.cookie || ''));
  // 登录/注册/登出/访问密码这类"建立或销毁会话"的接口要豁免：
  // 它们本来就是靠 Cookie 输入的入口，若一并拒绝，用户注册完再登录后台就会被挡住（实测踩过）。
  if (hasSessionCookie && !hasToken && !allowCookieOnly) return false;

  return true;
}

function requestOrigin(req) {
  const proto = String(req.headers['x-forwarded-proto'] || '').split(',')[0].trim() === 'https' ? 'https' : 'http';
  return proto + '://' + String(req.headers.host || 'localhost');
}

function serveStatic(req, res, pathname, search) {
  // 资源令牌：/a/<8位> → 真实文件。对外不出现 /js/xxx.js 这类路径与后缀。
  if (pathname.indexOf(assets.URL_PREFIX) === 0) {
    const token = pathname.slice(assets.URL_PREFIX.length);

    // 打包资源：一个 token 对应多个文件（css 或 js），现场拼接后按内容指纹长缓存
    const bundle = assets.resolveBundle(token);
    if (bundle) {
      const isCss = bundle[0].slice(-4) === '.css';
      let body = bundle.map(rel => {
        try { return fs.readFileSync(path.join(PUBLIC_DIR, rel), 'utf8'); } catch (e) { return ''; }
      }).join('\n');
      body = assets.rewriteUrls(body);
      body = isCss ? minify.minifyCss(body) : minify.minifyJs(body);
      return sendCompressed(req, res, Buffer.from(body, 'utf8'), {
        'Content-Type': isCss ? 'text/css; charset=utf-8' : 'text/javascript; charset=utf-8',
        'Cache-Control': 'public, max-age=31536000, immutable',
        'ETag': '"b-' + token + '"'
      });
    }

    const rel = assets.resolve(token);
    if (!rel) {
      res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' });
      return res.end('404');
    }
    return sendFile(req, res, path.join(PUBLIC_DIR, rel), false);
  }

  // 资源独立页面：/r/<id>（动态路由，没有实体文件）
  // ⚠️ 放在最前面：不能让下面的静态查找把 /r/xxx 当成目录找不到就 404
  if (pathname.startsWith('/r/')) return redirectResourcePage(res, pathname);

  // 分组独立页：/group/<id>（动态路由，没有实体文件）——
  // 每个二级菜单「分组」都是一个单独的页面，进页面后由 group.js 按网址里的 id 取数。
  // ⚠️ 也要放在静态查找之前，否则 /group/xxx 会被当成目录找不到就 404。
  if (pathname.startsWith('/group/')) {
    const gid = pathname.slice('/group/'.length);
    // id 非空且不含子路径才当成分组页；其余（/group、/group/a/b）落回静态查找 → 404
    if (gid && !gid.includes('/')) {
      return sendFile(req, res, path.join(PUBLIC_DIR, 'group.html'), true);
    }
  }

  // 目录访问默认打开 index.html
  let relative = pathname === '/' ? '/index.html' : pathname;

  // 上传目录可能被 UPLOAD_DIR 指到 public 外面（测试脚本就这么干），
  // 那种情况下普通静态查找是找不到文件的，这里单独映射过去。
  // 默认情况下 UPLOAD_SERVE_DIR 就等于 public/uploads，走的是同一条路，不影响。
  const uploadPrefix = (upload.UPLOAD_URL || '/uploads') + '/';
  if (pathname.startsWith(uploadPrefix)) {
    const rest = pathname.slice(uploadPrefix.length);
    // ⚠️ 这个分支以前直接 return，跳过了下面针对 public 目录的边界校验，于是：
    //    /uploads/../../data/users.json  → 拖走全部用户邮箱与口令哈希
    //    /uploads/../../server/config.js → 拖走后台上台地址与默认密码
    //    /uploads/C:/Windows/win.ini     → path.resolve 会原样采用绝对路径
    //    现在把目标限制在上传目录之内，任何越界一律 403。
    const uploadRoot = path.resolve(upload.UPLOAD_SERVE_DIR);
    const uploadTarget = path.resolve(uploadRoot, rest);
    if (uploadTarget !== uploadRoot && !uploadTarget.startsWith(uploadRoot + path.sep)) {
      res.writeHead(403, { 'Content-Type': 'text/plain; charset=utf-8' });
      return res.end('403 禁止访问');
    }
    return sendFile(req, res, uploadTarget, false);
  }

  // 后台的「废弃地址」（/admin、/admin.html）一律 404：
  //    否则别人直接访问 /admin.html 就能打开后台登录页，换地址就白换了。
  // ⚠️ 必须忽略大小写：Windows 文件系统不区分大小写，/Admin.html 会命中真实的 admin.html，
  //    「换随机后台地址」这层防护在本机部署时会直接失效。
  const lowerPath = pathname.toLowerCase();
  if (ADMIN_BLOCKED.includes(lowerPath) || lowerPath === '/admin.html' || lowerPath === '/admin') {
    res.writeHead(404, { 'Content-Type': 'text/html; charset=utf-8' });
    return res.end('404 页面不存在');
  }

  // 干净网址（不带 .html）：查到对照表就直接发对应的页面文件
  // 注意要放在上传目录判断之后，免得把 /assets、/css、/js 这些真实存在的路径也拦下来
  // ---------- 协助管理员专属入口：/staff-<12 位 hex> ----------
  // ⚠️ 必须放在 PAGES 判断**之前**：它不在 PAGES 表里，靠 admins.byPath 动态匹配。
  if (/^\/staff-[0-9a-f]{12}$/.test(pathname)) {
    const who = admins.byPath(pathname);
    if (!who) return sendNotFoundPage(res, '这个管理入口不存在或已失效，请找站长要新的专属地址');
    return sendAdminEntry(req, res, path.join(PUBLIC_DIR, 'admin.html'), true,
      { path: pathname, name: who.name });
  }
  // 旧的固定入口已废弃（一人一地址之后不再通用）
  if (pathname === config.staffPath) {
    return sendNotFoundPage(res, '协助管理员入口已改为「一人一地址」，请使用站长发给你的专属链接');
  }

  if (PAGES[pathname]) {
    const file = path.join(PUBLIC_DIR, PAGES[pathname]);
    if (pathname === config.adminPath) return sendAdminEntry(req, res, file, false);
    return sendFile(req, res, file, true);
  }

  // 老网址带 .html 的（如 /list.html）：301 永久跳转到干净网址，让旧链接、旧收藏还能用。
  // ⚠️ 只跳 LEGACY_HTML 里登记过的前台页面；后台不在里面（见上面的说明）。
  if (pathname.endsWith('.html') && LEGACY_HTML[pathname]) {
    res.writeHead(301, { Location: LEGACY_HTML[pathname] + (search || '') });
    return res.end();
  }

  // 安全处理：禁止用 ../../ 跳出 public 目录
  const filePath = path.join(PUBLIC_DIR, path.normalize(relative).replace(/^([/\\])+/, ''));
  // ⚠️ 用 path.relative 判断，不能只用 startsWith：兄弟目录 public-x 会被
  //    「public」前缀误判成在内部（例如 /../public-x/secret.txt）
  const relToPublic = path.relative(PUBLIC_DIR, filePath);
  if (relToPublic.startsWith('..') || path.isAbsolute(relToPublic)) {
    res.writeHead(403); return res.end('403 禁止访问');
  }
  sendFile(req, res, filePath, true);
}

/**
 * 发送后台页面，并在 <head> 里注入「这个入口是谁的」标记。
 * @param {boolean} isStaff true = 协助管理员入口，false = 站长入口
 */
function sendAdminEntry(req, res, filePath, isStaff, staffCtx) {
  fs.readFile(filePath, (err, data) => {
    if (err) { res.writeHead(404); return res.end('404'); }
    // ⚠️ 把入口标记注入到 <head> 最前面（比页面里的「防闪屏」脚本还早执行），
    //    这样首屏脚本才能根据「这是站长入口还是管理员入口」来正确决定要不要藏登录界面。
    //    —— 否则：站长令牌（adminToken）存在时打开管理员入口会被错误藏掉登录框，导致管理员进不去。
    const flag = '<script>window.__ADMIN_ENTRY__ = ' + (isStaff ? "'staff'" : "'owner'") + ';' +
      (staffCtx
        ? 'window.__STAFF__ = ' + JSON.stringify({
          path: String(staffCtx.path || ''),
          name: String(staffCtx.name || '')
        }) + ';'
        : '') +
      '</script>';
    // 先打包（此时资源还是 /css/x.css 原样），再注入站点信息
    let html = assets.bundleHtml(data.toString('utf8')).replace('<head>', '<head>\n' + flag);
    // 图标、分享卡片与前台一致，但**浏览器标签标题要带「后台管理」前缀**：
    // 站长常同时开着前台和后台两个标签，标题一样就分不清哪个是哪个。
    // 前台标题保持站点标题不变（这里只改后台入口返回的 HTML）。
    html = injectSiteMeta(html, requestOrigin(req));
    const baseTitle = siteMeta().siteTitle || siteMeta().siteName || '站点';
    html = html.replace(/<title>[\s\S]*?<\/title>/i,
      '<title>' + (isStaff ? '管理员' : '后台管理') + ' · ' + escHtml(baseTitle) + '</title>');
    // 后台页面同样要去掉 HTML 注释：DevTools 里注释是绿色明文，
    // 会直接把「哪个脚本管哪块、入口怎么隔离」这些实现细节交出去。
    html = html.replace(/<!--[\s\S]*?-->/g, '');
    html = assets.bundleHtml(html);
    html = assets.rewriteUrls(html);
    sendCompressed(req, res, Buffer.from(html, 'utf8'), {
      'Content-Type': 'text/html; charset=utf-8',
      'Cache-Control': 'no-store, no-cache, must-revalidate'
    });
  });
}

/** 能省 bandwidth 的类型：文本类才压，图片本身已经压过了 */
const COMPRESSIBLE = new Set(['.html', '.css', '.js', '.svg', '.json', '.txt', '.xml', '.map']);

/**
 * 压缩结果缓存：同一个文件版本只压一次。
 * admin.js 有 118KB、admin.html 有 61KB，以前每进一次后台都要现场 gzip 一遍。
 * 键用 ETag（= 文件版本），文件一改 ETag 就变，旧缓存最多占几十条，被挤掉即可。
 */
const GZIP_CACHE = new Map();
const GZIP_CACHE_MAX = 80;

/**
 * brotli 缓存：同样的文件版本只压一次。
 * 比 gzip 再小 15%~20%，但首次压缩慢 3~5 倍，所以必须缓存、且用 q=5 而非最高档。
 */
const BR_CACHE = new Map();
const BR_CACHE_MAX = 80;
const BROTLI_OPTS = {
  params: {
    // 质量 9：比 gzip 再小 10%~15%，首次压缩约 3 倍慢，
    // 但启动预热已经把所有前台资源各压了一遍，访客不会等。
    [zlib.constants.BROTLI_PARAM_QUALITY]: 9,
    [zlib.constants.BROTLI_PARAM_SIZE_HINT]: 64 * 1024
  }
};

/**
 * 启动预热：把前台 css/js 预先压好（gzip + brotli）塞进缓存。
 * 首个访客不用等首次压缩（admin.js 118KB，brotli 首次要 ~40ms）。
 */
function warmupAssets() {
  const targets = [];
  ['css', 'js'].forEach(dir => {
    const abs = path.join(PUBLIC_DIR, dir);
    try {
      fs.readdirSync(abs).filter(f => /\.(css|js)$/i.test(f))
        .forEach(f => targets.push(path.join(abs, f)));
    } catch (e) { /* 目录不存在就跳过 */ }
  });
  let done = 0;
  targets.forEach(fp => {
    fs.stat(fp, (e1, st) => {
      if (e1) return;
      const etag = '"' + st.mtimeMs.toString(36) + '-' + st.size.toString(36) + '"';
      fs.readFile(fp, (e2, data) => {
        if (e2) return;
        zlib.gzip(data, { level: 6 }, (e3, gz) => {
          if (!e3 && !GZIP_CACHE.has(etag)) GZIP_CACHE.set(etag, gz);
        });
        zlib.brotliCompress(data, BROTLI_OPTS, (e4, br) => {
          if (!e4 && !BR_CACHE.has(etag)) BR_CACHE.set(etag, br);
          done += 1;
          if (done === targets.length) {
            console.log('  ⚡ 已预热 ' + targets.length + ' 个静态资源（gzip + brotli）');
          }
        });
      });
    });
  });
}

/**
 * 统一出口：能 gzip 就 gzip（Node 自带 zlib，零依赖）。
 * @param {Object} headers 基础响应头
 */
function sendCompressed(req, res, data, headers) {
  const ext = String(headers['Content-Type'] || '').includes('javascript') ? '.js'
    : String(headers['Content-Type'] || '').includes('css') ? '.css'
      : String(headers['Content-Type'] || '').includes('html') ? '.html'
        : String(headers['Content-Type'] || '').includes('svg') ? '.svg' : '';
  const accept = String((req.headers && req.headers['accept-encoding']) || '');
  const acceptBr = /\bbr\b/i.test(accept);
  const acceptGzip = /\bgzip\b/i.test(accept);
  // ⚠️ 必须"gzip 或 br 任一支持"就压：
  //    以前只判断 gzip，客户端若只发 Accept-Encoding: br 就会被原样返回（未压缩）。
  if (!COMPRESSIBLE.has(ext) || (!acceptGzip && !acceptBr)) {
    res.writeHead(200, headers);
    return res.end(data);
  }

  const key = headers.ETag || '';
  const wantBr = /\bbr\b/i.test(accept);

  // ① brotli 优先（更小）
  if (wantBr) {
    const hit = key ? BR_CACHE.get(key) : null;
    if (hit) {
      res.writeHead(200, Object.assign({}, headers, {
        'Content-Encoding': 'br', 'Vary': 'Accept-Encoding'
      }));
      return res.end(hit);
    }
    zlib.brotliCompress(data, BROTLI_OPTS, (err, buf) => {
      if (err) return sendGzip(req, res, data, headers, key);
      if (key) {
        if (BR_CACHE.size >= BR_CACHE_MAX) BR_CACHE.delete(BR_CACHE.keys().next().value);
        BR_CACHE.set(key, buf);
      }
      res.writeHead(200, Object.assign({}, headers, {
        'Content-Encoding': 'br', 'Vary': 'Accept-Encoding'
      }));
      res.end(buf);
    });
    return;
  }

  sendGzip(req, res, data, headers, key);
}

/** gzip 通道（客户端不支持 br 时用，已有缓存逻辑不变） */
function sendGzip(req, res, data, headers, key) {
  const hit = key ? GZIP_CACHE.get(key) : null;
  if (hit) {
    res.writeHead(200, Object.assign({}, headers, {
      'Content-Encoding': 'gzip',
      'Vary': 'Accept-Encoding'
    }));
    return res.end(hit);
  }

  zlib.gzip(data, { level: 6 }, (err, buf) => {
    if (err) { res.writeHead(200, headers); return res.end(data); }
    if (key) {
      if (GZIP_CACHE.size >= GZIP_CACHE_MAX) GZIP_CACHE.delete(GZIP_CACHE.keys().next().value);
      GZIP_CACHE.set(key, buf);
    }
    res.writeHead(200, Object.assign({}, headers, {
      'Content-Encoding': 'gzip',
      'Vary': 'Accept-Encoding'
    }));
    res.end(buf);
  });
}

/**
 * 读取并返回一个文件
 * @param {string} filePath 磁盘上的绝对路径
 * @param {boolean} allowFallback 找不到时是否返回一个 HTML 版的 404 页
 */
/** 分组列表 + 统计（分类数 / 资源数），后台和前台侧栏都用这一份 */
function groupsWithCounts() {
  const catCount = categories.countsByGroup();
  const groupOf = {};
  categories.readAll().forEach(c => { groupOf[c.id] = c.groupId; });
  const resCount = {};
  db.readAll().forEach(r => {
    const gid = groupOf[r.category];
    if (gid) resCount[gid] = (resCount[gid] || 0) + 1;
  });
  return groups.readAll().map(g => ({
    ...g,
    categoryCount: catCount[g.id] || 0,
    resourceCount: resCount[g.id] || 0
  }));
}

/** 站点名称 / 标签页标题 / 图标：设置优先，空则回退 config 与默认 favicon */
function siteMeta() {
  const pub = settings.publicRead();
  const siteName = pub.siteName || config.siteName;
  return {
    siteName,
    // 默认显示站点名称：非空标题不会回退显示网址/IP，且所有页面保持一致
    siteTitle: pub.siteTitle || siteName,
    siteIcon: pub.siteIcon || '/favicon.svg?v=20261023'
  };
}

/**
 * 替换某条 <meta property/name="key" content="..."> 的 content 值。
 * 属性顺序不固定（content 可能在 property 前面），所以先定位整个标签，再改标签里的 content。
 */
function setMetaContent(html, key, value) {
  const tagRe = new RegExp('(<meta\\b[^>]*(?:property|name)=["\']' + key + '["\'][^>]*>)', 'i');
  return String(html).replace(tagRe, tag => tag.replace(/(content=["'])[^"']*(["'])/i,
    (m, open, close) => open + value + close));
}

/**
 * 把静态 HTML 里的 <title> / favicon / 分享卡片（og:*）换成后台配置。
 * ⚠️ og:site_name / og:title 以前是写死在 index.html 里的：
 *    后台把站名从「资源小站」改成别的，微信/QQ 分享出去的卡片还是旧名字。
 *    现在统一在这里注入，改名只需要改「站点设置」一处。
 * @param {string} origin 形如 http://localhost:4000（og:image 必须是绝对地址，爬虫才抓得到）
 */
function injectSiteMeta(html, origin) {
  const meta = siteMeta();
  const iconAbs = /^https?:\/\//i.test(meta.siteIcon)
    ? meta.siteIcon
    : String(origin || '') + meta.siteIcon;
  let out = String(html)
    .replace(/<title>[\s\S]*?<\/title>/i, '<title>' + escHtml(meta.siteTitle) + '</title>')
    // ⚠️ 用函数式替换：'$1' + value + '$2' 的写法里，value 中的 $& / $' 会被
    //    当成「替换模式」解析，把页面剩余 HTML 注入进来（页面结构错乱）。
    .replace(/(<link\b[^>]*\brel=["']icon["'][^>]*\bhref=["'])[^"']*(["'])/i,
      (m, open, close) => open + escHtml(meta.siteIcon) + close);
  out = setMetaContent(out, 'og:site_name', escHtml(meta.siteName));
  out = setMetaContent(out, 'og:title', escHtml(meta.siteTitle));
  /**
   * 给 css / js 的引用加「文件版本」查询串（?v=<mtime36>）。
   *
   * 为什么必须这么做：ETag 只能表达"服务端内容变没变"，
   * 一旦出现"源文件没变、返回内容变了"（比如之前的类名转换），
   * 或者浏览器过度信任旧 ETag，用户就会一直看到旧样式 ——
   * 表现是"页面全乱"，而实际代码是好的，只能靠手动清缓存恢复。
   * 带上文件自己的 mtime，文件一改 URL 就变，浏览器必然重新下载。
   */
  out = out.replace(/(href|src)="(\/(?:css|js)\/[^"?]+)(?:\?[^"]*)?"/g, (m, attr, p) => {
    try {
      const st = fs.statSync(path.join(PUBLIC_DIR, p));
      return attr + '="' + p + '?v=' + Math.floor(st.mtimeMs).toString(36) + '"';
    } catch (e) {
      return m;   // 取不到就保留原样，别让资源 404
    }
  });

  // 页面里埋一份「磁盘上的代码版本」：和 /api/site 返回的 build 不一致 → 提示重启
  // 同时埋一份「登录/注册开关」：首屏脚本可立即判断是否必须登录，避免先渲染再跳转的闪烁
  const authFlags = settings.authFlags();
  out = out.replace(/<head>/i, '<head>\n  <script>window.__AUTH_FLAGS__=' +
    JSON.stringify(authFlags) + ';window.__BUILD__=' + JSON.stringify(diskBuild()) + ';</script>');
  // 没有 og:image 就补一条（用站点图标），分享卡不再是没图的灰块
  if (iconAbs && !/property=["']og:image["']/i.test(out)) {
    out = out.replace(/(<meta\b[^>]*\bproperty=["']og:title["'][^>]*>)/i,
      '$1\n  <meta property="og:image" content="' + escHtml(iconAbs) + '" />');
  }
  return out;
}

/**
 * 返回前对 JS / CSS 做一次「去注释 + 去缩进」压缩（实现见 server/minify.js）。
 *
 * 目的：让浏览器里看到的源码没有注释、没有缩进，降低可读性 ——
 *      **这不是加密**，前端代码必然能被人看到（见 docs/前端代码保护.md）。
 * 关闭方式：环境变量 DISABLE_MINIFY=1（排查压缩相关问题时用）。
 */
function maybeMinify(filePath, ext, data, stat) {
  if (process.env.DISABLE_MINIFY === '1') return data;
  if (ext !== '.js' && ext !== '.css') return data;
  return minify.transform(filePath, ext, data, stat);
}

/* ---------------------------- 访问密码闸门 ---------------------------- */

// 闸门开启时仍然放行的静态资源（密码页自己要加载样式/图标）
const GATE_ASSET_RE = /\.(css|js|mjs|png|jpe?g|gif|webp|svg|ico|woff2?|ttf|map|txt)$/i;
const GATE_FILE = path.join(PUBLIC_DIR, 'gate.html');

/** 访问密码已经验证过（Cookie 里的通行证有效） */
function gatePassed(req) {
  return gate.check(readCookie(req, gate.COOKIE));
}

/**
 * 不受闸门影响的路径：
 * 后台入口与后台接口（那里有自己的登录密码，不该再被访客口令拦一道）、
 * 以及探活接口。
 */
function gateExempt(pathname) {
  if (pathname === '/health') return true;
  if (pathname === config.adminPath || pathname === config.staffPath) return true;
  return /^\/api\/(staff|admins|audit|backup|login|logout|settings|users|user-settings|admin|staff)(\/|$)/.test(pathname);
}

/** 返回访问密码页（标题用站点名，带 next 回跳） */
function sendGatePage(req, res) {
  fs.readFile(GATE_FILE, 'utf8', (err, html) => {
    if (err) {
      res.writeHead(500, { 'Content-Type': 'text/plain; charset=utf-8' });
      return res.end('访问密码页缺失（public/gate.html）');
    }
    const meta = siteMeta();
    const raw = String((url.parse(req.url, true).query.next) || '/');
    // 回跳地址必须是站内路径，挡掉 //evil.com 这种协议相对跳转
    const next = raw.charAt(0) === '/' && raw.charAt(1) !== '/' ? raw.slice(0, 500) : '/';
    const body = html
      .replace(/__SITE__/g, escHtml(meta.siteName || config.siteName))
      .replace(/__NEXT__/g, escHtml(next));
    res.writeHead(200, {
      'Content-Type': 'text/html; charset=utf-8',
      'Cache-Control': 'no-store, must-revalidate'
    });
    res.end(body);
  });
}

function sendFile(req, res, filePath, allowFallback) {  fs.stat(filePath, (statErr, st) => {
    if (statErr || !st.isFile()) {
      if (allowFallback) return sendNotFoundPage(res, '页面不存在');
      res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' });
      return res.end('404');
    }

    const ext = path.extname(filePath).toLowerCase();
    const isHtml = ext === '.html';
    // ⚠️ 页面 / 样式 / 脚本一律「不缓存内容」：
    //    以前这里什么缓存头都不发，浏览器会按自己的猜测缓存 CSS/JS，
    //    结果改完样式刷新了还是旧样子（真实踩过，用户以为没改）。
    //    图片、字体这类资源可以放心缓存，加快重复打开的速度。
    const cacheable = ['.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg', '.ico', '.woff2'];
    // 头像文件会被原地替换重绘：不走长缓存，改为 ETag 协商，保证换图立刻生效
    const isAvatarFile = String(filePath).replace(/\\/g, '/').includes('/assets/avatars/');

    // ETag：让「no-cache」变成 304 协商，而不是每次把 30~80KB 重新下一遍。
    // 以前只有 Cache-Control: no-cache、没有验证器，所以每次刷新都是 200 全量。
    // ⚠️ HTML 里注入了站点名称 / 图标 / 分享卡片 / 代码版本：只按文件 mtime 算 ETag 的话，
    //    后台改完站名浏览器还在用旧页面；改了 server/ 也会拿到旧 HTML（版本自查就失效了）。
    //    所以把「站点设置版本号 + 磁盘代码版本」都算进 ETag。
    const settingsRev = isHtml ? (settings.publicRead().rev || 0) : '';
    // ⚠️ 服务端会对 HTML 做"删注释"这类加工：源文件没变，但发给浏览器的内容变了。
    //    ETag 必须把这个加工版本算进去，否则浏览器拿旧 ETag 命中 304，永远看不到新页面。
    const HTML_PIPELINE = 'c2';   // 每次改 HTML 加工逻辑就 +1
    const etag = '"' + st.mtimeMs.toString(36) + '-' + st.size.toString(36) +
      (isHtml ? '-v' + settingsRev + '-b' + diskBuild() + '-p' + HTML_PIPELINE : '') + '"';
    // 带 ?v=<file mtime> 的 css/js：URL 本身随内容变化，可以放心长缓存 + immutable，
    // 浏览器连 304 都不用发（今天日志里有 585 次 304 协商，全是这些资源）。
    const versioned = (ext === '.css' || ext === '.js') && (/[?&]v=/.test(String(req.url || '')) || String(req.url || '').indexOf('/a/') === 0);
    let cacheControl;
    if (isHtml) {
      // HTML 一律不缓存：页面结构/文案随时会改，缓存住只会让用户看到旧版本
      // （反复出现"注释删了还看得到""改了文案没生效"都是它）。
      // 之前用 no-cache 只要求"验证"，浏览器仍可能拿本地副本；no-store 是彻底不存。
      cacheControl = 'no-store, no-cache, must-revalidate';
    } else if (versioned) {
      cacheControl = 'public, max-age=31536000, immutable';
    } else {
      cacheControl = (cacheable.includes(ext) && !isAvatarFile)
        ? 'public, max-age=86400' : 'no-cache, must-revalidate';
    }
    const headers = {
      'Content-Type': MIME_TYPES[ext] || 'application/octet-stream',
      'Cache-Control': cacheControl,
      'ETag': etag
    };

    const inm = String(req.headers['if-none-match'] || '');
    if (inm && inm.split(',').map(x => x.trim()).indexOf(etag) !== -1) {
      res.writeHead(304, headers);
      return res.end();
    }

    fs.readFile(filePath, (err, data) => {
      if (err) {
        if (allowFallback) return sendNotFoundPage(res, '页面不存在');
        res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' });
        return res.end('404');
      }
      if (isHtml) {
        let html = data.toString('utf8');
        // ⚠️ 顺序很关键：先打包，再注入站点信息。
        //    injectSiteMeta 会给 /css/x.css 追加 ?v=<mtime>，
        //    打包正则要求 href 紧接引号，先注入就会全部匹配不上（踩过）。
        html = html.replace(/<!--[\s\S]*?-->/g, '');
        html = assets.bundleHtml(html);              // 4 css + 7 js → 各 1 个
        html = injectSiteMeta(html, requestOrigin(req));
        html = assets.rewriteUrls(html);             // 残余单文件引用 → /a/<token>
        data = Buffer.from(html, 'utf8');
      }
      else {
        // JS 里可能有动态加载的路径（router.js 的 loadScript('/js/home.js')），
        // 不跟着改写就会去拉不存在的 /js/home.js（已被 /a/ 取代）
        if (ext === '.js') data = Buffer.from(assets.rewriteUrls(data.toString('utf8')), 'utf8');
        data = maybeMinify(filePath, ext, data, st);
      }
      sendCompressed(req, res, data, headers);
    });
  });
}

/**
 * 资源写入前先校验「分类」：
 * ⚠️ 分类必须是真实存在的，否则会出现"归属不明"的孤儿资源
 *    —— 前台没有对应分类入口，这条资源就成了谁都看不到的死数据。
 */
function assertCategory(body, isUpdate) {
  if (body.category === undefined || body.category === '') {
    if (isUpdate) return;                       // 编辑时不传分类，表示不动它
    const e = new Error('请选择资源分类');
    e.status = 400;
    throw e;
  }
  if (!categories.get(String(body.category))) {
    const e = new Error('分类不存在，请先在「分类管理」里添加这个分类');
    e.status = 400;
    throw e;
  }
}

/**
 * 解析「批量导入」的文本
 * 每行格式：标题 | 分类 | 网盘 | 链接 | 提取码 | 大小 | 简介
 * - 分隔符支持半角/全角竖线和 Tab；# 开头的行当注释
 * - 分类可以写 id 或中文名；网盘/提取码/大小/简介可留空
 * @returns {{ items: Array, skipped: Array<{line:number, reason:string}> }}
 */
function parseImportText(text) {
  const cats = categories.readAll();
  const items = [];
  const skipped = [];
  const lines = String(text || '').replace(/\r/g, '').split('\n');
  let validSeen = 0;

  lines.forEach((raw, i) => {
    const line = raw.trim();
    if (!line || line.startsWith('#')) return;
    validSeen += 1;
    if (validSeen > 200) {
      skipped.push({ line: i + 1, reason: '一次最多导入 200 行' });
      return;
    }

    const parts = line.split(/\s*[|｜\t]\s*/);
    const title = String(parts[0] || '').trim();
    const catRaw = String(parts[1] || '').trim();
    const disk = String(parts[2] || '').trim();
    const link = String(parts[3] || '').trim();
    const code = String(parts[4] || '').trim();
    const size = String(parts[5] || '').trim();
    const desc = String(parts[6] || '').trim();

    if (!title || !link) {
      skipped.push({ line: i + 1, reason: '标题和链接是必填的' });
      return;
    }
    if (!/^https?:\/\//i.test(link)) {
      skipped.push({ line: i + 1, reason: '链接要以 http:// 或 https:// 开头' });
      return;
    }
    const cat = cats.find(c => c.id === catRaw || c.name === catRaw);
    if (!cat) {
      skipped.push({ line: i + 1, reason: '分类不存在：' + (catRaw || '（空）') });
      return;
    }

    items.push({
      title,
      category: cat.id,
      links: [{ netdisk: disk || '其他网盘', link, code, size }],
      description: desc
    });
  });

  return { items, skipped };
}

/* ---------------------------- 接口逻辑 ---------------------------- */

/**
 * 所有 /api/ 开头的请求都在这里处理
 * 接口一览（写得很直白，方便新手照着改）：
 *   GET    /api/site                      站点信息（名称、分类、网盘、每页条数、页脚配置）
 *   GET    /api/settings                 站点设置（页脚）
 *   PUT    /api/settings                 保存站点设置 🔒
 *   GET    /api/user-settings            用户登录/注册开关（用户管理模块） 🔒
 *   PUT    /api/user-settings            保存用户登录/注册开关 🔒
 *   GET    /api/resources                 资源列表 ?keyword=&category=&netdisk=&sort=&page=&pageSize=
 *   GET    /api/resources/:id             资源详情
 *   POST   /api/resources/:id/view        浏览量 +1
 *   POST   /api/resources/:id/like        点赞 +1
 *   POST   /api/reports                   报告链接失效（免登录，按 IP 限频 + 去重）
 *   GET    /api/reports                   失效反馈列表 ?status=pending|resolved|ignored|all 🔒
 *   PUT    /api/reports/:id               处理一条反馈 { status } 🔒
 *   GET    /api/backup                    下载整站数据备份（JSON 附件）👑
 *   POST   /api/backup/restore            从备份恢复数据（会先留档当前数据）👑
 *   GET    /api/announcements             公告列表（前台只返回启用的；?scope=all 需管理员）
 *   POST   /api/announcements             发布公告 🔒
 *   PUT    /api/announcements/:id         修改公告 🔒
 *   DELETE /api/announcements/:id         删除公告 🔒
 *   POST   /api/auth/register             用户注册（注册完自动登录）
 *   POST   /api/auth/login                用户登录
 *   POST   /api/auth/logout               退出登录（请求头 X-User-Token）
 *   GET    /api/auth/me                   当前登录用户
 *   POST   /api/auth/password             用户自己修改密码（需旧密码）
 *   GET    /api/users                     用户列表 🔒
 *   PUT    /api/users/:id                 编辑用户 / 启用禁用 / 重置密码 🔒
 *   DELETE /api/users/:id                 删除用户 🔒
 *   GET    /api/stats                     统计信息
 *   GET    /api/netdisks                 网盘类型列表（带每个网盘的资源数）
 *   POST   /api/netdisks                 新增网盘类型 🔒
 *   PUT    /api/netdisks/:name           修改网盘（改名会级联更新资源）🔒
 *   POST   /api/netdisks/:name/move      网盘上移 / 下移（调整前台下拉顺序）🔒
 *   DELETE /api/netdisks/:name           删除网盘（有资源在用则拒绝）🔒
 *
 *   GET    /api/categories                分类列表（带每个分类下的资源数）
 *   GET    /api/covers                    内置封面图列表
 *   GET    /api/uploads                   已上传的图片列表
 *   POST   /api/login                     后台登录（校验密码）
 *   POST   /api/upload                    上传封面图（multipart 表单）🔒
 *   POST   /api/resources                 新增资源 🔒
 *   POST   /api/resources/batch-import    批量导入资源 { text } 🔒
 *   POST   /api/resources/batch-delete    批量删除资源 { ids: [] } 🔒
 *   PUT    /api/resources/:id             修改资源 🔒
 *   DELETE /api/resources/:id             删除资源 🔒
 *   POST   /api/categories                新增分类 🔒
 *   PUT    /api/categories/:id            修改分类（改名 / 换颜色）🔒
 *   DELETE /api/categories/:id            删除分类 🔒
 *   POST   /api/categories/:id/move       分类上移 / 下移 🔒
 *
 *   🔒 = 需要在请求头里带 X-Admin-Token: 管理密码
 *   👑 = 仅站长（后台密码）可用，协助管理员不行
 */
async function handleApi(req, res, pathname, query) {
  const method = req.method.toUpperCase();

  // 预检请求
  if (method === 'OPTIONS') return sendJson(res, 200, { ok: true });

  /* ---------- 访问密码：校验口令，换一张通行证 Cookie ----------
     口令错 5 次封 10 分钟；成功后 30 天不用再输。 */
  if (pathname === '/api/gate/verify' && method === 'POST') {
    const wait = ratelimit.check('gate', req);
    if (wait) return sendTooMany(res, wait, '尝试次数太多了，请 ' + Math.ceil(wait / 60) + ' 分钟后再试');

    if (!gate.isEnabled()) return sendJson(res, 200, { ok: true, message: '本站已无需访问密码' });

    const body = await readBody(req);
    if (!gate.verifyPassword(body.password)) {
      const blocked = ratelimit.fail('gate', req);
      if (blocked) return sendTooMany(res, blocked, '尝试次数太多了，请 ' + Math.ceil(blocked / 60) + ' 分钟后再试');
      return sendJson(res, 403, { ok: false, message: '访问密码不正确，请重新输入' });
    }
    ratelimit.pass('gate', req);
    const cookie = ['sg_pass=' + encodeURIComponent(gate.issue()), 'Path=/', 'HttpOnly', 'SameSite=Strict',
      'Max-Age=' + Math.floor(gate.TTL / 1000)];
    if (process.env.COOKIE_SECURE === '1') cookie.push('Secure');
    res.setHeader('Set-Cookie', cookie.join('; '));
    return sendJson(res, 200, { ok: true, message: '验证通过' });
  }

  /* ---------- 数据同步：变更指纹（两端轮询它，发现数据动过就刷新） ----------
     站长端与协助管理员端用的是同一份数据，本来就是一致的；
     这个接口只是告诉前端"数据刚刚有没有被别人改过"。 */
  if (pathname === '/api/sync' && method === 'GET') {
    if (!currentActor(req)) return sendJson(res, 401, { ok: false, message: denied(req) });
    return sendJson(res, 200, { ok: true, data: sync.fingerprint() });
  }

  /* ---------- 操作日志（只有站长能看） ---------- */
  if (pathname === '/api/audit' && method === 'GET') {
    if (!isOwner(req)) return sendJson(res, 401, { ok: false, message: '只有站长可以查看操作日志' });
    const data = audit.query({
      page: query.page,
      pageSize: query.pageSize,
      actor: query.actor,
      action: query.action,
      keyword: query.keyword,
      excludeRole: 'owner'        // ⚠️ 操作日志只给站长看「管理员（协助）」的操作，过滤掉站长自己的记录
    });
    return sendJson(res, 200, {
      ok: true,
      data: Object.assign({}, data, { actors: audit.actors('owner'), actions: audit.actions('owner') })
    });
  }

  /* ---------- 一键备份 / 恢复（只有站长能碰） ----------
     ⚠️ 恢复属于「覆盖整站数据」的高危操作：
        ① 先校验备份包结构（backup.validate）② 把当前数据另存一份
        ③ 才逐文件原子写入。任何一步失败都不会留下半套数据。 */
  /* ---------- 更新检查（仅站长） ----------
     版本号来自 git commit；data/ 不在版本控制里，更新只动代码不动数据。 */
  if (pathname === '/api/update/check' && method === 'GET') {
    if (!isOwner(req)) return sendJson(res, 401, { ok: false, message: '只有站长可以检查更新' });
    const caps = await update.capabilities();
    const r = await update.check();
    return sendJson(res, 200, { ok: true, data: Object.assign({}, r, {
      // 网页更新本身只要 git 仓库且工作区干净即可；是否由 PM2/systemd 托管只影响「重启服务」按钮
      canApply: caps.isGit && !caps.dirty,
      isGit: caps.isGit, branch: caps.branch, dirty: caps.dirty, supervised: caps.supervised,
      state: update.readState()
    }) });
  }

  if (pathname === '/api/update/apply' && method === 'POST') {
    if (!isOwner(req)) return sendJson(res, 401, { ok: false, message: '只有站长可以执行更新' });
    const body = await readBody(req);
    const r = await update.apply(!!body.dryRun);
    if (r.ok && !body.dryRun) {
      logAction(req, '更新网站代码', { type: '站点更新', id: 'update' },
        { before: r.before }, { after: r.after });
    }
    return sendJson(res, r.ok ? 200 : 400, { ok: !!r.ok, data: r, message: r.message });
  }

  if (pathname === '/api/update/rollback' && method === 'POST') {
    if (!isOwner(req)) return sendJson(res, 401, { ok: false, message: '只有站长可以回滚' });
    const body = await readBody(req);
    const r = await update.rollback(body && body.sha);
    return sendJson(res, r.ok ? 200 : 400, { ok: !!r.ok, data: r, message: r.message });
  }

  if (pathname === '/api/update/restart' && method === 'POST') {
    if (!isOwner(req)) return sendJson(res, 401, { ok: false, message: '只有站长可以重启服务' });
    const caps = await update.capabilities();
    if (!caps.supervised) {
      return sendJson(res, 400, {
        ok: false,
        message: '当前进程不由 PM2 / systemd 托管，网页重启会导致站点停掉。请联系运维手动重启。'
      });
    }
    sendJson(res, 200, { ok: true, message: '服务将在 1 秒后重启，刷新页面即可' });
    setTimeout(() => { try { process.exit(0); } catch (e) { /* ignore */ } }, 900);
    return;
  }

  if (pathname === '/api/backup' && method === 'GET') {
    if (!isOwner(req)) return sendJson(res, 401, { ok: false, message: denied(req) });
    // 计数器是延迟落盘的：导出前先写一次，免得备份漏掉最后几秒的浏览量
    db.flushCounters();
    try { metrics.flush(); } catch (e) { /* 指标写盘失败不该挡住导出 */ }
    const bundle = backup.exportBundle();
    const d = new Date();
    const p = n => String(n).padStart(2, '0');
    const stamp = '' + d.getFullYear() + p(d.getMonth() + 1) + p(d.getDate()) +
      '-' + p(d.getHours()) + p(d.getMinutes());
    const filename = 'resource-site-backup-' + stamp + '.json';
    const text = JSON.stringify(bundle, null, 2);
    res.writeHead(200, {
      'Content-Type': 'application/json; charset=utf-8',
      'Content-Disposition': 'attachment; filename="' + filename + '"',
      'Cache-Control': 'no-store'
    });
    res.end(text);
    logAction(req, '导出数据备份', { type: '站点设置', id: 'backup', name: filename }, null, {
      资源: bundle.counts.resources, 用户: bundle.counts.users, 大小: Math.max(1, Math.round(Buffer.byteLength(text) / 1024)) + ' KB'
    });
    return;
  }

  if (pathname === '/api/backup/restore' && method === 'POST') {
    if (!isOwner(req)) return sendJson(res, 401, { ok: false, message: denied(req) });
    // 整份备份可能远超普通接口的 2MB 上限，这里单独放宽到 30MB
    // 备份里现在还会带资源封面图（base64 会膨胀），上限放到 80MB
    const body = await readBody(req, 80 * 1024 * 1024);
    const result = backup.restoreBundle(body);
    logAction(req, '恢复数据备份', { type: '站点设置', id: 'backup', name: '从备份恢复' }, null, {
      恢复项: result.restored.join('、'),
      资源: result.counts.resources || 0,
      用户: result.counts.users || 0,
      恢复前留档: result.backupDir,
      引用提示: (result.warnings || []).length
    });
    console.log('♻️  已从备份恢复数据（恢复前留档：data/' + result.backupDir + '）');
    if ((result.warnings || []).length) {
      result.warnings.forEach(w => console.log('   ⚠️  ' + w));
    }
    const warnNote = (result.warnings || []).length
      ? '；⚠️ 有 ' + result.warnings.length + ' 处引用提示（个别资源可能显示为未分类）'
      : '';
    return sendJson(res, 200, {
      ok: true,
      data: result,
      message: '数据已恢复（共 ' + (result.counts.resources || 0) + ' 条资源），恢复前的数据已留档' +
        (result.keyMismatch
          ? '；⚠️ 这份备份来自另一台机器（密钥不同），管理员「查看密码」需要重新设置一次'
          : '') + warnNote
    });
  }

  /* ---------- 管理员（招募的协助人员）：列表 / 新增 / 改权限 / 删除 ---------- */
  if (pathname === '/api/admins' && method === 'GET') {
    if (!isOwner(req)) return sendJson(res, 401, { ok: false, message: denied(req) });
    // 站长视角：额外返回专属地址与密钥（密钥只在这个接口出现）
    return sendJson(res, 200, { ok: true, data: { list: admins.listForOwner(), perms: admins.PERMS } });
  }
  if (pathname === '/api/admins' && method === 'POST') {
    if (!isOwner(req)) return sendJson(res, 401, { ok: false, message: denied(req) });
    const body = await readBody(req);
    const item = admins.create(body);
    logAction(req, '添加管理员', { type: '管理员', id: item.id, name: item.name },
      null, { name: item.name, perms: item.perms });
    // item 里带 path 与 key —— 站长创建后立刻能看到并复制给本人
    return sendJson(res, 201, { ok: true, data: item, message: '管理员已添加，请把专属地址和密钥发给他' });
  }
  /* ---------- 批量删除（管理员 / 网盘 / 分组）----------
     统一约定：body 里给 id（或 name）数组，逐条按**单条删除的既有规则**处理。
     不满足条件的（分组非空、网盘被引用）不删，把原因带回去 ——
     批量与单条的约束完全一致，不会出现"批量能删掉单条不让删的"。 */
  if (pathname === '/api/admins/batch-delete' && method === 'POST') {
    if (!isOwner(req)) return sendJson(res, 401, { ok: false, message: denied(req) });
    const body = await readBody(req);
    const ids = Array.isArray(body.ids) ? body.ids.map(String).slice(0, 100) : [];
    if (!ids.length) return sendJson(res, 400, { ok: false, message: '没有选择要删除的管理员' });
    const skipped = [];
    let deleted = 0;
    for (const id of ids) {
      try {
        const item = admins.list().find(a => a.id === id);
        if (!item) { skipped.push({ key: id, reason: '已不存在' }); continue; }
        const gone = admins.remove(id, item.rev);
        if (!gone) { skipped.push({ key: id, reason: '已不存在' }); continue; }
        deleted += 1;
      } catch (err) {
        skipped.push({ key: id, reason: err.message || '删除失败' });
      }
    }
    if (deleted) logAction(req, '批量删除管理员', { type: '管理员', id: 'batch' },
      null, { 数量: deleted, 跳过: skipped.length });
    return sendJson(res, 200, {
      ok: true, data: { deleted, skipped },
      message: '已删除 ' + deleted + ' 位管理员' + (skipped.length ? '，' + skipped.length + ' 位未删除' : '')
    });
  }

  if (pathname === '/api/netdisks/batch-delete' && method === 'POST') {
    if (!can(req, 'footer')) return sendJson(res, 401, { ok: false, message: denied(req) });
    const body = await readBody(req);
    const names = Array.isArray(body.names) ? body.names.map(String).slice(0, 100) : [];
    if (!names.length) return sendJson(res, 400, { ok: false, message: '没有选择要删除的网盘' });
    const skipped = [];
    let deleted = 0;
    for (const name of names) {
      try {
        const item = netdisks.readAll().find(n => n.name === name);
        if (!item) { skipped.push({ key: name, reason: '已不存在' }); continue; }
        const okDel = netdisks.remove(name, item.rev);
        if (!okDel) { skipped.push({ key: name, reason: '已不存在' }); continue; }
        deleted += 1;
      } catch (err) {
        skipped.push({ key: name, reason: err.message || '删除失败' });
      }
    }
    if (deleted) logAction(req, '批量删除网盘', { type: '网盘', id: 'batch' },
      null, { 数量: deleted, 跳过: skipped.length });
    return sendJson(res, 200, {
      ok: true, data: { deleted, skipped },
      message: '已删除 ' + deleted + ' 个网盘' + (skipped.length ? '，' + skipped.length + ' 个未删除' : '')
    });
  }

  if (pathname === '/api/groups/batch-delete' && method === 'POST') {
    if (!can(req, 'resource')) return sendJson(res, 401, { ok: false, message: denied(req) });
    const body = await readBody(req);
    const ids = Array.isArray(body.ids) ? body.ids.map(String).slice(0, 100) : [];
    if (!ids.length) return sendJson(res, 400, { ok: false, message: '没有选择要删除的分组' });
    const skipped = [];
    let deleted = 0;
    const catCountOf = (gid) => (categories.readAll() || [])
      .filter(c => (c.groupId || 'general') === gid).length;
    for (const id of ids) {
      try {
        const item = groups.readAll().find(g => g.id === id);
        if (!item) { skipped.push({ key: id, reason: '已不存在' }); continue; }
        const gone = groups.remove(id, item.rev, catCountOf(id));
        if (!gone) { skipped.push({ key: id, reason: '已不存在' }); continue; }
        deleted += 1;
      } catch (err) {
        skipped.push({ key: id, reason: err.message || '删除失败' });
      }
    }
    if (deleted) logAction(req, '批量删除分组', { type: '分组', id: 'batch' },
      null, { 数量: deleted, 跳过: skipped.length });
    return sendJson(res, 200, {
      ok: true, data: { deleted, skipped },
      message: '已删除 ' + deleted + ' 个分组' + (skipped.length ? '，' + skipped.length + ' 个未删除' : '')
    });
  }

  /* ---------- 重置某位管理员的密钥与专属地址（仅站长） ---------- */
  const adminRegenMatch = pathname.match(/^\/api\/admins\/([^/]+)\/regenerate$/);
  if (adminRegenMatch && method === 'POST') {
    if (!isOwner(req)) return sendJson(res, 401, { ok: false, message: denied(req) });
    const before = admins.list().find(a => a.id === adminRegenMatch[1]);
    const item = admins.regenerate(adminRegenMatch[1]);
    if (!item) return sendJson(res, 404, { ok: false, message: '管理员不存在' });
    logAction(req, '重置管理员密钥', { type: '管理员', id: item.id, name: item.name },
      null, null);
    return sendJson(res, 200, {
      ok: true, data: item,
      message: '已生成新的地址与密钥，旧地址立即失效' + (before ? '' : '')
    });
  }

  const adminMatch = pathname.match(/^\/api\/admins\/([^/]+)$/);
  if (adminMatch) {
    if (!isOwner(req)) return sendJson(res, 401, { ok: false, message: denied(req) });
    const aid = adminMatch[1];
    if (method === 'PUT') {
      const body = await readBody(req);
      const before = admins.list().find(a => a.id === aid);
      const item = admins.update(aid, body);
      if (!item) return sendJson(res, 404, { ok: false, message: '管理员不存在' });
      if (body.perms !== undefined || body.name !== undefined
          || body.email !== undefined || body.active !== undefined) {
        logAction(req, '修改管理员', { type: '管理员', id: aid, name: item.name },
          before ? { name: before.name, perms: before.perms } : null,
          { name: item.name, perms: item.perms });
      }
      return sendJson(res, 200, { ok: true, data: item, message: '已保存' });
    }
    if (method === 'DELETE') {
      const before = admins.list().find(a => a.id === aid);
      const gone = admins.remove(aid, query.rev);
      if (!gone) return sendJson(res, 404, { ok: false, message: '管理员不存在' });
      logAction(req, '删除管理员', { type: '管理员', id: aid, name: before ? before.name : '' },
        before ? { name: before.name } : null, null);
      return sendJson(res, 200, { ok: true, message: '已删除管理员「' + (before ? before.name : '') + '」' });
    }
  }

  /* ---------- 协助管理员登录（用户名或邮箱 + 密码） ---------- */
  /* ---------- 账户信息设置：本人自助维护用户名 / 邮箱 / 密码 ---------- */
  if (pathname === '/api/staff/account' && method === 'GET') {
    const me = admins.byToken(sessionToken(req, 'staff'));
    if (!me) { res.writeHead(401); res.end(JSON.stringify({ ok: false, message: '\u8bf7\u5148\u767b\u5f55' })); return; }
    sendJson(res, 200, { ok: true, data: me });
    return;
  }
  if (pathname === '/api/staff/account' && method === 'PUT') {
    const me = admins.byToken(sessionToken(req, 'staff'));
    if (!me) { res.writeHead(401); res.end(JSON.stringify({ ok: false, message: '\u8bf7\u5148\u767b\u5f55' })); return; }
    const body = await readBody(req);
    try {
      const r = admins.updateSelf(me.id, body);
      if (!r) { sendJson(res, 404, { ok: false, message: '\u8d26\u53f7\u4e0d\u5b58\u5728' }); return; }
      // 变更前后：只记关键字段，密码不记内容（audit 会自动脱敏）
      const before = {}; const after = {};
      if (body.name !== undefined && body.name !== me.name) {
        before.name = me.name; after.name = r.name;
      }
      if (body.email !== undefined && body.email !== (me.email || '')) {
        before.email = me.email || ''; after.email = r.email || '';
      }
      if (Object.keys(after).length) {
        audit.add({ actor: r.name, role: 'staff', action: '账户信息设置',
          target: { type: '管理员', id: me.id, name: r.name }, before, after, req });
      }
      sendJson(res, 200, { ok: true, data: r, message: '\u5df2\u4fdd\u5b58' });
      return;
    } catch (err) {
      const status = (err.status && err.status >= 400 && err.status < 500) ? err.status : 400;
      sendJson(res, status, { ok: false, message: err.message });
      return;
    }
  }

  /* 专属地址对应的管理员名称（登录页展示用；只回名称，不泄露任何凭据） */
  if (pathname === '/api/staff/context' && method === 'GET') {
    const ctx = admins.byPath(query.path);
    return sendJson(res, 200, {
      ok: true,
      data: ctx ? { name: ctx.name, active: ctx.active } : null
    });
  }

  if (pathname === '/api/staff/login' && method === 'POST') {
    const wait = ratelimit.check('staffLogin', req);
    if (wait) return sendTooMany(res, wait, '登录失败次数太多了，请 ' + Math.ceil(wait / 60) + ' 分钟后再试');

    const body = await readBody(req);
    try {
      const r = admins.login(body.path, body.key);
      ratelimit.pass('staffLogin', req);
      // 令牌同时写进 httpOnly Cookie：JS 读不到，XSS 偷不走
      setSessionCookie(res, 'staff', r.token, 30 * 86400000);
      return sendJson(res, 200, { ok: true, data: r, message: '登录成功' });
    } catch (err) {
      // ⚠️ 只有「账号或密码不对」才计入失败；被停用（403）不该算爆破
      if (err.status !== 403) {
        const blocked = ratelimit.fail('staffLogin', req);
        if (blocked) return sendTooMany(res, blocked, '登录失败次数太多了，请 ' + Math.ceil(blocked / 60) + ' 分钟后再试');
      }
      throw err;
    }
  }
  if (pathname === '/api/staff/me' && method === 'GET') {
    return sendJson(res, 200, { ok: true, data: admins.byToken(sessionToken(req, 'staff')) });
  }
  if (pathname === '/api/staff/logout' && method === 'POST') {
    admins.logout(sessionToken(req, 'staff'));
    clearSessionCookie(res, 'staff');
    return sendJson(res, 200, { ok: true, message: '已退出' });
  }

  /* ---------- 管理员：修改后台密码 ---------- */
  if (pathname === '/api/admin/password' && method === 'POST') {
    if (!isOwner(req)) return sendJson(res, 401, { ok: false, message: denied(req) });
    const body = await readBody(req);
    if (!settings.verifyAdminPassword(String(body.oldPassword || ''))) {
      const e = new Error('当前密码不对'); e.status = 400; throw e;
    }
    const next = String(body.newPassword || '').trim();
    if (next.length < 8) {
      const e = new Error('新密码至少 8 位'); e.status = 400; throw e;
    }
    settings.setAdminPassword(next);
    // 改密后所有旧令牌立即作废，并给当前页面发一个新令牌（否则下一次请求就 401）
    revokeOwnerSessions();
    const token = issueOwnerToken();
    logAction(req, '修改后台密码', { type: '站点设置', id: 'adminPassword', name: '后台密码' },
      { adminPassword: '（旧密码）' }, { adminPassword: '（新密码）' });
    return sendJson(res, 200, {
      ok: true,
      data: { token },
      message: '后台密码已修改'
    });
  }

  /* ---------- 管理员：直接创建用户 ---------- */
  if (pathname === '/api/users' && method === 'POST') {
    if (!can(req, 'user')) return sendJson(res, 401, { ok: false, message: denied(req) });
    const body = await readBody(req);
    const item = users.adminCreate(body);
    logAction(req, '添加用户', { type: '用户', id: item.id, name: item.username },
      null, { username: item.username, email: item.email, uid: item.uid });
    return sendJson(res, 201, { ok: true, data: item, message: '用户已创建' });
  }

  /* ---------- 用户设置（用户管理模块 → 用户设置页） ---------- */
  if (pathname === '/api/user-settings' && method === 'GET') {
    if (!can(req, 'user')) return sendJson(res, 401, { ok: false, message: denied(req) });
    const s = settings.publicRead();
    return sendJson(res, 200, {
      ok: true,
      data: {
        loginRequired: s.loginRequired,
        registerEnabled: s.registerEnabled,
        rev: s.rev,
        updatedAt: s.updatedAt
      }
    });
  }
  if (pathname === '/api/user-settings' && method === 'PUT') {
    if (!can(req, 'user')) return sendJson(res, 401, { ok: false, message: denied(req) });
    const body = await readBody(req);
    if (body.loginRequired === undefined && body.registerEnabled === undefined) {
      return sendJson(res, 400, { ok: false, message: '请至少修改一项用户设置' });
    }
    // ⚠️ 只透传这两个开关（+ rev），不能把整包 body 丢给 settings.update：
    //    否则只有「管理用户」权限的协助管理员可以夹带 footerContent 等字段越权改站点设置。
    const payload = { rev: body.rev };
    if (body.loginRequired !== undefined) payload.loginRequired = body.loginRequired;
    if (body.registerEnabled !== undefined) payload.registerEnabled = body.registerEnabled;
    const before = settings.publicRead();
    const data = settings.update(payload, { owner: isOwner(req), userSettings: true });
    logAction(req, '修改用户设置', { type: '用户设置', id: 'user-settings', name: '用户设置' },
      { loginRequired: before.loginRequired, registerEnabled: before.registerEnabled },
      { loginRequired: data.loginRequired, registerEnabled: data.registerEnabled });
    return sendJson(res, 200, {
      ok: true,
      data: {
        loginRequired: data.loginRequired,
        registerEnabled: data.registerEnabled,
        rev: data.rev,
        updatedAt: data.updatedAt
      },
      message: '用户设置已保存'
    });
  }

  /* ---------- 站点设置（目前只有页脚） ---------- */
  if (pathname === '/api/settings' && method === 'GET') {
    // ⚠️ 这个接口是免鉴权的：只能返回页脚内容，绝不能把密码哈希一起发出去
    return sendJson(res, 200, { ok: true, data: settings.publicRead() });
  }
  if (pathname === '/api/settings' && method === 'PUT') {
    if (!can(req, 'footer')) return sendJson(res, 401, { ok: false, message: denied(req) });
    const body = await readBody(req);
    const before = settings.read();
    // ⚠️ 是否站长决定能不能改后台密码（见 settings.update 的说明）
    const data = settings.update(body, { owner: isOwner(req) });
    logAction(req, '修改站点设置', { type: '站点设置', id: 'settings', name: '站点设置' },
      { footerContent: before.footerContent }, { footerContent: data.footerContent });
    // ⚠️ 只回公开字段：settings.update 的返回值里有密码哈希，不能发给"有页脚权限"的协助管理员
    return sendJson(res, 200, { ok: true, data: settings.publicRead(), message: '设置已保存' });
  }

  /* ---------- 站点图标上传（只上传，落库由 PUT /api/settings 负责） ---------- */
  if (pathname === '/api/settings/site-icon' && method === 'POST') {
    if (!can(req, 'footer')) return sendJson(res, 401, { ok: false, message: denied(req) });
    const result = await upload.handleUpload(req);
    logAction(req, '上传站点图标', { type: '图片', id: result.url, name: result.name || result.url },
      null, { url: result.url, 大小: Math.max(1, Math.round(result.size / 1024)) + ' KB' });
    return sendJson(res, 200, { ok: true, data: { url: result.url }, message: '图标上传成功' });
  }

  /* ---------- 站点基础信息 ---------- */
  if (pathname === '/api/site' && method === 'GET') {
    const pub = settings.publicRead();
    const meta = siteMeta();
    return sendJson(res, 200, {
      ok: true,
      data: {
        siteName: meta.siteName,
        // 对外给前端用：未设置自定义标题时就是站点名称
        siteTitle: meta.siteTitle,
        avatars: avatars.LIST,
        // 只回自定义图标；没传时前端保持原来的线性品牌图标，favicon 仍由服务端注入默认值
        siteIcon: pub.siteIcon || '',
        categories: categories.withCounts(),
        groups: groupsWithCounts(),        // 来自 data/groups.json（分组的上一级：分组 → 分类）
        netdisks: netdisks.withCounts(),  // 来自 data/netdisks.json（后台可改，带每个网盘的资源数）
        pageSize: config.pageSize,
        stats: db.stats(),
        // 进程里正在跑的代码版本；前端拿它和页面里的 __BUILD__ 对比，就能发现「没重启」
        build: BUILD_ID,
        // ⚠️ 免鉴权接口：只给公开字段（settings.read() 里含密码哈希，不能整份下发）
        footer: pub
      }
    });
  }

  /* ---------- 统计 ---------- */
  if (pathname === '/api/stats' && method === 'GET') {
    return sendJson(res, 200, { ok: true, data: db.stats() });
  }

  /* ---------- 数据看板：概览 + 趋势 + 环比（只给有「资源」权限的管理员） ---------- */
  if (pathname === '/api/metrics' && method === 'GET') {
    if (!can(req, 'resource')) return sendJson(res, 401, { ok: false, message: denied(req) });
    // 可选 7 / 14 / 30 / 60 天（60 = metrics.json 的保留上限）
    const days = Math.max(7, Math.min(60, Number(query.days) || 14));
    const stats = db.stats();
    return sendJson(res, 200, {
      ok: true,
      data: {
        today: metrics.day(0),
        yesterday: metrics.day(1),
        week: metrics.totals(7, 0),        // 近 7 天（含今天）
        prevWeek: metrics.totals(7, 7),    // 再往前 7 天，用于算环比
        total: {
          views: Number(stats.views || 0),
          likes: Number(stats.likes || 0),
          resources: Number(stats.total || 0),
          users: users.list().length,
          reportsPending: reports.pendingCount()
        },
        series: metrics.series(days)
      }
    });
  }

  /* ---------- 分组（分组 → 分类 的两级结构的上一层） ---------- */
  if (pathname === '/api/groups' && method === 'GET') {
    return sendJson(res, 200, { ok: true, data: groupsWithCounts() });
  }

  if (pathname === '/api/groups' && method === 'POST') {
    if (!can(req, 'resource')) return sendJson(res, 401, { ok: false, message: denied(req) });
    const body = await readBody(req);
    const item = groups.create(body);
    logAction(req, '添加分组', { type: '分组', id: item.id, name: item.name },
      null, { name: item.name, color: item.color, order: item.order });
    return sendJson(res, 200, { ok: true, data: groupsWithCounts(), message: '分组「' + item.name + '」已添加' });
  }

  const groupMoveMatch = pathname.match(/^\/api\/groups\/([^/]+)\/move$/);
  if (groupMoveMatch && method === 'POST') {
    if (!can(req, 'resource')) return sendJson(res, 401, { ok: false, message: denied(req) });
    const body = await readBody(req);
    const target = groups.get(groupMoveMatch[1]);
    const list = groups.move(groupMoveMatch[1], body.direction);
    if (list === null) return sendJson(res, 404, { ok: false, message: '分组不存在' });
    logAction(req, '调整分组顺序', { type: '分组', id: groupMoveMatch[1], name: (target || {}).name },
      null, { direction: body.direction });
    return sendJson(res, 200, { ok: true, data: groupsWithCounts() });
  }

  const groupMatch = pathname.match(/^\/api\/groups\/([^/]+)$/);
  if (groupMatch) {
    const id = groupMatch[1];
    if (method === 'PUT') {
      if (!can(req, 'resource')) return sendJson(res, 401, { ok: false, message: denied(req) });
      const body = await readBody(req);
      const before = groups.get(id);
      const item = groups.update(id, body);
      if (!item) return sendJson(res, 404, { ok: false, message: '分组不存在' });
      logAction(req, '修改分组', { type: '分组', id, name: item.name },
        before ? { name: before.name, color: before.color, order: before.order } : null,
        { name: item.name, color: item.color, order: item.order });
      return sendJson(res, 200, { ok: true, data: groupsWithCounts(), message: '分组已保存' });
    }
    if (method === 'DELETE') {
      if (!can(req, 'resource')) return sendJson(res, 401, { ok: false, message: denied(req) });
      const target = groups.get(id);
      const catCount = categories.countsByGroup()[id] || 0;
      const done = groups.remove(id, query.rev, catCount);
      if (!done) return sendJson(res, 404, { ok: false, message: '分组不存在' });
      logAction(req, '删除分组', { type: '分组', id, name: (target || {}).name },
        target ? { name: target.name } : null, null);
      return sendJson(res, 200, { ok: true, data: groupsWithCounts(), message: '分组已删除' });
    }
  }

  /* ---------- 分类 ---------- */
  if (pathname === '/api/categories' && method === 'GET') {
    return sendJson(res, 200, { ok: true, data: categories.withCounts() });
  }

  if (pathname === '/api/categories' && method === 'POST') {
    if (!can(req, 'resource')) return sendJson(res, 401, { ok: false, message: denied(req) });
    const body = await readBody(req);
    const item = categories.create(body);
    logAction(req, '添加分类', { type: '分类', id: item.id, name: item.name },
      null, { name: item.name, color: item.color, order: item.order });
    return sendJson(res, 200, { ok: true, data: item, message: '分类已添加' });
  }

  const categoryMoveMatch = pathname.match(/^\/api\/categories\/([^/]+)\/move$/);
  if (categoryMoveMatch && method === 'POST') {
    if (!can(req, 'resource')) return sendJson(res, 401, { ok: false, message: denied(req) });
    const body = await readBody(req);
    const target = categories.get(categoryMoveMatch[1]);
    const list = categories.move(categoryMoveMatch[1], body.direction);
    if (list === null) return sendJson(res, 404, { ok: false, message: '分类不存在' });
    logAction(req, '调整分类顺序', { type: '分类', id: categoryMoveMatch[1], name: (target || {}).name },
      null, { direction: body.direction });
    return sendJson(res, 200, { ok: true, data: categories.withCounts() });
  }

  const categoryMatch = pathname.match(/^\/api\/categories\/([^/]+)$/);
  if (categoryMatch) {
    const id = categoryMatch[1];
    if (method === 'PUT') {
      if (!can(req, 'resource')) return sendJson(res, 401, { ok: false, message: denied(req) });
      const body = await readBody(req);
      const before = categories.get(id);
      const item = categories.update(id, body);
      if (!item) return sendJson(res, 404, { ok: false, message: '分类不存在' });
      logAction(req, '修改分类', { type: '分类', id, name: item.name },
        before ? { name: before.name, color: before.color, order: before.order } : null,
        { name: item.name, color: item.color, order: item.order });
      return sendJson(res, 200, { ok: true, data: item, message: '分类已保存' });
    }
    if (method === 'DELETE') {
      if (!can(req, 'resource')) return sendJson(res, 401, { ok: false, message: denied(req) });
      const target = categories.get(id);
      const done = categories.remove(id, query.rev);
      if (!done) return sendJson(res, 404, { ok: false, message: '分类不存在' });
      logAction(req, '删除分类', { type: '分类', id, name: (target || {}).name },
        target ? { name: target.name } : null, null);
      console.log('🗑️  删除分类：' + (target ? target.name : id) + '（' + id + '）');
      return sendJson(res, 200, { ok: true, message: '分类已删除' });
    }
  }

  /* ---------- 网盘类型：后台可增删改（改名会级联更新资源里的引用） ---------- */
  if (pathname === '/api/netdisks' && method === 'GET') {
    return sendJson(res, 200, { ok: true, data: netdisks.withCounts() });
  }

  if (pathname === '/api/netdisks' && method === 'POST') {
    if (!can(req, 'resource')) return sendJson(res, 401, { ok: false, message: denied(req) });
    const body = await readBody(req);
    const item = netdisks.create(body);
    logAction(req, '添加网盘类型', { type: '网盘', id: item.name, name: item.name },
      null, { name: item.name, color: item.color });
    return sendJson(res, 200, { ok: true, data: item, message: '网盘类型已添加' });
  }

  const netdiskMoveMatch = pathname.match(/^\/api\/netdisks\/([^/]+)\/move$/);
  if (netdiskMoveMatch && method === 'POST') {
    if (!can(req, 'resource')) return sendJson(res, 401, { ok: false, message: denied(req) });
    const body = await readBody(req);
    const targetNd = netdisks.get(netdiskMoveMatch[1]);
    const list = netdisks.move(netdiskMoveMatch[1], body.direction);
    if (list === null) return sendJson(res, 404, { ok: false, message: '网盘类型不存在' });
    logAction(req, '调整网盘顺序', { type: '网盘', id: netdiskMoveMatch[1], name: (targetNd || {}).name },
      null, { direction: body.direction });
    return sendJson(res, 200, { ok: true, data: netdisks.withCounts() });
  }

  const netdiskMatch = pathname.match(/^\/api\/netdisks\/([^/]+)$/);
  if (netdiskMatch) {
    const name = netdiskMatch[1];
    if (method === 'PUT') {
      if (!can(req, 'resource')) return sendJson(res, 401, { ok: false, message: denied(req) });
      const body = await readBody(req);
      const before = netdisks.get(name);
      const result = netdisks.update(name, body);
      if (!result) return sendJson(res, 404, { ok: false, message: '网盘类型不存在' });
      logAction(req, '修改网盘类型', { type: '网盘', id: name, name: result.item.name },
        before ? { name: before.name, color: before.color } : null,
        { name: result.item.name, color: result.item.color,
          ...(result.renamed ? { 级联更新资源: result.renamed + ' 个' } : {}) });
      return sendJson(res, 200, {
        ok: true, data: result.item,
        message: result.renamed ? '已保存，并同步更新了 ' + result.renamed + ' 个资源' : '已保存'
      });
    }
    if (method === 'DELETE') {
      if (!can(req, 'resource')) return sendJson(res, 401, { ok: false, message: denied(req) });
      const target = netdisks.get(name);
      const okDel = netdisks.remove(name, query.rev);
      if (!okDel) return sendJson(res, 404, { ok: false, message: '网盘类型不存在' });
      logAction(req, '删除网盘类型', { type: '网盘', id: name, name: (target || {}).name },
        target ? { name: target.name } : null, null);
      console.log('🗑️  删除网盘类型：' + name);
      return sendJson(res, 200, { ok: true, message: '网盘类型已删除' });
    }
  }

  /* ---------- 封面图：内置图库 / 已上传列表 / 上传 ---------- */
  if (pathname === '/api/covers' && method === 'GET') {
    return sendJson(res, 200, { ok: true, data: upload.listCovers() });
  }

  if (pathname === '/api/uploads' && method === 'GET') {
    // 上传目录里可能有还没上架的资源封面，不该让访客随便遍历
    if (!can(req, 'resource')) return sendJson(res, 401, { ok: false, message: denied(req) });
    return sendJson(res, 200, { ok: true, data: upload.listUploads() });
  }

  if (pathname === '/api/upload' && method === 'POST') {
    // ⚠️ 封面上传是资源管理的一部分：以前只认站长，协助管理员有"管理资源"权限
    //    却在上传封面时被 401 —— 与前端按权限显示的上传组件打架，现按权限点校验。
    if (!can(req, 'resource')) return sendJson(res, 401, { ok: false, message: denied(req) });
    const result = await upload.handleUpload(req);
    // ⚠️ 上传封面图也是关键管理操作，同样记进操作日志（此前漏了）
    logAction(req, '上传封面图', { type: '图片', id: result.url, name: result.name || result.url },
      null, { url: result.url, 大小: Math.max(1, Math.round(result.size / 1024)) + ' KB' });
    return sendJson(res, 200, { ok: true, data: result, message: '图片上传成功' });
  }

  /* ---------- 失效链接反馈 ----------
     前台不需要登录（谁都能报"打不开"），所以做了两重防刷：
     ① IP 频率限制；② 同一 IP 对同一条资源 10 分钟内只记一次。 */
  if (pathname === '/api/reports' && method === 'POST') {
    // 详情弹窗现在要登录才打得开，反馈也一并要求身份（顺带把匿名刷反馈堵掉）
    if (!canReadResources(req)) {
      return sendJson(res, 401, { ok: false, message: '请先登录后再反馈' });
    }
    const wait = ratelimit.check('report', req);
    if (wait) return sendTooMany(res, wait, '提交太频繁了，请 ' + Math.ceil(wait / 60) + ' 分钟后再试');
    ratelimit.fail('report', req);

    const body = await readBody(req);
    const item = db.getById(String(body.resourceId || '').trim());
    if (!item) return sendJson(res, 404, { ok: false, message: '这条资源已经不存在了' });

    // ⚠️ 「哪个网盘的链接坏了」必须由服务端从真实 links 里取，不能信前端传的字符串：
    //    否则后台看到的来源可能是伪造的（比如传一个不存在的网盘名）。
    // 只认「有网盘名 + 合法 http(s) 链接」的条目 —— 和前台详情里展示的那份规则一致。
    const links = (Array.isArray(item.links) ? item.links : [])
      .filter(l => l && l.netdisk && /^https?:\/\//i.test(String(l.link || '')));
    if (!links.length) {
      return sendJson(res, 400, { ok: false, message: '这条资源还没有网盘链接可以反馈' });
    }

    // 前端传「网盘名 + 链接特征」而不是数组下标：下标会因过滤规则细微差异而错位，
    // 名字 + 特征则是稳定标识。同一个网盘挂了多条链接时，用 linkTail 精确区分。
    const wantName = String(body.netdisk || '').trim();
    const wantTail = String(body.linkTail || '').trim();
    let picked = null;
    const sameName = wantName ? links.filter(l => String(l.netdisk) === wantName) : [];
    if (sameName.length === 1) {
      picked = sameName[0];
    } else if (sameName.length > 1) {
      picked = (wantTail && sameName.find(l => linkSignature(l.link) === wantTail)) || sameName[0];
    }
    if (!picked) {
      // 兜底：非常老的调用只传了下标
      const idx = Number(body.linkIndex);
      if (Number.isInteger(idx) && idx >= 0 && idx < links.length) picked = links[idx];
    }
    if (!picked) {
      return sendJson(res, 400, { ok: false, message: '请选择具体是哪个网盘的链接失效' });
    }

    const r = reports.create({
      resourceId: item.id,
      resourceTitle: item.title,
      netdisk: picked.netdisk,
      // 存一段链接特征（域名 + 末两段路径），后台能据此在资源里找到那一条
      linkTail: linkSignature(picked.link),
      reason: body.reason,
      userId: (currentUser(req) || {}).id || '',   // 归属到提交者，供「我的反馈」查询
      ip: ratelimit.clientIp(req)
    });

    return sendJson(res, 200, {
      ok: true,
      data: { duplicated: r.duplicated, netdisk: picked.netdisk },
      message: r.duplicated
        ? '已经收到你的反馈了，站长会尽快核实'
        : '已收到「' + picked.netdisk + '」的失效反馈，站长会尽快核实，谢谢！'
    });
  }

  if (pathname === '/api/reports' && method === 'GET') {
    if (!can(req, 'resource')) return sendJson(res, 401, { ok: false, message: denied(req) });
    const status = query.status || 'pending';
    const list = reports.list(status);
    // 给每条补上「资源还在不在 + 当前标题」：后台据此决定能不能点开 / 下架，
    // 以及显示资源现在的名字（report.resourceTitle 只是提交时的快照）。
    // ⚠️ 先把资源一次性读进 Map：以前循环里调 db.getById，每条都会解析一次整个
    //    resources.json，100 条反馈就是 100 次全量解析。
    const resMap = new Map(db.readAll().map(x => [x.id, x]));
    list.forEach(r => {
      const cur = resMap.get(r.resourceId);
      r.resourceExists = !!cur;
      r.currentTitle = cur ? cur.title : '';
    });
    return sendJson(res, 200, { ok: true, data: { list, pending: reports.pendingCount() } });
  }

  const reportMatch = pathname.match(/^\/api\/reports\/([^/]+)$/);
  if (reportMatch && method === 'PUT') {
    if (!can(req, 'resource')) return sendJson(res, 401, { ok: false, message: denied(req) });
    const body = await readBody(req);
    const actor = currentActor(req);
    const by = actor && actor.role === 'owner' ? '站长' : ((actor && actor.admin && actor.admin.username) || '管理员');
    const before = reports.list('all').find(r => r.id === reportMatch[1]) || null;
    const item = reports.resolve(reportMatch[1], body.status, by);
    if (!item) return sendJson(res, 404, { ok: false, message: '这条反馈不存在' });
    logAction(req, '处理失效反馈', { type: '资源', id: item.resourceId, name: item.resourceTitle },
      { status: before ? before.status : '' }, { status: item.status });
    const list = reports.list(body.scope || 'pending');
    const resMap = new Map(db.readAll().map(x => [x.id, x]));
    list.forEach(r => {
      const cur = resMap.get(r.resourceId);
      r.resourceExists = !!cur;
      r.currentTitle = cur ? cur.title : '';
    });
    return sendJson(res, 200, {
      ok: true,
      data: { list, pending: reports.pendingCount() },
      message: body.status === 'resolved' ? '已标记为处理完成' : body.status === 'ignored' ? '已忽略这条反馈' : '已恢复为待处理'
    });
  }

  /* ---------- 登录（站长后台密码） ---------- */
  if (pathname === '/api/login' && method === 'POST') {
    // 防爆破：先看这个 IP 在窗口内失败太多次没有
    const wait = ratelimit.check('ownerLogin', req);
    if (wait) return sendTooMany(res, wait, '密码错误次数太多了，请 ' + Math.ceil(wait / 60) + ' 分钟后再试');

    const body = await readBody(req);
    // 校验的是「settings 里的哈希」；没在后台改过密码时回退到 config.js 的初始密码
    if (settings.verifyAdminPassword(String(body.password || ''))) {
      ratelimit.pass('ownerLogin', req);           // 成功就清空失败计数
      // 登录成功后发一个随机会话令牌，后续请求不再携带密码本身
      const ownerToken = issueOwnerToken();
      setSessionCookie(res, 'admin', ownerToken, 7 * 86400000);
      return sendJson(res, 200, { ok: true, data: { token: ownerToken }, message: '登录成功' });
    }
    const blocked = ratelimit.fail('ownerLogin', req);
    if (blocked) return sendTooMany(res, blocked, '密码错误次数太多了，请 ' + Math.ceil(blocked / 60) + ' 分钟后再试');
    return sendJson(res, 401, { ok: false, message: '密码不对，再试一次' });
  }

  /* ---------- 资源列表 ---------- */
  if (pathname === '/api/resources' && method === 'GET') {
    if (!canReadResources(req)) {
      return sendJson(res, 401, { ok: false, message: '请先登录后再浏览资源' });
    }
    // 分组筛选：先按「分组 → 分类」算出这个组下所有分类 id，再交给数据层过滤
    let categoryIds;
    if (query.group && query.group !== 'all') {
      categoryIds = categories.readAll()
        .filter(c => c.groupId === query.group)
        .map(c => c.id);
    }
    const result = db.query({
      keyword: query.keyword,
      category: query.category,
      netdisk: query.netdisk,
      group: query.group,
      categoryIds,
      sort: query.sort,
      page: query.page,
      pageSize: query.pageSize,
      featured: query.featured
    });
    // 登录用户：给每条资源补上 liked / favorited / favs，前端据此直接渲染按钮状态
    marks.decorate(result.list, currentUser(req));
    return sendJson(res, 200, { ok: true, data: result });
  }

  /* ---------- 新增资源（需密码） ---------- */
  if (pathname === '/api/resources' && method === 'POST') {
    if (!can(req, 'resource')) return sendJson(res, 401, { ok: false, message: denied(req) });
    const body = await readBody(req);
    assertCategory(body, false);
    const item = db.create(body);
    logAction(req, '新增资源', { type: '资源', id: item.id, name: item.title },
      null, { title: item.title, category: item.category, links: (item.links || []).length + ' 个网盘' });
    return sendJson(res, 200, { ok: true, data: item, message: '添加成功' });
  }

  /* ---------- 批量导入（粘贴多行，一次写盘） ---------- */
  if (pathname === '/api/resources/batch-import' && method === 'POST') {
    if (!can(req, 'resource')) return sendJson(res, 401, { ok: false, message: denied(req) });
    const body = await readBody(req);
    const parsed = parseImportText(body.text);
    const result = db.createMany(parsed.items);
    const skipped = parsed.skipped.concat(result.skipped.map(x => ({
      line: 0,
      reason: '第 ' + (x.index + 1) + ' 条有效行：' + x.reason
    })));
    logAction(req, '批量导入资源', { type: '资源', id: 'batch-import', name: '批量导入' },
      null, { 导入: result.created.length + ' 条', 跳过: skipped.length + ' 条' });
    return sendJson(res, 200, {
      ok: true,
      data: { imported: result.created.length, skipped },
      message: '已导入 ' + result.created.length + ' 条' + (skipped.length ? '，跳过 ' + skipped.length + ' 条' : '')
    });
  }

  /* ---------- 批量删除（需密码） ---------- */
  if (pathname === '/api/resources/batch-delete' && method === 'POST') {
    if (!can(req, 'resource')) return sendJson(res, 401, { ok: false, message: denied(req) });
    const body = await readBody(req);
    const ids = Array.isArray(body.ids) ? body.ids : [];
    // 先记下标题，删完能看清楚到底删了什么
    const names = ids.map(id => (db.getById(id) || {}).title).filter(Boolean);
    const result = db.removeMany(ids);
    ids.forEach(rid => marks.purgeResource(rid));   // 连带清掉这些资源上的点赞/收藏记录
    ids.forEach(rid => reports.removeByResource(rid));  // 反馈也一起清，后台不留死条目
    logAction(req, '批量删除资源', { type: '资源', id: ids.join(','), name: names.join('、') || '（多条）' },
      { count: result.removed }, null);
    console.log('🗑️  批量删除 ' + result.removed + ' 条资源：' +
      (names.length ? names.join('、') : ids.join('、')));
    return sendJson(res, 200, {
      ok: true,
      data: result,
      message: '已删除 ' + result.removed + ' 条资源'
    });
  }

  /* ---------- 单个资源的操作 ---------- */
  const detailMatch = pathname.match(/^\/api\/resources\/([^/]+)$/);
  if (detailMatch) {
    const id = detailMatch[1];
    if (method === 'GET') {
      if (!canReadResources(req)) {
        return sendJson(res, 401, { ok: false, message: '请先登录后再浏览资源' });
      }
      const found = db.getById(id);
      if (!found) return sendJson(res, 404, { ok: false, message: '资源不存在' });
      // decorate 返回的是「带点赞/收藏状态」的副本（不污染 db 缓存里的对象）
      const item = marks.decorate([found], currentUser(req))[0];
      return sendJson(res, 200, { ok: true, data: item });
    }
    if (method === 'PUT') {
      if (!can(req, 'resource')) return sendJson(res, 401, { ok: false, message: denied(req) });
      const body = await readBody(req);
      assertCategory(body, true);
      const before = db.getById(id);
      const item = db.update(id, body);
      if (!item) return sendJson(res, 404, { ok: false, message: '资源不存在' });
      // 变更详情抽成摘要：标题 / 分类 / 是否精选 / 挂了几个网盘（详情太长会把日志撑爆）
      const brief = r => r ? {
        title: r.title, category: r.category, featured: !!r.featured,
        links: (r.links || []).length + ' 个网盘'
      } : null;
      logAction(req, '修改资源', { type: '资源', id, name: item.title },
        brief(before), brief(item));
      return sendJson(res, 200, { ok: true, data: item, message: '保存成功' });
    }
    if (method === 'DELETE') {
      if (!can(req, 'resource')) return sendJson(res, 401, { ok: false, message: denied(req) });
      const item = db.getById(id);
      const ok = db.remove(id);
      if (!ok) return sendJson(res, 404, { ok: false, message: '资源不存在' });
      marks.purgeResource(id);          // 连带清掉点赞/收藏记录，避免「我的中心」出现死条目
      reports.removeByResource(id);     // 这条资源名下的失效反馈也一并清掉
      logAction(req, '删除资源', { type: '资源', id, name: (item || {}).title },
        item ? { title: item.title } : null, null);
      console.log('🗑️  删除资源：' + (item ? item.title : id));
      return sendJson(res, 200, { ok: true, message: '删除成功' });
    }
  }

  /* ---------- 浏览量：登录用户 / 后台人员才能记（避免匿名刷数） ---------- */
  const viewMatch = pathname.match(/^\/api\/resources\/([^/]+)\/view$/);
  if (viewMatch && method === 'POST') {
    if (!canReadResources(req)) {
      return sendJson(res, 401, { ok: false, message: '请先登录' });
    }
    const item = db.increase(viewMatch[1], 'views');
    if (!item) return sendJson(res, 404, { ok: false, message: '资源不存在' });
    // 记一笔「今日浏览」，看板画趋势要用（累计值仍在资源自己的 views 字段里）
    try { metrics.hit('views'); } catch (e) { /* 指标失败不影响浏览 */ }
    return sendJson(res, 200, { ok: true, data: item });
  }

  /* ---------- 点赞 / 收藏：必须登录，且每个账号对同一条只算一次 ----------
     再点一次 = 取消（点赞计数同步回退）。「是否已赞」以 marks.json 的记录为准，
     资源自身的 likes 字段只是展示用的累计值。 */
  const markMatch = pathname.match(/^\/api\/resources\/([^/]+)\/(like|favorite)$/);
  if (markMatch && method === 'POST') {
    const [, id, kind] = markMatch;
    const isLike = kind === 'like';
    const me = currentUser(req);
    if (!me) {
      return sendJson(res, 401, { ok: false, message: '请先登录后再' + (isLike ? '点赞' : '收藏') });
    }
    if (!db.getById(id)) return sendJson(res, 404, { ok: false, message: '资源不存在' });

    if (isLike) {
      const on = marks.toggleLike(me.id, id);              // true = 现在是「已赞」
      const item = db.increase(id, 'likes', on ? 1 : -1);  // 取消时把计数减回去（下限 0）
      if (on) { try { metrics.hit('likes'); } catch (e) { /* ignore */ } }
      return sendJson(res, 200, {
        ok: true,
        data: { liked: on, likes: (item && item.likes) || 0 },
        message: on ? '已点赞' : '已取消点赞'
      });
    }
    const on = marks.toggleFav(me.id, id);
    return sendJson(res, 200, {
      ok: true,
      data: { favorited: on, favs: marks.favCount(id) },
      message: on ? '已收藏' : '已取消收藏'
    });
  }

  /* ---------- 公告 ---------- */
  // 前台只要「启用」的公告；后台带 scope=all 且有公告权限（站长 / 勾了"管理公告"的协助管理员）可拿到全部
  if (pathname === '/api/announcements' && method === 'GET') {
    const wantAll = query.scope === 'all' && can(req, 'notice');
    return sendJson(res, 200, {
      ok: true,
      data: wantAll ? announcements.all() : announcements.published()
    });
  }

  if (pathname === '/api/announcements' && method === 'POST') {
    // ⚠️ 以前这里用 isOwner（只认站长）——协助管理员明明有"管理公告"权限，
    //    发布时却被提示"请先登录后台"（前端又按权限显示了公告页，两头打架）。
    //    现在按权限点校验：站长恒可，协助管理员看"管理公告"开关。
    if (!can(req, 'notice')) return sendJson(res, 401, { ok: false, message: denied(req) });
    const body = await readBody(req);
    const item = announcements.create(body);
    logAction(req, '发布公告', { type: '公告', id: item.id, name: item.title },
      null, { title: item.title, pinned: !!item.pinned, active: item.active !== false });
    return sendJson(res, 200, { ok: true, data: item, message: '公告已发布' });
  }

  const noticeMatch = pathname.match(/^\/api\/announcements\/([^/]+)$/);
  if (noticeMatch) {
    const id = noticeMatch[1];
    if (method === 'PUT') {
      if (!can(req, 'notice')) return sendJson(res, 401, { ok: false, message: denied(req) });
      const body = await readBody(req);
      // 先取变更前的公告（原来 before 传的是 null，日志里看不出改了什么）
      const beforeNotice = announcements.all().find(n => n.id === id) || null;
      const item = announcements.update(id, body);
      if (!item) return sendJson(res, 404, { ok: false, message: '公告不存在' });
      logAction(req, '修改公告', { type: '公告', id, name: item.title },
        beforeNotice ? { title: beforeNotice.title, pinned: !!beforeNotice.pinned, active: beforeNotice.active !== false } : null,
        { title: item.title, pinned: !!item.pinned, active: item.active !== false });
      return sendJson(res, 200, { ok: true, data: item, message: '公告已保存' });
    }
    if (method === 'DELETE') {
      if (!can(req, 'notice')) return sendJson(res, 401, { ok: false, message: denied(req) });
      const gone = announcements.remove(id);
      if (!gone) return sendJson(res, 404, { ok: false, message: '公告不存在' });
      logAction(req, '删除公告', { type: '公告', id, name: gone.title }, { title: gone.title }, null);
      console.log('🗑️  删除公告：' + gone.title);
      return sendJson(res, 200, { ok: true, message: '公告已删除' });
    }
  }

  /* ---------- 用户：注册 / 登录 / 退出 / 当前登录用户 ---------- */
  if (pathname === '/api/auth/register' && method === 'POST') {
    // 后台关闭了注册开关：直接拒绝，连限流计数都不占用
    if (!settings.authFlags().registerEnabled) {
      return sendJson(res, 403, { ok: false, message: '本站暂未开放注册' });
    }
    // 注册也限一下频：防止有人写脚本批量灌小号
    const wait = ratelimit.check('register', req);
    if (wait) return sendTooMany(res, wait, '注册太频繁了，请 ' + Math.ceil(wait / 60) + ' 分钟后再试');
    const blockedNow = ratelimit.fail('register', req);   // 每提交一次注册就记一次（成功也算，限制的是频率）
    if (blockedNow) return sendTooMany(res, blockedNow, '注册太频繁了，请 ' + Math.ceil(blockedNow / 60) + ' 分钟后再试');

    const body = await readBody(req);
    const user = users.register(body);
    // 注册完直接帮他登录，省得再输一遍
    const logged = users.login({ account: user.username, password: body.password });
    setSessionCookie(res, 'user', logged.token, 7 * 86400000);
    return sendJson(res, 200, { ok: true, data: logged, message: '注册成功，已自动登录' });
  }

  if (pathname === '/api/auth/login' && method === 'POST') {
    const wait = ratelimit.check('userLogin', req);
    if (wait) return sendTooMany(res, wait, '登录失败次数太多了，请 ' + Math.ceil(wait / 60) + ' 分钟后再试');

    const body = await readBody(req);
    try {
      const logged = users.login(body);
      ratelimit.pass('userLogin', req);
      setSessionCookie(res, 'user', logged.token, 7 * 86400000);
      return sendJson(res, 200, { ok: true, data: logged, message: '登录成功' });
    } catch (err) {
      // 账号被禁用（403）不算密码爆破，不计数
      if (err.status !== 403) {
        const blocked = ratelimit.fail('userLogin', req);
        if (blocked) return sendTooMany(res, blocked, '登录失败次数太多了，请 ' + Math.ceil(blocked / 60) + ' 分钟后再试');
      }
      throw err;
    }
  }

  if (pathname === '/api/auth/logout' && method === 'POST') {
    users.logout(sessionToken(req, 'user'));
    clearSessionCookie(res, 'user');
    return sendJson(res, 200, { ok: true, message: '已退出登录' });
  }

  if (pathname === '/api/auth/me' && method === 'GET') {
    return sendJson(res, 200, { ok: true, data: currentUser(req) });
  }

  /* ---------- 用户自己修改密码（忘记密码可以找管理员在后台重置） ---------- */
  if (pathname === '/api/auth/password' && method === 'POST') {
    const me = currentUser(req);
    if (!me) return sendJson(res, 401, { ok: false, message: '请先登录' });
    const body = await readBody(req);
    users.changePassword(me.id, body.oldPassword, body.newPassword);
    return sendJson(res, 200, { ok: true, message: '密码已修改' });
  }

  /* ---------- 用户自己修改资料（昵称 / 邮箱；碰不到状态、编号、密码） ---------- */
  if (pathname === '/api/auth/profile' && method === 'PUT') {
    const me = currentUser(req);
    if (!me) return sendJson(res, 401, { ok: false, message: '请先登录' });
    const body = await readBody(req);
    const before = { username: me.username, email: me.email };
    const data = users.updateProfile(me.id, body);
    if (!data) return sendJson(res, 404, { ok: false, message: '账号不存在' });
    // 只记录改了什么字段，不记录具体值之外的内容（audit 内部还会脱敏）
    audit.add({
      actor: data.username, role: 'user', action: '更新个人资料',
      target: 'user:' + me.id,
      before, after: { username: data.username, email: data.email }, req
    });
    return sendJson(res, 200, { ok: true, data, message: '资料已保存' });
  }

  /* ---------- 退出所有设备（清掉该用户的全部会话，含当前这条） ---------- */
  if (pathname === '/api/auth/logout-all' && method === 'POST') {
    const me = currentUser(req);
    if (!me) return sendJson(res, 401, { ok: false, message: '请先登录' });
    const kicked = users.kick(me.id);        // 踢掉该用户的全部会话（含当前这条）
    audit.add({
      actor: me.username, role: 'user', action: '退出所有设备',
      target: 'user:' + me.id, before: { sessions: kicked }, req
    });
    return sendJson(res, 200, {
      ok: true,
      data: { kicked },
      message: '已退出所有设备，请重新登录'
    });
  }

  /* ---------- 我提交过的失效反馈（只返回自己的） ---------- */
  if (pathname === '/api/my/reports' && method === 'GET') {
    const me = currentUser(req);
    if (!me) return sendJson(res, 401, { ok: false, message: '请先登录' });
    return sendJson(res, 200, { ok: true, data: { list: reports.byUser(me.id, 20) } });
  }

  /* ---------- 用户自己更换头像（只允许内置头像或恢复文字头像） ---------- */
  if (pathname === '/api/me/avatar' && method === 'PUT') {
    const me = currentUser(req);
    if (!me) return sendJson(res, 401, { ok: false, message: '请先登录' });
    const body = await readBody(req);
    const avatar = String(body.avatar || '').trim();
    if (!avatar || !avatars.isValid(avatar)) {
      return sendJson(res, 400, { ok: false, message: '请从内置头像中选择' });
    }
    const updated = users.setAvatar(me.id, avatar);
    if (!updated) return sendJson(res, 404, { ok: false, message: '用户不存在' });
    return sendJson(res, 200, { ok: true, data: updated, message: '头像已更新' });
  }

  /* ---------- 我的中心：我点赞的 / 我收藏的 ---------- */
  if ((pathname === '/api/me/likes' || pathname === '/api/me/favorites') && method === 'GET') {
    const me = currentUser(req);
    if (!me) return sendJson(res, 401, { ok: false, message: '请先登录' });
    const ids = pathname === '/api/me/likes' ? marks.userLikes(me.id) : marks.userFavs(me.id);
    // 资源可能已被删除：取不到的过滤掉，保证分页总数是准的
    // ⚠️ 一次性读进 Map，别在 map 里逐条 db.getById（每条都会解析一次整库）
    const resMap = new Map(db.readAll().map(x => [x.id, x]));
    const items = ids.map(rid => resMap.get(rid)).filter(Boolean);
    const pageSize = Math.min(100, Math.max(1, Number(query.pageSize) || config.pageSize));
    const totalPages = Math.max(1, Math.ceil(items.length / pageSize));
    const page = Math.min(Math.max(1, Number(query.page) || 1), totalPages);
    const start = (page - 1) * pageSize;
    const list = items.slice(start, start + pageSize);
    marks.decorate(list, me);
    return sendJson(res, 200, {
      ok: true,
      data: { list, total: items.length, page, pageSize, totalPages }
    });
  }

  /* ---------- 用户管理（需管理员） ---------- */
  if (pathname === '/api/users' && method === 'GET') {
    if (!can(req, 'user')) return sendJson(res, 401, { ok: false, message: denied(req) });
    return sendJson(res, 200, { ok: true, data: users.list() });
  }

  const userMatch = pathname.match(/^\/api\/users\/([^/]+)$/);
  if (userMatch) {
    const id = userMatch[1];
    if (method === 'PUT') {
      if (!can(req, 'user')) return sendJson(res, 401, { ok: false, message: denied(req) });
      const body = await readBody(req);
      const before = users.list().find(u => u.id === id);
      const item = users.update(id, body);
      if (!item) return sendJson(res, 404, { ok: false, message: '用户不存在' });
      logAction(req, '修改用户', { type: '用户', id, name: item.username },
        before ? { username: before.username, email: before.email, active: before.active } : null,
        { username: item.username, email: item.email, active: item.active,
          password: body.password ? '（已重置）' : undefined });
      return sendJson(res, 200, { ok: true, data: item, message: '用户资料已保存' });
    }
    if (method === 'DELETE') {
      if (!can(req, 'user')) return sendJson(res, 401, { ok: false, message: denied(req) });
      const before = users.list().find(u => u.id === id);
      const item = users.remove(id, query.rev);
      if (!item) return sendJson(res, 404, { ok: false, message: '用户不存在' });
      marks.purgeUser(id);              // 连带清掉这个用户的点赞/收藏记录
      logAction(req, '删除用户', { type: '用户', id, name: item.username },
        before ? { username: before.username, uid: before.uid } : null, null);
      console.log('🗑️  删除用户：' + item.username);
      return sendJson(res, 200, { ok: true, message: '用户已删除' });
    }
  }

  return sendJson(res, 404, {
    ok: false,
    message: '接口不存在：' + pathname +
      '（如果刚更新过代码，请重启服务：关掉黑窗口重新双击 start.bat / restart.bat）'
  });
}

/* ---------------------------- 启动服务 ---------------------------- */

const server = http.createServer(async (req, res) => {
  const startedAt = Date.now();
  // 每个请求结束留一行日志（脱敏：只记方法/路径/状态/耗时/IP/UA）
  res.on('finish', () => { try { logger.access(req, res, startedAt); } catch (e) { /* 日志不该影响请求 */ } });
  // 带请求头令牌的请求 → 顺手同步成 Cookie（旧客户端 / 自测脚本刷新后不掉登录）
  try { syncTokenCookie(req, res); } catch (e) { /* 同步失败不影响本次请求 */ }
  const parsed = url.parse(req.url, true);
  // ⚠️ 网址里的百分号编码可能是坏的（例如有人请求 /% 或 /%zz），
  //    decodeURIComponent 会抛 URIError。这个异常发生在 try 外面，
  //    一旦抛出就是「未捕获异常」，整个服务进程直接退出
  //    —— 任何人都能用一条 /% 请求把网站打掉（实测过）。所以只回 400，绝不崩。
  let pathname;
  try {
    pathname = decodeURIComponent(parsed.pathname);
  } catch (err) {
    res.writeHead(400, { 'Content-Type': 'text/plain; charset=utf-8' });
    return res.end('400 网址格式不正确');
  }

  try {
    // 安全响应头：必须在写任何内容之前设好（writeHead 之后就改不动了）
    applySecurityHeaders(res);

    // ---------- 访问密码闸门：未验证的访客只能看到密码页 ----------
    if (gate.isEnabled() && !gateExempt(pathname) && !gatePassed(req) && !currentActor(req)) {
      const isVerify = pathname === '/api/gate/verify' && req.method === 'POST';
      if (!isVerify) {
        if (pathname.startsWith('/api/')) {
          // 内容接口一律 403，前端据此跳转密码页
          return sendJson(res, 403, {
            ok: false, gate: true, message: '本站为私密站点，请输入访问密码'
          });
        }
        // 页面请求 → 密码页（静态资源放行，否则密码页自己都加载不出来）
        if (!GATE_ASSET_RE.test(pathname)) return sendGatePage(req, res);
      }
    }

    if (pathname.startsWith('/api/')) {
      // 写请求只接受同源页面：令牌在自定义头里，本来就不吃 Cookie CSRF，
      // 这一层再加一道，防止恶意站点拿着被泄露的令牌跨源调用。
      // 「建立会话」的入口豁免 Cookie 兜底规则（Origin 仍照常校验）
      const AUTH_ENTRY = /^\/api\/(login|logout|staff\/(login|logout)|auth\/(login|register|logout)|gate\/verify)$/;
      const cookieOnlyOk = AUTH_ENTRY.test(pathname);
      if (!['GET', 'HEAD', 'OPTIONS'].includes(req.method) && !sameOriginRequest(req, cookieOnlyOk)) {
        return sendJson(res, 403, { ok: false, message: '请求来源不合法' });
      }
      await handleApi(req, res, pathname, parsed.query);
    } else if (pathname === '/health') {
      // 探活接口：给监控 / 反向代理 / 部署脚本用。
      // 只回最小信息（不含路径、配置、密钥），也不走登录校验。
      const stats = db.stats();
      res.writeHead(200, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
      res.end(JSON.stringify({
        ok: true,
        uptime: Math.round(process.uptime()),
        resources: stats.total,
        build: BUILD_ID,          // 进程里跑的代码版本（和磁盘不一致 = 忘了重启）
        time: new Date().toISOString()
      }));
    } else if (pathname === '/list' && /^(1|true)$/i.test(String(parsed.query.featured || ''))) {
      // 「精选」已经是独立页面：老的 /list?featured=1 一律 302 过去，
      // 其它筛选条件（分类 / 网盘 / 排序 / 关键词）原样带过去，旧分享链接不会失效。
      const keep = new URLSearchParams();
      Object.keys(parsed.query).forEach(k => {
        if (k !== 'featured') keep.set(k, String(parsed.query[k]));
      });
      const qs = keep.toString();
      res.writeHead(302, { Location: '/featured' + (qs ? '?' + qs : ''), 'Cache-Control': 'no-store' });
      res.end();
    } else if ((pathname === '/list' || pathname === '/featured') && parsed.query.group) {
      // 「分组」已经是独立页面：老的 /list?group=x、/featured?group=x 一律 302 到 /group/x，
      // 其它筛选条件（分类 / 网盘 / 排序 / 关键词）原样带过去，旧分享链接不会失效。
      // （/list?featured=1&group=x 会先被上面的分支跳到 /featured?group=x，再由这里接到分组页。）
      const keep = new URLSearchParams();
      Object.keys(parsed.query).forEach(k => {
        if (k !== 'group') keep.set(k, String(parsed.query[k]));
      });
      const qs = keep.toString();
      res.writeHead(302, {
        Location: '/group/' + encodeURIComponent(String(parsed.query.group)) + (qs ? '?' + qs : ''),
        'Cache-Control': 'no-store'
      });
      res.end();
    } else if (pathname === '/robots.txt') {
      // 公开页只有首页；登录/我的中心不希望被收录
      const body = 'User-agent: *\nAllow: /\nDisallow: /my\nDisallow: /login\n\n'
        + 'Sitemap: ' + requestOrigin(req) + '/sitemap.xml\n';
      res.writeHead(200, { 'Content-Type': 'text/plain; charset=utf-8', 'Cache-Control': 'public, max-age=3600' });
      res.end(body);
    } else if (pathname === '/sitemap.xml') {
      const origin = escXml(requestOrigin(req));
      const xml = '<?xml version="1.0" encoding="UTF-8"?>\n'
        + '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + '  <url><loc>' + origin + '/</loc><changefreq>weekly</changefreq><priority>1.0</priority></url>\n'
        + '</urlset>\n';
      res.writeHead(200, { 'Content-Type': 'application/xml; charset=utf-8', 'Cache-Control': 'public, max-age=3600' });
      res.end(xml);
    } else {
      // 把 ?xxx 一起传进去，老网址跳转到干净网址时才不会丢掉筛选条件
      serveStatic(req, res, pathname, parsed.search);
    }
  } catch (err) {
    // 400 = 用户填错了 / 操作不对（比如分类重名、图片格式不支持），属于正常情况
    // 500 = 服务器自己出问题了，需要排查
    const status = err.status || 500;
    if (status >= 500) {
      console.error('❌ 服务器出错了：', err.message);
      // 5xx 是"需要排查"的，必须落盘留档（控制台在进程重启后就没了）
      try { logger.error('5xx ' + req.method + ' ' + String(req.url || '').split('?')[0], err); } catch (e) { /* 忽略 */ }
    } else {
      console.log('⚠️  请求被拒绝：' + err.message);
    }
    // 5xx 不把内部错误（文件路径 / 堆栈信息）回给前端；明确的业务性 5xx 可标 expose
    const exposable = status < 500 || err.expose === true;
    sendJson(res, status, {
      ok: false,
      message: exposable ? err.message : '服务器开小差了，请稍后再试'
    });
  }
});

/**
 * 优雅停机 + 进程级兜底
 * - 收到 Ctrl+C / kill 时，先把「延迟落盘的计数器」写回，再关连接（最多等 3 秒）；
 * - 未捕获异常只记录、不退出：单机小站宁可少一条请求，也别整站挂掉。
 */
let shuttingDown = false;
function shutdown(signal) {
  if (shuttingDown) return;
  shuttingDown = true;
  console.log('\n  👋 收到 ' + signal + '，正在保存数据…');
  try { db.flushCounters(); } catch (err) { console.error('  ⚠️  退出前写盘失败：', err.message); }
  try { metrics.flush(); } catch (err) { console.error('  ⚠️  指标写盘失败：', err.message); }
  server.close(() => process.exit(0));
  setTimeout(() => process.exit(0), 3000).unref();
}
process.on('SIGINT', () => shutdown('SIGINT'));
process.on('SIGTERM', () => shutdown('SIGTERM'));
process.on('uncaughtException', err => {
  console.error('  ❌ 未捕获异常：', err);
  try { logger.error('uncaughtException', err); } catch (e) { /* 日志失败不影响退出 */ }
  // ⚠️ 不再「只打日志继续跑」：数据写入是同步的，异常可能发生在
  //    「内存缓存已改、磁盘还没写」的中间态，带病运行会把不一致越放越大。
  //    这里先把待落盘的计数刷下去，然后退出，由 restart.bat / 进程守护拉起。
  try { require('./db').flushCounters(); } catch (e) { /* 尽力而为 */ }
  process.exit(1);
});
process.on('unhandledRejection', err => {
  console.error('  ❌ 未处理的 Promise 拒绝：', err);
  try { logger.error('unhandledRejection', err); } catch (e) { /* 忽略 */ }
});

server.listen(config.port, () => {
  warmupAssets();   // 预压前台静态资源，首个访客不用等首次压缩
  console.log('');
  console.log('  ✅ ' + config.siteName + ' 已启动');
  console.log('  --------------------------------------------------');
  console.log('  🏠 网站首页： http://localhost:' + config.port);
  console.log('  🏠 全部资源： http://localhost:' + config.port + '/list');
  console.log('  🔧 后台管理： http://localhost:' + config.port + config.adminPath);
  console.log('  🔑 后台密码： 初始值见 server/config.js（在后台改过之后以新密码为准）');
  if (config.usedDefaultPassword && !settings.read().adminPasswordHash) {
    console.log('  ⚠️  正在使用出厂默认后台密码！请到后台改掉，或设置环境变量 ADMIN_PASSWORD');
  }
  console.log('  ℹ️  想换后台地址：改 config.js 的 adminPath（如 /mgr-9f2c7e）后重启服务');
  console.log('  --------------------------------------------------');
  console.log('  按 Ctrl + C 可以停止服务');
  console.log('');
});
