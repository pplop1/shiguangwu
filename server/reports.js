/**
 * ============================================================
 *  失效链接反馈  server/reports.js
 *  数据存在 data/reports.json（数组，一条反馈一条记录）
 *
 *  场景：用户在资源详情里点「链接失效？告诉站长」，前台不需要登录，
 *       这里做两件事：
 *         1) 同一 IP 对同一条资源 10 分钟内只记一次（防止连点刷屏）
 *         2) 后台按「待处理」队列查看，处理后标记已处理 / 忽略
 *
 *  ⚠️ resourceTitle 是**快照**：资源被删掉之后，后台仍能看出当时反馈的是哪条。
 * ============================================================
 */

const fs = require('fs');
const path = require('path');
const sync = require('./sync');

const DATA_DIR = process.env.DATA_DIR
  ? path.resolve(process.env.DATA_DIR)
  : path.join(__dirname, '..', 'data');
const FILE = path.join(DATA_DIR, 'reports.json');

// 同一 IP + 同一条资源的去重窗口
const DEDUPE_MS = 10 * 60 * 1000;

// 允许的处理状态
const STATUS = ['pending', 'resolved', 'ignored'];

function ensureFile() {
  if (!fs.existsSync(DATA_DIR)) fs.mkdirSync(DATA_DIR, { recursive: true });
  if (!fs.existsSync(FILE)) fs.writeFileSync(FILE, '[]', 'utf8');
}

function readAll() {
  ensureFile();
  try {
    const list = JSON.parse(fs.readFileSync(FILE, 'utf8'));
    return Array.isArray(list) ? list : [];
  } catch (err) {
    console.error('⚠️  反馈数据文件格式有误，已按空列表处理：', err.message);
    return [];
  }
}

function writeAll(list) {
  ensureFile();
  sync.write(FILE, JSON.stringify(list, null, 2));
}

function nextId(list) {
  let id = 'rp' + Date.now();
  while (list.some(item => item.id === id)) id += Math.floor(Math.random() * 10);
  return id;
}

/**
 * 新增一条反馈
 * @param {Object} input { resourceId, resourceTitle, reason, ip }
 * @returns {{ item: Object|null, duplicated: boolean }}
 */
function create(input = {}) {
  const resourceId = String(input.resourceId || '').trim();
  if (!resourceId) {
    const err = new Error('缺少资源 ID');
    err.status = 400;
    throw err;
  }
  // ⚠️ 网盘名由服务端从资源的 links 里取出后传入（见 server.js 的 POST /api/reports），
  //    不接受前端随便传 —— 否则后台看到的「问题来源」可能是伪造的。
  const netdisk = String(input.netdisk || '').trim().slice(0, 40);
  const linkTail = String(input.linkTail || '').trim().slice(0, 60);

  const list = readAll();
  // ⚠️ 只保存 IP 的哈希：既能做「同一 IP 10 分钟内只记一次」的去重，
  //    又不必把提交者的明文 IP 长期留在数据文件里（PII 最小化）。
  const rawIp = String(input.ip || '');
  const ip = rawIp
    ? require('crypto').createHash('sha256').update(rawIp + '|shiguangwu-report').digest('hex').slice(0, 16)
    : '';
  const now = Date.now();

  // 去重：同一 IP、同一条资源、**同一个网盘**，10 分钟内只算一次。
  // 带上网盘是必须的：一个资源挂 3 个网盘，用户先反馈夸克、再反馈百度，
  // 如果只按「IP + 资源」去重，第二次会被误判成重复而丢掉。
  const recent = list.find(r =>
    r.resourceId === resourceId &&
    (r.netdisk || '') === netdisk &&
    r.ip === ip &&
    now - new Date(r.createdAt).getTime() < DEDUPE_MS
  );
  if (recent) return { item: recent, duplicated: true };

  const item = {
    id: nextId(list),
    resourceId,
    resourceTitle: String(input.resourceTitle || '').slice(0, 120),
    netdisk,                                   // 具体是哪个网盘坏了（空 = 老数据/未指定）
    linkTail,                                  // 链接尾部片段，方便管理员在资源里定位那一条
    // 提交者（登录用户）：用于「我的中心 → 我的反馈」只看自己的记录。
    // 老记录没有这个字段，所以那些记录不会出现在任何人的列表里。
    userId: String(input.userId || ''),
    reason: String(input.reason || '链接打不开').slice(0, 200),
    ip,
    status: 'pending',
    createdAt: new Date(now).toISOString(),
    handledAt: '',
    handledBy: ''
  };
  list.unshift(item);
  // 文件里只留最近 2000 条，避免反馈久了把文件撑大
  writeAll(list.slice(0, 2000));
  try { require('./metrics').hit('reports'); } catch (e) { /* 指标失败不影响反馈 */ }
  return { item, duplicated: false };
}

/**
 * 查反馈列表
 * @param {string} status pending / resolved / ignored / all
 */
function list(status = 'pending') {
  const all = readAll();
  const want = String(status || 'all');
  const out = want === 'all' || !want ? all : all.filter(r => r.status === want);
  return out;
}

/** 待处理数量（后台导航角标用） */
function pendingCount() {
  return readAll().filter(r => r.status === 'pending').length;
}

/**
 * 某个用户提交过的反馈（「我的中心 → 我的反馈」）。
 * 只按 userId 精确匹配：老记录没有 userId 字段，不会出现在这里（不猜、不错配）。
 * @returns {Array} 按时间倒序，最多 limit 条
 */
function byUser(userId, limit = 20) {
  const uid = String(userId || '');
  if (!uid) return [];
  return readAll()
    .filter(r => r.userId === uid)
    .sort((a, b) => new Date(b.createdAt) - new Date(a.createdAt))
    .slice(0, Math.max(1, Math.min(100, Number(limit) || 20)));
}

/**
 * 处理一条反馈
 * @param {string} id
 * @param {string} status resolved / ignored / pending
 * @param {string} by 处理人（站长 / 管理员名）
 */
function resolve(id, status, by) {
  const next = String(status || '');
  if (!STATUS.includes(next)) {
    const err = new Error('处理状态不对');
    err.status = 400;
    throw err;
  }
  const all = readAll();
  const item = all.find(r => r.id === id);
  if (!item) return null;
  item.status = next;
  item.handledAt = next === 'pending' ? '' : new Date().toISOString();
  item.handledBy = next === 'pending' ? '' : String(by || '');
  writeAll(all);
  return item;
}

/** 资源被删除时，连带清掉它名下的反馈（避免后台堆一堆死链接） */
function removeByResource(resourceId) {
  const rid = String(resourceId || '');
  if (!rid) return 0;
  const all = readAll();
  const keep = all.filter(r => r.resourceId !== rid);
  const removed = all.length - keep.length;
  if (removed) writeAll(keep);
  return removed;
}

module.exports = { FILE, create, list, byUser, pendingCount, resolve, removeByResource, STATUS };
