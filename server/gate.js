/**
 * ============================================================
 *  访问密码闸门  server/gate.js
 *
 *  开启后，未通过验证的访客**看不到任何内容**：
 *  页面请求直接返回密码页，内容接口返回 403 { gate: true }。
 *
 *  设计要点：
 *  - 口令用 scrypt 哈希存（和后台密码同款），不落明文
 *  - 通行证是「过期时间 + HMAC 签名」的无状态 Cookie，服务端不用记会话表
 *  - 签名密钥是进程内随机的：重启服务后所有通行证失效，访客需重新输入
 *    （安全性更好；代价是重启后要重输一次）
 *  - 站长 / 协助管理员的令牌一律放行：后台已有自己的密码，不用再输访客密码
 * ============================================================
 */

const crypto = require('crypto');
const settings = require('./settings');

const COOKIE = 'sg_pass';
const TTL = 30 * 86400000;          // 通行证有效期 30 天
const SECRET = crypto.randomBytes(32);   // 进程内密钥：重启即失效

/**
 * 当前闸门配置（开启且设了口令才算生效）。
 * ⚠️ 不做缓存：settings.json 不到 1KB，读一次的成本远小于
 *    "保存了但 1 秒内还按旧状态判断"带来的困惑。
 */
function state() {
  const s = settings.readRaw();
  return {
    enabled: !!s.gateEnabled && !!s.gatePasswordHash,
    hasPassword: !!s.gatePasswordHash,
    hash: String(s.gatePasswordHash || '')
  };
}

function isEnabled() {
  return state().enabled;
}

/** 校验访问口令（scrypt + 定长比较，防时序侧信道） */
function verifyPassword(password) {
  const { hasPassword, hash: stored } = state();
  if (!hasPassword) return false;
  const hash = String(stored || '');
  const parts = hash.split(':');
  if (parts.length !== 2) return false;
  const [salt, expect] = parts;
  let got = '';
  try {
    got = crypto.scryptSync(String(password || ''), salt, 64).toString('hex');
  } catch (e) {
    return false;
  }
  const a = Buffer.from(got, 'hex');
  const b = Buffer.from(expect, 'hex');
  return a.length === b.length && crypto.timingSafeEqual(a, b);
}

function sign(exp) {
  return crypto.createHmac('sha256', SECRET).update('gate:' + exp).digest('hex').slice(0, 32);
}

/** 签发通行证：<过期时间戳>.<签名> */
function issue() {
  const exp = Date.now() + TTL;
  return exp + '.' + sign(exp);
}

/** 校验通行证 */
function check(value) {
  const raw = String(value || '');
  const dot = raw.indexOf('.');
  if (dot <= 0) return false;
  const exp = raw.slice(0, dot);
  const sig = raw.slice(dot + 1);
  if (!/^\d+$/.test(exp) || Number(exp) < Date.now()) return false;
  const want = sign(exp);
  if (sig.length !== want.length) return false;
  try {
    return crypto.timingSafeEqual(Buffer.from(sig), Buffer.from(want));
  } catch (e) {
    return false;
  }
}

module.exports = { COOKIE, TTL, isEnabled, state, verifyPassword, issue, check };
