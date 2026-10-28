/**
 * ============================================================
 *  多端同步基础设施  server/sync.js
 *  「站长端 / 协助管理员端」看着像两个后台，其实是同一套后端、同一份数据文件，
 *  所以两端数据天然一致 —— 真正要解决的是三件事：
 *
 *   1) 写入不打架：同一份 JSON 被两个人同时改时，不能把文件写坏、也不能互相悄悄覆盖；
 *   2) 改动能被发现：一端改了什么，另一端要能在几秒内看到（变更指纹 + 前端轮询）；
 *   3) 并发冲突有说法：两个人同时编辑同一条记录时，要提示「刚被谁改过」，而不是后写的赢。
 *
 *  做法：
 *   - 写入用「临时文件 + 原子改名」，不会写出半个文件；
 *   - 每条记录带版本号 rev（从 1 开始，每次修改 +1）：
 *     提交时带上你编辑时的 rev，服务端对不上就返回 409（冲突），前端提示并刷新成最新内容；
 *   - 变更指纹 = 各数据文件的「最后修改时间 + 条数」，
 *     前端隔一会儿问一次 /api/sync，指纹变了就自动刷新当前页面。
 * ============================================================
 */

const fs = require('fs');
const path = require('path');
const crypto = require('crypto');

const DATA_DIR = process.env.DATA_DIR
  ? path.resolve(process.env.DATA_DIR)
  : path.join(__dirname, '..', 'data');

/* ---------------------------- 一、安全读写 ---------------------------- */

/**
 * 原子写入：先写临时文件，再整体改名为目标文件。
 * 好处：万一写到一半进程挂了，目标文件还是上一次完整的版本，不会出现"半个 JSON"。
 * （Node 是单线程 + 同步写，所以同一个进程内的两次写入不会交错；
 *   真要防的是跨进程的覆盖 —— 那靠下面的版本号 rev 来发现。）
 * ⚠️ 临时文件名带随机后缀：两个 node 进程指向同一个 DATA_DIR 时不会互相覆盖临时文件。
 */
function write(file, text) {
  const tmp = file + '.tmp-' + process.pid + '-' + crypto.randomBytes(4).toString('hex');
  fs.writeFileSync(tmp, text, 'utf8');
  fs.renameSync(tmp, file);
}

/** 读一个 JSON 文件；文件坏了/不存在就返回兜底值，不至于让整个接口 500 */
function readJson(file, fallback) {
  try {
    const data = JSON.parse(fs.readFileSync(file, 'utf8'));
    return data;
  } catch (err) {
    return fallback;
  }
}

/**
 * 已经被隔离过的数据文件（绝对路径）。
 * ⚠️ 为什么需要记着：坏文件被改名后，原路径就空了，各模块的 ensureFile()
 *    会「顺手建一个空文件」，下一次读就变成「0 条数据」—— 错误被完美掩盖，
 *    站长还以为数据本来就是空的。所以隔离过就必须持续失败，直到人工修复并重启。
 */
const corruptFiles = new Set();

/**
 * 数据文件损坏时的处理：**绝不当成「没有数据」继续跑**。
 *
 * 为什么必须失败关闭：以前各模块 catch 住解析错误后返回空数组/默认值，
 * 于是下一次任何写入（注册、改设置、登录更新 lastLoginAt）都会用「只有一条」
 * 的列表把原文件覆盖掉 —— 整表永久丢失，连 .bak 都可能一起坏。
 *
 * 现在的做法：把坏文件改名留档（`.corrupt-<时间戳>`），然后抛 500，
 * 让调用方明确失败，由站长人工修复或还原备份。
 *
 * @param {string} file  损坏的文件路径
 * @param {Error}  cause 原始解析错误（只用于日志，不回给前端）
 */
function isolateCorrupt(file, cause) {
  const abs = path.resolve(file);
  corruptFiles.add(abs);
  const bad = file + '.corrupt-' + Date.now();
  let renamed = false;
  try {
    if (fs.existsSync(file)) { fs.renameSync(file, bad); renamed = true; }
  } catch (e) { /* 改名失败也要抛错，不能继续用空表 */ }
  const err = new Error('数据文件损坏（' + path.basename(file) + '）'
    + (renamed ? '，已隔离为 ' + path.basename(bad) : '，无法隔离')
    + '，请修复或从备份还原后重启');
  err.status = 500;
  err.expose = true;          // 业务性 5xx：这条提示要让站长看到
  err.cause = cause;
  return err;
}

/** 这个文件是不是已经因为损坏被隔离过（各模块的 ensureFile 要先问一句） */
function isCorrupt(file) {
  return corruptFiles.has(path.resolve(file));
}

/* ---------------------------- 二、版本号（乐观锁） ---------------------------- */

/** 新记录：给它第一个版本号 */
function init(item) {
  if (!item || typeof item !== 'object') return item;
  item.rev = 1;
  item.updatedAt = new Date().toISOString();
  return item;
}

/** 修改记录：版本号 +1，并刷新修改时间 */
function bump(item) {
  if (!item || typeof item !== 'object') return item;
  item.rev = (Number(item.rev) || 0) + 1;
  item.updatedAt = new Date().toISOString();
  return item;
}

/**
 * 校验版本号：你提交时带的是"你编辑时看到的版本"，服务端现在的版本对不上 → 冲突。
 * @param {Object} current 服务端当前的这条记录
 * @param {*}      rev     前端提交上来的 rev（不传 = 不校验，保持旧行为）
 * 冲突时抛出的错误 status = 409，并带上服务端最新版本 `err.latest`。
 */
function check(current, rev) {
  if (rev === undefined || rev === null || rev === '') return;   // 没带版本号就不校验
  if (!current) return;
  const mine = Number(rev);
  const now = Number(current.rev || 0);
  if (Number.isFinite(mine) && mine !== now) {
    const err = new Error('这条数据刚被别人改过了（你手上的是第 ' + mine +
      ' 版，现在是第 ' + now + ' 版），已帮你载入最新内容，请重新修改');
    err.status = 409;
    err.conflict = true;
    err.latest = current;
    throw err;
  }
}

/* ---------------------------- 三、变更指纹 ---------------------------- */

/**
 * 单个数据文件的"指纹"：最后修改时间 + 大小。
 * 任何一次写入都会让 mtime 变化 —— 前端拿着它就能判断"数据动过没"。
 */
function stamp(file) {
  try {
    const st = fs.statSync(file);
    return { mtime: Math.round(st.mtimeMs), size: st.size };
  } catch (err) {
    return { mtime: 0, size: 0 };
  }
}

/**
 * 全站变更指纹：把各数据文件的指纹汇总在一起。
 * 前端轮询 /api/sync 拿到它，跟上次比对，不一样就刷新页面数据。
 */
function fingerprint() {
  const files = {
    resources: 'resources.json',
    groups: 'groups.json',
    categories: 'categories.json',
    netdisks: 'netdisks.json',
    users: 'users.json',
    announcements: 'announcements.json',
    admins: 'admins.json',
    settings: 'settings.json',
    reports: 'reports.json',
    audit: 'audit.json'
  };
  const out = {};
  Object.keys(files).forEach(key => {
    out[key] = stamp(path.join(DATA_DIR, files[key]));
  });

  // 资源：优先用「内容指纹」（浏览量/点赞变化不会让它变）。
  // 没有指纹文件（老数据 / 刚恢复完备份）时，退回 mtime + size。
  try {
    const content = fs.readFileSync(path.join(DATA_DIR, '.resources.stamp'), 'utf8').trim();
    if (content) out.resources = { content };
  } catch (e) { /* 没有指纹就用上面的 mtime */ }

  return out;
}

/** 两个指纹是否完全一致 */
function same(a, b) {
  if (!a || !b) return false;
  // 直接比每个文件的指纹对象：既支持 {mtime,size}，也支持资源的 {content}
  return JSON.stringify(a) === JSON.stringify(b);
}

module.exports = { DATA_DIR, write, readJson, isolateCorrupt, isCorrupt, init, bump, check, stamp, fingerprint, same };
