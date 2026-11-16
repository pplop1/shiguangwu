/**
 * ============================================================
 *  资源令牌路由  server/assets.js
 *
 *  目标：F12 的 Elements / Network 里不要再出现 `/js/layout.js`、
 *  `/css/base.css` 这种「文件路径 + 后缀」——它会直接暴露技术栈与目录结构。
 *
 *  做法：给每个 js/css 文件算一个内容指纹，对外只暴露 `/a/<8位>`：
 *    <script src="/a/3f9a2b1c">
 *    <link rel="stylesheet" href="/a/9c4e7d02">
 *  Content-Type 由服务端按真实文件给出，所以浏览器解析完全正常。
 *
 *  ⚠️ 这是「隐藏」，不是「安全」：任何人仍然能下载到内容，
 *     只是看不出这是什么文件、什么技术栈。
 *  ⚠️ 令牌基于**内容**：文件一改令牌就变，所以天然不会被缓存住旧版本
 *     （这一点比 ETag 更彻底，也顺手解决了"改了代码浏览器还用旧样式"的老问题）。
 * ============================================================
 */

const fs = require('fs');
const path = require('path');
const crypto = require('crypto');

const PUBLIC_DIR = path.join(__dirname, '..', 'public');
// 只处理这两类：它们才是"暴露技术栈"的东西；图片/图标保留原路径更利于缓存
const DIRS = ['js', 'css'];
const URL_PREFIX = '/a/';

let table = null;        // token -> 相对路径（相对 public）
let tableKey = '';
const tokenCache = new Map();   // 相对路径 -> { key, token }

/** 扫描 public/js、public/css，生成 token 表（按 mtime+size 缓存） */
function build() {
  const files = [];
  DIRS.forEach(dir => {
    const abs = path.join(PUBLIC_DIR, dir);
    let names = [];
    try { names = fs.readdirSync(abs); } catch (e) { return; }
    names.filter(n => /\.(js|css)$/i.test(n)).forEach(n => files.push(dir + '/' + n));
  });

  const key = files.map(rel => {
    try {
      const st = fs.statSync(path.join(PUBLIC_DIR, rel));
      return rel + ':' + st.mtimeMs + ':' + st.size;
    } catch (e) { return rel + ':0'; }
  }).join('|');

  if (table && tableKey === key) return table;

  const next = {};
  tokenCache.clear();
  files.forEach(rel => {
    const abs = path.join(PUBLIC_DIR, rel);
    let buf;
    try { buf = fs.readFileSync(abs); } catch (e) { return; }
    const token = crypto.createHash('sha1').update(buf).digest('hex').slice(0, 8);
    next[token] = rel;
    let st = { mtimeMs: 0, size: 0 };
    try { st = fs.statSync(abs); } catch (e) { /* ignore */ }
    tokenCache.set(rel, { key: st.mtimeMs + ':' + st.size, token });
  });

  table = next;
  tableKey = key;
  return table;
}

/** 相对路径 → 对外 URL（如 js/layout.js → /a/3f9a2b1c） */
function urlOf(rel) {
  const map = build();
  const hit = tokenCache.get(rel);
  if (hit && map[hit.token] === rel) return URL_PREFIX + hit.token;
  // 兜底：表里找不到就直接线性搜一次（文件刚新增、缓存还没热的情况）
  const found = Object.keys(map).find(t => map[t] === rel);
  return found ? URL_PREFIX + found : '';
}

/** 对外 URL 的 token → 相对路径（不合法返回 ''） */
function resolve(token) {
  const t = String(token || '').replace(/[^a-z0-9]/gi, '');
  if (!t) return '';
  const map = build();
  return map[t] || '';
}

/**
 * 把文本里的 /js/x.js、/css/x.css 换成了 /a/xxx
 * @param {string} text
 * @param {(rel: string) => string} urlOfFn 可注入（测试用）
 */
function rewriteUrls(text) {
  return String(text).replace(/\/(js|css)\/([A-Za-z0-9._-]+\.(?:js|css))(\?[^"'\s)]*)?/g,
    (whole, dir, name, query) => {
      const url = urlOf(dir + '/' + name);
      // 换不出来就保留原样（宁可暴露路径，也不能让资源 404 导致页面裸奔）
      return url ? url + (query || '') : whole;
    });
}

module.exports = { urlOf, resolve, rewriteUrls, build, URL_PREFIX };
