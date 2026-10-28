/**
 * ============================================================
 *  分组数据层  server/groups.js
 *
 *  层级：分组（group）→ 分类（category）→ 资源（resource）
 *    · 一个分组下可以有多个分类，一个分类只属于一个分组；
 *    · 分类通过 categories.json 里的 groupId 指向分组；
 *    · 数据存在 data/groups.json，第一次运行会自动建一个「通用分组」，
 *      老分类没有 groupId 时一律归到它（不会丢数据）。
 *
 *  ⚠️ 删除分组：组里还有分类就不给删（和「分类下还有资源不给删」一个原则），
 *     否则分类会变成孤儿，前台筛选就再也找不到它们了。
 * ============================================================
 */

const fs = require('fs');
const path = require('path');
const sync = require('./sync');

const DATA_DIR = process.env.DATA_DIR
  ? path.resolve(process.env.DATA_DIR)
  : path.join(__dirname, '..', 'data');
const FILE = path.join(DATA_DIR, 'groups.json');
const BACKUP_FILE = path.join(DATA_DIR, 'groups.bak.json');

// 默认分组：老数据 / 首次安装都落到这个组，保证「每个分类都有归属」
const DEFAULT_ID = 'general';
const DEFAULT_NAME = '通用分组';
const COLORS = ['#2563eb', '#0ea5e9', '#14b8a6', '#22c55e', '#f59e0b', '#ef4444', '#ec4899', '#8b5cf6', '#64748b'];

function badRequest(message) {
  const err = new Error(message);
  err.status = 400;
  return err;
}

function nowIso() { return new Date().toISOString(); }

/** 确保文件存在：第一次运行建「通用分组」 */
function ensureFile() {
  if (sync.isCorrupt(FILE)) return;   // 已隔离：别再建空文件掩盖损坏
  if (!fs.existsSync(DATA_DIR)) fs.mkdirSync(DATA_DIR, { recursive: true });
  if (!fs.existsSync(FILE)) {
    const seed = [{
      id: DEFAULT_ID,
      name: DEFAULT_NAME,
      color: '#64748b',
      order: 10,
      rev: 1,
      createdAt: nowIso(),
      updatedAt: nowIso()
    }];
    try { fs.writeFileSync(FILE, JSON.stringify(seed, null, 2), 'utf8'); } catch (e) { /* 读的时候再兜底 */ }
  }
}

/** 按 order 升序返回全部分组 */
function readAll() {
  ensureFile();
  let list;
  try {
    list = JSON.parse(fs.readFileSync(FILE, 'utf8'));
    if (!Array.isArray(list)) list = [];
  } catch (err) {
    // ⚠️ 不再「重置为空」：空分组会让所有分类失去归属，且下一次写入会把空表覆盖上去。
    //    隔离坏文件并抛 500，等人工修复/还原备份。
    throw sync.isolateCorrupt(FILE, err);
  }

  let changed = false;
  list.forEach((g, i) => {
    if (!g || typeof g !== 'object') return;
    if (typeof g.order !== 'number' || Number.isNaN(g.order)) { g.order = (i + 1) * 10; changed = true; }
    if (!g.color) { g.color = '#64748b'; changed = true; }
  });
  // 一个分组都没有时补上默认分组（否则所有分类都会失去归属）
  if (!list.length) {
    list = [{ id: DEFAULT_ID, name: DEFAULT_NAME, color: '#64748b', order: 10, rev: 1, createdAt: nowIso(), updatedAt: nowIso() }];
    changed = true;
  }
  if (changed) {
    try { sync.write(FILE, JSON.stringify(list, null, 2)); } catch (e) { /* ignore */ }
  }
  return list.slice().sort((a, b) => a.order - b.order);
}

function writeAll(list) {
  ensureFile();
  try {
    const old = JSON.parse(fs.readFileSync(FILE, 'utf8'));
    if (Array.isArray(old) && old.length > list.length) {
      fs.writeFileSync(BACKUP_FILE, JSON.stringify(old, null, 2), 'utf8');
      console.log('💾 删除前已自动备份 ' + old.length + ' 个分组 → data/groups.bak.json');
    }
  } catch (err) { /* 备份失败不影响写入 */ }
  sync.write(FILE, JSON.stringify(list.slice().sort((a, b) => a.order - b.order), null, 2));
}

function get(id) {
  return readAll().find(g => g.id === id) || null;
}

/** 分组是否存在（分类保存时用；不存在就回落到默认分组） */
function has(id) {
  return !!get(id);
}

function pickColor(list) {
  const used = list.map(g => g.color);
  return COLORS.find(c => !used.includes(c)) || COLORS[list.length % COLORS.length];
}

function makeId(input, list) {
  const raw = String(input || '').trim().toLowerCase();
  if (raw) {
    if (!/^[a-z0-9][a-z0-9_-]{0,29}$/.test(raw)) {
      throw badRequest('分组标识只能用「英文字母、数字、下划线、短横线」，以字母或数字开头');
    }
    if (list.some(g => g.id === raw)) throw badRequest('分组标识「' + raw + '」已经被占用了');
    return raw;
  }
  let id = 'g' + Date.now().toString(36);
  while (list.some(g => g.id === id)) id += Math.floor(Math.random() * 10);
  return id;
}

/** 新增分组 */
function create(input = {}) {
  const list = readAll();
  const name = String(input.name || '').trim();
  if (!name) throw badRequest('请填写分组名称');
  if (name.length > 12) throw badRequest('分组名称建议不超过 12 个字');
  if (list.some(g => g.name === name)) throw badRequest('分组「' + name + '」已经存在了');

  const item = {
    id: makeId(input.id, list),
    name,
    color: /^#[0-9a-fA-F]{6}$/.test(String(input.color || '')) ? input.color : pickColor(list),
    order: (input.order !== undefined && input.order !== '' && Number.isFinite(Number(input.order)))
      ? Number(input.order)
      : (list.length ? Math.max(...list.map(g => g.order)) + 10 : 10)
  };
  sync.init(item);
  list.push(item);
  writeAll(list);
  return item;
}

/** 改名 / 换色 / 改排序 */
function update(id, input = {}) {
  const list = readAll();
  const index = list.findIndex(g => g.id === id);
  if (index === -1) return null;
  sync.check(list[index], input.rev);

  if (input.name !== undefined) {
    const name = String(input.name).trim();
    if (!name) throw badRequest('分组名称不能为空');
    if (name.length > 12) throw badRequest('分组名称建议不超过 12 个字');
    if (list.some((g, i) => i !== index && g.name === name)) throw badRequest('分组「' + name + '」已经存在了');
    list[index].name = name;
  }
  if (/^#[0-9a-fA-F]{6}$/.test(String(input.color || ''))) list[index].color = input.color;
  if (input.order !== undefined && input.order !== '') {
    const n = Number(input.order);
    if (!Number.isFinite(n)) throw badRequest('排序序号要填数字');
    list[index].order = n;
  }
  sync.bump(list[index]);
  writeAll(list);
  return list[index];
}

/**
 * 删除分组
 * @param {number} categoryCount 该分组下还剩多少个分类（由调用方统计，避免和 categories.js 互相 require）
 */
function remove(id, rev, categoryCount = 0) {
  const list = readAll();
  const index = list.findIndex(g => g.id === id);
  if (index === -1) return null;
  sync.check(list[index], rev);

  if (id === DEFAULT_ID) {
    throw badRequest('「' + DEFAULT_NAME + '」是兜底分组，不能删除（可以把里面的分类挪走后改名）');
  }
  if (categoryCount > 0) {
    throw badRequest('「' + list[index].name + '」下还有 ' + categoryCount + ' 个分类，请先把分类删掉或移到别的分组');
  }
  list.splice(index, 1);
  writeAll(list);
  return true;
}

/** 上移 / 下移：交换两个分组的排序序号 */
function move(id, direction) {
  const list = readAll();
  const index = list.findIndex(g => g.id === id);
  if (index === -1) return null;
  const target = direction === 'up' ? index - 1 : index + 1;
  if (target < 0 || target >= list.length) return list;
  if (list[index].order === list[target].order) {
    list[target].order = list[index].order + (direction === 'up' ? -1 : 1);
  }
  const tmp = list[index].order;
  list[index].order = list[target].order;
  list[target].order = tmp;
  sync.bump(list[index]); sync.bump(list[target]);
  writeAll(list);
  return readAll();
}

module.exports = {
  DATA_DIR, FILE, DEFAULT_ID, DEFAULT_NAME, COLORS,
  readAll, get, has, create, update, remove, move
};
