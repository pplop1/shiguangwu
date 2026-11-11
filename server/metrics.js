/**
 * ============================================================
 *  每日指标  server/metrics.js
 *  数据文件：data/metrics.json
 *
 *  {
 *    "days": {
 *      "2026-10-30": { "views": 128, "likes": 4, "users": 2, "resources": 1, "reports": 1 }
 *    }
 *  }
 *
 *  为什么单独存一个文件：
 *   - resources.json 里只有「累计」计数，看板要画趋势就必须按天留痕；
 *   - 塞进资源文件会让它越滚越大，还会污染内容指纹（管理端每 10 秒误判数据变化）。
 *
 *  写入策略与 db.js 的计数器一致：内存累加 + 10 秒最多落盘一次，
 *  退出/导出备份前调用 flush() 保证不丢。
 * ============================================================
 */

const fs = require('fs');
const path = require('path');
const sync = require('./sync');

const DATA_DIR = process.env.DATA_DIR
  ? path.resolve(process.env.DATA_DIR)
  : path.join(__dirname, '..', 'data');
const FILE = path.join(DATA_DIR, 'metrics.json');

const KEEP_DAYS = 60;             // 只留最近 60 天，文件不会无限长
const FLUSH_MS = 10 * 1000;

const EMPTY_DAY = () => ({ views: 0, likes: 0, users: 0, resources: 0, reports: 0 });

let cache = null;
let dirty = false;
let timer = null;

/** 本地日期键 YYYY-MM-DD（站长看的是本地"今天"，不用 UTC） */
function dayKey(d = new Date()) {
  const p = n => String(n).padStart(2, '0');
  return d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate());
}

function readAll() {
  if (cache) return cache;
  if (!fs.existsSync(DATA_DIR)) fs.mkdirSync(DATA_DIR, { recursive: true });
  if (!fs.existsSync(FILE)) {
    cache = { days: {} };
    return cache;
  }
  try {
    const data = JSON.parse(fs.readFileSync(FILE, 'utf8'));
    cache = (data && typeof data === 'object' && data.days && typeof data.days === 'object')
      ? data
      : { days: {} };
  } catch (err) {
    // 和其它数据文件一样：坏了就隔离并报错，不要当成「没有数据」重建
    throw sync.isolateCorrupt(FILE, err);
  }
  return cache;
}

function prune(data) {
  const keys = Object.keys(data.days).sort();
  const extra = keys.length - KEEP_DAYS;
  for (let i = 0; i < extra; i += 1) delete data.days[keys[i]];
}

function writeAll(data) {
  prune(data);
  sync.write(FILE, JSON.stringify(data, null, 2));
}

function scheduleFlush() {
  if (timer) return;
  timer = setTimeout(() => { timer = null; flush(); }, FLUSH_MS);
  if (timer.unref) timer.unref();     // 别拖着进程不让退出
}

/** 立刻写盘（退出前、导出备份前调用） */
function flush() {
  if (!dirty) return;
  try {
    writeAll(readAll());
    dirty = false;
  } catch (err) {
    console.error('⚠️  指标写盘失败，稍后重试：', err.message);
    scheduleFlush();
  }
}

/**
 * 记一次事件（当天累加）
 * @param {'views'|'likes'|'users'|'resources'|'reports'} field
 * @param {number} n 增量，默认 1
 */
function hit(field, n = 1) {
  const key = String(field || '');
  if (!key) return;
  const data = readAll();
  const today = dayKey();
  if (!data.days[today]) data.days[today] = EMPTY_DAY();
  const row = data.days[today];
  row[key] = Math.max(0, Number(row[key] || 0) + Number(n || 0));
  dirty = true;
  scheduleFlush();
}

/** 最近 N 天的逐日数据（缺失的日期补 0，保证图表 X 轴连续） */
function series(days = 14) {
  const n = Math.max(1, Math.min(KEEP_DAYS, Number(days) || 14));
  const data = readAll();
  const base = new Date();
  base.setHours(0, 0, 0, 0);
  const out = [];
  for (let i = n - 1; i >= 0; i -= 1) {
    const d = new Date(base.getTime() - i * 86400000);
    const key = dayKey(d);
    const row = data.days[key] || {};
    out.push({
      date: key,
      views: Number(row.views || 0),
      likes: Number(row.likes || 0),
      users: Number(row.users || 0),
      resources: Number(row.resources || 0),
      reports: Number(row.reports || 0)
    });
  }
  return out;
}

/** 指定区间的合计（用于环比：本周 vs 上周） */
function totals(days = 7, offset = 0) {
  const n = Math.max(1, Math.min(KEEP_DAYS, Number(days) || 7));
  const off = Math.max(0, Number(offset) || 0);
  const data = readAll();
  const base = new Date();
  base.setHours(0, 0, 0, 0);
  const acc = { views: 0, likes: 0, users: 0, resources: 0, reports: 0 };
  for (let i = 0; i < n; i += 1) {
    const d = new Date(base.getTime() - (i + off) * 86400000);
    const row = data.days[dayKey(d)] || {};
    Object.keys(acc).forEach(k => { acc[k] += Number(row[k] || 0); });
  }
  return acc;
}

/** 某一天的数据（offset=0 今天，1 昨天） */
function day(offset = 0) {
  const data = readAll();
  const base = new Date();
  base.setHours(0, 0, 0, 0);
  const key = dayKey(new Date(base.getTime() - Math.max(0, Number(offset) || 0) * 86400000));
  const row = data.days[key] || {};
  return {
    date: key,
    views: Number(row.views || 0),
    likes: Number(row.likes || 0),
    users: Number(row.users || 0),
    resources: Number(row.resources || 0),
    reports: Number(row.reports || 0)
  };
}

/**
 * 丢掉内存里的指标缓存。
 * 恢复备份后必须调用 —— 否则看板会一直显示恢复前的旧数据，
 * 而且下次 hit() 写盘时还会把旧的天数写回文件（等于把恢复结果覆盖掉）。
 */
function invalidateCache() {
  cache = null;
  dirty = false;
  if (timer) { clearTimeout(timer); timer = null; }
}

module.exports = { FILE, dayKey, hit, flush, invalidateCache, series, totals, day };
