/**
 * ============================================================
 *  数据层  server/db.js
 *  用最朴素的方式操作数据库：直接读写 data/resources.json
 *  好处：不用装 MySQL/MongoDB，用记事本就能打开数据文件看内容
 * ============================================================
 */

const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const config = require('./config');
const sync = require('./sync');

// 数据文件位置：项目根目录 / data / resources.json
// （自测脚本会通过 DATA_DIR 环境变量指向一份临时副本，避免动到正式数据）
const DATA_DIR = process.env.DATA_DIR
  ? path.resolve(process.env.DATA_DIR)
  : path.join(__dirname, '..', 'data');
const DATA_FILE = path.join(DATA_DIR, 'resources.json');
// 删除前自动留存上一版，误删可恢复
const BACKUP_FILE = path.join(DATA_DIR, 'resources.bak.json');
// 「内容指纹」：只跟真正的内容走（浏览量 / 点赞数不算）。
// 管理端每 10 秒比对它来决定要不要刷新页面 —— 以前直接看 resources.json 的 mtime，
// 结果任何一个访客打开资源（views+1）都会把后台正在看的页面刷掉。
const STAMP_FILE = path.join(DATA_DIR, '.resources.stamp');

/** 构造一个"用户填错了"类型的错误（服务端只提示、不当成崩溃报警） */
function badRequest(message) {
  const err = new Error(message);
  err.status = 400;
  return err;
}

/** 确保数据文件存在（第一次运行会自动创建） */
function ensureFile() {
  if (sync.isCorrupt(DATA_FILE)) return;   // 已隔离：别再建空文件掩盖损坏
  if (!fs.existsSync(DATA_DIR)) fs.mkdirSync(DATA_DIR, { recursive: true });
  if (!fs.existsSync(DATA_FILE)) fs.writeFileSync(DATA_FILE, '[]', 'utf8');
  migrateLegacy();
}

/**
 * 老数据自动升级：
 * 以前一条资源只有一个网盘（netdisk / link / code / size 四个平铺字段），
 * 现在支持一条资源挂多个网盘，统一放进 links 数组。
 * 第一次读取时会自动转换并写回文件，不用手动改。
 */
function migrateLegacy() {
  let list;
  try {
    list = JSON.parse(fs.readFileSync(DATA_FILE, 'utf8'));
  } catch (e) {
    return;
  }
  if (!Array.isArray(list)) return;

  let changed = 0;
  list.forEach(item => {
    if (Array.isArray(item.links) && item.links.length) {
      // 已经升级过，顺手把多余的老字段去掉
      if (item.netdisk !== undefined || item.link !== undefined ||
          item.code !== undefined || item.size !== undefined) {
        delete item.netdisk; delete item.link; delete item.code; delete item.size;
        changed++;
      }
      return;
    }
    if (item.link || item.netdisk) {
      item.links = [{
        netdisk: item.netdisk || '其他网盘',
        link: item.link || '',
        code: item.code || '',
        size: item.size || ''
      }];
      delete item.netdisk; delete item.link; delete item.code; delete item.size;
      changed++;
    }
  });

  if (changed) {
    // ⚠️ 迁移回写走原子写，避免写到一半留下坏文件（坏文件的后果见 readAll）
    sync.write(DATA_FILE, JSON.stringify(list, null, 2));
    console.log('ℹ️  已自动把 ' + changed + ' 条资源升级为「多网盘」格式');
  }
}

/**
 * 读出全部资源（数组）
 *
 * 加了一层 1.5 秒的只读缓存：列表页、详情、统计、管理端同步每 10 秒都会来读一次，
 * 以前每次都是 readFileSync + JSON.parse 一遍（40 条时无感，上千条就是纯浪费）。
 * ⚠️ 有「还没落盘的计数」时不能回读磁盘，否则刚加的浏览量会被旧数据覆盖掉。
 */
const CACHE_MS = 1500;
let cache = null;
let cacheAt = 0;
let dirty = false;          // 内存里有尚未写盘的计数（浏览量 / 点赞）

function readAll() {
  if (cache && (dirty || Date.now() - cacheAt < CACHE_MS)) return cache;
  ensureFile();
  try {
    const list = JSON.parse(fs.readFileSync(DATA_FILE, 'utf8'));
    cache = Array.isArray(list) ? list : [];
  } catch (err) {
    // ⚠️ 绝不把「读不出来」当成「没有资源」：那样下一次写入会把空表覆盖上去。
    //    隔离坏文件并抛 500，运维/站长能从提示里看到是哪个文件坏了。
    cache = null;
    throw sync.isolateCorrupt(DATA_FILE, err);
  }
  cacheAt = Date.now();
  return cache;
}

/** 内容指纹：浏览量 / 点赞数属于「会频繁变的计数器」，不参与 */
function contentStamp(list) {
  const normalized = (Array.isArray(list) ? list : []).map(item => {
    const copy = { ...item };
    copy.views = 0;
    copy.likes = 0;
    // ⚠️ 这三个字段是「按当前用户现算」的展示字段，不是资源本身的内容。
    //    历史版本误把它们写进过 resources.json，这里一并剔除，
    //    否则任何人点赞都会让指纹变化 → 管理端每 10 秒误判「数据被改」而自动刷新。
    delete copy.liked;
    delete copy.favorited;
    delete copy.favs;
    return copy;
  });
  return crypto.createHash('sha1').update(JSON.stringify(normalized)).digest('hex');
}

/** 只有内容真的变了才更新指纹文件（计数器变化不动它，避免管理端被刷） */
function refreshStamp(list) {
  try {
    const next = contentStamp(list);
    let old = '';
    try { old = fs.readFileSync(STAMP_FILE, 'utf8').trim(); } catch (e) { old = ''; }
    if (old !== next) sync.write(STAMP_FILE, next);
  } catch (err) {
    // 指纹写不进去不影响主流程（管理端最多回退到按文件时间判断）
  }
}

/** 把整个数组写回文件（格式化缩进，方便人工查看/编辑） */
function writeAll(list) {
  ensureFile();
  backupIfShrinking(list);
  // 走 sync.write：先写临时文件再整体改名，不会出现"半个 JSON"
  sync.write(DATA_FILE, JSON.stringify(list, null, 2));
  // 刚写下去的就是这份，直接拿来当缓存（待落盘的计数也随之清空）
  cache = list;
  cacheAt = Date.now();
  dirty = false;
  refreshStamp(list);
}

/**
 * 安全网：只要有资源被删（条数变少），就把删除前的整份数据留一份备份。
 * 万一误删了东西，把 data/resources.bak.json 改名成 resources.json 就能恢复。
 */
function backupIfShrinking(next) {
  try {
    const old = JSON.parse(fs.readFileSync(DATA_FILE, 'utf8'));
    if (Array.isArray(old) && old.length > next.length) {
      fs.writeFileSync(BACKUP_FILE, JSON.stringify(old, null, 2), 'utf8');
      console.log('💾 删除前已自动备份 ' + old.length + ' 条资源 → data/' + path.basename(BACKUP_FILE));
    }
  } catch (err) {
    // 备份失败不影响正常写入
  }
}

/** 生成一个不重复的 id，如 r1726812345678 */
function nextId(list, prefix = 'r') {
  let id = prefix + Date.now();
  while (list.some(item => item.id === id)) id = id + Math.floor(Math.random() * 10);
  return id;
}

/**
 * 规范化「网盘链接」数组
 * 支持两种传法：
 *   1) 新格式：{ links: [{ netdisk, link, code, size }, ...] }
 *   2) 老格式：{ netdisk, link, code, size }（只有一个网盘）
 * 没有链接的行会被丢掉；一条都不剩就报错。
 */
function normalizeLinks(input, old = {}) {
  let raw = input.links;

  if (!Array.isArray(raw) || !raw.length) {
    const netdisk = input.netdisk !== undefined ? input.netdisk : old.netdisk;
    const link = input.link !== undefined ? input.link : old.link;
    if (netdisk || link) {
      raw = [{
        netdisk: netdisk || '其他网盘',
        link: link || '',
        code: input.code !== undefined ? input.code : old.code,
        size: input.size !== undefined ? input.size : old.size
      }];
    } else {
      raw = old.links || [];
    }
  }

  const list = raw.map((item, i) => {
    const link = String((item && item.link) || '').trim();
    if (!link) return null;
    if (link.length > 2000) throw badRequest('第 ' + (i + 1) + ' 条网盘链接太长了');
    // ⚠️ 只允许 http(s)：javascript: / data: 这类链接被管理员或导入数据带进来，
    //    访客一点就会在站点源下执行脚本（存储型 XSS）。
    if (!/^https?:\/\//i.test(link)) {
      throw badRequest('第 ' + (i + 1) + ' 条链接必须以 http:// 或 https:// 开头');
    }
    return {
      netdisk: String((item && item.netdisk) || '其他网盘').trim().slice(0, 20),
      link,
      code: String((item && item.code) || '').trim().slice(0, 20),
      size: String((item && item.size) || '').trim().slice(0, 20)
    };
  }).filter(Boolean);

  if (!list.length) throw badRequest('至少要填写一条网盘链接');
  if (list.length > 12) throw badRequest('一条资源最多挂 12 个网盘链接');
  return list;
}

/**
 * 封面地址白名单：只接受本站资源目录或 http(s) 外链。
 * 前端渲染时都会转义，但服务端不能只靠前端兜 —— 一旦别处把它塞进 CSS url()
 * 或未转义的属性里，就成了注入点。
 */
function normalizeCover(v) {
  const s = String(v || '').trim().slice(0, 500);
  if (!s) return '';
  if (/^\/(assets|uploads)\//i.test(s) || /^https?:\/\//i.test(s)) return s;
  return '';
}

/** 把用户提交的数据"洗干净"，只保留我们需要的字段，避免脏字段写进文件 */
function normalize(input, old = {}) {
  const now = new Date().toISOString();
  const toArray = v => {
    if (Array.isArray(v)) return v.map(s => String(s).trim()).filter(Boolean);
    return String(v || '').split(/[,，\s]+/).map(s => s.trim()).filter(Boolean);
  };
  return {
    id: old.id || input.id,
    title: String(input.title || '').trim().slice(0, 120),
    description: String(input.description || '').trim().slice(0, 5000),
    category: String(input.category || '').trim().slice(0, 40),
    tags: toArray(input.tags).slice(0, 12).map(t => t.slice(0, 24)),
    cover: normalizeCover(input.cover),
    // 一条资源可以有多个网盘链接
    links: normalizeLinks(input, old),
    version: String(input.version || '').trim().slice(0, 40),
    views: Number(old.views || input.views || 0),
    likes: Number(old.likes || input.likes || 0),
    featured: Boolean(input.featured),
    createdAt: old.createdAt || now,
    updatedAt: now,
    // ⚠️ 版本号：每次修改 +1。两端同时编辑同一条时靠它发现冲突（详见 server/sync.js）
    rev: Number(old.rev || 0) + 1
  };
}

/**
 * 查询资源列表（搜索 + 筛选 + 排序 + 分页）
 * @param {Object} q  { keyword, category, netdisk, sort, page, pageSize, featured }
 * @returns {{ list: Array, total: number, page: number, pageSize: number, totalPages: number }}
 */
function query(q = {}) {
  // ⚠️ 必须 slice 一份再排序：readAll() 现在返回的是缓存数组本身，
  //    就地 sort 会把缓存（以及下一次写盘）的顺序也改掉。
  let list = readAll().slice();

  // 1) 关键词搜索：标题 / 简介 / 标签 / 网盘名 都能搜到
  const keyword = String(q.keyword || '').trim().toLowerCase().slice(0, 100);
  if (keyword) {
    list = list.filter(item => {
      const haystack = [
        item.title,
        item.description,
        (item.tags || []).join(' '),
        (item.links || []).map(l => l.netdisk).join(' '),
        item.version
      ].join(' ').toLowerCase();
      return haystack.includes(keyword);
    });
  }

  // 2) 分类筛选
  if (q.category && q.category !== 'all') {
    list = list.filter(item => item.category === q.category);
  }

  // 3) 网盘筛选：一条资源挂了多个网盘时，任一网盘命中就算命中
  if (q.netdisk && q.netdisk !== 'all') {
    list = list.filter(item => (item.links || []).some(l => l.netdisk === q.netdisk));
  }

  // 3.5) 分组筛选：调用方先按「分组 → 分类」算好分类 id 列表再传进来
  //      （数据层不直接依赖 categories.js，避免循环 require）
  if (Array.isArray(q.categoryIds)) {
    const ids = new Set(q.categoryIds);
    list = list.filter(item => ids.has(item.category));
  }

  // 4) 只看精选
  if (String(q.featured) === 'true') {
    list = list.filter(item => item.featured);
  }

  // 5) 排序
  const sort = q.sort || 'new';
  const sorters = {
    new:    (a, b) => new Date(b.createdAt) - new Date(a.createdAt),  // 最新
    hot:    (a, b) => (b.views || 0) - (a.views || 0),                // 最热
    likes:  (a, b) => (b.likes || 0) - (a.likes || 0),                // 最多点赞
    title:  (a, b) => String(a.title).localeCompare(String(b.title), 'zh') // 按名称
  };
  // ⚠️ 必须用 hasOwnProperty 判定：直接 sorters[sort] 会让 ?sort=__proto__ 取到
  //    Object.prototype（不是函数，sort 抛 TypeError → 500），?sort=constructor 取到 Object。
  const sorter = Object.prototype.hasOwnProperty.call(sorters, sort) ? sorters[sort] : sorters.new;
  list.sort(sorter);

  // 6) 分页（pageSize 封顶 100：避免有人一次拉走整库）
  const total = list.length;
  const pageSize = Math.min(100, Math.max(1, Number(q.pageSize) || config.pageSize));
  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  const page = Math.min(Math.max(1, Number(q.page) || 1), totalPages);
  const start = (page - 1) * pageSize;

  return {
    list: list.slice(start, start + pageSize),
    total,
    page,
    pageSize,
    totalPages
  };
}

/** 按 id 取单个资源 */
function getById(id) {
  return readAll().find(item => item.id === id) || null;
}

/** 新增一条资源 */
function create(input) {
  const list = readAll();
  const item = normalize({ ...input, id: nextId(list) });
  if (!item.title) throw badRequest('资源标题不能为空');
  if (!item.category) throw badRequest('请选择资源分类');
  sync.init(item);                     // 新记录：版本号从 1 开始
  list.unshift(item);
  writeAll(list);
  try { require('./metrics').hit('resources'); } catch (e) { /* 指标失败不影响主流程 */ }
  return item;
}

/** 批量新增：一次写盘，返回 { created, skipped }（跳过的带原因） */
function createMany(inputs = []) {
  const list = readAll();
  const created = [];
  const skipped = [];
  (Array.isArray(inputs) ? inputs : []).forEach((input, index) => {
    try {
      const item = normalize({ ...input, id: nextId(list.concat(created)) });
      if (!item.title) throw badRequest('资源标题不能为空');
      if (!item.category) throw badRequest('请选择资源分类');
      sync.init(item);
      created.push(item);
    } catch (err) {
      skipped.push({ index, reason: err.message });
    }
  });
  if (created.length) {
    list.unshift(...created);
    writeAll(list);
  }
  return { created, skipped };
}

/** 修改一条资源（带了 rev 就会先校验版本，冲突抛 409） */
function update(id, input) {
  const list = readAll();
  const index = list.findIndex(item => item.id === id);
  if (index === -1) return null;
  sync.check(list[index], input.rev);  // 你改的时候别人也改过 → 直接报冲突
  list[index] = normalize({ ...list[index], ...input }, list[index]);
  writeAll(list);
  return list[index];
}

/** 删除一条资源 */
function remove(id) {
  const list = readAll();
  const index = list.findIndex(item => item.id === id);
  if (index === -1) return false;
  list.splice(index, 1);
  writeAll(list);
  return true;
}

/** 批量删除：一次删掉多条，返回实际删掉的数量 */
function removeMany(ids = []) {
  const targets = (Array.isArray(ids) ? ids : []).map(id => String(id).trim()).filter(Boolean);
  if (!targets.length) throw badRequest('没有选择要删除的资源');

  const list = readAll();
  const keep = list.filter(item => !targets.includes(item.id));
  const removed = list.length - keep.length;
  if (!removed) throw badRequest('选中的资源都不存在了，刷新一下再看看');

  writeAll(keep);
  return { removed, left: keep.length };
}

/**
 * 给某个字段加一个增量（浏览量 +1 / 点赞 ±1）
 *
 * ⚠️ 这里以前是「改完立刻 writeAll」：每有人打开一条资源，就要把整个 resources.json
 *    读两遍、重新算一遍 sha1、整份写回磁盘一次。资源一多，光计数就把磁盘和事件循环打满。
 *    现在改成「先改内存（读接口立刻能看到新值）+ 10 秒最多落盘一次」。
 * @param {number} delta 默认 +1；取消点赞时传 -1，结果不会小于 0
 */
const FLUSH_MS = 10 * 1000;
let flushTimer = null;

/** 排一次延迟落盘（多次计数只会排一个定时器） */
function scheduleFlush() {
  if (flushTimer) return;
  flushTimer = setTimeout(() => { flushTimer = null; flushCounters(); }, FLUSH_MS);
  if (flushTimer.unref) flushTimer.unref();   // 定时器不该拖着进程不让退出
}

/** 立刻把内存里的计数写盘（退出前、导出备份前调用，保证不丢） */
function flushCounters() {
  if (!dirty) return;
  try {
    writeAll(readAll());
  } catch (err) {
    console.error('⚠️  计数写盘失败，稍后重试：', err.message);
    scheduleFlush();
  }
}

/**
 * 让内存缓存彻底失效（备份恢复后必须调用）。
 *
 * 为什么必须：readAll() 在 dirty 时永远返回内存缓存，而计数是 10 秒才落盘一次。
 * 恢复备份时文件被整体替换，如果不清缓存、不取消待落盘的定时器，
 * 10 秒后那次 flush 会把「恢复前的整份旧数据」重新写回磁盘 ——
 * 表现为「恢复成功了，一分钟后数据自己变回去了」，极难排查。
 */
function invalidateCache() {
  cache = null;
  cacheAt = 0;
  dirty = false;
  if (flushTimer) {
    clearTimeout(flushTimer);
    flushTimer = null;
  }
}

function increase(id, field, delta = 1) {
  const list = readAll();
  const item = list.find(item => item.id === id);
  if (!item) return null;
  const next = Number(item[field] || 0) + Number(delta || 0);
  item[field] = Math.max(0, next);
  dirty = true;
  scheduleFlush();
  return item;
}

/** 站点统计：总数、总浏览、总点赞、各分类数量、各网盘数量 */
function stats() {
  const list = readAll();
  const byCategory = {};
  const byNetdisk = {};
  let views = 0;
  let likes = 0;
  list.forEach(item => {
    byCategory[item.category] = (byCategory[item.category] || 0) + 1;
    (item.links || []).forEach(link => {
      byNetdisk[link.netdisk] = (byNetdisk[link.netdisk] || 0) + 1;
    });
    views += Number(item.views || 0);
    likes += Number(item.likes || 0);
  });
  return { total: list.length, views, likes, byCategory, byNetdisk };
}

module.exports = { readAll, writeAll, query, getById, create, createMany, update, remove, removeMany, increase, flushCounters, invalidateCache, stats, contentStamp, refreshStamp, STAMP_FILE };
