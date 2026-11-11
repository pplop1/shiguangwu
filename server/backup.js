/**
 * ============================================================
 *  一键备份 / 恢复  server/backup.js
 *
 *  「数据即文件」的站点最怕两件事：
 *    1) 误删、改错，却没有可回退的版本；
 *    2) 换机器 / 重装时不知道该带走哪些文件。
 *  这个模块把 data 下所有业务数据打包成一个 JSON 文件，方便下载留存；
 *  恢复时先校验结构，再把**当前数据**另存一份，最后才覆盖 —— 始终留退路。
 *
 *  ⚠️ 安全说明：
 *    - 导出时会去掉管理员的登录令牌（token）和可逆密文（passwordEnc），
 *      只保留密码哈希 —— 备份文件被拿走也无法直接登录。
 *    - 后台密码同样只导出 scrypt 哈希（settings.read()），不再出现明文；
 *      但哈希仍属于敏感数据，备份文件请妥善保管，不要发到公开群聊。
 * ============================================================
 */

const fs = require('fs');
const path = require('path');
const sync = require('./sync');
const upload = require('./upload');

const APP = 'resource-share-site';
const VERSION = 1;

// 备份里的图片：只收「资源封面实际引用到」的那些（不是整个图库），
// 否则备份文件会被一堆没用上的图撑大。
const UPLOAD_PREFIX = String(upload.UPLOAD_URL || '/uploads').replace(/\/+$/, '') + '/';
const MAX_UPLOAD_TOTAL = 40 * 1024 * 1024;   // 原图合计上限 40MB

const MIME_BY_EXT = {
  '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg',
  '.gif': 'image/gif', '.webp': 'image/webp', '.svg': 'image/svg+xml'
};

/** 把 /uploads/xxx 这样的封面地址映射到磁盘文件，并做目录越界保护 */
/** 相对路径的安全校验：不许绝对路径、不许 ..、必须落在上传目录内 */
function safeUploadRel(rel) {
  const r = String(rel || '').replace(/\\/g, '/').replace(/^\/+/, '');
  if (!r || r.split('/').indexOf('..') !== -1) return '';
  const root = path.resolve(upload.UPLOAD_DIR);
  const target = path.resolve(root, r);
  if (target !== root && !target.startsWith(root + path.sep)) return '';
  return r;
}

/** 把 /uploads/xxx 这样的封面地址映射到磁盘相对路径 */
function uploadRelPath(url) {
  const cover = String(url || '');
  if (cover.indexOf(UPLOAD_PREFIX) !== 0) return '';
  let rel = '';
  try { rel = decodeURIComponent(cover.slice(UPLOAD_PREFIX.length)); } catch (e) { return ''; }
  return safeUploadRel(rel);
}

/** 收集被资源封面引用的上传图片 → { '2026-10/x.webp': { type, data(base64) } } */
function collectUploads(resources) {
  const out = {};
  let total = 0;
  (Array.isArray(resources) ? resources : []).forEach(item => {
    const rel = uploadRelPath(item && item.cover);
    if (!rel || out[rel]) return;
    if (total >= MAX_UPLOAD_TOTAL) return;
    try {
      const buf = fs.readFileSync(path.join(upload.UPLOAD_DIR, rel));
      if (total + buf.length > MAX_UPLOAD_TOTAL) return;
      total += buf.length;
      out[rel] = {
        type: MIME_BY_EXT[path.extname(rel).toLowerCase()] || 'application/octet-stream',
        data: buf.toString('base64')
      };
    } catch (e) { /* 文件不在了就跳过，别让整个备份失败 */ }
  });
  return out;
}

const DATA_DIR = process.env.DATA_DIR
  ? path.resolve(process.env.DATA_DIR)
  : path.join(__dirname, '..', 'data');

// 参与备份的数据文件（顺序就是导出文件里的字段顺序）
const FILES = {
  resources:     { file: 'resources.json',     type: 'array',  label: '资源' },
  groups:        { file: 'groups.json',        type: 'array',  label: '分组' },
  categories:    { file: 'categories.json',    type: 'array',  label: '分类' },
  netdisks:      { file: 'netdisks.json',      type: 'array',  label: '网盘类型' },
  users:         { file: 'users.json',         type: 'array',  label: '用户' },
  admins:        { file: 'admins.json',        type: 'array',  label: '管理员' },
  announcements: { file: 'announcements.json', type: 'array',  label: '公告' },
  reports:       { file: 'reports.json',       type: 'array',  label: '失效反馈' },
  marks:         { file: 'marks.json',         type: 'object', label: '点赞收藏' },
  metrics:       { file: 'metrics.json',       type: 'object', label: '每日指标' },
  settings:      { file: 'settings.json',      type: 'object', label: '站点设置' },
  audit:         { file: 'audit.json',         type: 'array',  label: '操作日志' }
};

function readJson(file, fallback) {
  try {
    return JSON.parse(fs.readFileSync(file, 'utf8'));
  } catch (err) {
    return fallback;
  }
}

function defaultOf(key) {
  return FILES[key].type === 'array' ? [] : {};
}

/** 去掉管理员记录里不该随备份流动的字段 */
function sanitizeAdmins(list) {
  return (Array.isArray(list) ? list : []).map(a => {
    const copy = { ...a };
    delete copy.token;         // 登录令牌：换机器继续有效 = 安全漏洞
    delete copy.passwordEnc;   // 可逆密文：只有本机密钥能解，带走也没用
    return copy;
  });
}

/**
 * 导出整站数据
 * @returns {Object} 可直接 JSON.stringify 的备份包
 */
function exportBundle() {
  const data = {};
  const counts = {};
  Object.keys(FILES).forEach(key => {
    const conf = FILES[key];
    let value = readJson(path.join(DATA_DIR, conf.file), defaultOf(key));
    if (conf.type === 'array' && !Array.isArray(value)) value = [];
    if (conf.type === 'object' && (Array.isArray(value) || typeof value !== 'object' || value === null)) value = {};
    if (key === 'admins') value = sanitizeAdmins(value);
    // ⚠️ 设置里存的是密码哈希；但如果 settings.json 还是老的明文格式，
    //    直接读文件会把明文带进备份 —— 走 settings.read() 确保只导出哈希
    if (key === 'settings') value = require('./settings').read();
    data[key] = value;
    counts[key] = Array.isArray(value) ? value.length : Object.keys(value).length;
  });

  const uploads = collectUploads(data.resources);
  if (Object.keys(uploads).length) {
    data.uploads = uploads;
    counts.uploads = Object.keys(uploads).length;
  }

  return {
    app: APP,
    version: VERSION,
    exportedAt: new Date().toISOString(),
    siteName: require('./settings').publicRead().siteName || require('./config').siteName,
    // 密钥指纹：换机器恢复时用来提示「这份备份的密钥和本机不是同一把」
    keyFingerprint: require('./crypto').keyFingerprint(),
    counts,
    // 迁移到新服务器时用来核对环境：记录导出方的运行环境与数据规模
    meta: {
      node: process.version,
      platform: process.platform,
      arch: process.arch,
      resourceCount: counts.resources || 0,
      userCount: counts.users || 0,
      uploadCount: counts.uploads || 0
    },
    // 导出时就做一次引用完整性预检：源数据本身就带孤儿引用的话，提前告诉用户，
    // 免得迁到新环境才发现"资源指向不存在的分类"。
    integrity: checkIntegrity(data),
    // ⚠️ 含后台密码明文，只给站长下载，不要外传
    warning: '备份包含后台密码哈希与用户密码哈希，请妥善保管',
    data
  };
}

/**
 * 引用完整性预检（返回警告，不阻止备份 / 恢复）
 *
 * 为什么只警告不拦截：孤儿引用不影响整站可用（前台会兜底显示"未分类"），
 * 强行拦截反而会让用户拿着一份"能救回 99% 数据"的备份却恢复不了。
 * 迁移前看到这些提示，就知道哪些字段在新环境里需要手动补。
 */
function checkIntegrity(data) {
  const d = data || {};
  const arr = k => (Array.isArray(d[k]) ? d[k] : []);
  const out = [];

  const catIds = new Set(arr('categories').map(c => c.id));
  const groupIds = new Set(arr('groups').map(g => g.id));
  const diskNames = new Set(arr('netdisks').map(n => n.name));
  const resIds = new Set(arr('resources').map(r => r.id));

  // 分类 → 分组
  const orphanCats = arr('categories').filter(c => c.groupId && !groupIds.has(c.groupId));
  if (orphanCats.length) {
    out.push(orphanCats.length + ' 个分类指向不存在的分组（恢复后会自动归到「通用分组」）');
  }

  // 资源 → 分类
  const orphanResCat = arr('resources').filter(r => r.category && !catIds.has(r.category));
  if (orphanResCat.length) {
    out.push(orphanResCat.length + ' 条资源的分类不存在（前台会显示为未分类）');
  }

  // 资源 → 网盘类型
  const orphanDisk = arr('resources').filter(r =>
    (Array.isArray(r.links) ? r.links : []).some(l => l && l.netdisk && !diskNames.has(l.netdisk)));
  if (orphanDisk.length) {
    out.push(orphanDisk.length + ' 条资源用了备份里没有的网盘类型');
  }

  // 点赞收藏 → 资源
  const marks = d.marks && typeof d.marks === 'object' ? d.marks : {};
  ['likes', 'favs'].forEach(k => {
    const map = marks[k];
    if (!map || typeof map !== 'object') return;
    const missing = Object.keys(map).filter(id => !resIds.has(id));
    if (missing.length) {
      out.push('「' + (k === 'likes' ? '点赞' : '收藏') + '」里有 ' + missing.length +
        ' 条记录指向不存在的资源（恢复后不会显示）');
    }
  });

  return out;
}

/**
 * 校验备份包；不合法直接抛 400（调用方会把 message 回给前端）
 * @param {Object} bundle
 */
function validate(bundle) {
  const bad = message => { const e = new Error(message); e.status = 400; return e; };

  if (!bundle || typeof bundle !== 'object') throw bad('备份内容不是合法的 JSON 对象');
  if (bundle.app !== APP) throw bad('这不是本站的备份文件（缺少 app 标记）');
  if (!bundle.data || typeof bundle.data !== 'object' || Array.isArray(bundle.data)) {
    throw bad('备份文件里没有 data 数据段');
  }
  const keys = Object.keys(bundle.data).filter(k => FILES[k]);
  if (!keys.length) throw bad('备份文件里没有可识别的数据');
  if (bundle.version !== undefined && Number(bundle.version) > VERSION) {
    throw bad('这份备份来自更新版本的程序，请先升级后再恢复');
  }

  keys.forEach(key => {
    const conf = FILES[key];
    const value = bundle.data[key];
    if (conf.type === 'array' && !Array.isArray(value)) {
      throw bad('备份里的「' + conf.label + '」格式不对（应为数组）');
    }
    if (conf.type === 'object' && (Array.isArray(value) || typeof value !== 'object' || value === null)) {
      throw bad('备份里的「' + conf.label + '」格式不对（应为对象）');
    }
  });

  // 逐条检查关键字段：只校验外层的话，users:[{}] 这种也能恢复进去，
  // 之后登录会在 u.username.toLowerCase() 处直接 500，整站登不进。
  const checkList = (key, fields) => {
    const list = bundle.data[key];
    if (!Array.isArray(list)) return;
    const label = FILES[key].label;
    list.forEach((item, i) => {
      if (!item || typeof item !== 'object') {
        throw bad('备份里的「' + label + '」第 ' + (i + 1) + ' 条格式不对');
      }
      fields.forEach(f => {
        if (item[f] === undefined || item[f] === null || String(item[f]).trim() === '') {
          throw bad('备份里的「' + label + '」第 ' + (i + 1) + ' 条缺少 ' + f);
        }
      });
    });
  };
  checkList('users', ['id', 'username', 'password']);
  checkList('admins', ['id', 'username', 'password']);
  checkList('groups', ['id', 'name']);
  checkList('categories', ['id', 'name']);
  checkList('netdisks', ['name']);
  // ⚠️ 公告只校验 id：标题在业务上是**选填**的（前台空标题回落「站点公告」），
  //    以前这里要求 title 非空，导致"标题为空"的合法公告会让整份备份恢复不了。
  checkList('announcements', ['id']);

  // uploads：只允许相对路径 + base64，防止拿备份写文件写到目录外
  if (bundle.data.uploads !== undefined) {
    const up = bundle.data.uploads;
    if (!up || typeof up !== 'object' || Array.isArray(up)) throw bad('备份里的「图片」格式不对');
    const names = Object.keys(up);
    if (names.length > 500) throw bad('备份里的图片数量太多了');
    let total = 0;
    names.forEach(rel => {
      if (!safeUploadRel(rel)) throw bad('备份里的图片路径不合法：' + rel);
      // ⚠️ 扩展名白名单：恢复会把文件写进 public/uploads/ 并被当作静态资源直出。
      //    如果不限制，一份恶意备份可以塞进 .svg（内含 <script>）或 .html，
      //    用户直接访问就在本站源下执行脚本 —— 同源 XSS。
      if (!/\.(png|jpe?g|gif|webp)$/i.test(rel)) {
        throw bad('备份里的图片类型不支持（只接受 png/jpg/gif/webp）：' + rel);
      }
      const item = up[rel];
      if (!item || typeof item.data !== 'string') throw bad('备份里的图片数据不完整：' + rel);
      total += item.data.length;
    });
    if (total > 80 * 1024 * 1024) throw bad('备份里的图片太大了（base64 超过 80MB）');
  }

  // marks 是 { likes, favs } 两个对象；格式不对会让「我的中心」直接报错
  if (bundle.data.marks) {
    ['likes', 'favs'].forEach(k => {
      const v = bundle.data.marks[k];
      if (v !== undefined && (Array.isArray(v) || typeof v !== 'object' || v === null)) {
        throw bad('备份里的「点赞收藏」格式不对（' + k + ' 应为对象）');
      }
    });
  }

  // 资源是这个站的主体：必须存在，且每条都要有 id / 标题，否则恢复完前台会炸
  if (!Array.isArray(bundle.data.resources)) throw bad('备份里缺少「资源」数据');
  bundle.data.resources.forEach((item, i) => {
    if (!item || typeof item !== 'object') throw bad('第 ' + (i + 1) + ' 条资源格式不对');
    if (!item.id || !item.title) throw bad('第 ' + (i + 1) + ' 条资源缺少 id 或标题');
    if (item.links !== undefined && !Array.isArray(item.links)) {
      throw bad('第 ' + (i + 1) + ' 条资源的网盘链接格式不对');
    }
    // ⚠️ 链接协议必须校验：恢复的数据会被前台直接渲染成 <a href>。
    //    正常保存路径（db.normalizeLinks）只接受 http(s)，备份恢复这条路径以前漏了，
    //    一份恶意备份可以把 javascript: 链接写进资源里。
    (item.links || []).forEach(link => {
      const url = String((link && link.link) || '').trim();
      if (url && !/^https?:\/\//i.test(url)) {
        throw bad('第 ' + (i + 1) + ' 条资源有不合法的链接（只接受 http/https）');
      }
    });
    // 封面同理（会被渲染成 <img src>）
    const cover = String(item.cover || '').trim();
    if (cover && !/^(\/(assets|uploads)\/|https?:\/\/)/i.test(cover)) {
      throw bad('第 ' + (i + 1) + ' 条资源的封面地址不合法');
    }
  });

  return keys;
}

/** 时间戳：20261021-195512（文件名与备份目录用，别带冒号） */
function stamp() {
  const d = new Date();
  const p = n => String(n).padStart(2, '0');
  return '' + d.getFullYear() + p(d.getMonth() + 1) + p(d.getDate()) + '-' +
    p(d.getHours()) + p(d.getMinutes()) + p(d.getSeconds());
}

/**
 * 从备份包恢复
 * @param {Object} bundle 备份包
 * @param {Object} [options]
 *   - dryRun: true 时只做校验与预检，不写任何文件（迁移前先验一份备份能不能用）
 * @returns {{ restored: string[], backupDir: string, counts: Object, warnings: string[],
 *             keyMismatch: boolean, dryRun?: boolean }}
 */
function restoreBundle(bundle, options = {}) {
  const keys = validate(bundle);
  // 引用完整性只给警告：孤儿引用不影响整站可用，拦下来反而让人恢复不了
  const warnings = checkIntegrity(bundle.data || {});
  // 备份里记的是「导出那台机器」的密钥指纹。和本机对不上，说明两边的 .secret.key 不同，
  // 恢复回来的管理员密码密文是解不开的 —— 这里只做提示，不阻止恢复（数据本身没坏）。
  const currentKey = require('./crypto').keyFingerprint();
  const keyMismatch = !!(bundle.keyFingerprint && currentKey && bundle.keyFingerprint !== currentKey);

  const ts = stamp();
  const dirName = '_restore-backup-' + ts;
  const backupDir = path.join(DATA_DIR, dirName);
  const stagingDir = path.join(DATA_DIR, '_restore-staging-' + ts);

  // 只校验不落盘：给「迁移前先验一份备份」用
  if (options.dryRun) {
    const dryCounts = {};
    keys.forEach(key => {
      const v = bundle.data[key];
      dryCounts[key] = Array.isArray(v) ? v.length : Object.keys(v).length;
    });
    if (bundle.data.uploads) dryCounts.uploads = Object.keys(bundle.data.uploads).length;
    return { restored: [], backupDir: '', counts: dryCounts, warnings, keyMismatch, dryRun: true };
  }

  // 0) 把还没落盘的计数先写盘，再留档 —— 保证留档的是「最新完整数据」，
  //    也保证不会有定时器在恢复之后把旧数据写回来（见下面第 4 步）
  try { require('./db').flushCounters(); } catch (e) { /* 计数写盘失败不该挡住恢复 */ }
  // 指标同样是延迟落盘的：先落盘，留档里才有最新的看板数据
  try { require('./metrics').flush(); } catch (e) { /* 同上 */ }

  // 1) 先给当前数据整份留档（恢复错了还能找回来）
  fs.mkdirSync(backupDir, { recursive: true });
  const existed = {};
  Object.keys(FILES).forEach(key => {
    const src = path.join(DATA_DIR, FILES[key].file);
    existed[key] = fs.existsSync(src);
    if (existed[key]) fs.copyFileSync(src, path.join(backupDir, FILES[key].file));
  });

  const counts = {};
  try {
    // 2) 新数据先全部写进 staging —— 这一步正式文件一个都还没动
    fs.mkdirSync(stagingDir, { recursive: true });
    keys.forEach(key => {
      const conf = FILES[key];
      let value = bundle.data[key];
      if (key === 'admins') {
        // 恢复回来的记录不该带着别处的登录令牌
        value = value.map(a => {
          const copy = { ...a };
          delete copy.token;
          delete copy.tokenExpireAt;
          return copy;
        });
      }
      counts[key] = Array.isArray(value) ? value.length : Object.keys(value).length;
      sync.write(path.join(stagingDir, conf.file), JSON.stringify(value, null, 2));
    });

    // 3) 再逐个覆盖到正式目录；中途任何一步失败就整体回滚
    try {
      keys.forEach(key => {
        fs.copyFileSync(path.join(stagingDir, FILES[key].file),
          path.join(DATA_DIR, FILES[key].file));
      });
    } catch (err) {
      Object.keys(FILES).forEach(key => {
        const target = path.join(DATA_DIR, FILES[key].file);
        const src = path.join(backupDir, FILES[key].file);
        try {
          if (existed[key] && fs.existsSync(src)) fs.copyFileSync(src, target);
          else if (!existed[key] && fs.existsSync(target)) fs.unlinkSync(target);
        } catch (e) { /* 尽力而为：单个文件回滚失败也不该盖住原始错误 */ }
      });
      const e = new Error('恢复过程中出错，已回滚到恢复前的数据：' + err.message);
      e.status = 500;
      e.expose = true;   // 这是给用户的明确业务提示，可以回传
      throw e;
    }
  } finally {
    // staging 只是中转，成功失败都清掉
    try { fs.rmSync(stagingDir, { recursive: true, force: true }); } catch (e) { /* ignore */ }
  }

  // 4) 资源封面图：按相对路径写回上传目录（只写备份里带的，不动其它图）
  let restoredUploads = 0;
  if (bundle.data.uploads && typeof bundle.data.uploads === 'object') {
    Object.keys(bundle.data.uploads).forEach(rel => {
      const safe = safeUploadRel(rel);
      const item = bundle.data.uploads[rel];
      if (!safe || !item || typeof item.data !== 'string') return;
      const buf = Buffer.from(item.data, 'base64');
      if (!buf.length) return;
      const target = path.join(upload.UPLOAD_DIR, safe);
      fs.mkdirSync(path.dirname(target), { recursive: true });
      const tmp = target + '.tmp-' + process.pid;
      fs.writeFileSync(tmp, buf);
      try { fs.unlinkSync(target); } catch (e) { /* 目标不存在是正常的 */ }
      fs.renameSync(tmp, target);
      restoredUploads += 1;
    });
    counts.uploads = restoredUploads;
  }

  // 恢复后旧的「内容指纹」已经不对了：删掉它，让管理端先按文件时间感知一次变化，
  // 下一次真正的写入会自动生成新的指纹。
  try { fs.unlinkSync(path.join(DATA_DIR, '.resources.stamp')); } catch (e) { /* 没有就算了 */ }

  // 5) ⚠️ 关键：让内存缓存与待落盘定时器一起作废。
  //    不做这一步，10 秒后的计数 flush 会把「恢复前的旧数据」整份写回磁盘，
  //    恢复等于白做（而且现象是「过一会儿自己变回去了」，极难排查）。
  try { require('./db').invalidateCache(); } catch (e) { console.error('⚠️  清缓存失败：', e.message); }
  // 指标缓存同理：不清的话看板还是旧数字，而且下一次写盘会把旧指标覆盖回去
  try { require('./metrics').invalidateCache(); } catch (e) { console.error('⚠️  清指标缓存失败：', e.message); }

  return { restored: keys, backupDir: dirName, counts, warnings, keyMismatch };
}

module.exports = {
  APP, VERSION, FILES, exportBundle, validate, checkIntegrity,
  restoreBundle, sanitizeAdmins
};
