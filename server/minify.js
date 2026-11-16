/**
 * ============================================================
 *  前端资源压缩  server/minify.js   （零依赖）
 *
 *  ⚠️ 这不是加密，也不是混淆 —— 前端代码必然要下发到浏览器，
 *     任何人打开 F12 都能看到最终产物。这里做的是"降低可读性"：
 *     去掉注释（尤其是写着安全机制说明的注释）、去掉缩进与空行，
 *     让源码从"带说明书的工程代码"变成"挤在一起的裸代码"。
 *
 *  为什么在服务端做而不是构建时做：
 *    项目零依赖、没有构建步骤。服务端在返回 .js/.css 时压一次并缓存，
 *    磁盘上的源码保持可读（便于维护），浏览器拿到的永远是压缩版。
 *
 *  安全策略（宁可不压，也不能压坏）：
 *    压缩结果会先过一遍 `new Function()` 语法检查，不通过就返回原文。
 *    压缩只是"锦上添花"，绝不能因为正则判断失误让站点白屏。
 * ============================================================
 */

const fs = require('fs');

// 结果缓存：filePath -> { key, code }
const cache = new Map();

// 这些字符后面出现的 `/` 是正则字面量的开始，而不是除号
const REGEX_PREV_CHARS = '(,=:[!&|?{};+-*%<>~^';
// 这些关键字后面出现的 `/` 同样开始一个正则
const REGEX_PREV_WORDS = [
  'return', 'typeof', 'instanceof', 'in', 'of', 'new', 'delete',
  'void', 'throw', 'case', 'do', 'else', 'yield', 'await'
];

/** 判断当前位置的 `/` 是不是正则字面量的开始 */
function regexAllowed(tail) {
  const s = tail.replace(/[ \t\n\r]+$/, '');
  if (!s) return true;
  const last = s[s.length - 1];
  if (REGEX_PREV_CHARS.indexOf(last) !== -1) return true;
  const m = s.match(/([A-Za-z_$][\w$]*)$/);
  if (m && REGEX_PREV_WORDS.indexOf(m[1]) !== -1) return true;
  return false;
}

/**
 * 去掉 JS 注释（保留字符串与正则字面量里的 `//`、`/*`）
 * 逐字符扫描，不依赖正则替换 —— 用正则删注释会把 'http://...' 这类字符串切坏。
 */
function stripJsComments(src) {
  let out = '';
  let i = 0;
  const n = src.length;

  while (i < n) {
    const ch = src[i];
    const next = src[i + 1];

    // 行注释
    if (ch === '/' && next === '/') {
      while (i < n && src[i] !== '\n') i += 1;
      continue;
    }
    // 块注释
    if (ch === '/' && next === '*') {
      i += 2;
      while (i < n && !(src[i] === '*' && src[i + 1] === '/')) i += 1;
      i += 2;
      continue;
    }
    // 字符串（含模板字符串）
    if (ch === '"' || ch === "'" || ch === '`') {
      const quote = ch;
      const start = i;
      i += 1;
      while (i < n) {
        if (src[i] === '\\') { i += 2; continue; }
        if (src[i] === quote) { i += 1; break; }
        i += 1;
      }
      out += src.slice(start, i);
      continue;
    }
    // 正则字面量
    if (ch === '/' && regexAllowed(out)) {
      const start = i;
      i += 1;
      let inClass = false;
      let closed = false;
      while (i < n) {
        const c = src[i];
        if (c === '\\') { i += 2; continue; }
        if (c === '\n') break;                // 没闭合：按除号处理，原样保留
        if (c === '[') inClass = true;
        else if (c === ']') inClass = false;
        else if (c === '/' && !inClass) { i += 1; closed = true; break; }
        i += 1;
      }
      if (closed) {
        while (i < n && /[a-z]/i.test(src[i])) i += 1;   // flags：gimsuy
        out += src.slice(start, i);
      } else {
        out += src.slice(start, i);           // 没闭合就当普通字符，别吞掉后续内容
      }
      continue;
    }

    out += ch;
    i += 1;
  }
  return out;
}

/** 去掉行首尾空白与空行（保留换行 —— 合并成一行会踩 ASI 自动分号的坑） */
function squeeze(src) {
  return src
    .split('\n')
    .map(line => line.trim())
    .filter(line => line.length > 0)
    .join('\n');
}

/** 压缩 JS：只删注释与缩进，不改任何标识符（不做混淆，避免破坏代码） */
function minifyJs(src) {
  return squeeze(stripJsComments(String(src)));
}

/** 压缩 CSS：删注释 + 去缩进/空行（不动行内空白，避免破坏 content:"a  b"） */
function minifyCss(src) {
  const noComment = String(src).replace(/\/\*[\s\S]*?\*\//g, '');
  return squeeze(noComment);
}

/** 语法自检：压缩后能不能被解析（不能就让调用方回退原文） */
function jsIsValid(code) {
  try {
    // 只编译不执行
    new Function(code);   // eslint-disable-line no-new-func
    return true;
  } catch (e) {
    return false;
  }
}

/**
 * 读取并压缩一个前端文件（带缓存）
 * @param {string} filePath
 * @param {string} ext  .js / .css
 * @param {Buffer} raw 已经读出来的文件内容
 * @param {object} stat fs.Stats（用于做缓存键）
 * @returns {Buffer}
 */
function transform(filePath, ext, raw, stat) {
  const key = stat ? stat.mtimeMs + '-' + stat.size : '';
  const hit = cache.get(filePath);
  if (hit && hit.key === key) return hit.buf;

  let text = raw.toString('utf8');
  let out = text;
  try {
    if (ext === '.js') {
      const min = minifyJs(text);
      // ⚠️ 压缩后语法不通就放弃压缩：宁可少一层保护，也不能让站点打不开
      out = jsIsValid(min) ? min : text;
      if (out === text && min !== text) {
        console.warn('⚠️  ' + filePath + ' 压缩后语法校验失败，已回退原文');
      }
    } else if (ext === '.css') {
      out = minifyCss(text);
    }
  } catch (err) {
    console.warn('⚠️  ' + filePath + ' 压缩出错，已回退原文：' + err.message);
    out = text;
  }

  const buf = Buffer.from(out, 'utf8');
  cache.set(filePath, { key, buf });
  return buf;
}

module.exports = { minifyJs, minifyCss, stripJsComments, transform };
