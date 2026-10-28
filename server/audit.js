/**
 * ============================================================
 *  操作日志（安全审计）  server/audit.js
 *  数据存在 data/audit.json，最多保留 2000 条。
 *
 *  一条日志长这样：
 *  {
 *    id, actor（操作人）, role（owner 站长 / staff 协助管理员 / user 用户 / system）,
 *    action（操作类型，如「新增资源」）,
 *    target（操作对象：{ type, id, name }）,
 *    before / after（变更前后的关键内容，已脱敏）,
 *    ip, createdAt（操作时间）
 *  }
 *
 *  ⚠️ 脱敏规则：密码 / 令牌一律不记内容（只记「已修改」），邮箱记成 l***@shop.com。
 * ============================================================
 */

const fs = require('fs');
const path = require('path');
const sync = require('./sync');

const DATA_DIR = process.env.DATA_DIR
  ? path.resolve(process.env.DATA_DIR)
  : path.join(__dirname, '..', 'data');
const FILE = path.join(DATA_DIR, 'audit.json');

// 最多留多少条（分页查看，留太多文件会很大）
const MAX = 2000;
// 每页默认多少条
const PAGE_SIZE = 20;

/** 这些字段就算变了也**不能**把内容写进日志 */
const SECRET_KEYS = ['password', 'newPassword', 'oldPassword', 'token', 'pwd'];

function ensureFile() {
  if (!fs.existsSync(DATA_DIR)) fs.mkdirSync(DATA_DIR, { recursive: true });
  if (!fs.existsSync(FILE)) sync.write(FILE, '[]');
}

function readAll() {
  ensureFile();
  const list = sync.readJson(FILE, null);
  if (Array.isArray(list)) return list;
  sync.write(FILE, '[]');
  return [];
}

/* ---------------------------- 脱敏 ---------------------------- */

/** 邮箱脱敏：li@shop.com -> l***@shop.com */
function maskEmail(email) {
  const s = String(email || '');
  if (!s) return '(empty)';
  const at = s.indexOf('@');
  if (at <= 0) return s.slice(0, 1) + '***';
  return s.slice(0, 1) + '***' + s.slice(at);
}

/**
 * 把一个对象的敏感字段洗掉（只洗一层，够用且不复杂）
 * - 密码 / 令牌：整段换成「已修改（不记录内容）」
 * - 邮箱：脱敏
 * - 太长的内容：截断，免得日志文件被撑爆
 */
function mask(obj) {
  if (!obj || typeof obj !== 'object') return obj;
  const out = {};
  Object.keys(obj).forEach(key => {
    const lower = String(key).toLowerCase();
    if (SECRET_KEYS.some(s => lower.includes(s))) {
      out[key] = '已修改（不记录内容）';
      return;
    }
    const value = obj[key];
    if (lower.includes('email')) { out[key] = maskEmail(value); return; }
    if (typeof value === 'string' && value.length > 200) { out[key] = value.slice(0, 200) + '…'; return; }
    if (Array.isArray(value)) { out[key] = '[' + value.length + ' 项]'; return; }
    out[key] = value === undefined ? '' : value;
  });
  return out;
}

function ipOf(req) {
  if (!req) return '';
  // ⚠️ 复用限流模块的 clientIp：口径必须和限流一致。
  //    以前这里无条件信任 X-Forwarded-For 的最左值，攻击者可以把操作日志
  //    记成任意 IP —— 审计日志唯一的价值就是事后溯源，这样就废了。
  try {
    return require('./ratelimit').clientIp(req) || '';
  } catch (e) {
    return (req.socket && req.socket.remoteAddress) || '';
  }
}

/* ---------------------------- 记一条日志 ---------------------------- */

/**
 * 记一条操作日志。
 *
 * 两种写法都支持（新代码推荐用对象写法，字段清楚）：
 *   add({ actor, role, action, target, before, after, req })
 *   add('站长', '修改资源', { 变更内容 }, req)          ← 老写法，仍然可用
 *
 * @param {string} action 操作类型，如「新增资源」「修改用户」
 * @param {Object} target 操作对象 { type: '资源', id, name }
 * @param {Object} before 变更前（只放关键字段，会被脱敏）
 * @param {Object} after  变更后
 */
function add(input, action, changes, req) {
  let item;
  if (input && typeof input === 'object') {
    item = {
      id: 'log' + Date.now() + Math.floor(Math.random() * 1000),
      actor: input.actor || '系统',
      role: input.role || 'system',
      action: input.action || '',
      target: input.target || null,
      before: mask(input.before),
      after: mask(input.after),
      detail: input.detail || null,          // 兼容老字段（老日志直接是一个 detail 对象）
      ip: ipOf(input.req),
      createdAt: new Date().toISOString()
    };
  } else {
    // 老写法：(actor, action, detail, req)
    item = {
      id: 'log' + Date.now() + Math.floor(Math.random() * 1000),
      actor: input || '系统',
      role: 'system',
      action: action || '',
      target: null,
      before: null,
      after: null,
      detail: mask(changes),
      ip: ipOf(req),
      createdAt: new Date().toISOString()
    };
  }

  const list = readAll();
  list.unshift(item);
  if (list.length > MAX) list.length = MAX;
  try {
    sync.write(FILE, JSON.stringify(list, null, 2));
  } catch (err) {
    // 日志写不进去也不能影响主流程
  }
  return item;
}

/* ---------------------------- 查询（分页 + 筛选） ---------------------------- */

/**
 * 分页查询日志
 * @param {Object} q { page, pageSize, actor, action, keyword, excludeRole }
 *   - excludeRole：排除某个角色（如站长看日志时不想看到「站长自己」的操作，传 'owner'）
 * @returns {{ list, total, page, pageSize, totalPages }}
 */
function query(q = {}) {
  let list = readAll();

  const actor = String(q.actor || '').trim();
  if (actor && actor !== 'all') list = list.filter(i => (i.actor || '') === actor);

  // ⚠️ 排除某个角色：站长查看操作日志时，过滤掉「站长本人」的记录，
  //    只保留协助管理员等的操作（满足「操作日志只给站长看管理员干了什么」的诉求）。
  const excludeRole = String(q.excludeRole || '').trim();
  if (excludeRole) list = list.filter(i => (i.role || '') !== excludeRole);

  const action = String(q.action || '').trim();
  if (action && action !== 'all') list = list.filter(i => (i.action || '') === action);

  const keyword = String(q.keyword || '').trim().toLowerCase();
  if (keyword) {
    list = list.filter(i => {
      const hay = [
        i.actor, i.action, i.role,
        i.target && i.target.name, i.target && i.target.type, i.target && i.target.id,
        JSON.stringify(i.before || i.detail || {}),
        JSON.stringify(i.after || {})
      ].join(' ').toLowerCase();
      return hay.includes(keyword);
    });
  }

  const total = list.length;
  const pageSize = Math.max(1, Math.min(200, Number(q.pageSize) || PAGE_SIZE));
  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  const page = Math.min(Math.max(1, Number(q.page) || 1), totalPages);
  const start = (page - 1) * pageSize;

  return { list: list.slice(start, start + pageSize), total, page, pageSize, totalPages };
}

/** 日志里出现过的操作人（给前端下拉筛选用）；传 excludeRole 可排除某角色（如 'owner'） */
function actors(excludeRole) {
  const set = new Set();
  readAll().forEach(i => {
    if (!i.actor) return;
    // 被排除角色的记录不参与（比如站长被过滤后，下拉里也不再出现「站长」）
    if (excludeRole && (i.role || '') === excludeRole) return;
    set.add(i.actor);
  });
  return [...set];
}

/** 日志里出现过的操作类型（给前端下拉筛选用）；传 excludeRole 可排除该角色名下的记录（与列表过滤口径一致） */
function actions(excludeRole) {
  const set = new Set();
  readAll().forEach(i => {
    if (!i.action) return;
    if (excludeRole && (i.role || '') === excludeRole) return;
    set.add(i.action);
  });
  return [...set];
}

function list(limit) {
  return readAll().slice(0, limit || 50);
}

module.exports = { add, query, list, actors, actions, maskEmail, mask, MAX, PAGE_SIZE };
