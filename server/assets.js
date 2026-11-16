/**
 * ============================================================
 *  资源令牌路由  server/assets.js
 *
 *  F12 的 Elements / Network 里不再出现 `/js/layout.js`、`/css/base.css`
 *  这种「目录 + 后缀」，对外只暴露 `/a/<8位内容指纹>`：
 *     <script src="/a/3f9a2b1c"></script>
 *     <link rel="stylesheet" href="/a/9c4e7d02">
 *  Content-Type 由服务端按真实文件给出，浏览器解析完全正常。
 *
 *  ⚠️ 只做路径隐藏，不改任何类名 / 结构 / 逻辑。
 *  ⚠️ 令牌基于**文件内容**：文件一改令牌就变，天然破缓存，
 *     所以引用里不再需要 ?v= 版本号。
 * ============================================================
 */

const fs = require('fs');
const path = require('path');
const crypto = require('crypto');

const PUBLIC_DIR = path.join(__dirname, '..', 'public');
const DIRS = ['js', 'css'];          // 只处理这两类：它们暴露技术栈
const URL_PREFIX = '/a/';

let table = null;                    // token -> 相对路径
let tableKey = '';

/** 扫描 public/js、public/css 生成 token 表（按 mtime+size 缓存） */
function build() {
  const files = [];
  DIRS.forEach(dir => {
    let names = [];
    try { names = fs.readdirSync(path.join(PUBLIC_DIR, dir)); } catch (e) { return; }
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
  files.forEach(rel => {
    let buf;
    try { buf = fs.readFileSync(path.join(PUBLIC_DIR, rel)); } catch (e) { return; }
    const token = crypto.createHash('sha1').update(buf).digest('hex').slice(0, 8);
    next[token] = rel;
  });
  table = next;
  tableKey = key;
  return table;
}

/** 相对路径 → 对外 URL（js/layout.js → /a/3f9a2b1c）；找不到返回 '' */
function urlOf(rel) {
  const map = build();
  const found = Object.keys(map).find(t => map[t] === rel);
  return found ? URL_PREFIX + found : '';
}

/** token → 相对路径；不合法返回 '' */
function resolve(token) {
  const t = String(token || '').replace(/[^a-z0-9]/gi, '');
  if (!t) return '';
  return build()[t] || '';
}

/**
 * 把文本里的 /js/x.js、/css/x.css 换成 /a/xxx（顺手去掉 ?v= 查询串）。
 * 换不出来时保留原样 —— 宁可暴露路径，也不能让资源 404 导致页面裸奔。
 */
function rewriteUrls(text) {
  return String(text).replace(
    /(\/(?:js|css)\/[A-Za-z0-9._-]+\.(?:js|css))(\?[^"'\s)]*)?/g,
    (whole, p) => {
      const rel = p.replace(/^\//, '');
      const url = urlOf(rel);
      return url || whole;
    }
  );
}

module.exports = { urlOf, resolve, rewriteUrls, build, URL_PREFIX };
