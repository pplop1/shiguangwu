# -*- coding: utf-8 -*-
"""分组功能端到端验证：后台建分组 → 组内建分类 → 前台侧栏/筛选按分组工作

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
ADMIN_PATH = re.search(r"adminPath:\s*'([^']+)'", CFG).group(1)
ADMIN_PWD = re.search(r"adminPassword:[^\n]*\|\|\s*'([^']+)'", CFG)
ADMIN_PWD = ADMIN_PWD.group(1) if ADMIN_PWD else ""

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
                os.unlink(p)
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

srv = subprocess.Popen([NODE, os.path.join(PROJECT, "server", "server.js")], cwd=PROJECT,
                       env=dict(os.environ, PORT=str(APP_PORT), DATA_DIR=TMP_DATA),
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
s = requests.Session(); s.trust_env = False
for _ in range(60):
    try:
        if s.get(BASE + "/health", timeout=1).ok: break
    except Exception: pass
    time.sleep(0.2)

# 注册一个前台用户（后面看列表用）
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

send("Page.enable"); send("Runtime.enable"); time.sleep(1.2)

# ---------------- 后台 ----------------
send("Page.navigate", {"url": BASE + ADMIN_PATH}); time.sleep(2.2)
ev("""(() => { const i=document.getElementById('passwordInput');
  if (i) { i.value=%s; i.dispatchEvent(new Event('input',{bubbles:true})); } })()""" % json.dumps(ADMIN_PWD))
time.sleep(0.3)
ev("document.getElementById('loginForm').requestSubmit()")
time.sleep(2.2)

ev("""(() => { const t=[...document.querySelectorAll('.page-tab')]
  .find(x => (x.dataset.page||'')==='categories'); if(t) t.click(); return !!t; })()""")
time.sleep(1.2)

nav = ev("""(() => {
  const tab=[...document.querySelectorAll('.page-tab')].find(x=>x.dataset.page==='categories');
  return { label: tab ? tab.textContent.trim() : '', title: (document.querySelector('#pageCategories .admin-title')||{}).textContent||'',
           groupViewShown: !document.getElementById('groupView').hidden,
           catViewHidden: document.getElementById('catView').hidden,
           groups: [...document.querySelectorAll('#groupList .cat-item .name')].map(x=>x.textContent.trim()) };
})()""")
log(nav["label"] == '分组管理', '后台导航已改名「分组管理」', nav["label"])
log(nav["groupViewShown"] and nav["catViewHidden"], '进入页面先看到分组列表（不是分类）')
log('通用分组' in (nav["groups"] or []), '分组列表里有兜底的「通用分组」', nav["groups"])

# 新建分组「游戏区域」
ev("""(() => { const i=document.getElementById('groupName'); i.value='游戏区域';
  i.dispatchEvent(new Event('input',{bubbles:true})); document.getElementById('groupForm').requestSubmit(); })()""")
time.sleep(1.6)
groups_now = ev("""[...document.querySelectorAll('#groupList .cat-item .name')].map(x=>x.textContent.trim())""")
log('游戏区域' in (groups_now or []), '可以新增分组「游戏区域」', groups_now)

# 进入「游戏区域」
ev("""(() => { const li=[...document.querySelectorAll('#groupList .cat-item')]
  .find(x => x.querySelector('.name').textContent.trim()==='游戏区域');
  if(li) li.querySelector('[data-enter]').click(); })()""")
time.sleep(1.2)
inside = ev("""(() => ({ crumb: (document.getElementById('catGroupName')||{}).textContent||'',
  title: (document.getElementById('catViewTitle')||{}).textContent||'',
  groupViewHidden: document.getElementById('groupView').hidden,
  catViewShown: !document.getElementById('catView').hidden,
  cats: [...document.querySelectorAll('#catList .cat-item .name')].map(x=>x.textContent.trim()) }))()""")
log(inside["groupViewHidden"] and inside["catViewShown"], '点「进入」切到该分组的分类视图', inside["title"])
log(inside["cats"] == [], '新分组里还没有分类', inside["cats"])

# 组内加两个分类
for name in ('我的世界', '和平精英'):
    ev("""(() => { const i=document.getElementById('catName'); i.value=%s;
      i.dispatchEvent(new Event('input',{bubbles:true}));
      document.getElementById('catForm').requestSubmit(); })()""" % json.dumps(name))
    time.sleep(1.4)
cats_now = ev("""[...document.querySelectorAll('#catList .cat-item .name')].map(x=>x.textContent.trim())""")
log(cats_now == ['我的世界', '和平精英'], '组内添加分类只出现在当前分组', cats_now)

# 返回分组列表，检查分类数
ev("document.getElementById('backToGroups').click()"); time.sleep(1.0)
back = ev("""(() => { const li=[...document.querySelectorAll('#groupList .cat-item')]
  .find(x => x.querySelector('.name').textContent.trim()==='游戏区域');
  return { list: [...document.querySelectorAll('#groupList .cat-item .name')].map(x=>x.textContent.trim()),
           cnt: li ? li.querySelector('.cnt').textContent.trim() : '',
           catViewHidden: document.getElementById('catView').hidden }; })()""")
log(back["catViewHidden"] and '游戏区域' in (back["list"] or []), '可以返回分组列表', back["list"])
log('2 个分类' in back["cnt"], '分组行显示该组分类数', back["cnt"])

# 分组列表里只显示分组、不显示分类（层级看清）
log('我的世界' not in (back["list"] or []), '分组列表里不会混入分类', back["list"])

# 未进入分组时不能直接加分类（防止分类没有归属）
ev("""(() => { const li=[...document.querySelectorAll('#groupList .cat-item')]
  .find(x => x.querySelector('.name').textContent.trim()==='通用分组');
  if(li) li.querySelector('[data-enter]').click(); })()""")
time.sleep(1.0)
cr = ev("""(() => ({ crumb:(document.getElementById('catGroupName')||{}).textContent||'',
  cats:[...document.querySelectorAll('#catList .cat-item .name')].map(x=>x.textContent.trim()) }))()""")
log(cr["crumb"] == '通用分组' and len(cr["cats"]) >= 1, '进入「通用分组」能看到原分类（历史数据没丢）',
    "共 %d 个分类" % len(cr["cats"]))
ev("document.getElementById('backToGroups').click()"); time.sleep(0.8)

shot = send("Page.captureScreenshot", {"format": "png"})
if shot.get("result", {}).get("data"):
    open(os.path.join(SHOTS, "groups-admin.png"), "wb").write(base64.b64decode(shot["result"]["data"]))

# ---------------- 前台 ----------------
ev("localStorage.setItem('userToken', %s)" % json.dumps(utok))
send("Page.navigate", {"url": BASE + "/list"}); time.sleep(3.0)
ev("""(() => { const b=[...document.querySelectorAll('#noticeModal button')]
  .find(x=>x.textContent.trim()==='我知道了'); if(b) b.click(); })()""")
time.sleep(0.5)

side = ev("""(() => ({
  heads: [...document.querySelectorAll('.side-nav .side-nav-head')].map(x=>x.textContent.trim()),
  groupLinks: [...document.querySelectorAll('.side-nav [data-group]')].map(x=>x.textContent.trim()),
  order: [...document.querySelectorAll('.side-nav .nav-link, .side-nav .side-nav-head')].map(x=>x.textContent.trim()),
  hasSelect: !!document.getElementById('groupSelect'),
  groupOptions: [...document.querySelectorAll('#groupSelect option')].map(o=>o.textContent.trim()),
  catOptions: [...document.querySelectorAll('#categorySelect option')].map(o=>o.textContent.trim())
}))()""")
log(side["heads"] == ['中心', '分组'], '侧栏有「中心」和「分组」两个小标题', side["heads"])
log('游戏区域' in (side["groupLinks"] or []), '侧栏「分组」下出现新分组', side["groupLinks"])
log(side["order"].index('分组') > side["order"].index('精选'), '「分组」排在「精选」下方', side["order"])
log(side["hasSelect"] and side["groupOptions"][0] == '全部分组' and '游戏区域' in side["groupOptions"],
    '列表页有「分组」下拉，且在分类左侧', side["groupOptions"])

# 选分组 → 分类下拉只剩该组分类
ev("""(() => { const s=document.getElementById('groupSelect');
  const opt=[...s.options].find(o=>o.textContent.trim()==='游戏区域');
  s.value=opt.value; s.dispatchEvent(new Event('change',{bubbles:true})); })()""")
time.sleep(1.8)
after = ev("""(() => ({ url: location.pathname + location.search,
  cats: [...document.querySelectorAll('#categorySelect option')].map(o=>o.textContent.trim()),
  count: (document.getElementById('resultCount')||{}).textContent||'',
  activeGroup: (document.querySelector('.side-nav [data-group].active .nav-label')||{}).textContent||'' }))()""")
log('group=' in after["url"], '选分组后网址带上 group 参数', after["url"])
log(set(after["cats"]) == {'全部分类', '我的世界', '和平精英'}, '分类下拉只剩该分组的分类', after["cats"])
log(after["activeGroup"] == '游戏区域', '侧栏对应分组高亮', after["activeGroup"])

# 侧栏点分组入口
ev("""(() => { const a=[...document.querySelectorAll('.side-nav [data-group]')]
  .find(x=>x.textContent.trim()==='游戏区域'); if(a) a.click(); })()""")
time.sleep(2.2)
clicked = ev("""(() => ({ url: location.pathname + location.search,
  active: (document.querySelector('.side-nav [data-group].active .nav-label')||{}).textContent||'' }))()""")
log('group=' in clicked["url"] and clicked["active"] == '游戏区域', '点侧栏分组入口可筛选', str(clicked))

shot = send("Page.captureScreenshot", {"format": "png"})
if shot.get("result", {}).get("data"):
    open(os.path.join(SHOTS, "groups-front.png"), "wb").write(base64.b64decode(shot["result"]["data"]))

# ---------------- 手机：工具条多了一个「分组」下拉，不能挤坏 ----------------
send("Emulation.setDeviceMetricsOverride", {"width": 390, "height": 844, "deviceScaleFactor": 2, "mobile": True})
time.sleep(0.5)
send("Page.navigate", {"url": BASE + "/list"}); time.sleep(2.6)
ev("""(() => { const b=[...document.querySelectorAll('#noticeModal button')]
  .find(x=>x.textContent.trim()==='我知道了'); if(b) b.click(); })()""")
time.sleep(0.4)
m = ev("""(() => {
  const g = document.getElementById('groupSelect');
  const c = document.getElementById('categorySelect');
  const tb = document.querySelector('.toolbar');
  const r = tb.getBoundingClientRect();
  return { gw: g ? Math.round(g.getBoundingClientRect().width) : 0,
           cw: c ? Math.round(c.getBoundingClientRect().width) : 0,
           tbH: Math.round(r.height), overflow: tb.scrollWidth - Math.round(r.width),
           sideHeads: [...document.querySelectorAll('.side-nav .side-nav-head')].length,
           groupLinks: document.querySelectorAll('.side-nav [data-group]').length };
})()""")
log(m["gw"] > 40 and m["cw"] > 40 and m["overflow"] <= 1, '手机上「分组 / 分类」下拉都完整显示、不横向溢出',
    "宽 %s / %s px · 工具条高 %s · 溢出 %s" % (m["gw"], m["cw"], m["tbH"], m["overflow"]))
log(m["groupLinks"] >= 1, '手机上侧栏横排里也有分组入口', "%d 个" % m["groupLinks"])
# ⚠️ 分组一多，横向导航的 min-content 容易把整页撑宽（卡片右边被切掉），这里直接量文档宽度
pagew = ev("""(() => {
  const el = document.querySelector('#resourceGrid .card');
  const r = el ? el.getBoundingClientRect() : { width: 0, right: 0 };
  return { doc: document.documentElement.scrollWidth, cli: document.documentElement.clientWidth,
           inner: window.innerWidth, cardW: Math.round(r.width), cardRight: Math.round(r.right) };
})()""")
log(pagew["doc"] <= pagew["cli"] + 1, '手机上没有横向溢出（整页不会被拖动）',
    "scrollWidth=%s · clientWidth=%s" % (pagew["doc"], pagew["cli"]))
log(pagew["cardRight"] <= pagew["cli"] + 1, '手机上卡片右边没被切掉',
    "卡片右边 %s ≤ 视口 %s（卡宽 %s）" % (pagew["cardRight"], pagew["cli"], pagew["cardW"]))
shot = send("Page.captureScreenshot", {"format": "png"})
if shot.get("result", {}).get("data"):
    open(os.path.join(SHOTS, "groups-mobile.png"), "wb").write(base64.b64decode(shot["result"]["data"]))

print("\n===== 通过 %d 项，失败 %d 项 =====" % (len(report) - fails, fails))
open(os.path.join(PROJECT, "_tmptest", "groups-report.txt"), "w", encoding="utf-8").write("\n".join(report))
sys.exit(1 if fails else 0)
