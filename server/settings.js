/**
 * ============================================================
 *  站点设置  server/settings.js
 *  数据存在 data/settings.json（跟其它数据一样，删掉就用默认值）
 *
 *  目前存两块内容：
 *    1) siteName / siteTitle / siteIcon —— 站点名称、浏览器标签页标题、图标
 *    2) footerContent —— 自定义页脚（空 = 用默认页脚）
 *    3) 后台密码的**哈希**（adminPasswordHash）
 *
 *  ⚠️ 后台密码不再以明文落盘：
 *     - 以前 settings.json / 备份文件里能直接看到 adminPassword；
 *     - 现在只存 scrypt 加盐哈希；老数据在第一次读取时自动升级；
 *     - config.js 里的 adminPassword 只作为「首次安装的初始密码」，
 *       在后台改过密码之后就不再参与校验。
 * ============================================================
 */
const crypto = require('crypto');
const fs = require('fs');
const path = require('path');
const sync = require('./sync');
const config = require('./config');

const DATA_DIR = process.env.DATA_DIR
  ? path.resolve(process.env.DATA_DIR)
  : path.join(__dirname, '..', 'data');
const FILE = path.join(DATA_DIR, 'settings.json');

const DEFAULTS = {
  siteName: '',               // 站点名称（空 = 用 config.siteName）
  siteTitle: '',              // 浏览器标签页标题（空 = 站点名称 + 默认后缀）
  siteIcon: '',               // 站点图标 URL（空 = /favicon.svg）
  footerContent: '',          // 自定义页脚内容（空 = 用默认页脚）
  // 首页可自定义文案：留空 = 用 index.html 里的原生文案（默认行为完全不变）
  // ⚠️ 不设「格式选择」：服务端与前端都按内容自动识别 ——
  //    出现 <tag> 就按 HTML 渲染（走白名单净化），否则按纯文字渲染（保留换行）。
  homeBadge: '',              // hero 徽章，如「精选资源 · 一站直达」
  homeSub: '',                // hero 副标题
  homeIntro: '',              // hero 正文段落
  homeChips: '',              // hero 标签，逗号或换行分隔，最多 6 个
  homeAbout: '',              // 「关于本站」正文
  adminPasswordHash: '',      // 后台密码哈希："salt:hash"（scrypt）
  // 访问密码（站点级闸门）：开启后未通过验证的访客只能看到密码页
  gateEnabled: false,
  gatePasswordHash: '',       // 访问口令的哈希："salt:hash"（scrypt），绝不存明文
  // 用户登录开关：开启 = 必须登录/注册后才能浏览资源；关闭 = 游客免登录即可浏览
  loginRequired: true,
  // 注册开关：关闭后登录页不再出现注册入口，注册接口也会拒绝新注册
  registerEnabled: true,
  adminPassword: '',          // ⚠️ 仅兼容旧数据：读到后立即升级成哈希并清空
  // ⚠️ 版本号：站长端与管理员端可能同时改设置，靠它发现冲突（详见 server/sync.js）
  rev: 0,
  updatedAt: ''
};

/** 把明文密码变成 "salt:hash" */
function hashPassword(password) {
  const salt = crypto.randomBytes(16).toString('hex');
  const hash = crypto.scryptSync(String(password), salt, 64).toString('hex');
  return salt + ':' + hash;
}

/** 校验密码（固定时间比较，避免时序侧信道） */
function verifyHash(password, stored) {
  const [salt, hash] = String(stored || '').split(':');
  if (!salt || !hash) return false;
  const test = crypto.scryptSync(String(password), salt, 64);
  const expect = Buffer.from(hash, 'hex');
  return test.length === expect.length && crypto.timingSafeEqual(test, expect);
}

function ensureFile() {
  if (sync.isCorrupt(FILE)) return;   // 已隔离：别再建空文件掩盖损坏
  if (!fs.existsSync(DATA_DIR)) fs.mkdirSync(DATA_DIR, { recursive: true });
  if (!fs.existsSync(FILE)) fs.writeFileSync(FILE, JSON.stringify(DEFAULTS, null, 2), 'utf8');
}

/** 读整份原始设置（内部用；会自动做老数据升级） */
function readRaw() {
  ensureFile();
  let data;
  try {
    data = JSON.parse(fs.readFileSync(FILE, 'utf8'));
  } catch (err) {
    // ⚠️ 绝不能「恢复默认」：默认值里没有密码哈希，会回落到 config.js 的出厂密码，
    //    等于把后台密码重置成人尽皆知的默认值（fail-open）。
    //    隔离坏文件并抛 500，明确失败。
    throw sync.isolateCorrupt(FILE, err);
  }
  const now = Object.assign({}, DEFAULTS, data && typeof data === 'object' ? data : {});
  let changed = false;

  // 1) 明文后台密码 → 哈希（只升级一次，之后文件里再也看不到明文）
  if (now.adminPassword) {
    if (!now.adminPasswordHash) now.adminPasswordHash = hashPassword(now.adminPassword);
    delete now.adminPassword;
    changed = true;
  }

  // 2) 兼容更老的页脚字段（footerMode / footerText / footerHtml）
  if (now.footerContent === undefined && data && data.footerMode) {
    now.footerContent = data.footerMode === 'html' ? (data.footerHtml || '') : (data.footerText || '');
    delete now.footerMode; delete now.footerText; delete now.footerHtml;
    changed = true;
  }

  if (changed) write(now);
  return now;
}

function read() {
  const now = readRaw();
  return {
    siteName: now.siteName || '',
    siteTitle: now.siteTitle || '',
    siteIcon: now.siteIcon || '',
    footerContent: now.footerContent || '',
    homeBadge: now.homeBadge || '',
    homeSub: now.homeSub || '',
    homeIntro: now.homeIntro || '',
    homeChips: now.homeChips || '',
    homeAbout: now.homeAbout || '',
    gateEnabled: !!now.gateEnabled,
    hasGatePassword: !!now.gatePasswordHash,
    loginRequired: now.loginRequired !== false,
    registerEnabled: now.registerEnabled !== false,
    adminPasswordHash: now.adminPasswordHash || '',
    rev: Number(now.rev || 0),
    updatedAt: now.updatedAt || ''
  };
}

/**
 * 给「不需要后台身份」的公开接口用的版本：**只暴露页脚内容**。
 * ⚠️ GET /api/site 与 GET /api/settings 都是免鉴权的，
 *    绝不能把密码哈希也一起发出去。
 */
function publicRead() {
  const all = read();
  return {
    siteName: all.siteName,
    siteTitle: all.siteTitle,
    siteIcon: all.siteIcon,
    footerContent: all.footerContent,
    homeBadge: all.homeBadge || '',
    homeSub: all.homeSub || '',
    homeIntro: all.homeIntro || '',
    homeChips: all.homeChips || '',
    homeAbout: all.homeAbout || '',
    // 访问密码只暴露「开没开 / 设没设」，绝不返回哈希或明文
    gateEnabled: !!all.gateEnabled,
    hasGatePassword: !!all.hasGatePassword,   // read() 只给布尔，不给哈希
    loginRequired: all.loginRequired !== false,
    registerEnabled: all.registerEnabled !== false,
    rev: all.rev,
    updatedAt: all.updatedAt
  };
}

function write(data) {
  ensureFile();
  // 走 sync.write（先写临时文件再改名为目标文件）
  sync.write(FILE, JSON.stringify(data, null, 2));
}

/**
 * 校验后台密码
 * - 有哈希：走 scrypt 比对
 * - 没有哈希（还没在后台改过）：跟 config.js 的初始密码比
 *   （这样首次部署不用手动生成哈希就能登录）
 */
function verifyAdminPassword(password) {
  const now = read();
  if (now.adminPasswordHash) return verifyHash(password, now.adminPasswordHash);
  return String(password == null ? '' : password) === String(config.adminPassword || '');
}

/** 设置新后台密码（只存哈希）；老明文字段同时清掉 */
function setAdminPassword(password) {
  const now = readRaw();
  now.adminPasswordHash = hashPassword(String(password || ''));
  delete now.adminPassword;
  sync.bump(now);
  write(now);
  return true;
}

/**
 * 只更新传进来的字段
 * 传了 rev 就会先校验版本：对不上说明另一端刚改过设置 → 抛 409（冲突）
 */
function badRequest(message) {
  const err = new Error(message);
  err.status = 400;
  return err;
}

/**
 * 保存站点设置
 * @param {Object} input 前端提交的字段
 * @param {Object} opts  { owner: 是否站长本人 }
 *   ⚠️ 后台密码属于「站长级」字段：协助管理员即使有「站点设置」权限，
 *      也绝不能通过这个接口改密码（否则等于把站长账号送人）。
 *      历史上这里是遗留的兼容写法（adminPassword 和页脚混在一个 body），
 *      2026-10-28 审计发现可越权接管，已收紧为「仅 owner」。
 */
function update(input = {}, opts = {}) {
  const now = readRaw();
  sync.check(now, input.rev);

  // 站点名称 / 浏览器标题 / 图标：都可以清空，清空就用默认值
  if (input.siteName !== undefined) {
    const name = String(input.siteName || '').trim();
    if (name.length > 30) throw badRequest('站点名称最多 30 个字');
    now.siteName = name;
  }
  if (input.siteTitle !== undefined) {
    const title = String(input.siteTitle || '').trim();
    if (title.length > 60) throw badRequest('标签页标题最多 60 个字');
    now.siteTitle = title;
  }
  // 首页文案：格式由内容自动识别，不做手动选择
  const HOME_TEXT = [
    ['homeBadge', 40, '首页徽章'],
    ['homeSub', 80, '首页副标题'],
    ['homeIntro', 4000, '首页正文'],
    ['homeChips', 200, '首页标签'],
    ['homeAbout', 20000, '关于本站'],
  ];
  HOME_TEXT.forEach(([key, max, label]) => {
    if (input[key] === undefined) return;
    const val = String(input[key] || '');
    if (val.length > max) throw badRequest(label + '最多 ' + max + ' 个字符');
    now[key] = val;
  });

  if (input.siteIcon !== undefined) {
    const icon = String(input.siteIcon || '').trim();
    // 只接受本站上传目录或内置资源，避免被塞外链/恶意地址
    if (icon && !/^\/(uploads|assets)\//i.test(icon)) {
      throw badRequest('站点图标地址不合法');
    }
    now.siteIcon = icon.slice(0, 500);
  }
  // 兼容旧的三种页脚写法：谁有内容就取谁
  const raw = input.footerContent !== undefined ? input.footerContent
    : (input.footerMode === 'html' ? input.footerHtml
      : input.footerMode === 'text' ? input.footerText : undefined);
  if (raw !== undefined) now.footerContent = String(raw).slice(0, 20000);
  // 访问密码：只有站长能改。口令留空表示「不修改」，避免改站名时被顺手清掉
  if (input.gateEnabled !== undefined) {
    if (!opts.owner) { const e = new Error('只有站长可以修改访问密码'); e.status = 403; throw e; }
    now.gateEnabled = Boolean(input.gateEnabled);
  }
  if (input.gatePassword !== undefined) {
    if (!opts.owner) { const e = new Error('只有站长可以修改访问密码'); e.status = 403; throw e; }
    const pw = String(input.gatePassword || '').trim();
    if (pw) {
      if (pw.length < 4) throw badRequest('访问密码至少 4 位');
      if (pw.length > 64) throw badRequest('访问密码太长了（最多 64 位）');
      now.gatePasswordHash = hashPassword(pw);
    }
  }
  if (input.gateClear === true) {
    if (!opts.owner) { const e = new Error('只有站长可以修改访问密码'); e.status = 403; throw e; }
    now.gatePasswordHash = '';
    now.gateEnabled = false;
  }

  // 用户登录设置：站长或「管理用户」权限的后台人员可改（专用接口会传入 userSettings: true）
  if (input.loginRequired !== undefined || input.registerEnabled !== undefined) {
    if (!opts.owner && !opts.userSettings) {
      const e = new Error('没有权限修改用户登录设置');
      e.status = 403;
      throw e;
    }
    if (input.loginRequired !== undefined) now.loginRequired = Boolean(input.loginRequired);
    if (input.registerEnabled !== undefined) now.registerEnabled = Boolean(input.registerEnabled);
  }

  // 后台密码 / 密码哈希：只有站长能改（协助管理员一律拒绝）
  if (input.adminPassword !== undefined || input.adminPasswordHash !== undefined) {
    if (!opts.owner) {
      const e = new Error('只有站长可以修改后台密码');
      e.status = 403;
      throw e;
    }
    if (input.adminPassword !== undefined) {
      now.adminPasswordHash = hashPassword(String(input.adminPassword || ''));
    }
    if (input.adminPasswordHash !== undefined) {
      now.adminPasswordHash = String(input.adminPasswordHash || '').slice(0, 500);
    }
    delete now.adminPassword;
  }

  sync.bump(now);                      // 版本号 +1
  write(now);
  return read();
}

/**
 * 只取鉴权相关的两个开关（权限判断用，避免把整份设置都暴露出去）。
 * 老数据没有这两个字段时按「开启登录 / 开启注册」处理，保持原有行为。
 */
function authFlags() {
  const now = readRaw();
  return {
    loginRequired: now.loginRequired !== false,
    registerEnabled: now.registerEnabled !== false
  };
}

module.exports = { read, readRaw, publicRead, update, verifyAdminPassword, setAdminPassword, authFlags, DEFAULTS };
