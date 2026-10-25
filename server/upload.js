/**
 * ============================================================
 *  图片上传  server/upload.js
 *  不依赖任何第三方库，自己解析 multipart/form-data 表单
 *  上传的图片存到 public/uploads/年-月/ 下，返回可直接访问的网址
 * ============================================================
 */

const fs = require('fs');
const path = require('path');

const PUBLIC_DIR = path.join(__dirname, '..', 'public');
// 允许通过环境变量把「上传目录」和「上传目录对外暴露的网址前缀」分别指定。
//
// ⚠️ 为什么不能只用一句 path.relative 算出网址前缀：
//   path.relative 只在两个路径都是绝对路径时才靠谱。如果传进来的是相对路径
//   （比如测试脚本里的 UPLOAD_DIR="public/uploads/_uicheck"），
//   relative 的结果会多带一层目录，算出来的网址对不上真实文件，
//   静态服务就 404 —— 曾经就因为这个，测试截图里的封面图是破图。
//   所以这里显式支持 UPLOAD_URL_PREFIX；没给才退回自动推导。
//   （注意两个路径都要 resolve 成绝对路径再算，否则还会踩上面的坑。）
const UPLOAD_DIR = process.env.UPLOAD_DIR
  ? path.resolve(process.env.UPLOAD_DIR)
  : path.join(PUBLIC_DIR, 'uploads');

// 对外访问的网址前缀，默认就是 /uploads
const UPLOAD_URL = (() => {
  // 1) 优先用显式指定的前缀（前后多余的斜杠都削掉）
  const explicit = (process.env.UPLOAD_URL_PREFIX || '').trim();
  if (explicit) return '/' + explicit.replace(/^[/\\]+|[/\\]+$/g, '');

  // 2) 没指定就算：上传目录在 public 里面 → 用相对路径；在外面 → 用 /uploads 兜底
  const rel = path.relative(PUBLIC_DIR, UPLOAD_DIR);
  const isOutside = rel.startsWith('..') || path.isAbsolute(rel);
  if (isOutside || !rel) return '/uploads';
  return '/' + rel.split(path.sep).join('/');
})();

// 请求 UPLOAD_URL 前缀时，实际要到磁盘的哪个目录取文件（静态服务会用到）。
//
// ⚠️ 这里**不能**用 path.resolve(PUBLIC_DIR, UPLOAD_URL) 去猜：
//   只要 UPLOAD_DIR 被指到 public 外面（测试脚本就这么干），猜出来的路径
//   会落在 public 里，跟真正写文件的目录对不上，图片永远是 404（破图）。
//   正确的做法就是直接用 UPLOAD_DIR 本身 —— 上传写到哪，静态服务就读哪。
const UPLOAD_SERVE_DIR = UPLOAD_DIR;

const COVERS_DIR = path.join(PUBLIC_DIR, 'assets', 'covers');

// 单张图片最大 5MB
const MAX_SIZE = 5 * 1024 * 1024;

/** 构造一个"用户操作不对"类型的错误 */
function badRequest(message) {
  const err = new Error(message);
  err.status = 400;
  return err;
}

/** 把请求体完整读成二进制 Buffer（超过上限直接报错） */
function readRawBody(req, limit = MAX_SIZE + 100 * 1024) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    let size = 0;
    req.on('data', chunk => {
      size += chunk.length;
      if (size > limit) {
        reject(badRequest('图片太大了，请压缩到 5MB 以内再上传'));
        req.destroy();
        return;
      }
      chunks.push(chunk);
    });
    req.on('end', () => resolve(Buffer.concat(chunks)));
    req.on('error', reject);
  });
}

/**
 * 解析 multipart 表单，返回 [{ headers, data }]
 * 原理：表单用 boundary 分隔每一段，找到每段的分隔符和头尾就行
 */
function parseMultipart(buffer, boundary) {
  const parts = [];
  const delimiter = Buffer.from('--' + boundary);
  let cursor = buffer.indexOf(delimiter);
  if (cursor === -1) return parts;
  cursor += delimiter.length;

  while (cursor < buffer.length) {
    // 结尾是 --，说明表单结束了
    if (buffer.slice(cursor, cursor + 2).toString() === '--') break;
    if (buffer.slice(cursor, cursor + 2).toString() === '\r\n') cursor += 2;

    const headerEnd = buffer.indexOf('\r\n\r\n', cursor);
    if (headerEnd === -1) break;

    const headers = buffer.slice(cursor, headerEnd).toString('utf8');
    const bodyStart = headerEnd + 4;

    let next = buffer.indexOf(delimiter, bodyStart);
    if (next === -1) next = buffer.length;

    let bodyEnd = next;
    if (buffer.slice(bodyEnd - 2, bodyEnd).toString() === '\r\n') bodyEnd -= 2;

    parts.push({ headers, data: buffer.slice(bodyStart, bodyEnd) });
    cursor = next + delimiter.length;
  }
  return parts;
}

/** 看文件头判断真实图片类型（防止把改了后缀的文件传上来） */
function sniffExt(buf) {
  if (!buf || buf.length < 12) return null;
  if (buf[0] === 0xff && buf[1] === 0xd8 && buf[2] === 0xff) return '.jpg';
  if (buf[0] === 0x89 && buf[1] === 0x50 && buf[2] === 0x4e && buf[3] === 0x47) return '.png';
  if (buf.slice(0, 3).toString('latin1') === 'GIF') return '.gif';
  if (buf.slice(0, 4).toString('latin1') === 'RIFF' && buf.slice(8, 12).toString('latin1') === 'WEBP') return '.webp';
  return null;
}

/** 处理一次图片上传，返回 { url, size, name } */
async function handleUpload(req) {
  const contentType = String(req.headers['content-type'] || '');
  const match = contentType.match(/boundary=(?:"([^"]+)"|([^;]+))/i);
  if (!/multipart\/form-data/i.test(contentType) || !match) {
    throw badRequest('请使用表单方式上传图片');
  }
  const boundary = (match[1] || match[2]).trim();

  const buffer = await readRawBody(req);
  const parts = parseMultipart(buffer, boundary);
  const filePart = parts.find(p => /filename="/i.test(p.headers));
  if (!filePart) throw badRequest('没有收到图片文件');

  const ext = sniffExt(filePart.data);
  if (!ext) throw badRequest('只支持 JPG / PNG / GIF / WEBP 格式的图片');

  // 按月份分文件夹，避免所有图片堆在一起
  const month = new Date().toISOString().slice(0, 7);
  const dir = path.join(UPLOAD_DIR, month);
  fs.mkdirSync(dir, { recursive: true });

  const name = Date.now().toString(36) + Math.random().toString(36).slice(2, 6) + ext;
  fs.writeFileSync(path.join(dir, name), filePart.data);

  return { url: UPLOAD_URL + '/' + month + '/' + name, size: filePart.data.length, name };
}

/** 内置封面图列表（后台可以直接点选，不用自己找图） */
function listCovers() {
  if (!fs.existsSync(COVERS_DIR)) return [];
  return fs.readdirSync(COVERS_DIR)
    .filter(f => /\.(svg|png|jpe?g|webp)$/i.test(f))
    .sort()
    .map(f => ({ name: f.replace(/\.[^.]+$/, ''), url: '/assets/covers/' + f }));
}

/** 已上传的图片列表（按时间倒序，最新 60 张） */
function listUploads() {
  const out = [];
  if (!fs.existsSync(UPLOAD_DIR)) return out;
  fs.readdirSync(UPLOAD_DIR).sort().reverse().forEach(month => {
    const dir = path.join(UPLOAD_DIR, month);
    if (!fs.statSync(dir).isDirectory()) return;
    fs.readdirSync(dir).sort().reverse().forEach(f => {
      if (/\.(svg|png|jpe?g|webp|gif)$/i.test(f)) out.push({ name: f, url: UPLOAD_URL + '/' + month + '/' + f });
    });
  });
  return out.slice(0, 60);
}

module.exports = {
  handleUpload,
  listCovers,
  listUploads,
  UPLOAD_DIR,
  UPLOAD_URL,
  UPLOAD_SERVE_DIR,
  MAX_SIZE
};
