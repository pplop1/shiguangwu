# -*- coding: utf-8 -*-
"""导航层级验证：一级入口改名为「中心」、「我的中心」钉在侧栏最下方

跑法：python _tmptest/nav_layout_check.py
- 隔离服务（随机端口 + data 副本），绝不碰正式数据
- 桌面 1440×1000 量侧栏位置；手机 390×844 量横排是否并成一行
"""
import json, os, shutil, socket, subprocess, sys, time, atexit, base64
import requests, websocket

PROJECT = r"D:\项目\share"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
TMP_DATA = os.path.join(PROJECT, "_tmptest", ".nav-data")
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
    shutil.rmtree(os.path.join(PROJECT, "_tmptest", ".nav-chrome"), ignore_errors=True)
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
    "username": "navtest", "email": "navtest@example.com", "password": "Test-pass-123"
}, timeout=5).json().get("data") or {}).get("token", "")

profile = os.path.join(PROJECT, "_tmptest", ".nav-chrome")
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
send("Page.navigate", {"url": BASE + "/list"}); time.sleep(2.6)
ev("""(() => { const b=[...document.querySelectorAll('#noticeModal button')]
  .find(x=>x.textContent.trim()==='我知道了'); if(b) b.click(); })()""")
time.sleep(0.4)
log(ev("location.origin") == BASE, "浏览器停在隔离测试服务上")

GEO = """(() => {
  const nav = document.querySelector('.side-nav');
  const head = document.querySelector('.side-nav-head');
  const bottom = document.querySelector('.nav-bottom');
  const links = [...document.querySelectorAll('.side-nav .nav-link')];
  // 分组项（data-group）不属于「页面项」：页面项 = 全部资源 / 精选 / 我的中心
  const pageLinks = [...document.querySelectorAll('.side-nav .nav-link:not([data-group])')];
  const last = links[links.length - 1];
  const groups = [...document.querySelectorAll('.side-nav [data-group]')];
  const gLast = groups[groups.length - 1];
  const r = x => { const b = x.getBoundingClientRect(); return {t: Math.round(b.top), b: Math.round(b.bottom), h: Math.round(b.height)}; };
  return {
    head: head ? head.textContent.trim() : null,
    topLink: (document.getElementById('navCenter') || {}).textContent,
    labels: links.map(a => a.textContent.trim()),
    pageLabels: pageLinks.map(a => a.textContent.trim()),
    bottomLabel: bottom ? bottom.querySelector('.nav-link').textContent.trim() : null,
    nav: r(nav), bottom: bottom ? r(bottom) : null, last: r(last),
    groupBottom: gLast ? r(gLast).b : null,
    gapGroupToBottom: gLast && bottom ? Math.round(bottom.getBoundingClientRect().top - gLast.getBoundingClientRect().bottom) : null,
    gapBottomToNavEnd: bottom ? Math.round(nav.getBoundingClientRect().bottom - bottom.getBoundingClientRect().bottom) : null,
    bottomDisplay: bottom ? getComputedStyle(bottom).display : null
  };
})()"""

d = ev(GEO)
log(d["head"] == "中心", "侧栏标题已改为「中心」", d["head"])
log(d["topLink"] == "中心", "顶栏一级入口已改为「中心」", d["topLink"])
log(d["bottomLabel"] == "我的中心", "侧栏最后一项是「我的中心」", d["labels"])
log(d["groupBottom"] and d["bottom"]["t"] > d["groupBottom"], "「我的中心」排在资源分组之后",
    "分组底=%s · 我的中心顶=%s" % (d["groupBottom"], d["bottom"]["t"]))
log(d["gapBottomToNavEnd"] is not None and d["gapBottomToNavEnd"] <= 12,
    "「我的中心」贴在侧栏最下方（距离底部 ≤12px）", "距底 %s px · 与上方分组间距 %s px" % (d["gapBottomToNavEnd"], d["gapGroupToBottom"]))
log(d["pageLabels"][:2] == ["全部资源", "精选"] and "我的中心" in d["pageLabels"],
    "页面项仍是「全部资源 / 精选 / 我的中心」且「全部资源」在最上（分组另算一段）",
    d["pageLabels"])

shot = send("Page.captureScreenshot", {"format": "png"})
if shot.get("result", {}).get("data"):
    open(os.path.join(SHOTS, "nav-desktop.png"), "wb").write(base64.b64decode(shot["result"]["data"]))

# 手机：横排时「我的中心」并进同一行
send("Emulation.setDeviceMetricsOverride", {"width": 390, "height": 844, "deviceScaleFactor": 2, "mobile": True})
time.sleep(0.5)
send("Page.navigate", {"url": BASE + "/list"}); time.sleep(2.4)
ev("""(() => { const b=[...document.querySelectorAll('#noticeModal button')]
  .find(x=>x.textContent.trim()==='我知道了'); if(b) b.click(); })()""")
time.sleep(0.4)
m = ev(GEO)
inline = ev("""(() => {
  // 只比对可见项：手机端底部 Tab 栏里，分组项是被刻意隐藏的（改走筛选下拉），
  // 它们的 rect 全是 0，混进来会把「同一行」误判成 false
  const links = [...document.querySelectorAll('.side-nav .nav-link')]
    .filter(a => a.getBoundingClientRect().width > 0);
  const tops = links.map(a => Math.round(a.getBoundingClientRect().top));
  return { sameRow: new Set(tops).size === 1, tops, dir: getComputedStyle(document.querySelector('.side-nav')).flexDirection };
})()""")
log(inline["dir"] == "row", "窄屏侧栏是横排", inline["dir"])
log(inline["sameRow"], "手机上「我的中心」与其它项在同一行", inline["tops"])
shot = send("Page.captureScreenshot", {"format": "png"})
if shot.get("result", {}).get("data"):
    open(os.path.join(SHOTS, "nav-mobile.png"), "wb").write(base64.b64decode(shot["result"]["data"]))

print("\n===== 通过 %d 项，失败 %d 项 =====" % (len(report) - fails, fails))
sys.exit(1 if fails else 0)
