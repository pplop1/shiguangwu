/**
 * ============================================================
 *  server/crypto.js —— 可逆加密（AES-256-GCM）
 *
 *  用途：**仅**用于「站长查看管理员登录密码」这一个功能。
 *  普通用户（前台用户）不使用本模块，他们的密码依旧只有哈希、无法还原。
 *
 *  存两份：
 *    password    = 加盐哈希（登录校验用，不可逆）
 *    passwordEnc = 本模块加密的密文（站长查看明文用，可逆）
 *
 *  ⚠️⚠️ 密钥文件 data/.secret.key 必须和数据分开保管：
 *      「密钥 + admins.json」一起被拿走 = 等价于明文泄露。
 *      备份 / 迁移 / 上传代码时，**不要把 .secret.key 带上**。
 *
 *  安全说明：密文里带了认证标签（GCM tag），被改过就解不开；
 *  密钥变了也解不开 —— 这两种情况都返回空字符串，绝不抛异常。
 * ============================================================
 */

const fs = require('fs');
const path = require('path');
const crypto = require('crypto');

const DATA_DIR = process.env.DATA_DIR
  ? path.resolve(process.env.DATA_DIR)
  : path.join(__dirname, '..', 'data');
const KEY_FILE = path.join(DATA_DIR, '.secret.key');

let cachedKey = null;

/** 取密钥：没有就生成一个 32 字节随机密钥（本地演示够用；上线建议从环境变量注入） */
function getKey() {
  if (cachedKey) return cachedKey;
  try {
    if (fs.existsSync(KEY_FILE)) {
      const raw = fs.readFileSync(KEY_FILE);
      if (raw.length === 32) { cachedKey = raw; return cachedKey; }
    }
  } catch (err) { /* 读不到就当没有，下面重建 */ }

  const key = crypto.randomBytes(32);
  try {
    if (!fs.existsSync(DATA_DIR)) fs.mkdirSync(DATA_DIR, { recursive: true });
    fs.writeFileSync(KEY_FILE, key, { mode: 0o600 });
  } catch (err) { /* 写不进去也只能用内存里的这份，本次会话内仍可用 */ }
  cachedKey = key;
  return cachedKey;
}

/** 明文 → base64(iv + tag + 密文)。空值返回空串。 */
function encrypt(plain) {
  const text = String(plain == null ? '' : plain);
  if (!text) return '';
  const iv = crypto.randomBytes(12);
  const cipher = crypto.createCipheriv('aes-256-gcm', getKey(), iv);
  const body = Buffer.concat([cipher.update(text, 'utf8'), cipher.final()]);
  return Buffer.concat([iv, cipher.getAuthTag(), body]).toString('base64');
}

/** 解密：任何异常（被篡改 / 换过密钥）都返回空串，绝不抛 */
function decrypt(blob) {
  const s = String(blob || '');
  if (!s) return '';
  try {
    const buf = Buffer.from(s, 'base64');
    if (buf.length < 29) return '';                 // 12(iv) + 16(tag) + 至少 1 字节
    const iv = buf.subarray(0, 12);
    const tag = buf.subarray(12, 28);
    const data = buf.subarray(28);
    const d = crypto.createDecipheriv('aes-256-gcm', getKey(), iv);
    d.setAuthTag(tag);
    return Buffer.concat([d.update(data), d.final()]).toString('utf8');
  } catch (err) {
    return '';
  }
}

/**
 * 密钥指纹：sha256 前 16 位。
 * 用途：备份包里带一份，恢复时就能看出「这份备份是不是这台机器的密钥」。
 * ⚠️ 只读不写 —— 不会像 getKey() 那样顺手生成一把新密钥。
 */
function keyFingerprint() {
  try {
    if (!fs.existsSync(KEY_FILE)) return '';
    const raw = fs.readFileSync(KEY_FILE);
    if (raw.length !== 32) return '';
    return crypto.createHash('sha256').update(raw).digest('hex').slice(0, 16);
  } catch (err) {
    return '';
  }
}

module.exports = { encrypt, decrypt, keyFingerprint, KEY_FILE };
