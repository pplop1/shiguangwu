/**
 * 备份 / 恢复单元自测（不碰正式数据）
 * 跑： node _tmptest/backup_restore_check.js
 * 做法：把 data/*.json 复制到临时目录，用 DATA_DIR 指过去再测。
 */
const fs = require('fs');
const os = require('os');
const path = require('path');
const crypto = require('crypto');

const ROOT = path.join(__dirname, '..');
const REAL_DATA = path.join(ROOT, 'data');
const TMP = fs.mkdtempSync(path.join(os.tmpdir(), 'rs-backup-'));

// 必须在 require 之前设置：模块加载时就会读 DATA_DIR
process.env.DATA_DIR = TMP;

const backup = require('../server/backup');

let pass = 0, fail = 0;
function ok(cond, name, extra) {
  if (cond) { pass++; console.log('  ✅ ' + name); }
  else { fail++; console.log('  ❌ ' + name + (extra ? ' → ' + extra : '')); }
}
function hashDir(dir) {
  const h = crypto.createHash('sha1');
  fs.readdirSync(dir).filter(f => f.endsWith('.json')).sort().forEach(f => {
    h.update(f);
    h.update(fs.readFileSync(path.join(dir, f)));
  });
  return h.digest('hex');
}

// 1) 准备隔离副本
fs.readdirSync(REAL_DATA).filter(f => f.endsWith('.json') && !f.includes('.bak.')).forEach(f => {
  fs.copyFileSync(path.join(REAL_DATA, f), path.join(TMP, f));
});
const realBefore = hashDir(REAL_DATA);

console.log('\n【1】导出');
const bundle = backup.exportBundle();
ok(bundle.app === 'resource-share-site', '备份带 app 标记');
ok(Array.isArray(bundle.data.resources), '资源是数组');
ok(bundle.data.admins.every(a => !('token' in a)), '管理员不含登录令牌');
ok(bundle.data.admins.every(a => !('passwordEnc' in a)), '管理员不含可逆密文');
ok(bundle.counts.resources === JSON.parse(fs.readFileSync(path.join(TMP, 'resources.json'), 'utf8')).length,
   '资源计数与文件一致');

console.log('\n【2】校验（非法包应被拒绝）');
const throws = fn => { try { fn(); return null; } catch (e) { return e; } };
ok(!!throws(() => backup.validate({})), '空对象被拒绝');
ok(!!throws(() => backup.validate({ app: 'x', data: {} })), '错误 app 被拒绝');
ok(!!throws(() => backup.validate({ app: 'resource-share-site', data: { resources: 'no' } })), 'resources 非数组被拒绝');
ok(!!throws(() => backup.validate({ app: 'resource-share-site', data: { resources: [{ id: 'a' }] } })), '资源缺标题被拒绝');

console.log('\n【3】恢复');
const newTitle = '恢复测试标题-' + Date.now();
bundle.data.resources[0].title = newTitle;
const result = backup.restoreBundle(bundle);
ok(result.restored.includes('resources'), '恢复包含 resources');
ok(fs.existsSync(path.join(TMP, result.backupDir)), '恢复前留档目录已创建');
ok(fs.existsSync(path.join(TMP, result.backupDir, 'resources.json')), '留档里有原资源文件');

const after = JSON.parse(fs.readFileSync(path.join(TMP, 'resources.json'), 'utf8'));
ok(after[0].title === newTitle, '资源标题已按备份写入', after[0].title);

const oldTitle = JSON.parse(fs.readFileSync(path.join(TMP, result.backupDir, 'resources.json'), 'utf8'))[0].title;
ok(oldTitle !== newTitle, '留档保留的是恢复前的内容', oldTitle);

console.log('\n【3b】中途失败要整体回滚');
const beforeRollback = JSON.parse(fs.readFileSync(path.join(TMP, 'resources.json'), 'utf8'))[0].title;
const badBundle = JSON.parse(JSON.stringify(bundle));
badBundle.data.resources[0].title = '这条不该被写进去';
const realCopy = fs.copyFileSync;
let swapSeen = 0;
fs.copyFileSync = function (src, dst) {
  if (String(src).indexOf('_restore-staging-') !== -1) {
    swapSeen += 1;
    if (swapSeen === 2) { const e = new Error('模拟写盘失败'); e.code = 'EIO'; throw e; }
  }
  return realCopy.apply(fs, arguments);
};
let rollbackErr = null;
try { backup.restoreBundle(badBundle); } catch (e) { rollbackErr = e; }
fs.copyFileSync = realCopy;
ok(!!rollbackErr && /回滚/.test(rollbackErr.message), '中途失败会抛错并说明已回滚', rollbackErr && rollbackErr.message);
const afterRollback = JSON.parse(fs.readFileSync(path.join(TMP, 'resources.json'), 'utf8'))[0].title;
ok(afterRollback === beforeRollback, '回滚后资源文件还是恢复前的内容', afterRollback);
ok(!fs.readdirSync(TMP).some(f => f.indexOf('_restore-staging-') === 0), '失败后不留下 staging 临时目录');

console.log('\n【4】正式数据未被改动');
ok(hashDir(REAL_DATA) === realBefore, '真实 data/ 内容哈希未变');

// 清理
fs.rmSync(TMP, { recursive: true, force: true });

console.log('\n结果：' + pass + ' 通过 / ' + fail + ' 失败\n');
process.exit(fail ? 1 : 0);
