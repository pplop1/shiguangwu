/**
 * ============================================================
 *  版本检查与更新  server/update.js
 *
 *  思路：仓库只放「网站主体」，data/ 与 public/uploads/ 一直不在版本控制里。
 *  所以用 git 拉取新代码时，**数据文件根本不在更新范围内** —— 天然不会丢。
 *  更新前仍会额外备份一次 data/，并记录回滚点。
 *
 *  版本号 = git commit（短 SHA）。远端从 GitHub API 读，本地从 git HEAD 读。
 *  前提：部署时是 git clone 下来的（部署文档就是这么写的）。
 * ============================================================
 */

const fs = require('fs');
const os = require('os');
const path = require('path');
const https = require('https');
const { execFile } = require('child_process');

const config = require('./config');

const ROOT = path.join(__dirname, '..');
const DATA_DIR = process.env.DATA_DIR ? path.resolve(process.env.DATA_DIR) : path.join(ROOT, 'data');
const STATE_FILE = path.join(DATA_DIR, '.update-state.json');

/** 更新源：可在 config.js 覆盖 */
const REPO = String(config.updateRepo || 'pplop1/shiguangwu');
const BRANCH = String(config.updateBranch || 'main');

/* ------------------------------ 状态读写 ------------------------------ */

function readState() {
  try {
    return JSON.parse(fs.readFileSync(STATE_FILE, 'utf8')) || {};
  } catch (e) {
    return {};
  }
}

function writeState(patch) {
  const next = Object.assign(readState(), patch, { updatedAt: new Date().toISOString() });
  try {
    fs.mkdirSync(DATA_DIR, { recursive: true });
    fs.writeFileSync(STATE_FILE, JSON.stringify(next, null, 2), 'utf8');
  } catch (e) { /* 写不了就只影响"记住上次检查时间"，不影响功能 */ }
  return next;
}

/* ------------------------------ git 读取 ------------------------------ */

function git(args, timeoutMs) {
  return new Promise((resolve) => {
    execFile('git', args, {
      cwd: ROOT,
      timeout: timeoutMs || 15000,
      maxBuffer: 1024 * 512,
      // 禁止 git 在后台等待账号密码/主机确认输入，否则网页请求会卡到超时
      env: Object.assign({}, process.env, { GIT_TERMINAL_PROMPT: '0' })
    }, (err, stdout, stderr) => {
      resolve({ ok: !err, out: String(stdout || '').trim(), err: String(stderr || (err && err.message) || '').trim() });
    });
  });
}

/** 本地版本（短 SHA）；不是 git 仓库时返回空串 */
async function localVersion() {
  const r = await git(['rev-parse', '--short', 'HEAD'], 8000);
  return r.ok ? r.out : '';
}

/**
 * 完整版本信息：语义化版本号（package.json）+ 最近的版本 tag + 提交短 SHA。
 * 版本号是**给人看**的（v1.2.0），SHA 是**给机器比**的。
 */
async function versionInfo() {
  let pkgVersion = '';
  try {
    pkgVersion = String(JSON.parse(fs.readFileSync(path.join(ROOT, 'package.json'), 'utf8')).version || '');
  } catch (e) { /* 读不到就空着 */ }

  const tag = await git(['describe', '--tags', '--abbrev=0', '--match', 'v*'], 8000);
  const sha = await git(['rev-parse', '--short', 'HEAD'], 8000);
  // 当前提交是否正好在 tag 上（是则版本号就是发布版本，否则是 tag 之后的开发中版本）
  const exact = await git(['describe', '--tags', '--exact-match', '--match', 'v*'], 8000);

  return {
    version: pkgVersion ? 'v' + pkgVersion : '',
    tag: tag.ok ? tag.out.replace(/^v/, '') : '',
    exactTag: exact.ok ? exact.out.replace(/^v/, '') : '',
    sha: sha.ok ? sha.out : '',
    display: (pkgVersion ? 'v' + pkgVersion : '') +
      (sha.ok ? (pkgVersion ? ' · ' : '') + sha.out : '')
  };
}

/** 当前分支 */
async function currentBranch() {
  const r = await git(['rev-parse', '--abbrev-ref', 'HEAD'], 8000);
  return r.ok ? r.out : '';
}

/** 是否有未提交改动（有的话更新会拒绝，避免覆盖站长改过的代码） */
async function hasLocalChanges() {
  const r = await git(['status', '--porcelain', '--untracked-files=no'], 10000);
  return r.ok && r.out.length > 0;
}

/* ------------------------------ 远端查询 ------------------------------ */

function httpsJson(url, timeoutMs) {
  return new Promise((resolve) => {
    let done = false;
    const finish = (v) => { if (!done) { done = true; resolve(v); } };
    const headers = {
      // GitHub API 要求带 UA，否则 403
      'User-Agent': 'shiguangwu-update-check',
      'Accept': 'application/vnd.github+json'
    };
    // 私有仓库：未认证访问 API 会返回 404（不是 403），必须带 token
    const tk = String(process.env.GITHUB_TOKEN || process.env.UPDATE_TOKEN || '').trim();
    if (tk) headers['Authorization'] = 'Bearer ' + tk;

    const req = https.get(url, { timeout: timeoutMs || 9000, headers }, (res) => {
      let body = '';
      res.setEncoding('utf8');
      res.on('data', (d) => {
        body += d;
        if (body.length > 200 * 1024) { req.destroy(); finish({ ok: false, message: '响应过大' }); }
      });
      res.on('end', () => {
        if (res.statusCode !== 200) {
          let msg = 'HTTP ' + res.statusCode;
          try { const j = JSON.parse(body); if (j && j.message) msg += '：' + j.message; } catch (e) { /* 非 JSON */ }
          if (res.statusCode === 404) {
            msg += '（仓库可能已改私有：需要在服务器设置环境变量 GITHUB_TOKEN，' +
              '或把 config.js 的 updateRepo 改成正确的仓库）';
          }
          if (res.statusCode === 403) {
            msg += '（可能是 GitHub API 限流：未认证每小时 60 次）';
          }
          return finish({ ok: false, message: msg });
        }
        try { finish({ ok: true, data: JSON.parse(body) }); }
        catch (e) { finish({ ok: false, message: '更新源返回了非 JSON 内容' }); }
      });
    });
    req.on('timeout', () => { req.destroy(); finish({ ok: false, message: '连接更新源超时' }); });
    req.on('error', (e) => finish({ ok: false, message: '无法连接更新源：' + (e.code || e.message) }));
  });
}

/**
 * 远端最新提交 + 最新版本 tag。
 *
 * ⚠️ 优先用 `git ls-remote`：它走服务器上**已有的 SSH key**，
 *    私有仓库也能读，不需要 Personal Access Token，也不吃 GitHub API 限流。
 *    GitHub API 只作为兜底（公开仓库、或配了 GITHUB_TOKEN 的场景）。
 */
async function remoteInfo() {
  const heads = await git(['ls-remote', 'origin', 'refs/heads/' + BRANCH], 20000);
  if (heads.ok && heads.out) {
    const first = heads.out.split('\n').filter(Boolean)[0] || '';
    const sha = (first.split(/\s+/)[0] || '').slice(0, 12);

    // 版本 tag：取远端所有 v* 标签，按语义化版本比较取最大
    let tag = '';
    const tagsRes = await git(['ls-remote', '--tags', 'origin', 'v*'], 20000);
    if (tagsRes.ok && tagsRes.out) {
      const names = tagsRes.out.split('\n')
        .map(l => (l.split('refs/tags/')[1] || '').replace(/\^\{\}$/, '').trim())
        .filter(n => /^v\d/.test(n));
      const uniq = [...new Set(names)];
      if (uniq.length) {
        uniq.sort((a, b) => {
          const pa = a.replace(/^v/, '').split('.').map(Number);
          const pb = b.replace(/^v/, '').split('.').map(Number);
          for (let i = 0; i < 3; i += 1) {
            if ((pa[i] || 0) !== (pb[i] || 0)) return (pa[i] || 0) - (pb[i] || 0);
          }
          return 0;
        });
        tag = uniq[uniq.length - 1].replace(/^v/, '');
      }
    }

    // 提交说明：本地若已有 origin/<branch> 引用就直接读（不额外联网）
    let message = '';
    let author = '';
    let date = '';
    const log = await git(['log', '-1', '--format=%s%n%an%n%aI', 'origin/' + BRANCH], 8000);
    if (log.ok && log.out) {
      const parts = log.out.split('\n');
      message = String(parts[0] || '').slice(0, 200);
      author = String(parts[1] || '').slice(0, 60);
      date = String(parts[2] || '');
    }

    return { ok: true, sha, tag, message, author, date, source: 'git' };
  }

  // 兜底：GitHub API（公开仓库无需 token；私有仓库需 GITHUB_TOKEN）
  const r = await httpsJson('https://api.github.com/repos/' + REPO + '/commits/' + BRANCH);
  if (!r.ok) {
    return {
      ok: false,
      message: r.message + '（git ls-remote 也失败：' + (heads.err || '无输出').slice(0, 120) + '）'
    };
  }
  const d = r.data || {};
  const commit = d.commit || {};

  let latestTag = '';
  const tr = await httpsJson('https://api.github.com/repos/' + REPO + '/tags?per_page=10', 9000);
  if (tr.ok && Array.isArray(tr.data)) {
    const names = tr.data.map(x => String((x && x.name) || '')).filter(n => /^v\d/.test(n));
    if (names.length) {
      names.sort((a, b) => {
        const pa = a.replace(/^v/, '').split('.').map(Number);
        const pb = b.replace(/^v/, '').split('.').map(Number);
        for (let i = 0; i < 3; i += 1) {
          if ((pa[i] || 0) !== (pb[i] || 0)) return (pa[i] || 0) - (pb[i] || 0);
        }
        return 0;
      });
      latestTag = names[names.length - 1].replace(/^v/, '');
    }
  }

  return {
    ok: true,
    sha: String(d.sha || '').slice(0, 12),
    tag: latestTag,
    message: String((commit.message || '').split('\n')[0]).slice(0, 200),
    author: String((commit.author || {}).name || '').slice(0, 60),
    date: String((commit.author || {}).date || ''),
    source: 'api'
  };
}

/* ------------------------------ 检查版本 ------------------------------ */

/**
 * 检查是否有新版本。
 * @returns {Promise<{ok:boolean, hasUpdate:boolean, current:string, latest:string, ...}>}
 */
async function check() {
  const current = await localVersion();
  const ver = await versionInfo();
  const remote = await remoteInfo();

  const localDisplay = ver.display || current || '(未识别)';

  if (!remote.ok) {
    return {
      ok: false, hasUpdate: false,
      current: localDisplay,          // 失败时也要带版本号，不能只显示 commit
      currentVersion: ver.version,
      currentTag: ver.tag,
      currentSha: current,
      latest: '—',
      message: remote.message,
      hint: '服务器需要能访问 GitHub（git ls-remote 或 api.github.com）；离线环境可手动 git pull 更新。'
    };
  }

  const hasUpdate = !!current && remote.sha !== '' && !remote.sha.startsWith(current) && remote.sha !== current;
  writeState({ lastCheckAt: new Date().toISOString(), lastRemote: remote.sha });

  // 版本号展示：远端有 tag 用 tag，否则退回 commit
  const shortSha = String(remote.sha || '').slice(0, 7);
  const remoteDisplay = (remote.tag ? 'v' + remote.tag : '') +
    (shortSha ? (remote.tag ? ' · ' : '') + shortSha : '');

  return {
    ok: true,
    hasUpdate,
    current: localDisplay,
    currentVersion: ver.version,
    currentTag: ver.tag,
    currentSha: current,
    latest: remoteDisplay || remote.sha,
    latestVersion: remote.tag ? 'v' + remote.tag : '',
    latestSha: remote.sha,
    latestMessage: remote.message,
    latestAuthor: remote.author,
    latestDate: remote.date,
    repo: REPO,
    branch: BRANCH,
    isGitRepo: !!current
  };
}

/* ------------------------------ 环境能力 ------------------------------ */

/** 能否在网页里完成更新（需要 git 仓库 + 进程管理器） */
async function capabilities() {
  const branch = await currentBranch();
  const isGit = !!branch;
  const dirty = isGit ? await hasLocalChanges() : false;
  // PM2 会注入 pm_id；systemd 会注入 INVOCATION_ID
  const supervised = process.env.pm_id !== undefined || !!process.env.INVOCATION_ID ||
    !!process.env.SUPERVISOR_ENABLED;
  return { isGit, branch, dirty, supervised };
}

/* ------------------------------ 备份数据 ------------------------------ */

function stamp() {
  const d = new Date();
  const p = (n) => String(n).padStart(2, '0');
  return d.getFullYear() + p(d.getMonth() + 1) + p(d.getDate()) + '-' +
    p(d.getHours()) + p(d.getMinutes()) + p(d.getSeconds());
}

/**
 * 备份 data/ 里的数据文件到 data/_pre-update-<时间>/。
 *
 * ⚠️ 只复制**文件**，不递归目录：
 *    曾经用 fs.cpSync 递归复制整个 data/，遇到正在写入的 data/logs/ 会让进程
 *    直接原生崩溃（连 try/catch 都拦不住）。备份的意义是保住 JSON 数据，
 *    日志和上传图不在这个范围内，跳过即可。
 */
function backupData(label) {
  const dir = path.join(DATA_DIR, '_pre-update-' + (label || stamp()));
  fs.mkdirSync(dir, { recursive: true });
  let n = 0;
  let names = [];
  try { names = fs.readdirSync(DATA_DIR); } catch (e) { return { dir, count: 0 }; }
  for (const name of names) {
    if (name.startsWith('_pre-update-')) continue;
    // 数据文件（*.json）与隐藏配置（.secret.key / .resources.stamp 等）
    if (!/\.json$/i.test(name) && name.charAt(0) !== '.') continue;
    const src = path.join(DATA_DIR, name);
    try {
      const st = fs.statSync(src);
      if (!st.isFile()) continue;                    // 目录一律跳过
      if (st.size > 40 * 1024 * 1024) continue;      // 超大文件跳过
      fs.copyFileSync(src, path.join(dir, name));
      n += 1;
    } catch (e) { /* 单个文件失败不影响整体 */ }
  }
  return { dir, count: n };
}

/* ------------------------------ 执行更新 ------------------------------ */

/**
 * 拉取远端代码（多重回退）：
 *   1) 先用 origin 拉取，失败后短暂重试一次（SSH 偶发抖动很常见）；
 *   2) 再用 GitHub SSH 直连（服务器常用 SSH key）；
 *   3) 最后用 GitHub HTTPS（公开仓库无需凭据）。
 * 所有成功路径都会同步更新 refs/remotes/origin/<BRANCH>，后续 merge 与日志保持一致。
 */
async function fetchRemote() {
  const attempts = [];
  const refspec = '+refs/heads/' + BRANCH + ':refs/remotes/origin/' + BRANCH;
  const tryFetch = async (label, args, timeoutMs) => {
    const r = await git(args, timeoutMs || 20000);
    if (r.ok) return { ok: true, via: label };
    const detail = String(r.err || '无输出').replace(/\s+/g, ' ').slice(0, 180);
    attempts.push(label + '：' + detail);
    return null;
  };

  // 1) 原 remote（重试一次，覆盖 SSH 握手/网络瞬时失败）
  for (let i = 0; i < 2; i += 1) {
    const hit = await tryFetch(i === 0 ? 'origin' : 'origin-retry', ['fetch', 'origin', refspec], 20000);
    if (hit) return hit;
    if (i === 0) await new Promise((resolve) => setTimeout(resolve, 700));
  }

  // 2) 直连 GitHub SSH（不依赖 origin 是否被改坏）
  let hit = await tryFetch('github-ssh', ['fetch', 'git@github.com:' + REPO + '.git', refspec], 20000);
  if (hit) return hit;

  // 3) 公开仓库 HTTPS 兜底
  hit = await tryFetch('github-https', ['fetch', 'https://github.com/' + REPO + '.git', refspec], 20000);
  if (hit) return hit;

  return { ok: false, detail: attempts.join('；') };
}

/**
 * 拉取新代码。
 * 只动被 git 跟踪的文件（server/ public/ 等），data/ 与 uploads/ 不在其中。
 * @param {boolean} dryRun 只检查不落地
 */
async function apply(dryRun) {
  const caps = await capabilities();
  if (!caps.isGit) {
    return { ok: false, message: '当前目录不是 git 仓库，无法在网页内更新。请用 git clone 方式部署。' };
  }
  if (caps.dirty && !dryRun) {
    return { ok: false, message: '服务器上的代码有未提交的本地改动，为避免覆盖已拒绝更新。请先处理（git stash / commit）后再试。' };
  }

  const before = await localVersion();
  // 1) 备份数据（无论成败都先备份）
  let backup = null;
  try {
    backup = backupData();
  } catch (e) {
    return { ok: false, message: '备份数据失败，已中止更新：' + e.message };
  }

  if (dryRun) {
    return { ok: true, dryRun: true, before, backup, message: '演练完成（未改动任何文件）' };
  }

  // 2) fetch + 快进合并（多重回退，避免单次 SSH/网络抖动直接报「拉取失败」）
  const fetched = await fetchRemote();
  if (!fetched.ok) {
    return { ok: false, message: '拉取失败（已自动尝试多条线路）：' + fetched.detail, backup };
  }
  const pull = await git(['merge', '--ff-only', 'origin/' + BRANCH], 45000);
  if (!pull.ok) {
    return {
      ok: false,
      message: '合并失败（可能有本地改动冲突）：' + (pull.err || '').slice(0, 200),
      backup, before
    };
  }

  const after = await localVersion();

  // 3) 校验数据仍在
  let dataFiles = 0;
  try {
    dataFiles = fs.readdirSync(DATA_DIR).filter(n => n.endsWith('.json')).length;
  } catch (e) { /* ignore */ }

  writeState({ lastApplyAt: new Date().toISOString(), before, after, backup: backup && backup.dir });

  return {
    ok: true,
    before, after,
    changed: before !== after,
    backup: backup && backup.dir,
    dataFiles,
    needRestart: before !== after,
    supervised: caps.supervised,
    fetchedVia: fetched.via,
    message: before === after ? '已是最新版本' : '代码已更新（via ' + fetched.via + '）'
  };
}

/** 回滚到指定版本（默认回到上一次更新前） */
async function rollback(sha) {
  const target = String(sha || readState().before || '').trim();
  if (!/^[0-9a-f]{6,40}$/i.test(target)) {
    return { ok: false, message: '没有可用的回滚版本号' };
  }
  const caps = await capabilities();
  if (!caps.isGit) return { ok: false, message: '当前目录不是 git 仓库' };

  const backup = backupData('rollback-' + stamp());
  const r = await git(['reset', '--hard', target], 30000);
  if (!r.ok) return { ok: false, message: '回滚失败：' + (r.err || ''), backup: backup.dir };

  writeState({ lastRollbackAt: new Date().toISOString(), rolledBackTo: target });
  return { ok: true, to: target, backup: backup.dir, message: '已回滚到 ' + target };
}

module.exports = {
  check, apply, rollback, capabilities,
  localVersion, versionInfo, backupData, readState,
  REPO, BRANCH
};
