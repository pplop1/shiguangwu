/**
 * ============================================================
 *  分类数据层  server/categories.js
 *  分类存在 data/categories.json，第一次运行会拿 config.js 里的默认分类做初始化
 *  之后在后台「分组管理 → 进入某个分组」里增删改排序，改的都是这个文件
 *
 *  ⚠️ 层级：分组 → 分类 → 资源。每个分类用 groupId 指向自己的分组；
 *     老数据没有 groupId 时自动归到 groups.DEFAULT_ID（通用分组），不会丢分类。
 * ============================================================
 */

const fs = require('fs');
const path = require('path');
const config = require('./config');
const db = require('./db');
const groups = require('./groups');
const sync = require('./sync');

// 数据文件位置（可用 DATA_DIR 环境变量改成临时目录，自测脚本会这么用）
const DATA_DIR = process.env.DATA_DIR
  ? path.resolve(process.env.DATA_DIR)
  : path.join(__dirname, '..', 'data');
const FILE = path.join(DATA_DIR, 'categories.json');
// 删除前自动留存上一版，误删可恢复
const BACKUP_FILE = path.join(DATA_DIR, 'categories.bak.json');

// 新建分类时可选的颜色（后台点色块即可）
const COLORS = ['#2563eb', '#0ea5e9', '#14b8a6', '#22c55e', '#f59e0b', '#ef4444', '#ec4899', '#8b5cf6', '#64748b'];

/** 构造一个"用户填错了"类型的错误 */
function badRequest(message) {
  const err = new Error(message);
  err.status = 400;
  return err;
}

/** 确保分类文件存在（第一次运行用 config.js 的默认分类初始化） */
function ensureFile() {
  if (!fs.existsSync(DATA_DIR)) fs.mkdirSync(DATA_DIR, { recursive: true });
  if (!fs.existsSync(FILE)) fs.writeFileSync(FILE, JSON.stringify(config.categories, null, 2), 'utf8');
}

function readAll() {
  ensureFile();
  let list;
  try {
    list = JSON.parse(fs.readFileSync(FILE, 'utf8'));
    if (!Array.isArray(list)) list = [];
  } catch (err) {
    console.error('⚠️  分类文件格式有误，已按默认分类重置：', err.message);
    list = config.categories;
    fs.writeFileSync(FILE, JSON.stringify(list, null, 2), 'utf8');
  }

  // ⚠️ 每个分类都有一个「排序序号」order：
  //    老数据没有这个字段时，按原来的数组顺序自动补上（10、20、30…）；
  //    返回时**按 order 从小到大排** —— 前台的分类胶囊、分类页、后台都跟着这个顺序走。
  // ⚠️ 同时补齐 groupId：老分类没有归属时落到「通用分组」，
  //    分组被删掉后残留的 groupId 也在这里被纠正，保证不会出现“无主分类”。
  let changed = false;
  const groupIds = new Set(groups.readAll().map(g => g.id));
  list.forEach((c, i) => {
    if (typeof c.order !== 'number' || Number.isNaN(c.order)) {
      c.order = (i + 1) * 10;
      changed = true;
    }
    if (!c.groupId || !groupIds.has(c.groupId)) {
      c.groupId = groups.DEFAULT_ID;
      changed = true;
    }
  });
  if (changed) {
    try { fs.writeFileSync(FILE, JSON.stringify(list, null, 2), 'utf8'); } catch (err) { /* 写不进去也不影响这次返回 */ }
  }
  return list.slice().sort((a, b) => a.order - b.order);
}

function writeAll(list) {
  ensureFile();
  // 分类变少（被删）时，先把上一版备份下来
  try {
    const old = JSON.parse(fs.readFileSync(FILE, 'utf8'));
    if (Array.isArray(old) && old.length > list.length) {
      fs.writeFileSync(BACKUP_FILE, JSON.stringify(old, null, 2), 'utf8');
      console.log('💾 删除前已自动备份 ' + old.length + ' 个分类 → data/categories.bak.json');
    }
  } catch (err) {
    // 备份失败不影响正常写入
  }
  // 走 sync.write（先写临时文件再改名），避免写到一半被打断留下坏文件
  sync.write(FILE, JSON.stringify(list.slice().sort((a, b) => a.order - b.order), null, 2));
}

/** 取单个分类 */
function get(id) {
  return readAll().find(c => c.id === id) || null;
}

/** 自动挑一个还没用过的颜色 */
function pickColor(list) {
  const used = list.map(c => c.color);
  const free = COLORS.find(c => !used.includes(c));
  return free || COLORS[list.length % COLORS.length];
}

/**
 * 校验「这个分类属于哪个分组」
 * - 不传：新增时落到默认分组（老调用方不用改）
 * - 传了但不存在：直接报错，别让分类挂到一个已经不存在的分组上
 */
function resolveGroup(id) {
  const raw = String(id == null ? '' : id).trim();
  if (!raw) return groups.DEFAULT_ID;
  if (!groups.has(raw)) throw badRequest('这个分组不存在（可能刚被删掉），请刷新后重试');
  return raw;
}

/** 生成 / 校验分类标识（id） */function makeId(input, list) {
  const raw = String(input || '').trim().toLowerCase();
  if (raw) {
    if (!/^[a-z0-9][a-z0-9_-]{0,29}$/.test(raw)) {
      throw badRequest('分类标识只能用「英文字母、数字、下划线、短横线」，以字母或数字开头');
    }
    if (list.some(c => c.id === raw)) throw badRequest('分类标识「' + raw + '」已经被占用了');
    return raw;
  }
  // 留空就自动生成一个，小白不用管
  let id = 'c' + Date.now().toString(36);
  while (list.some(c => c.id === id)) id += Math.floor(Math.random() * 10);
  return id;
}

/** 新增分类 */
function create(input = {}) {
  const list = readAll();
  const name = String(input.name || '').trim();
  if (!name) throw badRequest('请填写分类名称');
  if (name.length > 12) throw badRequest('分类名称建议不超过 12 个字');
  if (list.some(c => c.name === name)) throw badRequest('分类「' + name + '」已经存在了');

  const item = {
    id: makeId(input.id, list),
    name,
    groupId: resolveGroup(input.groupId),
    color: /^#[0-9a-fA-F]{6}$/.test(String(input.color || '')) ? input.color : pickColor(list),
    // 排序序号：不填就自动排在最后（上一个的序号 + 10）
    order: (input.order !== undefined && input.order !== '' && Number.isFinite(Number(input.order)))
      ? Number(input.order)
      : (list.length ? Math.max(...list.map(c => c.order)) + 10 : 10)
  };
  sync.init(item);                     // 新分类：版本号从 1 开始
  list.push(item);
  writeAll(list);
  return item;
}

/** 修改分类（改名 / 换颜色 / 改排序序号） */
function update(id, input = {}) {
  const list = readAll();
  const index = list.findIndex(c => c.id === id);
  if (index === -1) return null;
  sync.check(list[index], input.rev);  // 版本对不上 = 别人刚改过 → 报冲突（409）

  if (input.name !== undefined) {
    const name = String(input.name).trim();
    if (!name) throw badRequest('分类名称不能为空');
    if (list.some((c, i) => i !== index && c.name === name)) throw badRequest('分类「' + name + '」已经存在了');
    list[index].name = name;
  }
  if (/^#[0-9a-fA-F]{6}$/.test(String(input.color || ''))) list[index].color = input.color;
  // 换分组：分组必须真实存在
  if (input.groupId !== undefined) list[index].groupId = resolveGroup(input.groupId);
  // 排序序号：数字越小越靠前
  if (input.order !== undefined && input.order !== '') {
    const n = Number(input.order);
    if (!Number.isFinite(n)) throw badRequest('排序序号要填数字');
    list[index].order = n;
  }

  sync.bump(list[index]);              // 版本号 +1
  writeAll(list);
  return list[index];
}

/** 删除分类：下面还有资源就不给删，避免出现"孤儿资源" */
function remove(id, rev) {
  const list = readAll();
  const index = list.findIndex(c => c.id === id);
  if (index === -1) return null;
  sync.check(list[index], rev);        // 删除也校验版本（防止删掉别人刚改过的分类）

  const used = db.readAll().filter(r => r.category === id).length;
  if (used > 0) {
    throw badRequest('「' + list[index].name + '」下面还有 ' + used + ' 个资源，请先把这些资源改到别的分类');
  }
  list.splice(index, 1);
  writeAll(list);
  return true;
}

/**
 * 上移 / 下移分类：就是把两个分类的排序序号对调
 * ⚠️ 只在「同一个分组内部」对调 —— 否则会把别的分组的分类卷进来，
 *    表现为「在 A 组点下移，B 组的分类顺序也变了」。
 */
function move(id, direction) {
  const list = readAll();                        // 已经按 order 排好
  const current = list.find(c => c.id === id);
  if (!current) return null;

  const siblings = list.filter(c => c.groupId === current.groupId);
  const index = siblings.findIndex(c => c.id === id);
  const target = direction === 'up' ? index - 1 : index + 1;
  if (target < 0 || target >= siblings.length) return list;   // 已经是组内第一个 / 最后一个

  const other = siblings[target];
  // 万一两个序号填成一样的，先拉开，保证对调一定有效
  if (current.order === other.order) {
    current.order = other.order + (direction === 'up' ? -1 : 1);
  }
  const tmp = current.order;
  current.order = other.order;
  other.order = tmp;
  sync.bump(current); sync.bump(other);         // 两个都算被改过
  writeAll(list);
  return readAll();
}

/** 带资源数量的分类列表（后台侧边栏和前台分类胶囊都用它） */
function withCounts() {
  const counts = {};
  db.readAll().forEach(r => {
    counts[r.category] = (counts[r.category] || 0) + 1;
  });
  return readAll().map(c => ({ ...c, count: counts[c.id] || 0 }));
}

/** 每个分组下有多少个分类：{ groupId: n }（分组列表要显示） */
function countsByGroup() {
  const out = {};
  readAll().forEach(c => { out[c.groupId] = (out[c.groupId] || 0) + 1; });
  return out;
}

module.exports = { readAll, withCounts, countsByGroup, get, create, update, remove, move, COLORS };
