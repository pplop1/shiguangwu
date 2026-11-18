#!/usr/bin/env node
/**
 * 发版工具：给每次更新附上版本号
 *
 *   node deploy/bump-version.js patch "修了筛选器的一个小问题"
 *   node deploy/bump-version.js minor "新增版本更新页"
 *   node deploy/bump-version.js major "重构资源模型"
 *   node deploy/bump-version.js show              # 只看当前版本
 *
 * 做了什么：
 *   1. package.json 的 version 按语义化版本递增
 *   2. git commit（chore(release): vX.Y.Z - 说明）
 *   3. git tag vX.Y.Z
 *   4. 提示推送命令（不自动推，避免误操作）
 *
 * 版本号规则（本项目习惯：**默认只用 patch，小步走**）：
 *   patch  ← 日常都用这个          1.1.0 → 1.1.1 → 1.1.2 → 1.1.3
 *   minor  只有大版本里程碑才用     1.1.x → 1.2.0
 *   major  改数据结构、不兼容       1.x.x → 2.0.0
 */

const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');

const ROOT = path.join(__dirname, '..');
const PKG = path.join(ROOT, 'package.json');

function sh(args) {
  return execFileSync('git', args, { cwd: ROOT, encoding: 'utf8' }).trim();
}

function readVersion() {
  return String(JSON.parse(fs.readFileSync(PKG, 'utf8')).version || '0.0.0');
}

function writeVersion(v) {
  const pkg = JSON.parse(fs.readFileSync(PKG, 'utf8'));
  pkg.version = v;
  fs.writeFileSync(PKG, JSON.stringify(pkg, null, 2) + '\n', 'utf8');
}

function bump(cur, kind) {
  const parts = cur.split('.').map(n => parseInt(n, 10) || 0);
  while (parts.length < 3) parts.push(0);
  if (kind === 'major') return [parts[0] + 1, 0, 0].join('.');
  if (kind === 'minor') return [parts[0], parts[1] + 1, 0].join('.');
  return [parts[0], parts[1], parts[2] + 1].join('.');
}

const kind = String(process.argv[2] || '').toLowerCase();
const note = process.argv.slice(3).join(' ').trim();

if (kind === 'show' || !kind) {
  const cur = readVersion();
  let tag = '';
  try { tag = sh(['describe', '--tags', '--abbrev=0', '--match', 'v*']); } catch (e) { tag = '(还没打过 tag)'; }
  console.log('当前版本: v' + cur);
  console.log('最近 tag : ' + tag);
  console.log('\n用法: node deploy/bump-version.js <patch|minor|major> "这一版改了什么"');
  process.exit(0);
}

if (!['patch', 'minor', 'major'].includes(kind)) {
  console.error('未知类型: ' + kind + '（只支持 patch / minor / major / show）');
  process.exit(1);
}
if (!note) {
  console.error('请附上一句说明，它会写进提交信息与 tag 说明：\n' +
    '  node deploy/bump-version.js ' + kind + ' "这一版改了什么"');
  process.exit(1);
}

// 工作区必须干净，否则把无关改动一起提交了
let dirty = '';
try { dirty = sh(['status', '--porcelain']); } catch (e) { dirty = ''; }
if (dirty) {
  console.error('工作区有未提交改动，请先提交或 stash：\n' + dirty.split('\n').slice(0, 8).join('\n'));
  process.exit(1);
}

const before = readVersion();
const after = bump(before, kind);
writeVersion(after);

sh(['add', 'package.json']);
sh(['commit', '-m', 'chore(release): v' + after + ' - ' + note]);
sh(['tag', '-a', 'v' + after, '-m', 'v' + after + ' - ' + note]);

console.log('');
console.log('  ✅ 已发布 v' + after + '（原 v' + before + '）');
console.log('     提交: chore(release): v' + after + ' - ' + note);
console.log('     标签: v' + after);
console.log('');
console.log('  推送（含标签）:');
console.log('     git push && git push --tags');
console.log('');
console.log('  之后在后台「版本更新」页点检查更新，会看到 v' + after + '。');
