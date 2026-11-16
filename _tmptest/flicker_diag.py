# -*- coding: utf-8 -*-
"""切页闪烁诊断：逐帧记录 DOM/布局状态，找出白屏或跳动的帧"""
import base64, json, os, shutil, socket, subprocess, sys, time, atexit
import requests, websocket

PROJECT = r"D:\项目\share"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
TMP_DATA = os.path.join(PROJECT, "_tmptest", ".flk-data")
NODE = shutil.which("node")
OUT = os.path.join(PROJECT, "_tmptest")

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

APP_PORT, CDP_PORT = free_port(), free_port()
BASE = "http://127.0.0.1:%d" % APP_PORT

srv = proc = None
def cleanup():
    for p in (srv, proc):
        try:
            if p: p.kill()
        except Exception: pass
    shutil.rmtree(TMP_DATA, ignore_errors=True)
    shutil.rmtree(os.path.join(OUT, ".flk-chrome"), ignore_errors=True)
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
for _ in range(80):
    try:
        if s.get(BASE + "/health", timeout=1).ok: break
    except Exception: pass
    time.sleep(0.2)

utok = (s.post(BASE + "/api/auth/register", json={
    "username": "flkuser", "email": "flk@example.com", "password": "Test-pass-123"
}, timeout=5).json().get("data") or {}).get("token", "")

profile = os.path.join(OUT, ".flk-chrome")
proc = subprocess.Popen([CHROME, "--headless=new", "--hide-scrollbars", "--no-first-run",
                         "--user-data-dir=" + profile, "--remote-debugging-port=%d" % CDP_PORT,
                         "--window-size=1440,900", BASE],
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
    print("连接 Chrome 失败"); sys.exit(1)

ws = websocket.create_connection(ws_url, suppress_origin=True, timeout=30)
_id = [0]
def send(m, p=None):
    _id[0] += 1; mid = _id[0]
    ws.send(json.dumps({"id": mid, "method": m, "params": p or {}}))
    while True:
        r = json.loads(ws.recv())
        if r.get("id") == mid: return r
def ev(e, wait=True):
    return send("Runtime.evaluate", {"expression": e, "awaitPromise": wait,
                                     "returnByValue": True, "userGesture": True}
                ).get("result", {}).get("result", {}).get("value")
def shot(name):
    d = send("Page.captureScreenshot", {"format": "png"}).get("result", {}).get("data")
    if d:
        open(os.path.join(OUT, name), "wb").write(base64.b64decode(d))

send("Page.enable"); send("Runtime.enable"); time.sleep(1)
ev("localStorage.setItem('userToken', %s)" % json.dumps(utok))
send("Page.navigate", {"url": BASE + "/list"}); time.sleep(3.0)
ev("""(() => { const b=[...document.querySelectorAll('#noticeModal button')]
  .find(x=>x.textContent.trim()==='我知道了'); if(b) b.click(); })()""")
time.sleep(0.4)
ev("window.scrollTo(0, 520)"); time.sleep(0.5)

START = ev("""(() => {
  window.__trace = [];
  window.__nodeRef = { topbar: document.querySelector('.topbar'),
                       side: document.querySelector('.site-side'),
                       main: document.querySelector('main#main') };
  const loop = t => {
    window.__trace.push({
      t: Math.round(t),
      y: Math.round(window.scrollY),
      bh: document.body.scrollHeight,
      mainN: document.querySelectorAll('main#main').length,
      topN: document.querySelectorAll('.topbar').length,
      topSame: document.querySelector('.topbar') === window.__nodeRef.topbar,
      sideSame: document.querySelector('.site-side') === window.__nodeRef.side,
      mainSame: document.querySelector('main#main') === window.__nodeRef.main,
      page: document.body.dataset.page || '',
      w: document.documentElement.scrollWidth
    });
    if (window.__trace.length < 300) requestAnimationFrame(loop);
  };
  requestAnimationFrame(loop);
  return performance.now();
})()""")

# 点侧栏「精选」触发软导航
shot("flk-before.png")
ev("""(() => { const a=[...document.querySelectorAll('.side-nav a')]
  .find(x=>x.getAttribute('href')==='/featured'); if(a){ a.click(); return true; } return false; })()""")
time.sleep(0.35)
shot("flk-mid.png")
time.sleep(1.2)
shot("flk-after.png")

trace = ev("window.__trace") or []
print("采样帧数:", len(trace))
if not trace:
    sys.exit(1)

base_bh = trace[0]["bh"]
base_w = trace[0]["w"]
blank = [f for f in trace if f["mainN"] == 0]
notop = [f for f in trace if f["topN"] == 0]
collapse = [f for f in trace if base_bh and f["bh"] < base_bh * 0.5]
replaced = [f for f in trace if not f["topSame"] or not f["sideSame"]]
reset = [f for f in trace if f["y"] == 0 and trace[0]["y"] > 100]
wdef = [f for f in trace if f["w"] != base_w]

print()
print("== 诊断结果 ==")
print("切页前 scrollY=%s bodyH=%s" % (trace[0]["y"], base_bh))
print("主体缺失帧（白屏）:", len(blank), [f["t"] for f in blank][:6])
print("顶栏缺失帧:", len(notop), [f["t"] for f in notop][:6])
print("高度塌陷帧(<50%%):", len(collapse), [(f["t"], f["bh"]) for f in collapse][:6])
print("顶栏/侧栏节点被替换:", len(replaced), "帧")
print("滚动被重置:", len(reset))
print("页面宽度变化:", len(wdef), sorted({f["w"] for f in wdef}) if wdef else "")
print()
print("== 关键帧时间线 ==")
for f in trace[:40]:
    print("t=%4d  y=%4d  bh=%5d  main=%d top=%d topSame=%-5s sideSame=%-5s page=%s"
          % (f["t"], f["y"], f["bh"], f["mainN"], f["topN"], f["topSame"], f["sideSame"], f["page"]))
