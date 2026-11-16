# -*- coding: utf-8 -*-
"""分组管理（左右两栏 + 弹窗新增）端到端验证

跑法：python _tmptest/groups_check.py
- 隔离服务（随机端口 + data 副本），绝不碰正式数据
- 后台用站长密码登录（从 server/config.js 读，不写字面量）
"""
import json, os, re, shutil, socket, subprocess, sys, time, atexit, base64
import requests, websocket

PROJECT = r"D:\项目\share"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
TMP_DATA = os.path.join(PROJECT, "_tmptest", ".grp-data")
SHOTS = os.path.join(PROJECT, "tools")
NODE = shutil.which("node")
CFG = open(os.path.join(PROJECT, "server", "config.js"), encoding="utf-8").read()
ADMIN_PATH = subprocess.check_output([NODE, "-e", "process.stdout.write(require('./server/config').adminPath)"], cwd=PROJECT).decode().strip()
_m = re.search(r"adminPassword:[^\n]*\|\|\s*'([^']+)'", CFG)
ADMIN_PWD = _m.group(1) if _m else ""

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

APP_PORT, CDP_PORT = free_port(), free_port()
BASE = "http://127.0.0.1:%d" % APP_PORT
report, fails = [], 0

def log(ok, name, extra=""):
    global fails
    if not ok: fails += 1
    line = "%s | %s%s" % ("PASS" if ok else "FAIL", name, (" | " + str(extra)) if extra else "")
    report.append(line); print(line)

srv = proc = None
def cleanup():
    for p in (srv, proc):
        try:
            if p: p.kill()
        except Exception: pass
    if os.path.isdir(TMP_DATA):
        for n in os.listdir(TMP_DATA):
            p = os.path.join(TMP_DATA, n)
            try:
                if os.path.isfile(p): os.unlink(p)
            except Exception: pass
        try: os.rmdir(TMP_DATA)
        except Exception: pass
    shutil.rmtree(os.path.join(PROJECT, "_tmptest", ".grp-chrome"), ignore_errors=True)
atexit.register(cleanup)

cleanup()
os.makedirs(TMP_DATA, exist_ok=True)
for n in os.listdir(os.path.join(PROJECT, "data")):
    src = os.path.join(PROJECT, "data", n)
    if os.path.isfile(src): shutil.copy2(src, os.path.join(TMP_DATA, n))

# 隔离副本里清掉后台密码哈希：否则登录只认线上真实密码，测试的固定密码进不去
_sp = os.path.join(TMP_DATA, "settings.json")
if os.path.exists(_sp):
    _st = json.load(open(_sp, encoding="utf-8"))
    _st.pop("adminPasswordHash", None)
    _st.pop("adminPasswordEnc", None)
    json.dump(_st, open(_sp, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

srv = subprocess.Popen([NODE, os.path.join(PROJECT, "server", "server.js")], cwd=PROJECT,
                       env=dict(os.environ, OBFUSCATE="0", PORT=str(APP_PORT), DATA_DIR=TMP_DATA),
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
s = requests.Session(); s.trust_env = False
for _ in range(60):
    try:
        if s.get(BASE + "/health", timeout=1).ok: break
    except Exception: pass
    time.sleep(0.2)

utok = (s.post(BASE + "/api/auth/register", json={
    "username": "grptest", "email": "grptest@example.com", "password": "Test-pass-123"
}, timeout=5).json().get("data") or {}).get("token", "")

profile = os.path.join(PROJECT, "_tmptest", ".grp-chrome")
proc = subprocess.Popen([CHROME, "--headless=new", "--hide-scrollbars", "--no-first-run",
                         "--user-data-dir=" + profile, "--remote-debugging-port=%d" % CDP_PORT,
                         "--window-size=1440,1100", BASE],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
ws_url = None
for _ in range(80):
    try:
        for t in s.get("http://127.0.0.1:%d/json/list" % CDP_PORT, timeout=1).json():
            if t.get("type") == "page" and t.get("url", "").startswith(BASE):
                ws_url = t["webSocketDebuggerUrl"]; break
        if ws_url: break
    except Exception: pass
    time.sleep(0.25)
if not ws_url:
    log(False, "连接 Chrome 调试端口"); sys.exit(1)

ws = websocket.create_connection(ws_url, suppress_origin=True, timeout=30)
_id = [0]
def send(m, p=None):
    _id[0] += 1; mid = _id[0]
    ws.send(json.dumps({"id": mid, "method": m, "params": p or {}}))
    while True:
        r = json.loads(ws.recv())
        if r.get("id") == mid: return r
def ev(e, wait=True):
    r = send("Runtime.evaluate", {"expression": e, "awaitPromise": wait,
                                  "returnByValue": True, "userGesture": True})
    return r.get("result", {}).get("result", {}).get("value")

def click(sel, wait=1.2):
    ev("(() => { const el = document.querySelector(%s); if (el) el.click(); return !!el; })()" % json.dumps(sel))
    time.sleep(wait)

send("Page.enable"); send("Runtime.enable"); time.sleep(1.2)

# ---------------- 登录后台 → 分组管理 ----------------
send("Page.navigate", {"url": BASE + ADMIN_PATH}); time.sleep(2.2)
ev("""(() => { const i=document.getElementById('passwordInput');
  if (i) { i.value=%s; i.dispatchEvent(new Event('input',{bubbles:true})); } })()""" % json.dumps(ADMIN_PWD))
time.sleep(0.3)
ev("document.getElementById('loginForm').requestSubmit()")
time.sleep(2.4)
ev("""(() => { const t=[...document.querySelectorAll('.page-tab')]
  .find(x => (x.dataset.page||'')==='categories'); if(t) t.click(); return !!t; })()""")
time.sleep(1.4)

layout = ev("""(() => {
  const g = document.querySelector('.group-pane').getBoundingClientRect();
  const c = document.querySelector('.cat-pane').getBoundingClientRect();
  const tab = [...document.querySelectorAll('.page-tab')].find(x=>x.dataset.page==='categories');
  return {
    label: tab ? tab.textContent.trim() : '',
    sideBySide: Math.abs(g.top - c.top) <= 4 && c.left > g.right - 2,
    gw: Math.round(g.width), cw: Math.round(c.width),
    groups: [...document.querySelectorAll('#groupList [data-gid] .g-name')].map(x=>x.textContent.trim()),
    activeGroup: (document.querySelector('#groupList [data-gid].active .g-name')||{}).textContent||'',
    paneTitle: (document.getElementById('groupPaneTitle')||{}).textContent||'',
    cats: [...document.querySelectorAll('#catList .cat-item .name')].map(x=>x.textContent.trim())
  };
})()""")
log(layout["label"] == '分组管理', '后台导航是「分组管理」', layout["label"])
log(layout["sideBySide"], '进入后是左右两栏（左分组 / 右分类，同一行）',
    "左 %spx · 右 %spx" % (layout["gw"], layout["cw"]))
log('通用分组' in (layout["groups"] or []), '左栏列出分组', layout["groups"])
log(layout["activeGroup"] == '通用分组', '默认选中第一个分组', layout["activeGroup"])
log('通用分组' in (layout["paneTitle"] or ''), '右栏标题跟着选中分组走', layout["paneTitle"])
log(len(layout["cats"]) >= 1, '右栏显示该分组下的分类', layout["cats"])

# ---------------- 弹窗新增分组 ----------------
click('#addGroupBtn')
modal = ev("""(() => { const m=document.getElementById('catModal');
  return { open: m.classList.contains('open'), title:(document.getElementById('catModalTitle')||{}).textContent||'',
           name:(document.getElementById('catModalName')||{}).value||'' }; })()""")
log(modal["open"] and modal["title"] == '添加分组', '点「＋ 添加」弹出分组弹窗', modal["title"])
_shot = send("Page.captureScreenshot", {"format": "png"})
if _shot.get("result", {}).get("data"):
    open(os.path.join(SHOTS, "groups-modal.png"), "wb").write(base64.b64decode(_shot["result"]["data"]))

_shot = send("Page.captureScreenshot", {"format": "png"})
if _shot.get("result", {}).get("data"):
    open(os.path.join(SHOTS, "groups-modal.png"), "wb").write(base64.b64decode(_shot["result"]["data"]))


ev("""(() => { const i=document.getElementById('catModalName'); i.value='游戏区域';
  i.dispatchEvent(new Event('input',{bubbles:true}));
  document.getElementById('catModalColor').value='#0ea5e9'; })()""")
time.sleep(0.3)
click('#catModalOk', 1.8)
after_add = ev("""(() => ({
  open: document.getElementById('catModal').classList.contains('open'),
  groups: [...document.querySelectorAll('#groupList [data-gid] .g-name')].map(x=>x.textContent.trim()),
  activeGroup: (document.querySelector('#groupList [data-gid].active .g-name')||{}).textContent||'',
  cats: [...document.querySelectorAll('#catList .cat-item .name')].map(x=>x.textContent.trim())
}))()""")
log(not after_add["open"] and '游戏区域' in (after_add["groups"] or []), '弹窗保存后分组出现在左栏', after_add["groups"])
log(after_add["activeGroup"] == '游戏区域', '新建立即选中该分组', after_add["activeGroup"])
log(after_add["cats"] == [], '新分组下还没有分类', after_add["cats"])

# ---------------- 弹窗新增分类 ----------------
for name in ('我的世界', '和平精英'):
    click('#addCatBtn')
    t = ev("(document.getElementById('catModalTitle')||{}).textContent||''")
    if name == '我的世界':
        log(t == '添加分类', '点「＋ 添加分类」弹出分类弹窗', t)
    ev("""(() => { const i=document.getElementById('catModalName'); i.value=%s;
      i.dispatchEvent(new Event('input',{bubbles:true})); })()""" % json.dumps(name))
    time.sleep(0.25)
    click('#catModalOk', 1.6)
cats_now = ev("[...document.querySelectorAll('#catList .cat-item .name')].map(x=>x.textContent.trim())")
log(cats_now == ['我的世界', '和平精英'], '两个分类都加进了当前分组', cats_now)

# ---------------- 切回通用分组：分类不得串组 ----------------
ev("""(() => { const b=[...document.querySelectorAll('#groupList [data-gid]')]
  .find(x => x.querySelector('.g-name').textContent.trim()==='通用分组'); if(b) b.click(); })()""")
time.sleep(1.0)
back = ev("""(() => ({ title:(document.getElementById('groupPaneTitle')||{}).textContent||'',
  cats:[...document.querySelectorAll('#catList .cat-item .name')].map(x=>x.textContent.trim()) }))()""")
log('通用分组' in back["title"] and '我的世界' not in back["cats"], '点左栏切换分组，右栏只显示该组分类',
    "%s · %s 个分类" % (back["title"], len(back["cats"])))

# ---------------- 铅笔改名走弹窗（预填 + 改色） ----------------
ev("""(() => { const b=[...document.querySelectorAll('#groupList [data-gid]')]
  .find(x => x.querySelector('.g-name').textContent.trim()==='游戏区域'); if(b) b.click(); })()""")
time.sleep(0.8)
click('#catList .cat-item [data-edit]', 1.0)
edit = ev("""(() => ({ open: document.getElementById('catModal').classList.contains('open'),
  title:(document.getElementById('catModalTitle')||{}).textContent||'',
  name:(document.getElementById('catModalName')||{}).value||'' }))()""")
log(edit["open"] and edit["title"] == '编辑分类' and edit["name"] == '我的世界',
    '点铅笔弹出编辑弹窗并预填名称', "%s · %s" % (edit["title"], edit["name"]))
ev("""(() => { const i=document.getElementById('catModalName'); i.value='我的世界（Java）'; })()""")
click('#catModalOk', 1.6)
renamed = ev("[...document.querySelectorAll('#catList .cat-item .name')].map(x=>x.textContent.trim())")
log('我的世界（Java）' in (renamed or []), '弹窗改名生效', renamed)

# ---------------- 左栏「改名」按钮改分组名 ----------------
click('#editGroupBtn', 1.0)
eg = ev("(document.getElementById('catModalTitle')||{}).textContent||''")
log(eg == '编辑分组', '「改名」按钮弹出分组编辑弹窗', eg)
ev("(document.getElementById('catModalName').value='游戏专区')")
click('#catModalOk', 1.6)
gnames = ev("[...document.querySelectorAll('#groupList [data-gid] .g-name')].map(x=>x.textContent.trim())")
log('游戏专区' in (gnames or []), '分组改名生效', gnames)

shot = send("Page.captureScreenshot", {"format": "png"})
if shot.get("result", {}).get("data"):
    open(os.path.join(SHOTS, "groups-admin.png"), "wb").write(base64.b64decode(shot["result"]["data"]))

# ---------------- 资源表单：分组联动 + 编辑时自动回填 ----------------
ev("""(() => { const t=[...document.querySelectorAll('.page-tab')]
  .find(x => (x.dataset.page||'')==='resources'); if(t) t.click(); })()""")
time.sleep(1.6)
ev("document.getElementById('addBtn').click()"); time.sleep(1.2)

form = ev("""(() => ({
  open: document.getElementById('formModal').classList.contains('open'),
  groups: [...document.querySelectorAll('#f-group option')].map(o=>o.textContent.trim()),
  cats: [...document.querySelectorAll('#f-category option')].map(o=>o.textContent.trim()),
  groupVal: (document.getElementById('f-group')||{}).value||''
}))()""")
log(form["open"] and len(form["groups"]) >= 2, '资源表单里有「所属分组」下拉', form["groups"])

# 切到「游戏专区」，分类下拉应只剩这组的
ev("""(() => { const s=document.getElementById('f-group');
  const o=[...s.options].find(o=>o.textContent.trim()==='游戏专区');
  s.value=o.value; s.dispatchEvent(new Event('change',{bubbles:true})); })()""")
time.sleep(0.6)
switched = ev("[...document.querySelectorAll('#f-category option')].map(o=>o.textContent.trim())")
log(set(switched) == {'我的世界（Java）', '和平精英'}, '选分组后分类下拉只列该组分类', switched)

# 编辑一条现有资源：分组要自动对上它的分类
ev("document.querySelector('#formModal [data-close]').click()"); time.sleep(0.8)
ev("""(async () => {
  const d = await API.getResources({ page: 1, pageSize: 1, sort: 'new' });
  Admin.openForm(d.list[0]);
  return true;
})()""")
time.sleep(1.2)
edited = ev("""(() => {
  const cat = document.getElementById('f-category');
  if (!document.getElementById('formModal').classList.contains('open') || !cat) return null;
  const gsel = document.getElementById('f-group');
  const gname = gsel && gsel.selectedIndex >= 0 ? gsel.options[gsel.selectedIndex].text : '';
  const cname = cat && cat.selectedIndex >= 0 ? cat.options[cat.selectedIndex].text : '';
  const opts = [...cat.options].map(o=>o.textContent.trim());
  return { gname, cname, contains: opts.includes(cname), n: opts.length };
})()""")
if edited:
    log(edited["gname"] == '通用分组' and edited["contains"] and edited["n"] >= 1,
        '编辑资源时「分组」自动对上该资源的分类',
        "%s → %s（分类下拉 %d 项）" % (edited["gname"], edited["cname"], edited["n"]))
else:
    log(False, '编辑资源时「分组」自动对上该资源的分类', '没能打开编辑弹窗')

# ---------------- 前台：侧栏分组区块 + 工具栏分组下拉，两者都要有 ----------------
ev("document.getElementById('formModal').classList.remove('open')"); time.sleep(0.3)
ev("localStorage.setItem('userToken', %s)" % json.dumps(utok))
send("Page.navigate", {"url": BASE + "/list"}); time.sleep(3.0)
ev("""(() => { const b=[...document.querySelectorAll('#noticeModal button')]
  .find(x=>x.textContent.trim()==='我知道了'); if(b) b.click(); })()""")
time.sleep(0.5)

side = ev("""(() => ({
  heads: [...document.querySelectorAll('.side-nav .side-nav-head')].map(x=>x.textContent.trim()),
  groups: [...document.querySelectorAll('.side-nav [data-group]')].map(a=>a.textContent.trim()),
  hrefs: [...document.querySelectorAll('.side-nav [data-group]')].map(a=>a.getAttribute('href')),
  active: [...document.querySelectorAll('.side-nav .nav-link.active .nav-label')].map(x=>x.textContent.trim()),
  hasGroupSel: !!document.getElementById('groupSelect'),
  opts: [...document.querySelectorAll('#groupSelect option')].map(o=>o.textContent.trim())
}))()""")
log(side["heads"] == ['中心', '分组'], '侧栏保留「分组」这段二级菜单', side["heads"])
log(len(side["groups"]) >= 2, '侧栏列出分组条目', side["groups"])
log(all(h and h.startswith('/group/') for h in side["hrefs"]),
    '侧栏分组链接都指向独立页面 /group/<id>', side["hrefs"])
log(side["active"] == ['全部资源'], '未选分组时高亮「全部资源」', side["active"])
log(side["hasGroupSel"] is True and len(side["opts"]) >= 3,
    '工具栏同时保留「分组」下拉', side["opts"])

_shot = send("Page.captureScreenshot", {"format": "png"})
if _shot.get("result", {}).get("data"):
    open(os.path.join(SHOTS, "groups-front.png"), "wb").write(base64.b64decode(_shot["result"]["data"]))

# ---- 工具栏分组下拉：原地筛选，不跳页面、网址不带 group ----
ev("""(() => { const s=document.getElementById('groupSelect');
  s.value=s.options[1].value; s.dispatchEvent(new Event('change',{bubbles:true})); })()""")
time.sleep(2.0)
inline = ev("""(() => ({
  url: location.pathname + location.search,
  active: [...document.querySelectorAll('.side-nav .nav-link.active .nav-label')].map(x=>x.textContent.trim()),
  cats: [...document.querySelectorAll('#categorySelect option')].map(o=>o.textContent.trim()),
  cards: document.querySelectorAll('#resourceGrid .card').length,
  count: (document.getElementById('resultCount')||{}).textContent||''
}))()""")
log('/group' not in inline["url"] and 'group=' not in inline["url"],
    '列表页下拉选分组：原地筛选，不跳分组页（网址不变、不带 group）', inline["url"])
log(inline["active"] == ['全部资源'], '原地筛选不高亮侧栏分组项', inline["active"])
log(inline["cats"][:1] == ['全部分类'] and len(inline["cats"]) >= 1,
    '分类下拉联动只列该组分类', inline["cats"])
ev("""(() => { const s=document.getElementById('groupSelect');
  s.value='all'; s.dispatchEvent(new Event('change',{bubbles:true})); })()""")
time.sleep(1.6)

# ---- 点侧栏分组：软导航到独立页面 /group/<id> ----
target_group = side["groups"][0]
target_href = side["hrefs"][side["groups"].index(target_group)]
ev("""document.querySelector('.topbar').dataset.navMark = 'keep'""")
ev("""(() => { const a=[...document.querySelectorAll('.side-nav [data-group]')]
  .find(x => x.textContent.trim()===%s); if(a) a.click(); })()""" % json.dumps(target_group))
time.sleep(3.0)
gpage = ev("""(() => ({
  url: location.pathname,
  mark: (document.querySelector('.topbar') || {dataset:{}}).dataset.navMark || '',
  title: (document.querySelector('.page-title')||{}).textContent||'',
  active: [...document.querySelectorAll('.side-nav .nav-link.active .nav-label')].map(x=>x.textContent.trim()),
  hasGroupSel: !!document.getElementById('groupSelect'),
  hasListSel: !!document.getElementById('categorySelect'),
  gCat: !!document.getElementById('gCatSelect'),
  gDisk: !!document.getElementById('gDiskSelect'),
  gSort: !!document.getElementById('gSortSelect'),
  cats: [...document.querySelectorAll('#gCatSelect option')].map(o=>o.textContent.trim()),
  labels: [...document.querySelectorAll('.toolbar .select-label')].map(x=>x.textContent.trim()),
  cards: document.querySelectorAll('#resourceGrid .card').length,
  count: (document.getElementById('resultCount')||{}).textContent||''
}))()""")
log(gpage["url"] == target_href, '点侧栏分组跳到独立页面（网址 = /group/<id>）',
    "%s → %s" % (target_group, gpage["url"]))
log(gpage["mark"] == 'keep', '跳转走的是软导航（顶栏 DOM 未重建）', gpage["mark"])
log(gpage["title"] == target_group, '页面标题就是分组名', gpage["title"])
log(gpage["active"] == [target_group], '分组页只有该分组高亮（全部资源/精选都取消）', gpage["active"])
log(gpage["hasGroupSel"] is False and gpage["hasListSel"] is False,
    '分组页筛选器没有「分组」选项，也没有列表页的旧筛选器', "")
log(gpage["gCat"] and gpage["gDisk"] and gpage["gSort"],
    '分组页用自己的新筛选器（g- 前缀：分类/网盘/排序）',
    "cat=%s disk=%s sort=%s" % (gpage["gCat"], gpage["gDisk"], gpage["gSort"]))
log('分组' not in ''.join(gpage["labels"]), '分组页工具栏标签里没有「分组：」', gpage["labels"])
log(gpage["cats"][:1] == ['全部分类'], '分类下拉只列本分组的分类', gpage["cats"])
log(gpage["cards"] >= 1 and '资源' in gpage["count"], '分组页加载出了该组资源', gpage["count"])

# ---- 分组页筛选器原地生效：选分类、换排序，网址只变查询串 ----
ev("""(() => { const s=document.getElementById('gCatSelect');
  if (s.options.length > 1) { s.value=s.options[1].value;
    s.dispatchEvent(new Event('change',{bubbles:true})); } })()""")
time.sleep(2.0)
gfiltered = ev("""(() => ({
  url: location.pathname + location.search,
  cards: document.querySelectorAll('#resourceGrid .card').length
}))()""")
log(gfiltered["url"].startswith('/group/') and gfiltered["url"] != target_href,
    '分组页筛选只改查询串，仍在本分组页', gfiltered["url"])

# ---- 分组页点另一个分组：跳到那个分组的页面 ----
other = side["groups"][1] if len(side["groups"]) > 1 else side["groups"][0]
other_href = side["hrefs"][side["groups"].index(other)]
ev("""(() => { const a=[...document.querySelectorAll('.side-nav [data-group]')]
  .find(x => x.textContent.trim()===%s); if(a) a.click(); })()""" % json.dumps(other))
time.sleep(2.6)
other_page = ev("""(() => ({
  url: location.pathname,
  title: (document.querySelector('.page-title')||{}).textContent||'',
  active: [...document.querySelectorAll('.side-nav .nav-link.active .nav-label')].map(x=>x.textContent.trim())
}))()""")
log(other_page["url"] == other_href and other_page["title"] == other,
    '分组页里点另一个分组，切到那个分组的独立页面', "%s → %s" % (other, other_page["url"]))
log(other_page["active"] == [other], '侧栏高亮跟着切到新分组', other_page["active"])

# ---- 分组页点「全部资源」：回到列表页，分组取消高亮 ----
ev("""(() => { const a=document.querySelector('.side-nav .nav-link[href="/list"]'); if(a) a.click(); })()""")
time.sleep(2.6)
back2 = ev("""(() => ({
  url: location.pathname,
  active: [...document.querySelectorAll('.side-nav .nav-link.active .nav-label')].map(x=>x.textContent.trim()),
  title: (document.querySelector('.page-title')||{}).textContent||''
}))()""")
log(back2["url"] == '/list' and back2["active"] == ['全部资源'] and back2["title"] == '全部资源',
    '分组页点回「全部资源」正常回去且高亮正确', back2)

# ---- 老链接 /list?group=x、/featured?group=x：服务端 302 到 /group/x ----
r1 = s.get(BASE + "/list?group=" + side["groups"][0], allow_redirects=False, timeout=5)
r2 = s.get(BASE + "/featured?group=" + side["groups"][1] + "&sort=hot", allow_redirects=False, timeout=5)
log(r1.status_code == 302 and '/group/' in r1.headers.get('Location', ''),
    '老链接 /list?group=x 302 到独立分组页',
    "%s → %s" % (r1.status_code, r1.headers.get('Location', '')))
log(r2.status_code == 302 and '/group/' in r2.headers.get('Location', '') and 'sort=hot' in r2.headers.get('Location', ''),
    '老链接 /featured?group=x 302 到分组页并保留其它参数',
    "%s → %s" % (r2.status_code, r2.headers.get('Location', '')))

# 我的中心：不该出现分组区块
send("Page.navigate", {"url": BASE + "/my"}); time.sleep(2.6)
my = ev("""(() => ({
  heads: [...document.querySelectorAll('.side-nav .side-nav-head')].map(x=>x.textContent.trim()),
  groups: document.querySelectorAll('.side-nav [data-group]').length,
  hasGroupSel: !!document.getElementById('groupSelect')
}))()""")
log(my["heads"] == ['中心'] and my["groups"] == 0 and not my["hasGroupSel"],
    '我的中心页没有分组入口（只有全部资源/精选/分组页才有）', my)

# ---------------- 精选页也要有「分组」下拉，且能原地筛 ----------------
send("Page.navigate", {"url": BASE + "/featured"}); time.sleep(2.8)
ev("""(() => { const b=[...document.querySelectorAll('#noticeModal button')]
  .find(x=>x.textContent.trim()==='我知道了'); if(b) b.click(); })()""")
time.sleep(0.4)
fp = ev("""(() => ({
  hasSel: !!document.getElementById('groupSelect'),
  opts: [...document.querySelectorAll('#groupSelect option')].map(o=>o.textContent.trim()),
  title: (document.querySelector('.page-title')||{}).textContent||'',
  cards: document.querySelectorAll('#resourceGrid .card').length
}))()""")
log(fp["hasSel"] and len(fp["opts"]) >= 3, '精选页保留「分组」下拉并列出分组', fp["opts"])
log(fp["title"] == '精选资源' and fp["cards"] >= 1, '精选页本身正常', "%s · %s 张卡片" % (fp["title"], fp["cards"]))

if len(fp["opts"]) >= 2:
    ev("""(() => { const s=document.getElementById('groupSelect');
      s.value=s.options[1].value; s.dispatchEvent(new Event('change',{bubbles:true})); })()""")
    time.sleep(2.0)
    fp2 = ev("""(() => ({
      url: location.pathname + location.search,
      cats: [...document.querySelectorAll('#categorySelect option')].map(o=>o.textContent.trim()),
      active: [...document.querySelectorAll('.side-nav .nav-link.active .nav-label')].map(x=>x.textContent.trim())
    }))()""")
    log(fp2["url"] == '/featured' and 'group=' not in fp2["url"],
        '精选页下拉筛分组：原地筛选，网址不带 group、不跳分组页', fp2["url"])
    log(fp2["active"] == ['精选'], '精选页原地筛选时高亮保持「精选」', fp2["active"])
    log(len(fp2["cats"]) >= 1, '精选页分类下拉联动', fp2["cats"])

# 精选页点侧栏分组：软导航到分组独立页
ev("""document.querySelector('.topbar').dataset.navMark = 'keep'""")
ev("""(() => { const a=[...document.querySelectorAll('.side-nav [data-group]')]
  .find(x => !x.classList.contains('active')); if(a) a.click(); })()""")
time.sleep(2.8)
stay = ev("""(() => ({
  path: location.pathname,
  mark: (document.querySelector('.topbar') || {dataset:{}}).dataset.navMark || '',
  title: (document.querySelector('.page-title')||{}).textContent||'',
  hasGroupSel: !!document.getElementById('groupSelect')
}))()""")
log(stay["path"].startswith('/group/') and stay["mark"] == 'keep',
    '精选页点侧栏分组跳到分组独立页（软导航）', stay)
log(stay["title"] != '精选资源' and stay["hasGroupSel"] is False,
    '分组页标题为分组名且筛选器无分组选项', stay["title"])

print("\n===== 通过 %d 项，失败 %d 项 =====" % (len(report) - fails, fails))
open(os.path.join(PROJECT, "_tmptest", "groups-report.txt"), "w", encoding="utf-8").write("\n".join(report))
sys.exit(1 if fails else 0)
