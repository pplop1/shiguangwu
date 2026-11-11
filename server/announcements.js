/**
 * ============================================================
 *  公告数据层  server/announcements.js
 *  公告存在 data/announcements.json，后台「公告」页增删改，前台弹窗展示
 * ============================================================
 */

const fs = require('fs');
const path = require('path');
const sync = require('./sync');

// 数据文件位置（可用 DATA_DIR 环境变量改成临时目录，自测脚本会这么用）
const DATA_DIR = process.env.DATA_DIR
  ? path.resolve(process.env.DATA_DIR)
  : path.join(__dirname, '..', 'data');
const FILE = path.join(DATA_DIR, 'announcements.json');
// 删除前自动留存上一版，误删可恢复
const BACKUP_FILE = path.join(DATA_DIR, 'announcements.bak.json');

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

function readAll() {
  ensureFile();
  try {
    const list = JSON.parse(fs.readFileSync(FILE, 'utf8'));
    return Array.isArray(list) ? list : [];
  } catch (err) {
    // ⚠️ 不再「重置为空」：隔离坏文件并抛 500，避免下一次写入把空表覆盖上去。
    throw sync.isolateCorrupt(FILE, err);
  }
}

function writeAll(list) {
  ensureFile();
  try {
    const old = JSON.parse(fs.readFileSync(FILE, 'utf8'));
    if (Array.isArray(old) && old.length > list.length) {
      fs.writeFileSync(BACKUP_FILE, JSON.stringify(old, null, 2), 'utf8');
      console.log('💾 删除前已自动备份 ' + old.length + ' 条公告 → data/announcements.bak.json');
    }
  } catch (err) {
    // 备份失败不影响正常写入
  }
  // 走 sync.write（先写临时文件再整体改名），避免写到一半被打断留下坏 JSON
  sync.write(FILE, JSON.stringify(list, null, 2));
}

/** 生成一个不重复的 id */
function nextId(list) {
  let id = 'n' + Date.now();
  while (list.some(item => item.id === id)) id += Math.floor(Math.random() * 10);
  return id;
}

/**
 * 排序：置顶的在前，其余按时间从新到旧（后台和前台都用这个顺序）
 */
function sortList(list) {
  return list.slice().sort((a, b) => {
    if (Boolean(b.pinned) !== Boolean(a.pinned)) return b.pinned ? 1 : -1;
    return new Date(b.updatedAt || b.createdAt || 0) - new Date(a.updatedAt || a.createdAt || 0);
  });
}

/** 取全部公告（后台用，含未启用的） */
function all() {
  return sortList(readAll());
}

/**
 * 定时发布时间：空字符串 = 立即生效；否则必须是合法时间（统一存 ISO）
 * @returns {string} ISO 字符串或 ''
 */
function normalizePublishAt(value) {
  if (value === undefined) return '';
  const raw = String(value || '').trim();
  if (!raw) return '';
  const t = new Date(raw).getTime();
  if (!Number.isFinite(t)) throw badRequest('发布时间格式不对');
  return new Date(t).toISOString();
}

/**
 * 循环弹出间隔：0 = 只弹一次（默认）；1~365 = 每隔 N 天再弹一次
 */
function normalizeRepeatDays(value) {
  if (value === undefined || value === null || value === '') return 0;
  const n = Math.floor(Number(value));
  if (!Number.isFinite(n) || n < 0 || n > 365) {
    throw badRequest('弹出间隔请填 0～365 天（0 = 只弹一次）');
  }
  return n;
}

/** 是否已到发布时间（没设时间 = 一直可发布） */
function isPublished(item, now = Date.now()) {
  if (!item) return false;
  if (!item.publishAt) return true;
  const at = new Date(item.publishAt).getTime();
  return !Number.isFinite(at) || at <= now;   // 时间解析不出来就别卡住公告
}

/** 取给前台看的公告：只保留「启用」且「已到发布时间」的 */
function published() {
  const now = Date.now();
  return all().filter(item => item.active && isPublished(item, now));
}

function get(id) {
  return readAll().find(item => item.id === id) || null;
}

/** 新增公告 */
function create(input = {}) {
  const list = readAll();
  // 标题可选（留空就存空字符串，前台用「站点公告」兜底）；内容必填
  const title = String(input.title || '').trim();
  const content = String(input.content || '').trim();
  if (title.length > 40) throw badRequest('公告标题建议不超过 40 个字');
  if (!content) throw badRequest('公告内容不能为空');
  if (content.length > 20000) throw badRequest('公告内容太长了（最多 2 万字）');

  const now = new Date().toISOString();
  const item = {
    id: nextId(list),
    title,
    content,
    active: input.active === undefined ? true : Boolean(input.active),
    pinned: Boolean(input.pinned),
    // 定时发布：到点之前前台完全看不到（后台列表照常显示）
    publishAt: normalizePublishAt(input.publishAt),
    // 循环弹出：0 = 只弹一次；N = 每隔 N 天再弹一次
    repeatDays: normalizeRepeatDays(input.repeatDays),
    createdAt: now,
    updatedAt: now
  };
  list.unshift(item);
  writeAll(list);
  return item;
}

/** 修改公告 */
function update(id, input = {}) {
  const list = readAll();
  const index = list.findIndex(item => item.id === id);
  if (index === -1) return null;

  if (input.title !== undefined) {
    // 标题允许清空
    const title = String(input.title).trim();
    if (title.length > 40) throw badRequest('公告标题建议不超过 40 个字');
    list[index].title = title;
  }
  if (input.content !== undefined) {
    const content = String(input.content).trim();
    if (!content) throw badRequest('公告内容不能为空');
    if (content.length > 20000) throw badRequest('公告内容太长了（最多 2 万字）');
    list[index].content = content;
  }
  if (input.active !== undefined) list[index].active = Boolean(input.active);
  if (input.pinned !== undefined) list[index].pinned = Boolean(input.pinned);
  if (input.publishAt !== undefined) list[index].publishAt = normalizePublishAt(input.publishAt);
  if (input.repeatDays !== undefined) list[index].repeatDays = normalizeRepeatDays(input.repeatDays);

  list[index].updatedAt = new Date().toISOString();
  writeAll(list);
  return list[index];
}

/** 删除公告 */
function remove(id) {
  const list = readAll();
  const index = list.findIndex(item => item.id === id);
  if (index === -1) return null;
  const [target] = list.splice(index, 1);
  writeAll(list);
  return target;
}

module.exports = {
  readAll, all, published, get, create, update, remove,
  isPublished, normalizePublishAt, normalizeRepeatDays
};
