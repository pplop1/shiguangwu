/**
 * ============================================================
 *  后台管理员  server/admins.js
 *  数据存在 data/admins.json
 *
 *  用途：站长后续招人帮忙管理时，给每个人开一个管理员账号，
 *        并按需开关各项权限（管理资源 / 管理用户 / 管理公告 / 站点设置）。
 *
 *  ⚠️ 站长本人（用 config.js 里的后台密码登录的那个）是"超级管理员"，
 *     不受这里开关限制；这里管理的是额外招募的协助人员。
 * ============================================================
 */
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const users = require('./users');
const sync = require('./sync');
const secret = require('./crypto');   // 可逆加密：给「站长查看管理员密码」用

// 协助管理员令牌有效期：30 天（以前是永久有效，泄露了只能等站长手动清）
const TOKEN_TTL = 30 * 24 * 60 * 60 * 1000;

const DATA_DIR = process.env.DATA_DIR
  ? path.resolve(process.env.DATA_DIR)
  : path.join(__dirname, '..', 'data');
const FILE = path.join(DATA_DIR, 'admins.json');

/** 可勾选的权限项（key 与前端开关一一对应） */
const PERMS = [
  { key: 'resource', label: '管理资源', desc: '新增 / 编辑 / 删除资源与分类' },
  { key: 'user',     label: '管理用户', desc: '查看 / 编辑 / 禁用 / 删除前台用户' },
  { key: 'notice',   label: '管理公告', desc: '发布、停止公告' },
  { key: 'footer',   label: '站点设置', desc: '自定义页脚等站点设置' }
];

function ensureFile() {
  if (sync.isCorrupt(FILE)) return;   // 已隔离：别再建空文件掩盖损坏
  if (!fs.existsSync(DATA_DIR)) fs.mkdirSync(DATA_DIR, { recursive: true });
  if (!fs.existsSync(FILE)) fs.writeFileSync(FILE, '[]', 'utf8');
}

function readAll() {
  ensureFile();
  try {
    const list = JSON.parse(fs.readFileSync(FILE, 'utf8'));
    const rows = Array.isArray(list) ? list : [];
    // 老数据升级：以前登录发的令牌是永久有效的，没有 tokenExpireAt。
    // 这里给它们补一个 30 天有效期（保留现有登录状态，不用把人踢下线）。
    let changed = false;
    rows.forEach(a => {
      if (a && a.token && !a.tokenExpireAt) {
        a.tokenExpireAt = new Date(Date.now() + TOKEN_TTL).toISOString();
        changed = true;
      }
    });
    if (changed) writeAll(rows);
    return rows;
  } catch (err) {
    // ⚠️ 不再「重置为空」：空表会让所有协助管理员（含令牌）一并消失，
    //    而且下一次写入会把空表覆盖上去。隔离坏文件并抛 500。
    throw sync.isolateCorrupt(FILE, err);
  }
}

/** 写文件走 sync.write（先写临时文件再改名），避免写到一半被打断留下坏文件 */
function writeAll(list) { ensureFile(); sync.write(FILE, JSON.stringify(list, null, 2)); }

function bad(msg) { const e = new Error(msg); e.status = 400; return e; }

/**
 * 权限默认值：**全部关闭**（最小权限原则）。
 * 新加的管理员默认什么都做不了，你在「管理员」页里按需把开关打开。
 */
function blankPerms(input) {
  const out = {};
  PERMS.forEach(p => { out[p.key] = !!(input && input[p.key]); });
  return out;
}

/** 对外输出：绝不含密码 */
function publicAdmin(a) {
  if (!a) return null;
  return {
    id: a.id,
    username: a.username,
    email: a.email || '',
    emailVerified: a.emailVerified === true,
    perms: Object.assign(blankPerms(), a.perms || {}),
    active: a.active !== false,
    createdAt: a.createdAt || '',
    lastLoginAt: a.lastLoginAt || '',
    // 版本号：编辑时带回服务端，用来发现"两端同时改"的冲突
    rev: Number(a.rev || 0),
    updatedAt: a.updatedAt || '',
    // ⚠️ 只给一个布尔标记（这个账号能否查看明文），**绝不把 password / passwordEnc 发出去**
    canReveal: !!a.passwordEnc
  };
}

/**
 * 取某个管理员的**明文**密码。
 * ⚠️ 只有站长接口可以调用（server.js 里用 isOwner 把闸门焊死）。
 * 旧账号的密码是早期哈希存的，无法还原 —— 那种情况给 password: null，提示站长先重置一次。
 * @returns {{ found: boolean, password: string|null }}
 */
function revealPassword(id) {
  const item = readAll().find(a => a.id === id);
  if (!item) return { found: false, password: null };
  const plain = item.passwordEnc ? secret.decrypt(item.passwordEnc) : '';
  return { found: true, password: plain || null };
}

function list() {
  return readAll().map(publicAdmin)
    .sort((a, b) => new Date(b.createdAt || 0) - new Date(a.createdAt || 0));
}

function create(input = {}) {
  const all = readAll();
  const username = String(input.username || '').trim();
  if (username.length < 2 || username.length > 20) throw bad('管理员名字请填 2～20 个字');
  if (all.some(a => a.username === username)) throw bad('管理员「' + username + '」已经存在了');
  const password = String(input.password || '');
  if (password.length < 6 || password.length > 64) throw bad('密码请填 6～64 位');

  const item = {
    id: 'a' + Date.now() + Math.floor(Math.random() * 1000),
    username,
    email: String(input.email || '').trim().toLowerCase(),
    password: users.hashPassword(password),
    // ⚠️ 同时存一份可逆密文，仅供站长在后台「查看密码」用（见 server/crypto.js 的说明与风险提示）
    passwordEnc: secret.encrypt(password),
    perms: blankPerms(input.perms),
    active: input.active !== false,
    createdAt: new Date().toISOString(),
    lastLoginAt: ''
  };
  sync.init(item);                     // 新管理员：版本号从 1 开始
  all.push(item);
  writeAll(all);
  return publicAdmin(item);
}

function update(id, input = {}) {
  const all = readAll();
  const item = all.find(a => a.id === id);
  if (!item) return null;
  sync.check(item, input.rev);         // 版本对不上 = 别处刚改过 → 报冲突（409）

  if (input.username !== undefined) {
    const username = String(input.username).trim();
    if (username.length < 2 || username.length > 20) throw bad('管理员名字请填 2～20 个字');
    if (all.some(a => a.id !== id && a.username === username)) throw bad('管理员「' + username + '」已经存在了');
    item.username = username;
  }
  if (input.email !== undefined) item.email = String(input.email).trim().toLowerCase();
  if (input.password) {
    const password = String(input.password);
    if (password.length < 6 || password.length > 64) throw bad('密码请填 6～64 位');
    item.password = users.hashPassword(password);
    item.passwordEnc = secret.encrypt(password);      // 同步更新可查看的密文
  }
  // 权限开关：只改传进来的那几项，其它保持
  if (input.perms && typeof input.perms === 'object') {
    const next = Object.assign(blankPerms(), item.perms || {});
    PERMS.forEach(p => { if (input.perms[p.key] !== undefined) next[p.key] = !!input.perms[p.key]; });
    item.perms = next;
  }
  if (input.active !== undefined) item.active = !!input.active;

  sync.bump(item);                     // 版本号 +1
  writeAll(all);
  return publicAdmin(item);
}

/**
 * 本人自助维护资料（用户名 / 邮箱 / 密码）
 * - 只能改自己（由接口层保证：token 是谁就改谁 ✓
 * - 唯一性校验要**排除自己 ✓
 * - 改密码必须先验当前密码 ✓
 * - 改了邮箱 → 标记为「未验证」 ✓
 */
function updateSelf(id, input) {
  input = input || {};
  const all = readAll();
  const me = all.find(a => a.id === id);
  if (!me) return null;
  sync.check(me, input.rev);           // 版本对不上 = 别处刚改过 → 报冲突（409）

  // 用户名
  if (input.username !== undefined) {
    const username = String(input.username).trim();
    if (username.length < 2 || username.length > 20) throw bad('用户名请填 2～20 个字');
    if (!/^[\u4e00-\u9fa5A-Za-z0-9_-]+$/.test(username)) {
      throw bad('用户名只能用中文、字母、数字、下划线、短横线');
    }
    if (all.some(u => u.id !== id && u.username === username)) {
      throw bad('用户名「' + username + '」已经被占用了');
    }
    me.username = username;
  }

  // 邮箱
  if (input.email !== undefined) {
    const email = String(input.email).trim().toLowerCase();
    if (email && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) throw bad('邮箱格式不对');
    if (email && all.some(u => u.id !== id && (u.email || '').toLowerCase() === email)) {
      throw bad('这个邮箱已经被占用了');
    }
    if (email !== (me.email || '').toLowerCase()) {
      me.email = email;
      me.emailVerified = false;   // 换邮箱 → 未验证 ✓
    }
  }

  // 密码：必须先验当前密码 ✓
  if (input.newPassword) {
    if (!input.oldPassword || !users.verifyPassword(String(input.oldPassword), me.password)) throw bad('当前密码不对');
    const np = String(input.newPassword);
    if (np.length < 6 || np.length > 64) throw bad('新密码请填 6～64 位');
    if (np === String(input.oldPassword)) throw bad('新密码不能和当前密码一样');
    me.password = users.hashPassword(np);
    me.passwordEnc = secret.encrypt(np);              // 管理员自己改的密码，站长同样可查看
  }

  sync.bump(me);                       // 版本号 +1
  writeAll(all);
  return publicAdmin(me);
}

function remove(id, rev) {
  const all = readAll();
  const i = all.findIndex(a => a.id === id);
  if (i === -1) return null;
  sync.check(all[i], rev);             // 删除也校验版本
  const [gone] = all.splice(i, 1);
  writeAll(all);
  return publicAdmin(gone);
}

/* ---------------- 登录（协助管理员专用：用户名或邮箱 + 密码） ----------------
   ⚠️ 会话令牌直接写在管理员记录里（持久化）：
   - 页面刷新、甚至服务重启都不会掉登录（内存 Map 会丢）；
   - 权限每次都从文件现读 —— 站长改了开关，协助管理员**刷新页面就生效**。 */

/** 登录：账号可以是「用户名 / 邮箱」，密码加盐哈希校验；成功就发一个持久令牌 */
function login(account, password) {
  const all = readAll();
  const acc = String(account || '').trim();
  const lower = acc.toLowerCase();
  const admin = all.find(a =>
    a.username.toLowerCase() === lower ||
    (a.email || '').toLowerCase() === lower
  );
  if (!admin || !users.verifyPassword(String(password || ''), admin.password)) {
    throw bad('账号或密码不对');
  }
  if (admin.active === false) {
    const e = new Error('这个管理员账号已被停用'); e.status = 403; throw e;
  }
  admin.lastLoginAt = new Date().toISOString();
  // ⚠️ 用加密随机数，不要用 Math.random（可预测性不足）
  admin.token = 'st' + crypto.randomBytes(24).toString('hex');
  admin.tokenExpireAt = new Date(Date.now() + TOKEN_TTL).toISOString();
  writeAll(all);
  return { token: admin.token, admin: publicAdmin(admin) };
}

/** 用令牌取当前协助管理员（令牌不存在/已失效返回 null） */
function byToken(token) {
  const t = String(token || '');
  if (!t) return null;
  const admin = readAll().find(a => a.token === t);
  if (!admin || admin.active === false) return null;
  // 老数据里没有 tokenExpireAt（升级前的永久令牌）：一律当作过期，重新登录一次
  const exp = Date.parse(admin.tokenExpireAt || '');
  if (!Number.isFinite(exp) || exp <= Date.now()) return null;
  return publicAdmin(admin);
}

function logout(token) {
  const all = readAll();
  const admin = all.find(a => a.token === String(token || ''));
  if (admin) { delete admin.token; delete admin.tokenExpireAt; writeAll(all); }
}

module.exports = { PERMS, list, create, update, remove, publicAdmin, readAll, login, byToken, logout, updateSelf, revealPassword };
