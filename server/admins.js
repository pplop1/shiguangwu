/**
 * ============================================================
 *  协助管理员  server/admins.js
 *  数据存在 data/admins.json
 *
 *  ⚠️ 认证方式（2026-11-18 重构）：
 *     不再有「账号 + 密码」。每位管理员创建时由系统生成两样东西：
 *       path  专属访问地址 /staff-<12 位随机>   —— 一人一地址
 *       key   长期有效的随机密钥（32 位 hex）    —— 只在对应地址下有效
 *     两者一一绑定：拿 A 的密钥去 B 的地址，一律拒绝。
 *     密钥仅站长可见（后台「管理员」页可查看 / 重置）。
 *
 *     站长本人（用 config.js 的后台密码登录）是超级管理员，不受这里限制。
 * ============================================================
 */
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const sync = require('./sync');

// 协助管理员令牌有效期：30 天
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

/** 32 位 hex 密钥（128 bit 随机，长期有效） */
function randomKey() {
  return crypto.randomBytes(16).toString('hex');
}

/** 专属访问地址：/staff-<12 位 hex>（48 bit 随机，不可枚举） */
function randomPath() {
  return '/staff-' + crypto.randomBytes(6).toString('hex');
}

function readAll() {
  ensureFile();
  try {
    const list = JSON.parse(fs.readFileSync(FILE, 'utf8'));
    const rows = Array.isArray(list) ? list : [];
    let changed = false;

    rows.forEach((a) => {
      if (!a) return;
      // 老数据升级：以前是「用户名 + 密码」，统一成「名称 + 密钥 + 专属地址」
      if (!a.name && a.username) { a.name = a.username; changed = true; }
      if (!a.key) { a.key = randomKey(); changed = true; }
      if (!a.path) { a.path = randomPath(); changed = true; }
      if (a.username) { delete a.username; changed = true; }
      if (a.password) { delete a.password; changed = true; }
      if (a.passwordEnc) { delete a.passwordEnc; changed = true; }
      if (a.emailVerified !== undefined) { delete a.emailVerified; changed = true; }
      if (a.token && !a.tokenExpireAt) {
        a.tokenExpireAt = new Date(Date.now() + TOKEN_TTL).toISOString();
        changed = true;
      }
    });

    if (changed) writeAll(rows);
    return rows;
  } catch (err) {
    // ⚠️ 不「重置为空」：空表会让所有管理员一并消失，下次写入还会覆盖上去
    throw sync.isolateCorrupt(FILE, err);
  }
}

/** 写文件走 sync.write（先写临时文件再改名），避免写到一半留下坏文件 */
function writeAll(list) { ensureFile(); sync.write(FILE, JSON.stringify(list, null, 2)); }

function bad(msg) { const e = new Error(msg); e.status = 400; return e; }

function blankPerms(input) {
  const out = {};
  PERMS.forEach((p) => { out[p.key] = input && input[p.key] !== undefined ? !!input[p.key] : false; });
  return out;
}

/**
 * 对外的管理员信息（本人 / 一般接口用）。
 * ⚠️ 绝不含 key 与 path —— 密钥只有站长能看。
 */
function publicAdmin(a) {
  if (!a) return null;
  return {
    id: a.id,
    name: a.name || '',
    email: a.email || '',
    avatar: a.avatar || '',
    perms: Object.assign(blankPerms(), a.perms || {}),
    active: a.active !== false,
    createdAt: a.createdAt || '',
    lastLoginAt: a.lastLoginAt || '',
    rev: Number(a.rev || 0),
    updatedAt: a.updatedAt || ''
  };
}

/** 站长视角：额外带上专属地址与密钥（只有 isOwner 的接口能调） */
function ownerView(a) {
  return Object.assign(publicAdmin(a), {
    path: a.path || '',
    key: a.key || ''
  });
}

function list() {
  return readAll().map(publicAdmin)
    .sort((a, b) => new Date(b.createdAt || 0) - new Date(a.createdAt || 0));
}

function listForOwner() {
  return readAll().map(ownerView)
    .sort((a, b) => new Date(b.createdAt || 0) - new Date(a.createdAt || 0));
}

/** 按专属地址找管理员（登录页展示名称用） */
function byPath(p) {
  const target = String(p || '').trim();
  if (!target) return null;
  const a = readAll().find(x => x.path === target);
  return a ? publicAdmin(a) : null;
}

/** 密钥比对：等长才用 timingSafeEqual，长度不同直接判否 */
function keyMatches(input, stored) {
  const a = Buffer.from(String(input || ''));
  const b = Buffer.from(String(stored || ''));
  if (!b.length || a.length !== b.length) return false;
  try { return crypto.timingSafeEqual(a, b); } catch (e) { return false; }
}

/**
 * 新增管理员：只收名称（+权限），由系统生成密钥与专属地址。
 * 返回含 key / path 的对象 —— 站长在创建后能立刻看到并复制。
 */
function create(input = {}) {
  const all = readAll();
  const name = String(input.name || input.username || '').trim();
  if (name.length < 1 || name.length > 20) throw bad('管理员名称请填 1～20 个字');
  if (all.some(a => (a.name || '') === name)) throw bad('管理员「' + name + '」已经存在了');

  const item = {
    id: 'a' + Date.now() + Math.floor(Math.random() * 1000),
    name,
    email: String(input.email || '').trim().toLowerCase(),
    avatar: '',
    key: randomKey(),
    path: randomPath(),
    perms: blankPerms(input.perms),
    active: input.active !== false,
    createdAt: new Date().toISOString(),
    lastLoginAt: ''
  };
  sync.init(item);
  all.push(item);
  writeAll(all);
  return ownerView(item);
}

function update(id, input = {}) {
  const all = readAll();
  const item = all.find(a => a.id === id);
  if (!item) return null;
  sync.check(item, input.rev);

  if (input.name !== undefined) {
    const name = String(input.name).trim();
    if (name.length < 1 || name.length > 20) throw bad('管理员名称请填 1～20 个字');
    if (all.some(a => a.id !== id && a.name === name)) throw bad('管理员「' + name + '」已经存在了');
    item.name = name;
  }
  if (input.email !== undefined) item.email = String(input.email).trim().toLowerCase();
  if (input.perms && typeof input.perms === 'object') {
    const next = Object.assign(blankPerms(), item.perms || {});
    PERMS.forEach((p) => { if (input.perms[p.key] !== undefined) next[p.key] = !!input.perms[p.key]; });
    item.perms = next;
  }
  if (input.active !== undefined) item.active = !!input.active;

  sync.bump(item);
  writeAll(all);
  return ownerView(item);
}

/**
 * 管理员本人改资料：名称 / 邮箱 / 头像。
 * 凭据（密钥 + 地址）不在这里改，泄露时由站长侧重置。
 */
function updateSelf(id, input) {
  input = input || {};
  const all = readAll();
  const me = all.find(a => a.id === id);
  if (!me) return null;
  sync.check(me, input.rev);

  if (input.name !== undefined) {
    const name = String(input.name).trim();
    if (name.length < 1 || name.length > 20) throw bad('名称请填 1～20 个字');
    if (all.some(u => u.id !== id && (u.name || '') === name)) throw bad('名称「' + name + '」已经被占用了');
    me.name = name;
  }
  if (input.email !== undefined) {
    const email = String(input.email).trim().toLowerCase();
    if (email && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) throw bad('邮箱格式不对');
    me.email = email;
  }
  if (input.avatar !== undefined) {
    const av = String(input.avatar || '').trim();
    if (av && !/^\/(uploads|assets)\//i.test(av)) throw bad('头像地址不合法');
    me.avatar = av.slice(0, 500);
  }

  sync.bump(me);
  writeAll(all);
  return publicAdmin(me);
}

function remove(id, rev) {
  const all = readAll();
  const idx = all.findIndex(a => a.id === id);
  if (idx < 0) return false;
  sync.check(all[idx], rev);
  all.splice(idx, 1);
  writeAll(all);
  return true;
}

/**
 * 登录：**地址 + 密钥**必须同时匹配。
 * @param {string} p   访问路径，如 /staff-a1b2c3d4e5f6
 * @param {string} key 该管理员的密钥
 */
function login(p, key) {
  const target = String(p || '').trim();
  if (!target) throw bad('缺少访问地址');
  const all = readAll();
  const admin = all.find(a => a.path === target);

  // ⚠️ 地址不存在与密钥不匹配返回同一句提示，避免被用来枚举有效地址
  if (!admin || !keyMatches(key, admin.key)) {
    throw bad('地址或密钥不正确');
  }
  if (admin.active === false) {
    const e = new Error('这个管理员已被停用'); e.status = 403; throw e;
  }

  admin.lastLoginAt = new Date().toISOString();
  admin.token = 'st' + crypto.randomBytes(24).toString('hex');
  admin.tokenExpireAt = new Date(Date.now() + TOKEN_TTL).toISOString();
  writeAll(all);
  return { token: admin.token, admin: publicAdmin(admin) };
}

/** 用令牌取当前管理员（无效返回 null） */
function byToken(token) {
  const t = String(token || '');
  if (!t) return null;
  const admin = readAll().find(a => a.token === t);
  if (!admin || admin.active === false) return null;
  const exp = Date.parse(admin.tokenExpireAt || '');
  if (!Number.isFinite(exp) || exp <= Date.now()) return null;
  return publicAdmin(admin);
}

function logout(token) {
  const all = readAll();
  const admin = all.find(a => a.token === String(token || ''));
  if (admin) { delete admin.token; delete admin.tokenExpireAt; writeAll(all); }
}

/**
 * 重置凭据：换新密钥 + 新地址（旧地址立即失效，已登录令牌一并作废）。
 * 用于密钥泄露或人员交接。
 */
function regenerate(id) {
  const all = readAll();
  const item = all.find(a => a.id === id);
  if (!item) return null;
  item.key = randomKey();
  item.path = randomPath();
  delete item.token;
  delete item.tokenExpireAt;
  sync.bump(item);
  writeAll(all);
  return ownerView(item);
}

module.exports = {
  PERMS, list, listForOwner, create, update, updateSelf, remove,
  publicAdmin, ownerView, readAll, byPath, login, byToken, logout, regenerate
};
