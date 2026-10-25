/**
 * ============================================================
 *  网盘类型数据层  server/netdisks.js
 *
 *  网盘类型存在 data/netdisks.json，第一次运行会拿 config.js 里的默认列表做初始化；
 *  之后在后台「网盘管理」里增删改，改的都是这个文件（和分类是同一套思路）。
 *
 *  ⚠️ 与分类的关键区别：资源里存的是**网盘名字**（不是 id），
 *     所以「改名」必须级联把资源里的 netdisk 一起改掉，否则那些资源会变成孤儿。
 * ============================================================
 */

const fs = require('fs');
const path = require('path');
const config = require('./config');
const db = require('./db');
const sync = require('./sync');

// 数据文件位置（可用 DATA_DIR 环境变量改成临时目录，自测脚本会这么用）
const DATA_DIR = process.env.DATA_DIR
  ? path.resolve(process.env.DATA_DIR)
  : path.join(__dirname, '..', 'data');
const FILE = path.join(DATA_DIR, 'netdisks.json');
// 删除前自动留存上一版，误删可恢复
const BACKUP_FILE = path.join(DATA_DIR, 'netdisks.bak.json');

// 新建网盘时可选的颜色（后台点色块即可）
const COLORS = ['#2b6cff', '#8b5cf6', '#ff6b00', '#0086d1', '#16a3f0', '#3c9ae8', '#00a0e9', '#22c55e', '#6b7280'];

function badRequest(message) {
  const err = new Error(message);
  err.status = 400;
  return err;
}

/** 确保文件存在（第一次运行用 config.js 的默认网盘初始化） */
function ensureFile() {
  if (!fs.existsSync(DATA_DIR)) fs.mkdirSync(DATA_DIR, { recursive: true });
  if (!fs.existsSync(FILE)) fs.writeFileSync(FILE, JSON.stringify(config.netdisks, null, 2), 'utf8');
}

function readAll() {
  ensureFile();
  let list;
  try {
    list = JSON.parse(fs.readFileSync(FILE, 'utf8'));
    if (!Array.isArray(list)) list = [];
  } catch (err) {
    console.error('⚠️  网盘列表格式有误，已按默认值重置：', err.message);
    list = config.netdisks;
    fs.writeFileSync(FILE, JSON.stringify(list, null, 2), 'utf8');
  }
  // 老数据没有 order 时按原顺序补上，返回时按 order 排（和分类一致）
  let changed = false;
  list.forEach((n, i) => {
    if (typeof n.order !== 'number' || Number.isNaN(n.order)) {
      n.order = (i + 1) * 10;
      changed = true;
    }
  });
  if (changed) {
    try { fs.writeFileSync(FILE, JSON.stringify(list, null, 2), 'utf8'); } catch (err) { /* 忽略 */ }
  }
  return list.slice().sort((a, b) => a.order - b.order);
}

function writeAll(list) {
  ensureFile();
  try {
    const old = JSON.parse(fs.readFileSync(FILE, 'utf8'));
    if (Array.isArray(old) && old.length > list.length) {
      fs.writeFileSync(BACKUP_FILE, JSON.stringify(old, null, 2), 'utf8');
      console.log('💾 删除前已自动备份 ' + old.length + ' 个网盘 → data/netdisks.bak.json');
    }
  } catch (err) { /* 备份失败不影响写入 */ }
  sync.write(FILE, JSON.stringify(list.slice().sort((a, b) => a.order - b.order), null, 2));
}

/** 按名字取一个网盘 */
function get(name) {
  return readAll().find(n => n.name === name) || null;
}

function pickColor(list) {
  const used = list.map(n => n.color);
  return COLORS.find(c => !used.includes(c)) || COLORS[list.length % COLORS.length];
}

/** 新增网盘 */
function create(input = {}) {
  const list = readAll();
  const name = String(input.name || '').trim();
  if (!name) throw badRequest('请填写网盘名称');
  if (name.length > 12) throw badRequest('网盘名称建议不超过 12 个字');
  if (list.some(n => n.name === name)) throw badRequest('网盘「' + name + '」已经存在了');

  const item = {
    name,
    color: /^#[0-9a-fA-F]{6}$/.test(String(input.color || '')) ? input.color : pickColor(list),
    order: (input.order !== undefined && input.order !== '' && Number.isFinite(Number(input.order)))
      ? Number(input.order)
      : (list.length ? Math.max(...list.map(n => n.order)) + 10 : 10)
  };
  sync.init(item);
  list.push(item);
  writeAll(list);
  return item;
}

/**
 * 修改网盘（改名 / 换颜色）
 * ⚠️ 改名时必须把资源里引用的旧名字一起改掉（资源存的是名字，不是 id）
 */
function update(name, input = {}) {
  const list = readAll();
  const index = list.findIndex(n => n.name === name);
  if (index === -1) return null;
  sync.check(list[index], input.rev);         // 版本对不上 = 别人刚改过 → 409

  const oldName = list[index].name;
  let renamed = 0;
  if (input.name !== undefined) {
    const next = String(input.name).trim();
    if (!next) throw badRequest('网盘名称不能为空');
    if (list.some((n, i) => i !== index && n.name === next)) throw badRequest('网盘「' + next + '」已经存在了');
    if (next !== oldName) {
      // ⚠️ 级联改名的正确做法：资源身上存的是 links[].netdisk，
      //    以前这里查的是旧的平铺字段 r.netdisk（多网盘改版后就再没人写它了），
      //    于是"改名"实际一个资源都没更新，前台全变成孤儿引用。
      //    另外不再逐条 db.update（那样每条都重写整个 resources.json），改成一次性落盘。
      const allRes = db.readAll();
      let touched = false;
      allRes.forEach(r => {
        let hit = false;
        (Array.isArray(r.links) ? r.links : []).forEach(l => {
          if (l && l.netdisk === oldName) { l.netdisk = next; hit = true; }
        });
        if (hit) { sync.bump(r); renamed += 1; touched = true; }
      });
      if (touched) db.writeAll(allRes);
      list[index].name = next;
    }
  }
  if (/^#[0-9a-fA-F]{6}$/.test(String(input.color || ''))) list[index].color = input.color;
  if (input.order !== undefined && input.order !== '') {
    const n = Number(input.order);
    if (!Number.isFinite(n)) throw badRequest('排序序号要填数字');
    list[index].order = n;
  }

  sync.bump(list[index]);
  writeAll(list);
  return { item: list[index], renamed };
}

/** 删除网盘：还有资源在用就不给删，避免出现"孤儿资源" */
function remove(name, rev) {
  const list = readAll();
  const index = list.findIndex(n => n.name === name);
  if (index === -1) return null;
  sync.check(list[index], rev);

  // ⚠️ 占用统计必须按 links[].netdisk 来（与 withCounts 的口径一致），
  //    以前查的是废弃的 r.netdisk，恒为 0，导致"还在用的网盘也能被删掉"。
  const used = db.readAll().filter(r => (r.links || []).some(l => l && l.netdisk === name)).length;
  if (used > 0) {
    throw badRequest('「' + name + '」下面还有 ' + used + ' 个资源，请先把这些资源改成别的网盘');
  }
  list.splice(index, 1);
  writeAll(list);
  return true;
}

/**
 * 带数量的网盘列表（后台用）
 * ⚠️ 口径：统计的是**链接条数**，不是资源条数 ——
 *    资源身上没有 netdisk 字段，网盘信息在 links[].netdisk 里，
 *    而且一个资源可以同时挂多个网盘。（与看板 stats() 的 byNetdisk 口径保持一致）
 */
/**
 * 上移 / 下移：把相邻两项的 order 对调
 * （和「管理分类」同一套做法：order 数字越小越靠前）
 */
function move(name, direction) {
  const list = readAll();                        // 已按 order 排好
  const index = list.findIndex(n => n.name === name);
  if (index === -1) return null;

  const target = direction === 'up' ? index - 1 : index + 1;
  if (target < 0 || target >= list.length) return list;   // 已经在最前 / 最后，不动

  // 万一两个 order 填成一样，先拉开，保证对调一定有效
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

/** 带数量的网盘列表（后台用） */
function withCounts() {
  const counts = {};
  db.readAll().forEach(r => {
    (r.links || []).forEach(link => {
      if (link && link.netdisk) counts[link.netdisk] = (counts[link.netdisk] || 0) + 1;
    });
  });
  return readAll().map(n => ({ ...n, count: counts[n.name] || 0 }));
}

module.exports = { readAll, withCounts, get, create, update, remove, move, COLORS, FILE };
