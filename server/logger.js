/**
 * ============================================================
 *  运行日志  server/logger.js   （零依赖）
 *
 *  之前整个服务只有 console.log：进程一重启就什么都不剩，
 *  出问题（谁把你后台密码试了、哪个接口在 500）完全查不到。
 *
 *  这里只做两件事，都写在 data/logs/ 下，按天分文件：
 *    access-YYYY-MM-DD.log   谁在什么时候请求了什么、结果如何、耗时多久
 *    error-YYYY-MM-DD.log    5xx、未捕获异常、未处理的 Promise 拒绝（带堆栈）
 *
 *  ⚠️ 脱敏原则：只记 方法 / 路径 / 状态码 / 耗时 / IP / UA，
 *     **绝不记录请求头里的令牌、请求体里的密码**。
 *  ⚠️ 保留 7 天，单文件超过 8MB 停止写入（先保命，别把磁盘写满）。
 * ============================================================
 */

const fs = require('fs');
const path = require('path');

const DATA_DIR = process.env.DATA_DIR
  ? path.resolve(process.env.DATA_DIR)
  : path.join(__dirname, '..', 'data');
const LOG_DIR = path.join(DATA_DIR, 'logs');

const KEEP_DAYS = 7;
const MAX_BYTES = 8 * 1024 * 1024;

let ready = false;
let lastDay = '';

function enabled() {
  return process.env.LOG_REQUESTS !== '0';
}

function dayKey(d = new Date()) {
  const p = n => String(n).padStart(2, '0');
  return d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate());
}

function stamp(d = new Date()) {
  const p = n => String(n).padStart(2, '0');
  return d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate()) +
    ' ' + p(d.getHours()) + ':' + p(d.getMinutes()) + ':' + p(d.getSeconds());
}

/** 建目录 + 清理过期日志（每天第一次写时做一次） */
function prepare() {
  try {
    if (!fs.existsSync(LOG_DIR)) fs.mkdirSync(LOG_DIR, { recursive: true });
    const files = fs.readdirSync(LOG_DIR).filter(f => /^(access|error)-\d{4}-\d{2}-\d{2}\.log$/.test(f));
    const keep = new Set();
    for (let i = 0; i < KEEP_DAYS; i += 1) {
      const d = new Date(Date.now() - i * 86400000);
      keep.add('access-' + dayKey(d) + '.log');
      keep.add('error-' + dayKey(d) + '.log');
    }
    files.forEach(f => {
      if (!keep.has(f)) {
        try { fs.unlinkSync(path.join(LOG_DIR, f)); } catch (e) { /* 删不掉就算了 */ }
      }
    });
    ready = true;
  } catch (e) {
    ready = false;   // 日志目录建不出来（权限问题）就静默关闭，别影响站点
  }
}

function write(kind, text) {
  if (!enabled()) return;
  const day = dayKey();
  if (!ready || day !== lastDay) { lastDay = day; prepare(); }
  if (!ready) return;
  const file = path.join(LOG_DIR, kind + '-' + day + '.log');
  try {
    if (fs.existsSync(file) && fs.statSync(file).size > MAX_BYTES) return;
  } catch (e) { /* stat 失败就当没超 */ }
  // 异步追加：不阻塞请求；写失败也不抛出（日志不该拖垮业务）
  fs.appendFile(file, text + '\n', () => {});
}

/** 取客户端 IP（与限流模块一致的思路：默认不信 X-Forwarded-For） */
function clientIp(req) {
  const direct = (req.socket && req.socket.remoteAddress) || '-';
  const trustProxy = process.env.TRUST_PROXY === '1';
  if (trustProxy) {
    const xff = String(req.headers['x-forwarded-for'] || '').split(',')[0].trim();
    if (xff) return xff;
  }
  return String(direct).replace(/^::ffff:/, '');
}

/** 记录一次请求（在 res 的 finish 事件里调用） */
function access(req, res, startedAt, extra) {
  const ms = Date.now() - startedAt;
  const status = res.statusCode || 0;
  // 只记路径，不记 query（令牌走请求头，这里再保险一道）
  const p = String(req.url || '/').split('?')[0].slice(0, 200);
  // 静态资源正常返回不记：一个页面就能刷 10 行，真正要看的 API 会被淹掉。
  // 但静态资源 404 要记 —— 扫描器找漏洞就靠这个露头。
  const isStatic = /\.(js|css|png|jpe?g|gif|webp|svg|ico|woff2?|map)$/i.test(p);
  if (isStatic && status < 400) return;

  const ua = String(req.headers['user-agent'] || '-').replace(/[\r\n]/g, ' ').slice(0, 120);
  const line = [
    stamp(), String(status), ms + 'ms', req.method, p,
    'ip=' + clientIp(req), 'ua="' + ua + '"'
  ].join('  ');
  write('access', line);
  if (status >= 500 && extra) write('error', stamp() + '  [5xx] ' + req.method + ' ' + p + '  ' + extra);
}

/** 记录一条错误（5xx 业务错误 / 未捕获异常 / Promise 拒绝） */
function error(label, err) {
  const text = stamp() + '  [' + label + ']  ' +
    (err && err.stack ? err.stack : String(err || ''));
  write('error', text);
}

module.exports = { access, error, clientIp, LOG_DIR };
