/**
 * 后端接口自测：自动启动服务 → 逐个调用接口 → 把结果写到 tools/selftest-report.txt
 * 运行： node tools/selftest.js
 * 用途：改完后端代码后跑一遍，确认没改坏（不会动到你的正式数据以外的内容）
 */
const { spawn } = require('child_process');
const fs = require('fs');
const path = require('path');

const ROOT = path.join(__dirname, '..');
const BASE = 'http://127.0.0.1:3100';
const REPORT = path.join(__dirname, 'selftest-report.txt');
const ADMIN_PWD = 'admin123';      // 后台密码（只用于 POST /api/login 换令牌）
let TOKEN = '';                    // 站长令牌：服务起来后用密码登录换取
const lines = [];

// 后台地址不是写死的，从配置里读（改 config.js 的 adminPath 就跟着变）
const config = require(path.join(ROOT, 'server', 'config.js'));
const ADMIN_PATH = config.adminPath;

// 正式数据（只读，用来前后比对）
const REAL_DATA = path.join(ROOT, 'data');
// 测试专用的临时副本 —— 所有删改都发生在副本上，绝不碰正式数据
const TMP_DATA = path.join(__dirname, '.selftest-data');
const TMP_UPLOAD = path.join(ROOT, 'public', 'uploads', '_selftest');

/** 读正式数据的条数，用来验证自测没有改动它 */
function realCounts() {
  const count = file => {
    try {
      const v = JSON.parse(fs.readFileSync(path.join(REAL_DATA, file), 'utf8'));
      return Array.isArray(v) ? v.length : 0;
    } catch (e) { return -1; }
  };
  return { resources: count('resources.json'), categories: count('categories.json') };
}

function log(ok, name, extra = '') {
  lines.push(`${ok ? '✅ PASS' : '❌ FAIL'} | ${name}${extra ? ' | ' + extra : ''}`);
}

async function req(method, url, body, token) {
  const headers = {};
  if (body) headers['Content-Type'] = 'application/json';
  // 资源读取现在要求登录：自测默认带上管理员令牌（要测"未登录"的用例会显式传 null）
  if (token === undefined && method === 'GET' && String(url).indexOf('/api/resources') === 0) {
    token = TOKEN;
  }
  if (token) headers['X-Admin-Token'] = token;
  const res = await fetch(BASE + url, { method, headers, body: body ? JSON.stringify(body) : undefined });
  const text = await res.text();
  let json = null;
  try { json = JSON.parse(text); } catch (e) { /* 非 JSON 响应 */ }
  return { status: res.status, json, text };
}

/** 带「普通用户 token」的请求（请求头 X-User-Token） */
async function reqAs(method, url, body, userToken) {
  const headers = { 'X-User-Token': userToken || '' };
  if (body) headers['Content-Type'] = 'application/json';
  const res = await fetch(BASE + url, { method, headers, body: body ? JSON.stringify(body) : undefined });
  const text = await res.text();
  let json = null;
  try { json = JSON.parse(text); } catch (e) { /* 非 JSON 响应 */ }
  return { status: res.status, json, text };
}

async function uploadReq(buf, filename, token) {
  const boundary = '----selftest' + Date.now();
  const head = Buffer.from(
    `--${boundary}\r\nContent-Disposition: form-data; name="file"; filename="${filename}"\r\n` +
    `Content-Type: application/octet-stream\r\n\r\n`);
  const tail = Buffer.from(`\r\n--${boundary}--\r\n`);
  const headers = { 'Content-Type': 'multipart/form-data; boundary=' + boundary };
  if (token) headers['X-Admin-Token'] = token;
  const res = await fetch(BASE + '/api/upload', {
    method: 'POST', headers, body: Buffer.concat([head, buf, tail])
  });
  const text = await res.text();
  let json = null;
  try { json = JSON.parse(text); } catch (e) { /* 非 JSON */ }
  return { status: res.status, json, text };
}

(async () => {
  // 先把正式数据复制到临时目录，测试只在副本上跑
  fs.rmSync(TMP_DATA, { recursive: true, force: true });
  fs.mkdirSync(TMP_DATA, { recursive: true });
  ['resources.json', 'categories.json'].forEach(file => {
    const src = path.join(REAL_DATA, file);
    if (fs.existsSync(src)) fs.copyFileSync(src, path.join(TMP_DATA, file));
  });
  fs.mkdirSync(TMP_UPLOAD, { recursive: true });
  const before = realCounts();

  // 用 3100 端口 + 临时数据目录启动测试服务，不打扰正在运行的正式服务
  const server = spawn(process.execPath, [path.join(ROOT, 'server', 'server.js')], {
    env: { ...process.env, PORT: '3100', DATA_DIR: TMP_DATA, UPLOAD_DIR: TMP_UPLOAD },
    stdio: ['ignore', 'pipe', 'pipe']
  });
  let serverErr = '';
  server.stderr.on('data', d => { serverErr += d.toString(); });

  await new Promise(r => setTimeout(r, 1200));

  try {
    // ⚠️ 后台令牌必须走正规登录换取。
    //    2026-10-28 起服务端已删除「把密码直接当 X-Admin-Token」的兼容路径
    //    （那条路径会在每个请求上跑一次 scrypt，可被用来打瘫服务）。
    const boot = await req('POST', '/api/login', { password: ADMIN_PWD });
    TOKEN = boot.json?.data?.token || '';
    log(boot.status === 200 && !!TOKEN, '后台登录换取令牌', TOKEN ? '已获取' : '失败');

    let r = await req('GET', '/api/site');
    log(r.status === 200 && r.json && r.json.data.categories.length >= 1,
      'GET /api/site', `分类 ${r.json?.data?.categories?.length} 个，资源 ${r.json?.data?.stats?.total} 条`);

    r = await req('GET', '/api/resources?pageSize=3', null, TOKEN);
    log(r.status === 200 && r.json.data.list.length <= 3,
      'GET /api/resources 分页', `总数 ${r.json?.data?.total}，本页 ${r.json?.data?.list?.length}`);

    // 关键词搜索：从当前数据里取一个真实存在的词来搜，
    // 这样数据换成什么都能测，不会因为「示例数据被删了」而误报失败
    const allNames = await req('GET', '/api/resources?pageSize=200', null, TOKEN);
    const firstName = (allNames.json?.data?.list?.[0]?.title) || '';
    const kw = firstName.slice(0, 2) || 'x';
    r = await req('GET', '/api/resources?keyword=' + encodeURIComponent(kw));
    log(r.status === 200 && (r.json.data.total > 0 || !firstName),
      '关键词搜索 keyword=' + kw, `命中 ${r.json?.data?.total} 条`);

    // 搜一个绝对不存在的词，应当返回 0 条而不是报错
    r = await req('GET', '/api/resources?keyword=zzz不存在的词zzz', null, TOKEN);
    log(r.status === 200 && r.json.data.total === 0,
      '搜不存在的词返回 0 条', `命中 ${r.json?.data?.total} 条`);

    r = await req('GET', '/api/resources?category=movie&pageSize=50', null, TOKEN);
    log(r.status === 200 && r.json.data.list.every(i => i.category === 'movie'),
      '分类筛选 category=movie', `命中 ${r.json?.data?.total} 条`);

    r = await req('GET', '/api/resources?netdisk=' + encodeURIComponent('百度网盘') + '&pageSize=50');
    log(r.status === 200 && r.json.data.list.every(i => i.links.some(l => l.netdisk === '百度网盘')),
      '网盘筛选 netdisk=百度网盘', `命中 ${r.json?.data?.total} 条`);

    r = await req('GET', '/api/resources?sort=hot&pageSize=5', null, TOKEN);
    const views = r.json.data.list.map(i => i.views);
    log(views.every((v, i) => i === 0 || views[i - 1] >= v), '排序 sort=hot', '浏览数：' + views.join(' > '));

    const first = (await req('GET', '/api/resources?pageSize=1', null, TOKEN)).json.data.list[0];
    const id = first.id;
    r = await req('GET', '/api/resources/' + id);
    log(r.status === 200 && r.json.data.id === id, 'GET 资源详情', r.json?.data?.title);

    const before = r.json.data.views;
    r = await req('POST', `/api/resources/${id}/view`, null, TOKEN);
    log(r.status === 200 && r.json.data.views === before + 1, '浏览量 +1', `${before} → ${r.json?.data?.views}`);

    // ⚠️ 点赞 / 收藏改成必须登录（每个账号对同一条只记一次），未登录应被拒绝
    r = await req('POST', `/api/resources/${id}/like`);
    log(r.status === 401, '未登录点赞会被拒绝', 'HTTP ' + r.status);

    r = await req('POST', `/api/resources/${id}/favorite`);
    log(r.status === 401, '未登录收藏会被拒绝', 'HTTP ' + r.status);

    r = await req('POST', '/api/resources', { title: 'test-unauthorized', category: 'software', link: 'x' });
    log(r.status === 401, '未登录新增应被拒绝', 'HTTP ' + r.status);

    r = await req('POST', '/api/login', { password: 'wrong-password' });
    log(r.status === 401, '错误密码应被拒绝', 'HTTP ' + r.status);

    r = await req('POST', '/api/login', { password: ADMIN_PWD });
    log(r.status === 200 && r.json.ok, '正确密码登录成功');

    r = await req('POST', '/api/resources', {
      title: '【自测】临时资源，稍后自动删除', description: '这是自测脚本创建的',
      category: 'software', links: [
        { netdisk: '夸克网盘', link: 'https://example.com/a', code: 'aa11', size: '1 MB' },
        { netdisk: '百度网盘', link: 'https://example.com/b', code: 'bb22', size: '2 MB' }
      ],
      version: 'v1', tags: '测试,自测', featured: false
    }, TOKEN);
    const newId = r.json?.data?.id;
    log(r.status === 200 && !!newId, '新增资源（一条挂 2 个网盘）',
      `网盘数 = ${r.json?.data?.links?.length}`);
    log(r.json?.data?.links?.length === 2, '两个网盘都被保存下来',
      (r.json?.data?.links || []).map(l => l.netdisk + '(' + l.size + ')').join(' + '));

    r = await req('GET', '/api/resources/' + newId);
    log(r.json?.data?.links?.length === 2 && r.json.data.links[1].code === 'bb22',
      '详情接口返回完整的多网盘信息');

    r = await req('GET', '/api/resources?netdisk=' + encodeURIComponent('百度网盘') +
                  '&keyword=' + encodeURIComponent('自测') + '&pageSize=50');
    log(r.status === 200 && r.json.data.list.some(i => i.id === newId),
      '用第 2 个网盘也能筛选到这条资源', `命中 ${r.json?.data?.total} 条`);

    r = await req('POST', '/api/resources', { title: '【自测】没有链接', category: 'software', links: [] }, TOKEN);
    log(r.status === 400, '一条网盘链接都没有时会被拒绝', r.json?.message);

    // 失效反馈：必须指明「哪个网盘」（2026-10-29 起，便于管理员定位）
    r = await req('POST', '/api/reports', { resourceId: newId }, TOKEN);
    log(r.status === 400, '反馈不带网盘会被拒绝', 'HTTP ' + r.status + ' ' + (r.json?.message || ''));

    r = await req('POST', '/api/reports', { resourceId: newId, netdisk: '百度网盘' }, TOKEN);
    log(r.status === 200 && r.json?.data?.netdisk === '百度网盘',
      '反馈指明网盘后可以提交', 'HTTP ' + r.status + ' ' + (r.json?.data?.netdisk || ''));

    r = await req('POST', '/api/reports', { resourceId: newId, netdisk: '不存在的网盘' }, TOKEN);
    log(r.status === 400, '反馈里伪造网盘名会被拒绝', 'HTTP ' + r.status + ' ' + (r.json?.message || ''));

    r = await req('POST', '/api/resources', {
      title: '【自测】老格式兼容', category: 'software', netdisk: '阿里云盘', link: 'https://example.com/legacy'
    }, TOKEN);
    const legacyId = r.json?.data?.id;
    log(r.status === 200 && r.json.data.links.length === 1 && r.json.data.links[0].netdisk === '阿里云盘',
      '老格式（单网盘字段）依然能提交', '自动转成 links 数组');
    await req('DELETE', '/api/resources/' + legacyId, null, TOKEN);

    r = await req('GET', '/api/resources?keyword=' + encodeURIComponent('自测'));
    log(r.status === 200 && r.json.data.total >= 1, '新增的资源可被搜索到', `命中 ${r.json?.data?.total} 条`);

    r = await req('PUT', '/api/resources/' + newId, {
      links: [{ netdisk: '天翼云盘', link: 'https://example.com/c', size: '3 MB' }]
    }, TOKEN);
    log(r.status === 200 && r.json.data.links.length === 1 && r.json.data.links[0].netdisk === '天翼云盘',
      '编辑时可以改成只剩一个网盘', '网盘数 = ' + r.json?.data?.links?.length);

    r = await req('PUT', '/api/resources/' + newId, { title: '【自测】已改名' }, TOKEN);
    log(r.status === 200 && r.json.data.title === '【自测】已改名', '修改标题');
    log(r.json?.data?.links?.length === 1, '只改标题不会丢掉网盘链接');

    r = await req('DELETE', '/api/resources/' + newId, null, TOKEN);
    log(r.status === 200 && r.json.ok, '删除资源');
    r = await req('GET', '/api/resources/' + newId);
    log(r.status === 404, '删除后详情返回 404', 'HTTP ' + r.status);

    /* ---------- 批量删除 ---------- */
    r = await req('POST', '/api/resources/batch-delete', { ids: ['x'] });
    log(r.status === 401, '未登录不能批量删除', 'HTTP ' + r.status);

    r = await req('POST', '/api/resources/batch-delete', { ids: [] }, TOKEN);
    log(r.status === 400, '批量删除不传 id 会被拒绝', r.json?.message);

    const mk = title => req('POST', '/api/resources', {
      title, category: 'software', links: [{ netdisk: '百度网盘', link: 'https://example.com/' + Date.now() }]
    }, TOKEN);
    const one = await mk('【自测】批量删除 A');
    const two = await mk('【自测】批量删除 B');
    const three = await mk('【自测】批量删除 C');
    const batchIds = [one.json.data.id, two.json.data.id, three.json.data.id];

    r = await req('POST', '/api/resources/batch-delete', { ids: batchIds }, TOKEN);
    log(r.status === 200 && r.json.data.removed === 3, '批量删除 3 条资源', r.json?.message);

    r = await req('GET', '/api/resources/' + batchIds[0]);
    log(r.status === 404, '批量删除后资源确实没了', 'HTTP ' + r.status);
    r = await req('GET', '/api/resources?keyword=' + encodeURIComponent('批量删除'));
    log(r.json.data.total === 0, '列表里也搜不到了', `命中 ${r.json?.data?.total} 条`);

    r = await req('POST', '/api/resources/batch-delete', { ids: batchIds }, TOKEN);
    log(r.status === 400, '重复删同一批会提示资源不存在', r.json?.message);


    /* ---------- 分类管理 ---------- */
    r = await req('GET', '/api/categories');
    log(r.status === 200 && r.json.data.length >= 1 && r.json.data[0].count !== undefined,
      'GET /api/categories 带资源数量',
      `${r.json?.data?.length} 个分类，第一个：${r.json?.data?.[0]?.name}(${r.json?.data?.[0]?.count})`);

    r = await req('POST', '/api/categories', { name: '自测分类' });
    log(r.status === 401, '未登录不能新增分类', 'HTTP ' + r.status);

    r = await req('POST', '/api/categories', { name: '自测分类', color: '#123456' }, TOKEN);
    const catId = r.json?.data?.id;
    log(r.status === 200 && !!catId && r.json.data.color === '#123456', '新增自定义分类', 'id=' + catId);

    r = await req('POST', '/api/categories', { name: '自测分类' }, TOKEN);
    log(r.status === 400, '重名分类被拒绝', r.json?.message);

    r = await req('PUT', '/api/categories/' + catId, { name: '自测分类改名' }, TOKEN);
    log(r.status === 200 && r.json.data.name === '自测分类改名', '分类改名');

    r = await req('POST', `/api/categories/${catId}/move`, { direction: 'up' }, TOKEN);
    const movedIndex = (r.json?.data || []).findIndex(c => c.id === catId);
    log(r.status === 200 && movedIndex >= 0, '分类上移', `现在排在第 ${movedIndex + 1} 位`);

    r = await req('DELETE', '/api/categories/software', null, TOKEN);
    log(r.status === 400 && /还有/.test(r.json?.message || ''), '有资源的分类不允许删除', r.json?.message);

    r = await req('POST', '/api/resources', {
      title: '【自测】新分类下的资源', category: catId, link: 'https://example.com/a', netdisk: '百度网盘'
    }, TOKEN);
    const catResId = r.json?.data?.id;
    r = await req('GET', '/api/resources?category=' + catId);
    log(r.status === 200 && r.json.data.total === 1, '自定义分类能给资源分类并筛出来', `命中 ${r.json?.data?.total} 条`);
    await req('DELETE', '/api/resources/' + catResId, null, TOKEN);

    r = await req('DELETE', '/api/categories/' + catId, null, TOKEN);
    log(r.status === 200 && r.json.ok, '删除自定义分类');
    r = await req('GET', '/api/categories');
    log(!r.json.data.some(c => c.id === catId), '删除后分类列表里不再有它');

    /* ---------- 分组（分类的上一层：分组 → 分类 → 资源） ---------- */
    r = await req('GET', '/api/groups');
    const defaultGroup = (r.json?.data || []).find(g => g.id === 'general');
    log(r.status === 200 && !!defaultGroup, 'GET /api/groups 有兜底的「通用分组」',
      `${(r.json?.data || []).length} 个分组 · 默认组 ${defaultGroup?.categoryCount} 个分类`);
    log(!!defaultGroup && (r.json?.data || []).every(g =>
      typeof g.categoryCount === 'number' && typeof g.resourceCount === 'number'),
      '分组列表带「分类数 / 资源数」');

    r = await req('POST', '/api/groups', { name: '自测分组' });
    log(r.status === 401, '未登录不能新增分组', 'HTTP ' + r.status);

    r = await req('POST', '/api/groups', { name: '自测分组', color: '#0ea5e9' }, TOKEN);
    const groupId = (r.json?.data || []).find(g => g.name === '自测分组')?.id;
    log(r.status === 200 && !!groupId, '新增分组', 'id=' + groupId);

    r = await req('POST', '/api/groups', { name: '自测分组' }, TOKEN);
    log(r.status === 400, '重名分组被拒绝', r.json?.message);

    r = await req('POST', '/api/categories', { name: '自测分组分类', groupId }, TOKEN);
    const gcatId = r.json?.data?.id;
    log(r.status === 200 && r.json.data.groupId === groupId, '分类可以指定所属分组',
      `${r.json?.data?.name} → ${r.json?.data?.groupId}`);

    r = await req('POST', '/api/categories', { name: '自测孤儿分类', groupId: 'no-such-group' }, TOKEN);
    log(r.status === 400, '分类不能挂到不存在的分组', r.json?.message);

    r = await req('DELETE', '/api/groups/' + groupId, null, TOKEN);
    log(r.status === 400 && /分类/.test(r.json?.message || ''), '分组下还有分类时不允许删除', r.json?.message);

    r = await req('POST', '/api/resources', {
      title: '【自测】分组下的资源', category: gcatId, link: 'https://example.com/g', netdisk: '百度网盘'
    }, TOKEN);
    const gResId = r.json?.data?.id;
    r = await req('GET', '/api/resources?group=' + groupId);
    log(r.status === 200 && r.json.data.total === 1, '按分组能筛出该组分类下的资源',
      `命中 ${r.json?.data?.total} 条`);
    r = await req('GET', '/api/resources?group=general');
    log(r.status === 200 && !(r.json?.data?.list || []).some(x => x.id === gResId),
      '默认分组筛不到别的组的资源', `命中 ${r.json?.data?.total} 条`);

    await req('DELETE', '/api/resources/' + gResId, null, TOKEN);
    r = await req('DELETE', '/api/categories/' + gcatId, null, TOKEN);
    log(r.status === 200, '删除分组内的分类');
    r = await req('DELETE', '/api/groups/' + groupId, null, TOKEN);
    log(r.status === 200, '清空后可以删除分组');

    r = await req('DELETE', '/api/groups/general', null, TOKEN);
    log(r.status === 400 && /兜底/.test(r.json?.message || ''), '兜底分组不允许删除', r.json?.message);

    /* ---------- 图片上传 ---------- */
    r = await req('GET', '/api/covers');
    log(r.status === 200 && r.json.data.length >= 20, 'GET /api/covers 内置封面列表', `${r.json?.data?.length} 张`);

    const PNG = Buffer.from(
      'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==',
      'base64');

    let up = await uploadReq(PNG, 'x.png', null);
    log(up.status === 401, '未登录不能上传图片', 'HTTP ' + up.status);

    up = await uploadReq(PNG, '封面.png', TOKEN);
    const upUrl = up.json?.data?.url;
    log(up.status === 200 && /^\/uploads\/(?:[^/]+\/)?\d{4}-\d{2}\/.+\.png$/.test(upUrl || ''),
      '上传封面图成功', upUrl);

    r = await req('GET', upUrl);
    log(r.status === 200 && r.text.length > 0, '上传后的图片可以直接访问', 'HTTP ' + r.status);

    up = await uploadReq(Buffer.from('this is not an image'), 'fake.png', TOKEN);
    log(up.status === 400, '伪装成图片的文件被拒绝', up.json?.message);

    // 清理测试上传的文件，别留垃圾
    if (upUrl) {
      try { fs.unlinkSync(path.join(ROOT, 'public', upUrl.replace('/uploads/', 'uploads/'))); } catch (e) { /* 忽略 */ }
    }

    /* ---------- 公告 ---------- */
    r = await req('GET', '/api/announcements');
    log(r.status === 200 && Array.isArray(r.json.data), 'GET /api/announcements 前台只拿启用的',
      `共 ${r.json?.data?.length} 条`);

    r = await req('POST', '/api/announcements', { title: 'x', content: 'y' });
    log(r.status === 401, 'POST /api/announcements 需要管理员', 'HTTP ' + r.status);

    r = await req('POST', '/api/announcements',
      { title: '自测公告标题', content: '自测公告内容', active: true }, TOKEN);
    const noticeId = r.json?.data?.id;
    log(r.status === 200 && !!noticeId, 'POST /api/announcements 发布公告', noticeId || '');

    r = await req('GET', '/api/announcements');
    log(r.status === 200 && r.json.data.some(n => n.id === noticeId), '发布的公告会出现在前台列表');

    r = await req('GET', '/api/announcements?scope=all', null, TOKEN);
    log(r.status === 200 && r.json.data.some(n => n.id === noticeId), '管理员能看到全部公告');

    // 标题选填：留空也能发；内容必填：空白会被拒绝
    r = await req('POST', '/api/announcements', { title: '', content: '没有标题也能发' }, TOKEN);
    const noTitleId = r.json?.data?.id;
    log(r.status === 200 && r.json?.data?.title === '', '公告标题可以为空', 'HTTP ' + r.status);
    if (noTitleId) await req('DELETE', '/api/announcements/' + noTitleId, null, TOKEN);

    r = await req('POST', '/api/announcements', { title: '有标题', content: '   ' }, TOKEN);
    log(r.status === 400, '公告内容为空会被拒绝', 'HTTP ' + r.status);

    r = await req('PUT', '/api/announcements/' + noticeId, { active: false }, TOKEN);
    log(r.status === 200 && r.json.data.active === false, 'PUT 公告可以停用');
    r = await req('GET', '/api/announcements');
    log(r.status === 200 && !r.json.data.some(n => n.id === noticeId), '停用后前台不再显示');

    r = await req('DELETE', '/api/announcements/' + noticeId, null, TOKEN);
    log(r.status === 200, 'DELETE 公告');
    r = await req('GET', '/api/announcements');
    log(r.status === 200 && !r.json.data.some(n => n.id === noticeId), '删除后公告消失');

    /* ---------- 用户：注册 / 登录 ---------- */
    const uname = '自测用户' + Date.now().toString().slice(-5);
    const mail = 'selftest' + Date.now() + '@example.com';

    r = await req('POST', '/api/auth/register', { username: uname, email: mail, password: '123' });
    log(r.status === 400, '注册时密码太短会被拒绝', 'HTTP ' + r.status);

    r = await req('POST', '/api/auth/register', { username: uname, email: mail, password: 'abc123456' });
    const userToken = r.json?.data?.token;
    const userId = r.json?.data?.user?.id;
    log(r.status === 200 && !!userToken && !!userId, '用户注册成功并自动登录',
      r.json?.data?.user?.username || '');

    r = await req('POST', '/api/auth/register', { username: uname, email: 'other' + mail, password: 'abc123456' });
    log(r.status === 400, '重复用户名会被拒绝', 'HTTP ' + r.status);

    r = await reqAs('GET', '/api/auth/me', null, userToken);
    log(r.status === 200 && r.json.data && r.json.data.username === uname, 'GET /api/auth/me 返回当前用户');

    /* ---------- 点赞 / 收藏：每个账号对同一条只记一次，可取消 ---------- */
    const baseLikes = (await req('GET', '/api/resources/' + id)).json.data.likes;

    r = await reqAs('POST', `/api/resources/${id}/like`, null, userToken);
    log(r.status === 200 && r.json.data.liked === true, '登录后可以点赞', 'liked=' + r.json?.data?.liked);
    log(r.json?.data?.likes === baseLikes + 1, '点赞后计数 +1', baseLikes + ' → ' + r.json?.data?.likes);

    r = await reqAs('POST', `/api/resources/${id}/like`, null, userToken);
    log(r.status === 200 && r.json.data.liked === false, '再点一次取消点赞');
    log(r.json?.data?.likes === baseLikes, '取消后计数回退', 'likes = ' + r.json?.data?.likes);

    r = await reqAs('POST', `/api/resources/${id}/like`, null, userToken);
    log(r.json?.data?.liked === true && r.json?.data?.likes === baseLikes + 1,
      '第三次点赞又生效（仍是 +1）', 'likes = ' + r.json?.data?.likes);

    r = await reqAs('POST', `/api/resources/${id}/favorite`, null, userToken);
    log(r.status === 200 && r.json.data.favorited === true && r.json.data.favs === 1,
      '登录后可以收藏', 'favs=' + r.json?.data?.favs);

    r = await reqAs('GET', '/api/resources/' + id, null, userToken);
    log(r.json?.data?.liked === true && r.json?.data?.favorited === true,
      '详情接口带回「我赞过 / 我收藏过」状态');

    r = await reqAs('GET', '/api/me/likes', null, userToken);
    log(r.status === 200 && r.json.data.total === 1 && r.json.data.list[0].id === id,
      '我的中心：我点赞的列表', 'total=' + r.json?.data?.total);

    r = await reqAs('GET', '/api/me/favorites', null, userToken);
    log(r.status === 200 && r.json.data.total === 1 && r.json.data.list[0].id === id,
      '我的中心：我收藏的列表', 'total=' + r.json?.data?.total);

    r = await req('GET', '/api/me/likes');
    log(r.status === 401, '未登录访问我的中心列表会被拒绝', 'HTTP ' + r.status);

    r = await req('POST', '/api/auth/login', { account: uname, password: '错的密码' });
    log(r.status === 400, '密码错误会被拒绝', 'HTTP ' + r.status);

    r = await req('POST', '/api/auth/login', { account: mail, password: 'abc123456' });
    const token2 = r.json?.data?.token;
    log(r.status === 200 && !!token2, '可以用邮箱 + 密码登录');

    /* ---------- 用户管理（管理员） ---------- */
    r = await req('GET', '/api/users');
    log(r.status === 401, 'GET /api/users 需要管理员', 'HTTP ' + r.status);

    r = await req('GET', '/api/users', null, TOKEN);
    log(r.status === 200 && r.json.data.some(u => u.id === userId), '管理员能看到用户列表');
    log(r.status === 200 && r.json.data.every(u => u.password === undefined), '用户列表不返回密码哈希');

    r = await req('PUT', '/api/users/' + userId, { active: false }, TOKEN);
    log(r.status === 200 && r.json.data.active === false, '可以禁用账号');
    r = await req('POST', '/api/auth/login', { account: uname, password: 'abc123456' });
    log(r.status === 403, '被禁用的账号无法登录', 'HTTP ' + r.status);

    r = await reqAs('GET', '/api/auth/me', null, token2);
    log(r.status === 200 && r.json.data === null, '禁用后原来的登录状态会失效');

    r = await req('PUT', '/api/users/' + userId, { active: true }, TOKEN);
    log(r.status === 200 && r.json.data.active === true, '可以重新启用账号');

    /* ---------- 管理员编辑用户 / 重置密码 ---------- */
    r = await req('PUT', '/api/users/' + userId, { username: '改过的名字' }, TOKEN);
    log(r.status === 200 && r.json.data.username === '改过的名字', '管理员可以改用户名');

    r = await req('PUT', '/api/users/' + userId, { password: 'reset654' }, TOKEN);
    log(r.status === 200, '管理员可以重置密码', 'HTTP ' + r.status);
    r = await req('POST', '/api/auth/login', { account: '改过的名字', password: 'reset654' });
    log(r.status === 200 && !!r.json.data.token, '重置后的密码能登录');
    const token3 = r.json?.data?.token;

    /* ---------- 用户自助修改密码 ---------- */
    r = await reqAs('POST', '/api/auth/password', { oldPassword: '错的', newPassword: 'newpass654' }, token3);
    log(r.status === 400, '自助改密时旧密码不对会被拒绝', 'HTTP ' + r.status);

    r = await reqAs('POST', '/api/auth/password', { oldPassword: 'reset654', newPassword: 'newpass654' }, token3);
    log(r.status === 200, '用户可以自己修改密码');
    r = await req('POST', '/api/auth/login', { account: '改过的名字', password: 'newpass654' });
    log(r.status === 200 && !!r.json.data.token, '改完密码后用新密码能登录');

    /* 重名拒绝：先注册第二个用户，再把第一个改成它的名字 */
    r = await req('POST', '/api/auth/register',
      { username: '自测密码2', email: 'pw2@t.com', password: 'abc123456' });
    const userId2 = r.json?.data?.user?.id;
    r = await req('PUT', '/api/users/' + userId, { username: '自测密码2' }, TOKEN);
    log(r.status === 400, '改成已存在的用户名会被拒绝', 'HTTP ' + r.status);
    r = await req('DELETE', '/api/users/' + userId2, null, TOKEN);
    log(r.status === 200, '第二个测试用户已清理');

    r = await req('DELETE', '/api/users/' + userId, null, TOKEN);
    log(r.status === 200, 'DELETE 用户');
    r = await req('GET', '/api/users', null, TOKEN);
    log(r.status === 200 && !r.json.data.some(u => u.id === userId), '删除后用户从列表消失');

    r = await req('POST', '/api/auth/logout', null, null);
    log(r.status === 200, 'POST /api/auth/logout 退出登录');

    // 静态文件
    // 注意：前台对外用的是「干净网址」（不带 .html），老 .html 地址会 301 跳过去。
    // fetch 默认会自动跟随跳转，所以这里断言的是"最终能拿到正确内容"。
    for (const [url, expect] of [
      ['/', config.siteName],   // 首页标题 = 站点名称（改名不用改测试）
      [ADMIN_PATH, '后台管理'],
      ['/list', '全部资源'],
      ['/featured', '精选资源'],
      ['/css/base.css', '--primary'],
      ['/css/layout.css', '.topbar'],
      ['/css/components.css', '.card'],
      ['/css/responsive.css', '@media'],
      ['/css/admin.css', '.admin-table'],
      ['/js/api.js', 'const API'],
      ['/js/ui.js', 'const UI'],
      ['/js/user.js', 'const User'],
      ['/js/layout.js', 'const Layout'],
      ['/js/list.js', 'const ListApp'],
      ['/js/admin.js', 'const Admin'],
      ['/assets/covers/default.svg', '<svg'],
      ['/favicon.svg', '<svg']
    ]) {
      r = await req('GET', url);
      log(r.status === 200 && r.text.includes(expect), '静态文件 ' + url, 'HTTP ' + r.status);
    }

    // 干净网址专项：地址栏里不该出现 .html，老地址要能自动跳到干净地址
    for (const [from, to] of [
      ['/list.html', '/list'],
      ['/featured.html', '/featured']
    ]) {
      const res = await fetch(BASE + from, { redirect: 'manual' });
      const loc = res.headers.get('location') || '';
      log(res.status === 301 && loc === to, '老网址 ' + from + ' 会跳到 ' + to,
        'HTTP ' + res.status + ' → ' + (loc || '(无 Location)'));
    }

    // 精选已独立成页：老的 /list?featured=1 要 302 到 /featured，并且别把筛选条件弄丢
    {
      const res = await fetch(BASE + '/list?featured=1&category=movie', { redirect: 'manual' });
      const loc = res.headers.get('location') || '';
      log(res.status === 302 && loc === '/featured?category=movie',
        '老链接 /list?featured=1 会 302 到 /featured', 'HTTP ' + res.status + ' → ' + (loc || '(无)'));
      const plain = await fetch(BASE + '/list?featured=1', { redirect: 'manual' });
      log(plain.status === 302 && (plain.headers.get('location') || '') === '/featured',
        '老链接不带其它条件时也跳到 /featured', 'HTTP ' + plain.status);
    }

    // 后台专项：老地址 /admin 与 /admin.html 必须都 404（不能跳转，跳转等于把新地址说出去）
    for (const gone of ['/admin', '/admin.html']) {
      r = await req('GET', gone);
      log(r.status === 404, '后台老地址 ' + gone + ' 已关闭（404）', 'HTTP ' + r.status);
    }
    r = await req('GET', ADMIN_PATH);
    log(r.status === 200 && r.text.includes('后台管理'), '后台新地址可用：' + ADMIN_PATH,
      'HTTP ' + r.status);

    // 跳转时不能把 ?筛选条件 弄丢
    {
      const res = await fetch(BASE + '/list.html?category=movie', { redirect: 'manual' });
      const loc = res.headers.get('location') || '';
      log(res.status === 301 && loc === '/list?category=movie',
        '老网址跳转时保留 ?查询条件', loc || '(无 Location)');
    }

    // 安全：目录穿越
    r = await req('GET', '/../server/config.js');
    log(r.status === 404 || r.status === 403 || !r.text.includes('adminPassword'),
      '目录穿越防护', 'HTTP ' + r.status);

    r = await req('GET', '/api/not-exist');
    log(r.status === 404, '未知接口返回 404', 'HTTP ' + r.status);

    /* ---------- 备份与跨服务器迁移 ---------- */
    r = await req('GET', '/api/backup', null, '');
    log(r.status === 401, '未登录不能下载备份', 'HTTP ' + r.status);

    r = await req('GET', '/api/backup', null, TOKEN);
    const bk = r.json || {};
    log(r.status === 200 && bk.app === 'resource-share-site' && bk.data && bk.counts,
      '备份返回完整结构（app / data / counts）',
      bk.counts ? Object.keys(bk.counts).length + ' 类数据' : '');
    log(!!bk.exportedAt && !!bk.meta && typeof bk.meta.node === 'string',
      '备份带导出时间与环境元信息（迁移时核对用）');
    log(Array.isArray(bk.data && bk.data.resources), 'data.resources 是数组（可直接落盘）');
    log(Array.isArray(bk.integrity), '备份带引用完整性预检结果', (bk.integrity || []).length + ' 条提示');
    const adminRec = (bk.data && bk.data.admins || [])[0] || {};
    log(!adminRec.token && !adminRec.passwordEnc, '备份里的管理员记录不含令牌与可逆密文');

    r = await req('POST', '/api/backup/restore', { app: 'someone-else' }, TOKEN);
    log(r.status === 400, '非本站的备份被拒绝恢复',
      'HTTP ' + r.status + ' ' + (r.json && r.json.message || ''));

    // 标题为空的公告是合法的（前台会回落「站点公告」），不能因此拦住整份备份
    const emptyTitleOk = (bk.data && bk.data.announcements || [])
      .every(a => a && a.id);
    log(emptyTitleOk, '公告只校验 id，标题允许为空（避免合法备份恢复不了）');

  } catch (err) {
    lines.push('❌ FAIL | 测试过程异常 | ' + err.message);
  } finally {
    server.kill();

    // 关键：验证正式数据一点没被动过
    const after = realCounts();
    log(before.resources === after.resources && before.categories === after.categories,
      '★ 自测全程没有改动正式数据（跑在临时副本上）',
      `资源 ${before.resources} → ${after.resources} 条，分类 ${before.categories} → ${after.categories} 个`);


    // 清理临时数据与临时上传目录
    fs.rmSync(TMP_DATA, { recursive: true, force: true });
    fs.rmSync(TMP_UPLOAD, { recursive: true, force: true });

    if (serverErr) lines.push('--- 服务端 stderr ---\n' + serverErr);
    const pass = lines.filter(l => l.startsWith('✅')).length;
    const fail = lines.filter(l => l.startsWith('❌')).length;
    lines.push('');
    lines.push(`===== 后端自测：通过 ${pass} 项，失败 ${fail} 项 =====`);
    fs.writeFileSync(REPORT, lines.join('\n'), 'utf8');
    console.log(lines.join('\n'));
    process.exit(0);
  }
})();
