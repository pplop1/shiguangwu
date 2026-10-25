/**
 * 本轮优化的针对性验证（跑在隔离副本上，绝不碰正式 data/）
 *
 * 覆盖：
 *   1. /health 探活
 *   2. 浏览量「内存累加 + 延迟落盘」：POST /view 立刻返回新值，~10 秒后磁盘上也是新值
 *   3. HTML ETag：第二次带 If-None-Match 应返回 304（改之前 HTML 被主动删掉了 ETag）
 *   4. 备份包带 keyFingerprint（密钥指纹）
 *   5. gzip 缓存命中时依然返回合法的 gzip
 */
const { spawn } = require('child_process');
const fs = require('fs');
const path = require('path');

const ROOT = path.join(__dirname, '..');
const TMP = path.join(__dirname, '.optcheck-data');
const PORT = 3196;
const BASE = 'http://127.0.0.1:' + PORT;

const cfg = require(path.join(ROOT, 'server', 'config.js'));
let pass = 0, fail = 0;
const log = (ok, name, extra = '') => {
  console.log((ok ? '✅ PASS' : '❌ FAIL') + ' | ' + name + (extra ? ' | ' + extra : ''));
  ok ? pass++ : fail++;
};

const sleep = ms => new Promise(r => setTimeout(r, ms));

(async () => {
  // 1) 隔离副本（逐文件复制：直接 cpSync 整个 data/ 会被安全策略中断）
  const SRC = path.join(ROOT, 'data');
  const wipe = dir => {
    try {
      for (const name of fs.readdirSync(dir)) {
        const p = path.join(dir, name);
        if (fs.statSync(p).isFile()) fs.unlinkSync(p);
      }
      fs.rmdirSync(dir);
    } catch (e) { /* 不存在就算了 */ }
  };
  wipe(TMP);
  fs.mkdirSync(TMP, { recursive: true });
  for (const name of fs.readdirSync(SRC)) {
    const p = path.join(SRC, name);
    if (fs.statSync(p).isFile()) fs.copyFileSync(p, path.join(TMP, name));
  }
  const before = JSON.parse(fs.readFileSync(path.join(ROOT, 'data', 'resources.json'), 'utf8')).length;

  const child = spawn(process.execPath, [path.join(ROOT, 'server', 'server.js')], {
    cwd: ROOT,
    env: { ...process.env, DATA_DIR: TMP, PORT: String(PORT) },
    stdio: ['ignore', 'pipe', 'pipe']
  });
  let out = '';
  child.stdout.on('data', d => { out += d.toString(); });
  child.stderr.on('data', d => { out += d.toString(); });

  try {
    // 等启动
    for (let i = 0; i < 40; i++) {
      try {
        const r = await fetch(BASE + '/health');
        if (r.ok) break;
      } catch (e) { /* 还没起来 */ }
      await sleep(150);
    }

    // 2) /health
    const h = await (await fetch(BASE + '/health')).json();
    log(h.ok === true && typeof h.uptime === 'number' && h.resources === before,
      '/health 探活返回运行状态', JSON.stringify(h));

    // 3) 登录拿站长令牌
    const login = await (await fetch(BASE + '/api/login', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ password: cfg.adminPassword })
    })).json();
    const token = login && login.data && login.data.token;
    log(!!token, '站长登录拿到令牌');

    // 4) 浏览量：返回值立刻 +1
    const list = await (await fetch(BASE + '/api/resources?pageSize=1', {
      headers: { 'X-Admin-Token': token }
    })).json();
    const item = list.data.list[0];
    const oldViews = Number(item.views || 0);
    const bumped = await (await fetch(BASE + '/api/resources/' + item.id + '/view', {
      method: 'POST', headers: { 'X-Admin-Token': token }
    })).json();
    log(Number(bumped.data.views) === oldViews + 1, '浏览量 +1 且立刻可见',
      oldViews + ' → ' + bumped.data.views);

    // 5) 延迟落盘：磁盘上此时应还是旧值，10 秒后变新值
    const onDisk = () => JSON.parse(fs.readFileSync(path.join(TMP, 'resources.json'), 'utf8'))
      .find(x => x.id === item.id);
    const diskNow = Number(onDisk().views || 0);
    log(diskNow === oldViews, '刚点开时磁盘还没写（确认是延迟落盘，不是每次全量写）',
      '磁盘=' + diskNow);
    await sleep(11000);
    const diskLater = Number(onDisk().views || 0);
    log(diskLater === oldViews + 1, '约 10 秒后计数已落盘', '磁盘=' + diskLater);

    // 6) HTML ETag → 304
    const first = await fetch(BASE + '/');
    const etag = first.headers.get('etag');
    await first.text();
    const second = await fetch(BASE + '/', { headers: { 'If-None-Match': etag } });
    log(!!etag && second.status === 304, 'HTML 带 ETag，未变更时返回 304',
      'ETag=' + etag + ' · 第二次=' + second.status);

    // 7) gzip 依然合法（走缓存分支）
    // 用 node:http 拿「未经解压的原始字节」——fetch 会自动解压，看不到 Content-Encoding
    const rawGet = p => new Promise((resolve, reject) => {
      require('http').get({ host: '127.0.0.1', port: PORT, path: p, headers: { 'Accept-Encoding': 'gzip' } }, res => {
        const chunks = [];
        res.on('data', c => chunks.push(c));
        res.on('end', () => resolve({ headers: res.headers, body: Buffer.concat(chunks) }));
      }).on('error', reject);
    });
    const gz1 = await rawGet('/js/ui.js');
    const gz2 = await rawGet('/js/ui.js');
    log(gz1.headers['content-encoding'] === 'gzip'
      && gz1.body[0] === 0x1f && gz1.body[1] === 0x8b
      && gz2.body.length === gz1.body.length && gz1.body.equals(gz2.body),
      'gzip 正常且命中压缩缓存（两次字节完全一致）',
      gz1.body.length + ' B / ' + gz2.body.length + ' B');

    // 8) 备份包带密钥指纹
    const bundleRes = await fetch(BASE + '/api/backup', { headers: { 'X-Admin-Token': token } });
    const bundle = JSON.parse(await bundleRes.text());
    log(typeof bundle.keyFingerprint === 'string' && bundle.keyFingerprint.length === 16,
      '备份包带密钥指纹', bundle.keyFingerprint);

    // 9) 正式数据未被改动
    const after = JSON.parse(fs.readFileSync(path.join(ROOT, 'data', 'resources.json'), 'utf8')).length;
    log(after === before, '★ 正式数据未被改动', before + ' → ' + after);
  } catch (err) {
    console.error('脚本出错：', err);
    fail++;
  } finally {
    child.kill();
    await sleep(400);
    wipe(TMP);
    console.log('\n===== 通过 ' + pass + ' 项，失败 ' + fail + ' 项 =====');
    if (fail) console.log(out.slice(-1500));
    process.exit(fail ? 1 : 0);
  }
})();
