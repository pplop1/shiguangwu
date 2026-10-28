/**
 * ============================================================
 *  用户互动数据层  server/marks.js
 *  记录「谁点赞了哪条资源」「谁收藏了哪条资源」，存在 data/marks.json。
 *
 *  ⚠️ 每个账号对同一条资源只记一次：
 *     点赞 / 收藏都是「切换」语义（再点一次 = 取消），
 *     "是否已赞"以本文件为准；资源自身的 likes 字段只是展示用的累计值。
 * ============================================================
 */

const fs = require('fs');
const path = require('path');
const sync = require('./sync');

const DATA_DIR = process.env.DATA_DIR
  ? path.resolve(process.env.DATA_DIR)
  : path.join(__dirname, '..', 'data');
const FILE = path.join(DATA_DIR, 'marks.json');

/** 空结构：{ likes: { userId: { resourceId: 时间 } }, favs: { ... } } */
function blank() { return { likes: {}, favs: {} }; }

function ensureFile() {
  if (!fs.existsSync(DATA_DIR)) fs.mkdirSync(DATA_DIR, { recursive: true });
  if (!fs.existsSync(FILE)) sync.write(FILE, JSON.stringify(blank(), null, 2));
}

function readAll() {
  ensureFile();
  const data = sync.readJson(FILE, null);
  if (!data || typeof data !== 'object' || Array.isArray(data)) {
    sync.write(FILE, JSON.stringify(blank(), null, 2));
    return blank();
  }
  return {
    likes: (data.likes && typeof data.likes === 'object') ? data.likes : {},
    favs: (data.favs && typeof data.favs === 'object') ? data.favs : {}
  };
}

function writeAll(data) {
  ensureFile();
  sync.write(FILE, JSON.stringify(data, null, 2));
}

function keyOf(kind) { return kind === 'likes' ? 'likes' : 'favs'; }

/** 取某个用户在某类记录里的那张表（create=true 时没有就建） */
function tableOf(data, kind, userId, create) {
  const uid = String(userId || '');
  if (!uid) return null;
  const key = keyOf(kind);
  if (!data[key][uid]) {
    if (!create) return null;
    data[key][uid] = {};
  }
  return data[key][uid];
}

function has(kind, userId, resourceId) {
  const uid = String(userId || '');
  const rid = String(resourceId || '');
  if (!uid || !rid) return false;
  const table = readAll()[keyOf(kind)][uid];
  return !!(table && table[rid]);
}

/** 切换标记，返回切换后的状态（true = 现在是「已赞 / 已收藏」） */
function toggle(kind, userId, resourceId) {
  const rid = String(resourceId || '');
  if (!rid) return false;
  const data = readAll();
  const table = tableOf(data, kind, userId, true);
  if (!table) return false;
  let on;
  if (table[rid]) { delete table[rid]; on = false; }
  else { table[rid] = new Date().toISOString(); on = true; }
  writeAll(data);
  return on;
}

/** 这个用户标记过的资源 id，按时间从新到旧 */
function userList(kind, userId) {
  const uid = String(userId || '');
  if (!uid) return [];
  const table = readAll()[keyOf(kind)][uid] || {};
  return Object.keys(table).sort((a, b) => String(table[b]).localeCompare(String(table[a])));
}

/** 一条资源被多少人收藏（我的中心 / 详情弹窗显示用） */
function favCount(resourceId) {
  const rid = String(resourceId || '');
  if (!rid) return 0;
  const data = readAll();
  let n = 0;
  Object.keys(data.favs).forEach(uid => { if (data.favs[uid][rid]) n += 1; });
  return n;
}

/**
 * 给接口要返回的资源对象补三个字段（一次请求只读一遍 marks.json）：
 *   liked / favorited —— 当前用户赞过、收藏过没（没登录时恒为 false）
 *   favs              —— 这条资源被多少人收藏
 */
function decorate(items, user) {
  if (!Array.isArray(items) || !items.length) return items;
  const data = readAll();
  const uid = (user && user.id) ? String(user.id) : '';
  const myLikes = (uid && data.likes[uid]) || {};
  const myFavs = (uid && data.favs[uid]) || {};
  const favCounts = {};
  Object.keys(data.favs).forEach(u => {
    Object.keys(data.favs[u]).forEach(rid => { favCounts[rid] = (favCounts[rid] || 0) + 1; });
  });
  // ⚠️ 用「浅拷贝替换数组元素」，而不是直接往 item 上写字段。
  //    以前 item 就是 db.readAll() 缓存里的同一个对象，直接赋值会：
  //      1) 把 liked/favorited/favs 当成资源内容写进 resources.json；
  //      2) 让「内容指纹」每次点赞都变，管理端误以为数据被改而自动刷新。
  //    这里原地替换元素，调用方不接返回值也能生效（保持原有调用习惯）。
  items.forEach((item, i) => {
    if (!item || !item.id) return;
    items[i] = Object.assign({}, item, {
      liked: !!myLikes[item.id],
      favorited: !!myFavs[item.id],
      favs: favCounts[item.id] || 0
    });
  });
  return items;
}

/** 资源被删除：把所有用户对它的记录清掉，避免「我的中心」出现死条目 */
function purgeResource(resourceId) {
  const rid = String(resourceId || '');
  if (!rid) return 0;
  const data = readAll();
  let n = 0;
  ['likes', 'favs'].forEach(kind => {
    Object.keys(data[kind]).forEach(uid => {
      if (data[kind][uid][rid]) { delete data[kind][uid][rid]; n += 1; }
      if (!Object.keys(data[kind][uid]).length) delete data[kind][uid];   // 顺手收掉空表
    });
  });
  if (n) writeAll(data);
  return n;
}

/** 用户被删除：清掉他的记录（资源上的累计点赞数不重算，与浏览量口径一致） */
function purgeUser(userId) {
  const uid = String(userId || '');
  if (!uid) return 0;
  const data = readAll();
  let n = 0;
  ['likes', 'favs'].forEach(kind => {
    if (data[kind][uid]) { n += Object.keys(data[kind][uid]).length; delete data[kind][uid]; }
  });
  if (n) writeAll(data);
  return n;
}

module.exports = {
  FILE, readAll,
  isLiked: (uid, rid) => has('likes', uid, rid),
  isFav: (uid, rid) => has('favs', uid, rid),
  toggleLike: (uid, rid) => toggle('likes', uid, rid),
  toggleFav: (uid, rid) => toggle('favs', uid, rid),
  userLikes: uid => userList('likes', uid),
  userFavs: uid => userList('favs', uid),
  favCount, decorate, purgeResource, purgeUser
};
