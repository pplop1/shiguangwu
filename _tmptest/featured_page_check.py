# -*- coding: utf-8 -*-
"""精选独立页（/featured）验证：直接整页打开也要能用

跑法：python _tmptest/featured_page_check.py
覆盖：直接访问 /featured（不是从 /list 软导航过来）、页头/工具条/分页、
      侧栏选中态、卡片确实是精选、刷新后仍停在精选、点「全部资源」能回去
"""
import json, os, shutil, socket, subprocess, sys, time, atexit, base64
import requests, websocket

PROJECT = r"D:\项目\share"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
TMP_DATA = os.path.join(PROJECT, "_tmptest", ".feat-data")
SHOTS = os.path.join(PROJECT, "tools")
NODE = shutil.which("node")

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
            try: os.unlink(os.path.join(TMP_DATA, n))
            except Exception: pass
        try: os.rmdir(TMP_DATA)
        except Exception: pass
    shutil.rmtree(os.path.join(PROJECT, "_tmptest", ".feat-chrome"), ignore_errors=True)
atexit.register(cleanup)

cleanup()
os.makedirs(TMP_DATA, exist_ok=True)
for n in os.listdir(os.path.join(PROJECT, "data")):
    src = os.path.join(PROJECT, "data", n)
    if os.path.isfile(src): shutil.copy2(src, os.path.join(TMP_DATA, n))

srv = subprocess.Popen([NODE, os.path.join(PROJECT, "server", "server.js")], cwd=PROJECT,
                       env=dict(os.environ, OBFUSCATE="0", PORT=str(APP_PORT), DATA_DIR=TMP_DATA),
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
s = requests.Session(); s.trust_env = False
for _ in range(60):
    try:
        if s.get(BASE + "/health", timeout=1).ok: break
    except Exception: pass
    time.sleep(0.2)

tok = (s.post(BASE + "/api/auth/register", json={
    "username": "feattest", "email": "feattest@example.com", "password": "Test-pass-123"
}, timeout=5).json().get("data") or {}).get("token", "")

# 接口侧的精选总数（用来和页面上渲染的卡片数对齐）
api_featured = s.get(BASE + "/api/resources?featured=true&pageSize=100",
                     headers={"X-User-Token": tok}, timeout=5).json()["data"]

# 老链接跳转
r = s.get(BASE + "/list?featured=1", allow_redirects=False, timeout=5)
log(r.status_code == 302 and r.headers.get("location") == "/featured",
    "老链接 /list?featured=1 → 302 /featured", "%s → %s" % (r.status_code, r.headers.get("location")))
r2 = s.get(BASE + "/featured?category=movie", timeout=5)
log(r2.status_code == 200 and "精选资源" in r2.text, "/featured 直接打开返回 200", "HTTP %s" % r2.status_code)

profile = os.path.join(PROJECT, "_tmptest", ".feat-chrome")
proc = subprocess.Popen([CHROME, "--headless=new", "--hide-scrollbars", "--no-first-run",
                         "--user-data-dir=" + profile, "--remote-debugging-port=%d" % CDP_PORT,
                         "--window-size=1440,1000", BASE],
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
ev("localStorage.setItem('userToken', %s)" % json.dumps(tok))
ev("localStorage.setItem('noticeSeen', 'test')")

# 直接整页打开 /featured（不是软导航）
send("Page.navigate", {"url": BASE + "/featured"}); time.sleep(3.0)
ev("""(() => { const b=[...document.querySelectorAll('#noticeModal button')]
  .find(x=>x.textContent.trim()==='我知道了'); if(b) b.click(); })()""")
time.sleep(0.5)

st = ev("""(() => ({
  url: location.pathname + location.search,
  bodyPage: document.body.dataset.page,
  title: (document.querySelector('.page-title') || {}).textContent || '',
  desc: (document.querySelector('.page-desc') || {}).textContent || '',
  active: (document.querySelector('.side-nav .nav-link.active .nav-label') || {}).textContent || '',
  cards: document.querySelectorAll('#resourceGrid .card').length,
  count: (document.getElementById('resultCount') || {}).textContent || '',
  toolbar: !!document.querySelector('#categorySelect') && !!document.querySelector('#netdiskSelect') && !!document.querySelector('#sortSelect'),
  pager: !!document.getElementById('pagination'),
  isFeaturedMain: (document.querySelector('main.page') || {}).className || '',
  sidebar: [...document.querySelectorAll('.side-nav .nav-link:not([data-group])')].map(a => a.textContent.trim())
}))()""")
log(st["url"] == "/featured" and st["bodyPage"] == "featured", "直接整页打开 /featured，页面模式正确",
    "URL=%s · data-page=%s" % (st["url"], st["bodyPage"]))
log(st["title"] == "精选资源" and len(st["desc"]) >= 10 and "精" in st["desc"],
    "页头是「精选资源」+ 精选说明", "%s · %s" % (st["title"], st["desc"]))
log(st["toolbar"] and st["pager"], "工具条（分类/网盘/排序）与分页都在", "同「全部资源」一套骨架")
log(st["active"] == "精选", "侧栏高亮「精选」", st["active"])
log(st["cards"] == min(api_featured["total"], api_featured["pageSize"]) and st["cards"] > 0,
    "卡片数 = 接口返回的精选条数", "页面 %s / 接口 %s" % (st["cards"], api_featured["total"]))
log("精选" in st["count"], "计数文案是「N 个精选」", st["count"])
log("is-featured" in st["isFeaturedMain"], "main 带 is-featured（金色页头）", st["isFeaturedMain"])
log(st["sidebar"] == ["全部资源", "精选", "我的中心"], "侧栏一级仍是一样三项，精选与全部资源平级（分组是另一段）", st["sidebar"])

shot = send("Page.captureScreenshot", {"format": "png"})
if shot.get("result", {}).get("data"):
    open(os.path.join(SHOTS, "featured-desktop.png"), "wb").write(base64.b64decode(shot["result"]["data"]))

# 刷新（F5）后仍停在精选，不会掉回全部资源
send("Page.reload"); time.sleep(3.0)
ev("""(() => { const b=[...document.querySelectorAll('#noticeModal button')]
  .find(x=>x.textContent.trim()==='我知道了'); if(b) b.click(); })()""")
time.sleep(0.4)
re1 = ev("({url: location.pathname, title: (document.querySelector('.page-title')||{}).textContent||''})")
log(re1["url"] == "/featured" and re1["title"] == "精选资源", "刷新后仍在精选页", str(re1))

# 点「全部资源」回去
ev("document.querySelector('.side-nav .nav-link[href=\"/list\"]').click()"); time.sleep(2.4)
back = ev("({url: location.pathname, title: (document.querySelector('.page-title')||{}).textContent||'', "
          "active: (document.querySelector('.side-nav .nav-link.active .nav-label')||{}).textContent||''})")
log(back["url"] == "/list" and back["title"] == "全部资源" and back["active"] == "全部资源",
    "点「全部资源」回到 /list 并高亮正确", str(back))

# 手机端截图
send("Emulation.setDeviceMetricsOverride", {"width": 390, "height": 844, "deviceScaleFactor": 2, "mobile": True})
time.sleep(0.5)
send("Page.navigate", {"url": BASE + "/featured"}); time.sleep(2.8)
ev("""(() => { const b=[...document.querySelectorAll('#noticeModal button')]
  .find(x=>x.textContent.trim()==='我知道了'); if(b) b.click(); })()""")
time.sleep(0.4)
shot = send("Page.captureScreenshot", {"format": "png"})
if shot.get("result", {}).get("data"):
    open(os.path.join(SHOTS, "featured-mobile.png"), "wb").write(base64.b64decode(shot["result"]["data"]))
m = ev("({cards: document.querySelectorAll('#resourceGrid .card').length, title: (document.querySelector('.page-title')||{}).textContent||''})")
log(m["cards"] > 0 and m["title"] == "精选资源", "手机上精选页正常渲染", "%s 张卡片" % m["cards"])

print("\n===== 通过 %d 项，失败 %d 项 =====" % (len(report) - fails, fails))
open(os.path.join(PROJECT, "_tmptest", "featured-report.txt"), "w", encoding="utf-8").write("\n".join(report))
sys.exit(1 if fails else 0)
