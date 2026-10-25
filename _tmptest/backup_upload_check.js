/**
 * 备份是否带上资源封面图（含路径越界防护）。隔离数据，不碰正式目录。
 * 跑： node _tmptest/backup_upload_check.js
 */
const fs = require('fs');
const os = require('os');
const path = require('path');

const ROOT = path.join(__dirname, '..');
const TMP = fs.mkdtempSync(path.join(os.tmpdir(), 'rs-bkup-'));
const DATA = path.join(TMP, 'data');
const UPLOADS = path.join(TMP, 'uploads');
fs.mkdirSync(DATA, { recursive: true });
fs.mkdirSync(path.join(UPLOADS, '2026-10'), { recursive: true });
fs.copyFileSync(path.join(ROOT, 'data', 'resources.json'), path.join(DATA, 'resources.json'));

process.env.DATA_DIR = DATA;
process.env.UPLOAD_DIR = UPLOADS;
process.env.UPLOAD_URL_PREFIX = '/uploads';

const backup = require('../server/backup');

let pass = 0, fail = 0;
const ok = (cond, name, extra) => {
  if (cond) { pass++; console.log('  ✅ ' + name); }
  else { fail++; console.log('  ❌ ' + name + (extra ? ' → ' + extra : '')); }
};

// 造一张被引用的图 + 一张没人用的图
const png = Buffer.from('89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000a49444154789c6360000002000100ffff03000006000557bfabd40000000049454e44ae426082', 'hex');
fs.writeFileSync(path.join(UPLOADS, '2026-10', 'used.png'), png);
fs.writeFileSync(path.join(UPLOADS, '2026-10', 'unused.png'), png);

const list = JSON.parse(fs.readFileSync(path.join(DATA, 'resources.json'), 'utf8'));
list[0].cover = '/uploads/2026-10/used.png';
fs.writeFileSync(path.join(DATA, 'resources.json'), JSON.stringify(list, null, 2));

console.log('\n【1】导出');
const bundle = backup.exportBundle();
ok(bundle.data.uploads && !!bundle.data.uploads['2026-10/used.png'], '被引用的封面进了备份');
ok(!bundle.data.uploads['2026-10/unused.png'], '没人引用的图不会塞进备份');
ok(bundle.counts.uploads === 1, '备份统计里有图片数量', String(bundle.counts.uploads));

console.log('\n【2】恢复');
fs.unlinkSync(path.join(UPLOADS, '2026-10', 'used.png'));
const r = backup.restoreBundle(bundle);
const restored = fs.readFileSync(path.join(UPLOADS, '2026-10', 'used.png'));
ok(restored.equals(png), '恢复后图片内容一致');
ok(r.counts.uploads === 1, '恢复结果里报告了图片数量');

console.log('\n【3】越界防护');
let blocked = false;
try {
  backup.validate({
    app: 'resource-share-site', version: 1,
    data: { resources: [], uploads: { '../evil.txt': { data: 'aGk=' } } }
  });
} catch (e) { blocked = /路径不合法/.test(e.message); }
ok(blocked, '备份里带 ../ 的图片路径会被拒绝');

fs.rmSync(TMP, { recursive: true, force: true });
console.log('\n结果：' + pass + ' 通过 / ' + fail + ' 失败\n');
process.exit(fail ? 1 : 0);
