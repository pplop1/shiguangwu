/**
 * ============================================================
 *  类名指纹化  server/obfuscate.js
 *
 *  目标：让浏览器 F12 里看到的类名变成 `card-K3f9aQ` 这种形态，
 *  和主流构建工具（webpack / vite 的 CSS Modules）产物一样。
 *
 *  ⚠️ 这不是加密，是**命名指纹化**。它改变不了任何实际安全性 ——
 *     真正的保护是「访问密码 + httpOnly Cookie + 服务端校验」。
 *     这里解决的是"打开 F12 一眼就能看懂页面结构"。
 *
 *  实现原则（很重要，决定了会不会把站点搞坏）：
 *    1. 映射是**确定性**的：同一个类名永远映射到同一个指纹，进程重启也不变
 *    2. **状态类不参与映射**（open / active / hidden / show / disabled …）：
 *       这些词会同时出现在 JS 的 `classList.contains('open')` 和业务比较里，
 *       一旦被改，运行时逻辑会静默失效。它们本来也不暴露结构。
 *    3. CSS 选择器、HTML class 属性、JS 字符串字面量**三处同步替换**，否则样式断链
 *    4. 原始映射表写到 data/.classmap.json，测试脚本可以反查
 *    5. `OBFUSCATE=0` 可整体关闭（排查样式问题时用）
 * ============================================================
 */

const fs = require('fs');
const path = require('path');
const crypto = require('crypto');

const PUBLIC_DIR = path.join(__dirname, '..', 'public');
const MAP_FILE = path.join(
  process.env.DATA_DIR ? path.resolve(process.env.DATA_DIR) : path.join(__dirname, '..', 'data'),
  '.classmap.json'
);

/**
 * 状态类白名单：这些名字是"运行时语义"，绝不改写。
 * 判断标准：它会不会出现在 classList.contains / classList.toggle / 字符串比较里。
 */
const KEEP = new Set([
  'active', 'open', 'opened', 'closed', 'close', 'hidden', 'show', 'showing',
  'loading', 'loaded', 'disabled', 'enabled', 'selected', 'current', 'checked',
  'visible', 'invisible', 'is-off', 'is-pinned', 'is-wide', 'is-left', 'is-right',
  'is-open', 'is-active', 'on', 'off', 'on-home', 'shake', 'show'
]);

/** 6 位指纹：稳定（同名同值），字母数字混排，看起来像构建产物 */
function fingerprint(name) {
  const h = crypto.createHash('sha1').update('cls:' + name).digest('base64')
    .replace(/[^a-zA-Z0-9]/g, '');
  return h.slice(0, 6);
}

let cache = { key: '', map: null };

/** 扫描全部 CSS，收集类名并生成映射 */
function buildMap() {
  let files = [];
  try {
    files = fs.readdirSync(path.join(PUBLIC_DIR, 'css')).filter(f => f.endsWith('.css'));
  } catch (e) {
    return {};
  }
  // 缓存键：所有 css 的 mtime + 大小
  const key = files.map(f => {
    try {
      const st = fs.statSync(path.join(PUBLIC_DIR, 'css', f));
      return f + ':' + st.mtimeMs + ':' + st.size;
    } catch (e) { return f + ':0'; }
  }).join('|');
  if (cache.map && cache.key === key) return cache.map;

  const names = new Set();
  files.forEach(f => {
    let css = '';
    try { css = fs.readFileSync(path.join(PUBLIC_DIR, 'css', f), 'utf8'); } catch (e) { return; }
    // 去掉注释再提取，避免把注释里的示例类名也收进来
    css = css.replace(/\/\*[\s\S]*?\*\//g, '');
    const re = /\.(-?[_a-zA-Z][\w-]*)/g;
    let m;
    while ((m = re.exec(css)) !== null) names.add(m[1]);
  });

  const map = {};
  names.forEach(n => {
    if (KEEP.has(n)) return;
    if (n.length < 3) return;                 // 太短的名字替换容易误伤（如 .x .on）
    if (/^\d/.test(n)) return;
    map[n] = n + '-' + fingerprint(n);
  });

  cache = { key, map };
  // 落盘一份，给测试脚本反查
  try {
    fs.writeFileSync(MAP_FILE, JSON.stringify(map, null, 2), 'utf8');
  } catch (e) { /* 写不了就算了，不影响转换 */ }
  return map;
}

/** 按映射表替换文本里的类名（词边界，长名优先，避免 card 把 card-body 拆坏） */
function replaceNames(text, map) {
  const names = Object.keys(map).sort((a, b) => b.length - a.length);
  if (!names.length) return text;
  // 一次扫描替换：用联合正则，保证长名优先匹配
  const re = new RegExp('(?<![\\w-])(' + names.map(escapeRe).join('|') + ')(?![\\w-])', 'g');
  return text.replace(re, m => map[m] || m);
}

function escapeRe(s) {
  return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

/** CSS：只替换选择器里的 .name（属性值、字符串里的不动） */
function transformCss(css, map) {
  // 先按规则块切分，只处理"选择器部分"（{ 之前），声明部分不动
  return css.replace(/(^|})([^{}]+)\{/g, (whole, lead, selectors) => {
    const done = String(selectors).replace(/\.(-?[_a-zA-Z][\w-]*)/g, (m, name) => {
      return map[name] ? '.' + map[name] : m;
    });
    return lead + done + '{';
  });
}

/** HTML：替换 class 属性里的类名 + 删掉 HTML 注释 */
function transformHtml(html, map) {
  let out = String(html).replace(/<!--[\s\S]*?-->/g, '');   // 中文注释一并去掉
  out = out.replace(/\bclass\s*=\s*"([^"]*)"/g, (m, value) => {
    const done = value.split(/\s+/).filter(Boolean)
      .map(c => map[c] || c).join(' ');
    return 'class="' + done + '"';
  });
  out = out.replace(/\bclass\s*=\s*'([^']*)'/g, (m, value) => {
    const done = value.split(/\s+/).filter(Boolean)
      .map(c => map[c] || c).join(' ');
    return "class='" + done + "'";
  });
  return out;
}

/**
 * JS：只改字符串字面量里的类名。
 *
 * ⚠️ 这里必须逐字符扫描，不能用正则匹配引号对：
 *   项目里有大量跨行模板字符串（HTML 模板），正则遇到 \${} 与内部引号会错位，
 *    把后面的代码吞进"字符串"里 —— 实测直接报 Malformed arrow function parameter list。
 *
 * 处理策略：
 *  - 普通字符串（'…' / "…"）：整串按类名替换（选择器、classList 的入参都在这里）
 *  - 模板字符串（`…`）：**只**替换 class="…" 属性里的类名，\${} 表达式不动
 */
function walkStrings(src, onString) {
  let out = '';
  let i = 0;
  const n = src.length;
  while (i < n) {
    const ch = src[i];
    if (ch !== '"' && ch !== "'" && ch !== '`') {
      out += ch;
      i += 1;
      continue;
    }
    const quote = ch;
    const start = i;
    i += 1;
    let closed = false;
    while (i < n) {
      const c = src[i];
      if (c === '\\') { i += 2; continue; }
      if (quote === '`' && c === '$' && src[i + 1] === '{') {
        // 表达式段：跳过到配对的 }（简化处理，够用即可）
        let depth = 1;
        i += 2;
        while (i < n && depth > 0) {
          if (src[i] === '{') depth += 1;
          else if (src[i] === '}') depth -= 1;
          i += 1;
        }
        continue;
      }
      if (c === quote) { i += 1; closed = true; break; }
      if (quote !== '`' && c === '\n') break;   // 普通字符串不跨行
      i += 1;
    }
    const raw = src.slice(start, i);
    if (!closed) { out += raw; continue; }
    const body = raw.slice(1, -1);
    // 回调需要"字符串前面是什么"，用来识别 getElementById('id') 这种参数
    const before = src.slice(Math.max(0, start - 40), start);
    let fixed;
    try {
      fixed = onString(body, quote, before);
    } catch (e) {
      fixed = body;
    }
    out += quote + fixed + quote;
  }
  return out;
}

function transformJs(js, map) {
  return walkStrings(String(js), (body, quote, before) => {
    if (!body) return body;
    if (quote === '`') {
      // 模板字符串：只处理 HTML class 属性，绝不碰 ${} 里的表达式
      return body.replace(/class=(["'])([^"']*)\1/g, (m, q, v) => {
        const names = v.split(/\s+/).filter(Boolean).map(c => map[c] || c).join(' ');
        return 'class=' + q + names + q;
      });
    }
    // 普通字符串里拼 HTML 片段的（'<i class="leaf">' 这种）：
    // 只替换 class 属性里的类名，别的一概不动。
    // ⚠️ 踩过的坑：以前这里"含 < 就整串跳过"，
    //    结果 home.js 用单引号拼出来的落叶 <i class="leaf"> 没被替换，
    //    与 CSS 的 .leaf-xxxxx 对不上 —— 落叶全部变成不可见的大方块。
    if (body.indexOf('<') !== -1) {
      return body.replace(/class=(["'])([^"']*)\1/g, (m, q, v) => {
        const names = v.split(/\s+/).filter(Boolean).map(c => map[c] || c).join(' ');
        return 'class=' + q + names + q;
      });
    }
    if (body.length > 120) return body;

    // ⚠️ getElementById 的参数是 **id**，不是类名 —— 绝不能改。
    //    踩过的坑：pagination 既是 CSS 类名又是元素 id，
    //    被替换成 pagination-Ik1YZK 后 getElementById 拿到 null，
    //    整个 bindEvents 抛错、页面只渲染一半。
    if (/getElementById\s*\(\s*$/.test(before)) return body;

    // 纯 id 选择器（'#xxx'）同理不动
    if (/^#[\w-]+$/.test(body)) return body;

    // 复合选择器里的 #id 段要保护起来，只替换 .class 段
    if (body.indexOf('#') !== -1) {
      const guards = [];
      const masked = body.replace(/#[\w-]+/g, (m) => {
        guards.push(m);
        return '\u0001' + (guards.length - 1) + '\u0001';
      });
      const done = replaceNames(masked, map);
      return done.replace(/\u0001(\d+)\u0001/g, (m, i) => guards[Number(i)] || m);
    }

    if (body.indexOf('.') === -1 && !/\s/.test(body) && !map[body]) return body;
    return replaceNames(body, map);
  });
}

/**
 * 统一入口：按扩展名转换
 * @param {string} filePath
 * @param {string} ext
 * @param {Buffer} buf
 * @returns {Buffer}
 */
function transform(filePath, ext, buf) {
  if (process.env.OBFUSCATE === '0') return buf;
  if (ext !== '.html' && ext !== '.css' && ext !== '.js') return buf;
  const map = buildMap();
  if (!Object.keys(map).length) return buf;
  let text = buf.toString('utf8');
  try {
    // 顺序很重要：先把 /js/x.js 换成 /a/xxxx，再做类名替换
    // （类名替换会扫描字符串字面量，路径先变短更不容易误判）
    if (ext === '.html' || ext === '.js') text = require('./assets').rewriteUrls(text);
    if (ext === '.css') text = transformCss(text, map);
    else if (ext === '.html') text = transformHtml(text, map);
    else text = transformJs(text, map);
  } catch (e) {
    console.warn('⚠️  类名指纹化失败，回退原文：' + filePath + ' ' + e.message);
    return buf;
  }
  return Buffer.from(text, 'utf8');
}

/**
 * 当前映射表的版本号（映射一变，这个值就变）。
 * 用途：CSS/JS 的 ETag 必须把它算进去 ——
 * 否则"源文件没变、但下发内容变了"时，浏览器会拿旧 ETag 命中 304，
 * 继续用指纹化之前的旧样式，页面直接失去全部样式（实测踩过）。
 */
function version() {
  const map = buildMap();
  const keys = Object.keys(map).sort();
  let h = 0;
  const s = keys.map(k => k + '=' + map[k]).join(',');
  for (let i = 0; i < s.length; i += 1) {
    h = (h * 31 + s.charCodeAt(i)) >>> 0;
  }
  return h.toString(36);
}

module.exports = { buildMap, transform, transformCss, transformHtml, transformJs, version, KEEP };
