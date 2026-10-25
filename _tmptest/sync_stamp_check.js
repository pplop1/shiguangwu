/**
 * 同步指纹自测：浏览量 / 点赞变化不该让管理端刷新，内容变化才刷新。
 * 跑： node _tmptest/sync_stamp_check.js
 */
const fs = require('fs');
const os = require('os');
const path = require('path');

const ROOT = path.join(__dirname, '..');
const TMP = fs.mkdtempSync(path.join(os.tmpdir(), 'rs-stamp-'));
fs.copyFileSync(path.join(ROOT, 'data', 'resources.json'), path.join(TMP, 'resources.json'));
process.env.DATA_DIR = TMP;

const db = require('../server/db');
const sync = require('../server/sync');

let pass = 0, fail = 0;
const ok = (cond, name, extra) => {
  if (cond) { pass++; console.log('  ✅ ' + name); }
  else { fail++; console.log('  ❌ ' + name + (extra ? ' → ' + extra : '')); }
};

const list = db.readAll();
const id = list[0] && list[0].id;
db.writeAll(list);                       // 先建立指纹
const fp0 = sync.fingerprint();

console.log('\n【1】计数器变化');
db.increase(id, 'views');
const fp1 = sync.fingerprint();
ok(JSON.stringify(fp0) === JSON.stringify(fp1), '浏览量 +1 不改变同步指纹');
db.increase(id, 'likes');
const fp2 = sync.fingerprint();
ok(JSON.stringify(fp1) === JSON.stringify(fp2), '点赞数 +1 不改变同步指纹');
ok(fs.existsSync(path.join(TMP, '.resources.stamp')), '内容指纹文件已生成');

console.log('\n【2】内容变化');
db.update(id, { title: (list[0].title || '') + '·改' });
const fp3 = sync.fingerprint();
ok(JSON.stringify(fp2) !== JSON.stringify(fp3), '改标题会改变同步指纹（管理端会刷新）');

console.log('\n【3】指纹本身');
ok(/^[0-9a-f]{40}$/.test(db.contentStamp(db.readAll())), '指纹是 40 位 sha1');

fs.rmSync(TMP, { recursive: true, force: true });
console.log('\n结果：' + pass + ' 通过 / ' + fail + ' 失败\n');
process.exit(fail ? 1 : 0);
