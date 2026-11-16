# -*- coding: utf-8 -*-
"""诊断：资源中心左侧导航在桌面端滚动时是否真的悬浮固定（并检查各断点行为）"""
import os, sys, json, time, shutil, tempfile, socket, subprocess, threading, base64, atexit, secrets
import websocket, requests

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT = os.path.join(ROOT, "tools")
NODE = r"C:/Users/32161/.workbuddy/binaries/node/versions/22.22.2-3/node.exe"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PW = secrets.token_urlsafe(9)          # 运行时生成，脚本里不留凭据字面量

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close(); return port

PORT = free_port(); TMP = tempfile.mkdtemp(prefix="sidediag_")
shutil.copytree(os.path.join(ROOT, "data"), os.path.join(TMP, "data"))
srv = subprocess.Popen([NODE, "server/server.js"], cwd=ROOT,
    env=dict(os.environ, OBFUSCATE="0", DATA_DIR=os.path.join(TMP, "data"), PORT=str(PORT),
             UPLOAD_DIR=os.path.join(TMP, "uploads"), UPLOAD_URL_PREFIX="/uploads"),
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
atexit.register(lambda: (srv.kill(), shutil.rmtree(TMP, ignore_errors=True)))
BASE = "http://127.0.0.1:%d" % PORT
for _ in range(40):
    try:
        requests.get(BASE + "/api/site", timeout=1); break
    except Exception: time.sleep(0.25)
UN = "侧栏诊断访客"
requests.post(BASE + "/api/auth/register", json={"username": UN, "email": "side@t.com", "password": PW}, timeout=5)

port = free_port(); ud = tempfile.mkdtemp(prefix="cdp_sd_")
proc = subprocess.Popen([CHROME, "--headless=new", "--disable-gpu", "--no-first-run",
    "--no-default-browser-check", "--remote-allow-origins=*", "--window-size=1440,900",
    "--user-data-dir=" + ud, "--remote-debugging-port=" + str(port), "about:blank"],
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
atexit.register(lambda: proc.kill())
ws_url = None
for _ in range(50):
    try:
        for t in requests.get("http://127.0.0.1:%d/json/list" % port, timeout=1).json():
            if t.get("type") == "page": ws_url = t["webSocketDebuggerUrl"]; break
        if ws_url: break
    except Exception: time.sleep(0.2)
ws = websocket.create_connection(ws_url, suppress_origin=True); ws.settimeout(40)
evs = []
def reader():
    while True:
        try: evs.append(json.loads(ws.recv()))
        except Exception: break
threading.Thread(target=reader, daemon=True).start()
c = [0]
def send(m, p=None):
    c[0] += 1; ws.send(json.dumps({"id": c[0], "method": m, "params": p or {}})); return c[0]
def wait(i, t=40):
    end = time.time() + t
    while time.time() < end:
        for m in list(evs):
            if m.get("id") == i: return m
        time.sleep(0.05)
    return None
def ev(expr):
    i = send("Runtime.evaluate", {"expression": expr, "returnByValue": True,
                                   "awaitPromise": True, "userGesture": True})
    m = wait(i); rr = (m or {}).get("result", {}).get("result", {})
    if rr.get("subtype") == "error": return {"error": rr.get("description", str(rr))}
    return rr.get("value")
def shot(name):
    i = send("Page.captureScreenshot", {"format": "png"})
    m = wait(i, 30); d = (m or {}).get("result", {}).get("data")
    if d: open(os.path.join(OUT, name), "wb").write(base64.b64decode(d)); print("已截图 →", name)

send("Runtime.enable"); send("Page.enable")
send("Page.navigate", {"url": BASE + "/login"}); time.sleep(2.2)
ev("""(async () => {
  const j = await (await fetch('/api/auth/login', {method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({account: %s, password: %s})})).json();
  if (j.ok && j.data && j.data.token) localStorage.setItem('userToken', j.data.token);
})()""" % (json.dumps(UN), json.dumps(PW)))
send("Page.navigate", {"url": BASE + "/list"}); time.sleep(2.6)

def probe(label):
    return ev("""(() => {
      const side = document.querySelector('.site-side');
      const nav = document.querySelector('.side-nav');
      if (!side) return 'NO-SIDE';
      const cs = getComputedStyle(side);
      const r = side.getBoundingClientRect();
      return JSON.stringify({
        pos: cs.position, top: Math.round(r.top), h: Math.round(r.height),
        left: Math.round(r.left), w: Math.round(r.width),
        navRadius: nav ? getComputedStyle(nav).borderTopLeftRadius : '-',
        navH: nav ? Math.round(nav.getBoundingClientRect().height) : -1,
        gapBelow: nav ? Math.round(side.getBoundingClientRect().bottom - nav.getBoundingClientRect().bottom) : -1,
        scrollY: Math.round(window.scrollY), vw: window.innerWidth, vh: window.innerHeight
      });
    })()""")

print("=== 1440×900（桌面）===")
print("  滚动前:", probe("before"))
shot("diag-side-top.png")   # 滚动前截一张：能拍到工具栏与分类下拉
ev("window.scrollTo({top: 500, behavior: 'instant'})"); time.sleep(0.6)
print("  滚动后:", probe("after"))
shot("diag-side-scrolled.png")
ev("window.scrollTo({top: 0, behavior: 'instant'})"); time.sleep(0.4)

print("=== 1280×800 ===")
send("Emulation.setDeviceMetricsOverride", {"width": 1280, "height": 800, "deviceScaleFactor": 1, "mobile": False})
time.sleep(0.8)
print("  滚动前:", probe("b"))
ev("window.scrollTo({top: 500, behavior: 'instant'})"); time.sleep(0.6)
print("  滚动后:", probe("a"))

print("=== 1024×768（临界，当前断点会让侧栏变静态）===")
send("Emulation.setDeviceMetricsOverride", {"width": 1024, "height": 768, "deviceScaleFactor": 1, "mobile": False})
time.sleep(0.8)
print("  ", probe("1024"))
send("Emulation.clearDeviceMetricsOverride"); time.sleep(0.5)

print("=== 900×700（窄窗口）===")
send("Emulation.setDeviceMetricsOverride", {"width": 900, "height": 700, "deviceScaleFactor": 1, "mobile": False})
time.sleep(0.8)
print("  ", probe("900"))
send("Emulation.clearDeviceMetricsOverride")
