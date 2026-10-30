/**
 * ============================================================
 *  用户数据层  server/users.js
 *  用户存在 data/users.json；密码用 Node 原生 crypto 加盐哈希后保存，
 *  明文密码绝不落盘。登录状态用「内存里的 token」维持，重启服务即失效。
 *  零依赖：只用 Node 自带的 crypto，不需要 npm install。
 * ============================================================
 */

const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const sync = require('./sync');
const avatars = require('./avatars');

// 数据文件位置（可用 DATA_DIR 环境变量改成临时目录，自测脚本会这么用）
const DATA_DIR = process.env.DATA_DIR
  ? path.resolve(process.env.DATA_DIR)
  : path.join(__dirname, '..', 'data');
const FILE = path.join(DATA_DIR, 'users.json');
const BACKUP_FILE = path.join(DATA_DIR, 'users.bak.json');

// 会话有效期：7 天
const SESSION_TTL = 7 * 24 * 60 * 60 * 1000;
// 登录状态放内存（服务重启后需要重新登录，简单省事，也避免多写一个文件）
const sessions = new Map();   // token -> { userId, expireAt }

/** 构造一个"用户填错了"类型的错误 */
function badRequest(message) {
  const err = new Error(message);
  err.status = 400;
  return err;
}

function ensureFile() {
  if (sync.isCorrupt(FILE)) return;   // 已隔离：别再建空文件掩盖损坏
  if (!fs.existsSync(DATA_DIR)) fs.mkdirSync(DATA_DIR, { recursive: true });
  if (!fs.existsSync(FILE)) fs.writeFileSync(FILE, '[]', 'utf8');
}

/**
 * 生成「用户 ID」：**从 1000000 开始、按顺序递增**（1000000、1000001、1000002…）。
 * 取现有最大的 ID + 1，所以删掉用户后也不会把旧编号重复分给别人。
 */
function makeUid(list) {
  const START = 1000000;                     // 起始编号
  const used = (list || [])
    .map(u => Number(u.uid))
    .filter(n => Number.isSafeInteger(n) && n > 0);
  const max = used.length ? Math.max(...used) : START - 1;
  return Math.max(max + 1, START);
}

/**
 * 校验「用户 ID」：只接受纯数字（整数）。
 * 字母、符号、空格、小数、负数都会报 400，并给出明确提示。
 */
function validateUid(value) {
  const raw = String(value == null ? '' : value).trim();
  if (!raw) throw badRequest('用户 ID 不能为空');
  if (!/^\d+$/.test(raw)) throw badRequest('用户 ID 只能是数字，不能包含字母、符号或空格');
  const n = Number(raw);
  if (!Number.isSafeInteger(n) || n <= 0) throw badRequest('用户 ID 必须是正整数');
  return n;
}

function readAll() {
  ensureFile();
  try {
    const list = JSON.parse(fs.readFileSync(FILE, 'utf8'));
    if (!Array.isArray(list)) return [];

    // ⚠️ 用户 ID（uid）：唯一、不易重复、不可预测的短标识，用于区分和查找用户。
    //    老用户没有就自动生成并落盘；已经有的**永不改变**（不是按注册顺序排的序号）。
    let changed = false;
    list.forEach(u => {
      // ⚠️ 用户 ID 统一是「纯数字」：
      //    老数据里没有的、或者带字母的（上一版是 U + 字母）一律按规则重新生成；
      //    是数字字符串的转成真正的数字类型存储。
      const raw = String(u.uid == null ? '' : u.uid).trim();
      if (!/^\d+$/.test(raw)) { u.uid = makeUid(list); changed = true; }   // 不是纯数字就按顺序补一个
      else if (typeof u.uid !== 'number') { u.uid = Number(raw); changed = true; }
      if ('regNo' in u) { delete u.regNo; changed = true; }   // 清掉旧版序号字段
      // 老用户 / 历史空头像：升级成带版本号的图片头像（保留原选择），彻底不再使用文字头像
      const normalizedAvatar = avatars.normalize(u.avatar);
      if (normalizedAvatar) {
        if (u.avatar !== normalizedAvatar) {
          u.avatar = normalizedAvatar;
          u.rev = Number(u.rev || 0) + 1;
          changed = true;
        }
      } else {
        u.avatar = avatars.randomUrl();
        u.rev = Number(u.rev || 0) + 1;
        changed = true;
      }
    });
    if (changed) {
      // ⚠️ 迁移回写也必须走原子写：裸 writeFileSync 直接截断文件后写，
      //    进程被强杀/断电会留下半个 JSON，下次启动就变成「用户表为空」。
      try { sync.write(FILE, JSON.stringify(list, null, 2)); } catch (e) { /* 不影响本次返回 */ }
    }
    return list;
  } catch (err) {
    // ⚠️ 绝不返回空数组：空表一旦被上层写回，整张用户表就永久没了。
    //    隔离坏文件并抛 500，明确失败，等人工修复或还原备份。
    if (err.status === 500 && err.expose) throw err;        // 已经是隔离错误，别重复包装
    throw sync.isolateCorrupt(FILE, err);
  }
}

function writeAll(list) {
  ensureFile();
  try {
    const old = JSON.parse(fs.readFileSync(FILE, 'utf8'));
    if (Array.isArray(old) && old.length > list.length) {
      fs.writeFileSync(BACKUP_FILE, JSON.stringify(old, null, 2), 'utf8');
      console.log('💾 删除前已自动备份 ' + old.length + ' 个用户 → data/users.bak.json');
    }
  } catch (err) {
    // 备份失败不影响正常写入
  }
  // 走 sync.write（先写临时文件再改名），避免写到一半被打断留下坏文件
  sync.write(FILE, JSON.stringify(list, null, 2));
}

/* ---------------- 密码：加盐哈希 ---------------- */

/** 把明文密码变成 "salt:hash"，保存进数据文件 */
function hashPassword(password) {
  const salt = crypto.randomBytes(16).toString('hex');
  const hash = crypto.scryptSync(String(password), salt, 64).toString('hex');
  return salt + ':' + hash;
}

/** 校验密码（用固定时间比较，避免时序侧信道） */
function verifyPassword(password, stored) {
  const [salt, hash] = String(stored || '').split(':');
  if (!salt || !hash) return false;
  const test = crypto.scryptSync(String(password), salt, 64);
  const expect = Buffer.from(hash, 'hex');
  return test.length === expect.length && crypto.timingSafeEqual(test, expect);
}

/* ---------------- 生成 / 取用 ---------------- */

function nextId(list) {
  let id = 'u' + Date.now();
  while (list.some(u => u.id === id)) id += Math.floor(Math.random() * 10);
  return id;
}

/** 去掉密码哈希，只留能安全返回给前端的字段 */
function publicUser(u) {
  if (!u) return null;
  return {
    id: u.id,
    uid: u.uid || '',            // 用户 ID：唯一标识，前台/后台都显示它
    username: u.username,
    avatar: u.avatar || '',
    email: u.email || '',
    active: u.active !== false,
    createdAt: u.createdAt || '',
    lastLoginAt: u.lastLoginAt || '',
    // ⚠️ 版本号：后台编辑时会带回来，服务端用它判断"你编辑时有没有人抢先改过"
    rev: Number(u.rev || 0),
    updatedAt: u.updatedAt || ''
  };
}

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

/** 注册 */
function register(input = {}) {
  const list = readAll();
  const username = String(input.username || '').trim();
  const email = String(input.email || '').trim().toLowerCase();
  const password = String(input.password || '');

  if (username.length < 1 || username.length > 12) throw badRequest('用户名请填 1～12 个字符');
  if (!/^[\u4e00-\u9fa5A-Za-z0-9_-]+$/.test(username)) throw badRequest('用户名只能用中文、字母、数字、下划线、短横线');
  if (!EMAIL_RE.test(email)) throw badRequest('邮箱格式不对');
  if (password.length < 6 || password.length > 64) throw badRequest('密码请填 6～64 位');
  if (list.some(u => u.username === username)) throw badRequest('用户名「' + username + '」已经被注册了');
  if (list.some(u => (u.email || '').toLowerCase() === email)) throw badRequest('这个邮箱已经注册过了');

  const now = new Date().toISOString();
  const allUsers = readAll();
  const user = {
    uid: makeUid(allUsers),
    id: nextId(list),
    username,
    avatar: avatars.randomUrl(),
    email,
    password: hashPassword(password),
    active: true,
    createdAt: now,
    lastLoginAt: ''
  };
  list.push(user);
  writeAll(list);
  try { require('./metrics').hit('users'); } catch (e) { /* 指标失败不影响注册 */ }
  return publicUser(user);
}

/** 登录：账号可以填「用户名 / 邮箱 / 用户 ID」 */
/** 管理员直接创建用户（不自动登录、不产生会话） */
function adminCreate(input = {}) {
  const list = readAll();
  const username = cleanUsername(input.username, list, null);
  const email = cleanEmail(input.email, list, null);
  const password = cleanPassword(input.password);

  const user = {
    id: 'u' + Date.now() + Math.floor(Math.random() * 1000),
    uid: makeUid(list),
    username,
    avatar: avatars.randomUrl(),
    email,
    password: hashPassword(password),
    active: input.active !== false,
    createdAt: new Date().toISOString(),
    lastLoginAt: ''
  };
  sync.init(user);                     // 新用户：版本号从 1 开始
  list.push(user);
  writeAll(list);
  return publicUser(user);
}

function login(input = {}) {
  const list = readAll();
  const account = String(input.account || '').trim();
  const lower = account.toLowerCase();
  const user = list.find(u =>
    u.username.toLowerCase() === lower ||
    (u.email || '').toLowerCase() === lower ||
    String(u.uid) === account                       // 也支持直接用「用户 ID」登录
  );
  const password = String(input.password || '');
  if (!account || !password) throw badRequest('请填写账号和密码');
  if (!user || !verifyPassword(password, user.password)) throw badRequest('账号或密码不对');

  if (user.active === false) {
    const err = new Error('这个账号已被管理员禁用');
    err.status = 403;
    throw err;
  }

  user.lastLoginAt = new Date().toISOString();
  writeAll(list);

  const token = crypto.randomBytes(24).toString('hex');
  // ⚠️ 同一用户只保留最新的会话：否则每次登录（含重复登录）都留一个 7 天的令牌，
  //    Map 会线性增长且永不回收。
  for (const [t, rec] of sessions) if (rec.userId === user.id) sessions.delete(t);
  sessions.set(token, { userId: user.id, expireAt: Date.now() + SESSION_TTL });
  return { token, user: publicUser(user) };
}

// 定期回收过期会话（10 分钟一次，unref 不阻止进程退出）
setInterval(() => {
  const now = Date.now();
  for (const [t, rec] of sessions) if (!rec || rec.expireAt <= now) sessions.delete(t);
}, 10 * 60 * 1000).unref();

/** 用 token 找当前登录用户（过期自动失效） */
function byToken(token) {
  const rec = sessions.get(String(token || ''));
  if (!rec) return null;
  if (rec.expireAt < Date.now()) { sessions.delete(token); return null; }
  const user = readAll().find(u => u.id === rec.userId);
  if (!user || user.active === false) return null;
  return publicUser(user);
}

/** 退出登录 */
function logout(token) {
  return sessions.delete(String(token || ''));
}

/* ---------------- 后台管理用 ---------------- */

function list() {
  // 新的在前
  return readAll()
    .map(publicUser)
    .sort((a, b) => new Date(b.createdAt || 0) - new Date(a.createdAt || 0));
}

/** 校验并清洗用户名 */
function cleanUsername(name, list, selfId) {
  const username = String(name || '').trim();
  if (username.length < 1 || username.length > 12) throw badRequest('用户名请填 1～12 个字符');
  if (!/^[\u4e00-\u9fa5A-Za-z0-9_-]+$/.test(username)) {
    throw badRequest('用户名只能用中文、字母、数字、下划线、短横线');
  }
  if (list.some(u => u.id !== selfId && u.username === username)) {
    throw badRequest('用户名「' + username + '」已经被占用了');
  }
  return username;
}

/** 校验并清洗邮箱（允许留空） */
function cleanEmail(mail, list, selfId) {
  const email = String(mail || '').trim().toLowerCase();
  if (!email) return '';
  if (!EMAIL_RE.test(email)) throw badRequest('邮箱格式不对');
  if (list.some(u => u.id !== selfId && (u.email || '').toLowerCase() === email)) {
    throw badRequest('这个邮箱已经注册过了');
  }
  return email;
}

/** 校验密码长度 */
function cleanPassword(password) {
  const pwd = String(password || '');
  if (pwd.length < 6 || pwd.length > 64) throw badRequest('密码请填 6～64 位');
  return pwd;
}

/** 踢掉某个用户的所有登录状态（改密码 / 禁用之后必须重新登录） */
function kick(userId) {
  let n = 0;
  for (const [token, rec] of sessions) if (rec.userId === userId) { sessions.delete(token); n += 1; }
  return n;
}

/**
 * 用户自助修改资料（「我的中心 → 编辑资料」用）。
 * ⚠️ 故意和管理员的 update() 分开：这里只允许改用户名 / 邮箱，
 *    碰不到 active（启用禁用）、uid（用户编号）、密码——避免越权面。
 */
function updateProfile(id, input = {}) {
  const list = readAll();
  const user = list.find(u => u.id === id);
  if (!user) return null;

  if (input.username !== undefined) {
    user.username = cleanUsername(input.username, list, id);
  }
  if (input.email !== undefined) {
    user.email = cleanEmail(input.email, list, id);
  }
  sync.bump(user);                 // 版本号 +1、刷新 updatedAt
  writeAll(list);
  return publicUser(user);
}

/**
 * 管理员编辑用户：可改 用户名 / 邮箱 / 状态，也能直接填新密码帮用户重置。
 * body 里没传的字段就保持不动。
 */
function update(id, input = {}) {
  const list = readAll();
  const user = list.find(u => u.id === id);
  if (!user) return null;
  sync.check(user, input.rev);          // 版本对不上 = 另一端刚改过 → 报冲突（409）

  if (input.uid !== undefined) {
    const next = validateUid(input.uid);                 // 只接受整数，其它一律 400
    if (next !== user.uid && list.some(u => u.id !== id && u.uid === next)) {
      throw badRequest('用户 ID「' + next + '」已经存在了');
    }
    user.uid = next;
  }
  if (input.username !== undefined) user.username = cleanUsername(input.username, list, id);
  if (input.email !== undefined) user.email = cleanEmail(input.email, list, id);
  if (input.active !== undefined) user.active = Boolean(input.active);
  if (input.password) {
    user.password = hashPassword(cleanPassword(input.password));
    kick(user.id);                     // 重置密码后让该用户重新登录
  }
  if (user.active === false) kick(user.id);

  sync.bump(user);                      // 版本号 +1
  writeAll(list);
  return publicUser(user);
}

/** 用户自己更换头像：只接受空字符串（恢复文字头像）或内置头像 URL */
function setAvatar(userId, avatar) {
  const list = readAll();
  const user = list.find(u => u.id === userId);
  if (!user) return null;
  const next = String(avatar || '').trim();
  if (!avatars.isValid(next)) throw badRequest('请选择内置头像');
  if (user.avatar === next) return publicUser(user);
  user.avatar = next;
  sync.bump(user);
  writeAll(list);
  return publicUser(user);
}

/** 用户自己改密码：必须验当前的密码 */
function changePassword(userId, oldPassword, newPassword) {
  const list = readAll();
  const user = list.find(u => u.id === userId);
  if (!user) return null;

  if (!verifyPassword(oldPassword, user.password)) {
    const err = new Error('当前密码不对');
    err.status = 400;
    throw err;
  }
  const pwd = cleanPassword(newPassword);
  if (pwd === String(oldPassword)) throw badRequest('新密码不能和当前密码一样');

  user.password = hashPassword(pwd);
  writeAll(list);
  return publicUser(user);
}

function remove(id, rev) {
  const list_ = readAll();
  const index = list_.findIndex(u => u.id === id);
  if (index === -1) return null;
  sync.check(list_[index], rev);        // 删除也校验版本
  const [target] = list_.splice(index, 1);
  writeAll(list_);
  kick(target.id);
  return publicUser(target);
}

module.exports = {
  register, login, byToken, logout, list, update, updateProfile, changePassword,
  setAvatar, remove, kick, publicUser, validateUid, adminCreate, hashPassword, verifyPassword
};
