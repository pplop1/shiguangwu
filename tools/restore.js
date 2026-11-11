#!/usr/bin/env node
/**
 * ============================================================
 *  离线恢复工具  tools/restore.js
 *
 *  为什么需要它：后台的「恢复」要先登录，而换服务器时新环境的后台密码
 *  可能是刚初始化的，甚至站点还没跑起来。这个脚本不依赖 HTTP 服务，
 *  直接在目标机器上跑一条命令就能把备份写回 data 目录。
 *
 *  用法：
 *    node tools/restore.js <备份文件.json>
 *    node tools/restore.js backup.json --data-dir /var/www/site/data
 *    node tools/restore.js backup.json --uploads /var/www/site/public/uploads
 *    node tools/restore.js backup.json --dry-run      # 只校验，不写任何文件
 *    node tools/restore.js backup.json --yes          # 跳过交互确认（脚本化）
 *
 *  ⚠️ 恢复会用备份覆盖目标 data 目录下的同名文件；
 *     覆盖前会自动把当前数据整份留档到 data/_restore-backup-<时间戳>/
 * ============================================================
 */

const fs = require('fs');
const path = require('path');
const readline = require('readline');

const ROOT = path.join(__dirname, '..');

/** 极简参数解析：支持 --k=v、--k v、--flag */
function parseArgs(argv) {
  const out = { _: [] };
  for (let i = 0; i < argv.length; i += 1) {
    const a = argv[i];
    if (!a.startsWith('--')) { out._.push(a); continue; }
    const eq = a.indexOf('=');
    if (eq > 0) {
      out[a.slice(2, eq)] = a.slice(eq + 1);
      continue;
    }
    const key = a.slice(2);
    const next = argv[i + 1];
    if (next && !next.startsWith('--')) { out[key] = next; i += 1; }
    else out[key] = true;
  }
  return out;
}

const opts = parseArgs(process.argv.slice(2));
const file = opts._[0];

function usage() {
  console.log(`
用法：node tools/restore.js <备份文件.json> [选项]

选项：
  --data-dir <目录>   目标数据目录（默认：项目下的 data/）
  --uploads <目录>    目标上传目录（默认：项目下的 public/uploads/）
  --dry-run           只校验备份并列出将要恢复的内容，不写任何文件
  --yes, -y           跳过确认（适合脚本 / 自动化迁移）

示例：
  node tools/restore.js ./backup-20261111-2330.json
  node tools/restore.js ./backup.json --data-dir D:/new-site/data --dry-run
`);
}

if (!file || opts.help) { usage(); process.exit(file ? 0 : 1); }

const DATA_DIR = path.resolve(opts['data-dir'] || path.join(ROOT, 'data'));
const UPLOAD_DIR = path.resolve(opts.uploads || path.join(ROOT, 'public', 'uploads'));

// ⚠️ 必须在 require 业务模块之前设置：backup / upload 在加载时就读取这两个环境变量
process.env.DATA_DIR = DATA_DIR;
process.env.UPLOAD_DIR = UPLOAD_DIR;

const backup = require(path.join(ROOT, 'server', 'backup'));
const FILES = backup.FILES;

const LABEL = Object.keys(FILES).reduce((acc, k) => {
  acc[k] = FILES[k].label;
  return acc;
}, {});

function mb(n) { return (n / 1024 / 1024).toFixed(2) + ' MB'; }
function line(t) { console.log(t); }
function step(n, total, text) { console.log(`\n[${n}/${total}] ${text}`); }

/** 目标目录是不是"全新环境"：目录不存在，或者没有任何业务数据文件 */
function isFreshEnv() {
  if (!fs.existsSync(DATA_DIR)) return true;
  return !Object.keys(FILES).some(k => fs.existsSync(path.join(DATA_DIR, FILES[k].file)));
}

async function confirm(question) {
  if (opts.yes || opts.y === true) return true;
  if (!process.stdin.isTTY) {
    line('  （非交互环境，未加 --yes 视为取消）');
    return false;
  }
  const rl = readline.createInterface({ input: process.stdin, output: process.stdout });
  const answer = await new Promise(resolve => rl.question(question, resolve));
  rl.close();
  return /^y(es)?$/i.test(String(answer).trim());
}

(async function main() {
  const abs = path.resolve(file);
  step(1, 4, '读取备份文件');
  if (!fs.existsSync(abs)) {
    line('  ✗ 文件不存在：' + abs);
    process.exit(1);
  }
  const size = fs.statSync(abs).size;
  if (size > 300 * 1024 * 1024) {
    line('  ✗ 文件过大（' + mb(size) + '），正常备份不会超过 300MB，请确认文件是否正确');
    process.exit(1);
  }
  let bundle;
  try {
    bundle = JSON.parse(fs.readFileSync(abs, 'utf8'));
  } catch (err) {
    line('  ✗ 不是合法的 JSON：' + err.message);
    process.exit(1);
  }
  line('  ✓ ' + path.basename(abs) + '（' + mb(size) + '）');

  step(2, 4, '校验备份内容');
  const dry = backup.restoreBundle(bundle, { dryRun: true });
  const counts = dry.counts || {};
  line('  ✓ 通过校验（' + (bundle.app || '?') + ' / schema v' + (bundle.version || 1) + '）');
  line('    站点名称：' + (bundle.siteName || '（未记录）'));
  line('    导出时间：' + (bundle.exportedAt || '（未记录）'));
  if (bundle.meta) {
    line('    导出环境：Node ' + (bundle.meta.node || '?') + ' / ' + (bundle.meta.platform || '?') +
      (bundle.meta.arch ? '/' + bundle.meta.arch : ''));
  }
  line('    数据规模：' + Object.keys(counts)
    .filter(k => counts[k])
    .map(k => (LABEL[k] || (k === 'uploads' ? '封面图' : k)) + ' ' + counts[k])
    .join(' · '));

  if (Array.isArray(bundle.integrity) && bundle.integrity.length) {
    line('    备份自带完整性提示：');
    bundle.integrity.forEach(w => line('      · ' + w));
  }

  step(3, 4, '检查目标环境');
  const fresh = isFreshEnv();
  line('  数据目录：' + DATA_DIR + (fresh ? '（全新环境）' : '（已有数据，将被覆盖）'));
  line('  上传目录：' + UPLOAD_DIR);

  if (dry.warnings && dry.warnings.length) {
    line('\n  ⚠️  引用完整性提示（不影响恢复，恢复后可能有个别资源显示为未分类）：');
    dry.warnings.forEach(w => line('     · ' + w));
  }
  if (dry.keyMismatch) {
    line('\n  ⚠️  这份备份来自另一台机器（AES 密钥不同）：');
    line('     · 管理员与用户仍可用原密码登录（密码是哈希，不依赖密钥）');
    line('     · 但后台「查看管理员密码」会失效，需要在新站重新设置一次密码');
  }
  if (fresh) {
    line('\n  提示：全新环境首次启动会自动生成默认分组 / 分类 / 网盘 / 设置，');
    line('        恢复会把这些默认数据一并替换成备份里的版本。');
  }

  if (opts['dry-run']) {
    step(4, 4, '仅校验（--dry-run），未写入任何文件');
    line('  ✓ 这份备份可以直接用于恢复');
    process.exit(0);
  }

  step(4, 4, '写入目标环境');
  if (!fresh) {
    const ok = await confirm('  这会覆盖 ' + DATA_DIR + ' 下的数据，继续？[y/N] ');
    if (!ok) { line('  已取消，未做任何修改'); process.exit(0); }
  }

  let result;
  try {
    result = backup.restoreBundle(bundle);
  } catch (err) {
    line('  ✗ 恢复失败：' + err.message);
    if (err.status === 400) line('    备份文件本身不合法，目标数据没有被修改。');
    else line('    已尝试回滚到恢复前的数据；如仍有异常，请用留档目录手动还原。');
    process.exit(1);
  }

  line('  ✓ 已恢复 ' + result.restored.length + ' 类数据');
  Object.keys(result.counts || {}).forEach(k => {
    if (result.counts[k]) line('    · ' + (LABEL[k] || (k === 'uploads' ? '封面图' : k)) + '：' + result.counts[k]);
  });
  if (result.backupDir) line('  ✓ 恢复前的数据已留档：' + path.join(DATA_DIR, result.backupDir));

  line('\n完成。接下来：');
  line('  1) 启动（或重启）站点：node server/server.js');
  line('  2) 用备份里的管理员账号登录后台，核对资源 / 分类 / 公告数量');
  line('  3) 打开几条资源详情，确认封面图能正常显示');
  if (result.keyMismatch) {
    line('  4) 在「后台 → 账号」重新设置一次后台密码（新机器密钥不同，旧密文解不开）');
  }
})().catch(err => {
  console.error('意外错误：', err && err.message ? err.message : err);
  process.exit(1);
});
