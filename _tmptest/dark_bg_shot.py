# -*- coding: utf-8 -*-
"""深色夜空背景截图（去掉月亮后）"""
import base64, json, os, shutil, socket, subprocess, sys, time, atexit
import requests, websocket

PROJECT = r"D:\项目\share"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
TMP_DATA = os.path.join(PROJECT, "_tmptest", ".darkshot-data")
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
    shutil.rmtree(os.path.join(OUT, ".darkshot-chrome"), ignore_errors=True)
atexit.register(cleanup)

cleanup(); os.makedirs(TMP_DATA, exist_ok=True)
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
    "username": "darkshot", "email": "dark@example.com", "password": "Test-pass-123"
}, timeout=5).json().get("data") or {}).get("token", "")

profile = os.path.join(OUT, ".darkshot-chrome")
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

ws = websocket.create_connection(ws_url, suppress_origin=True, timeout=30)
_id = [0]
def send(m, p=None):
    _id[0] += 1; mid = _id[0]
    ws.send(json.dumps({"id": mid, "method": m, "params": p or {}}))
    while True:
        r = json.loads(ws.recv())
        if r.get("id") == mid: return r
def ev(e):
    return send("Runtime.evaluate", {"expression": e, "awaitPromise": True,
                                     "returnByValue": True, "userGesture": True}
                ).get("result", {}).get("result", {}).get("value")
def shot(name):
    d = send("Page.captureScreenshot", {"format": "png"}).get("result", {}).get("data")
    if d: open(os.path.join(OUT, name), "wb").write(base64.b64decode(d)); print("已保存", name)

send("Page.enable"); send("Runtime.enable"); time.sleep(1)
ev("localStorage.setItem('userToken', %s); localStorage.setItem('theme','dark')" % json.dumps(utok))
send("Page.navigate", {"url": BASE + "/list"}); time.sleep(3.2)
ev("""(() => { const b=[...document.querySelectorAll('#noticeModal button')]
  .find(x=>x.textContent.trim()==='我知道了'); if(b) b.click(); })()""")
time.sleep(0.6)

info = ev("""(() => {
  const cs = getComputedStyle(document.body, '::before');
  const bg = cs.backgroundImage || '';
  return {
    theme: document.documentElement.getAttribute('data-theme'),
    layers: (bg.match(/radial-gradient|linear-gradient/g) || []).length,
    hasMoon: bg.indexOf('83% 15%') >= 0,
    hasStar: bg.indexOf('2px 2px at 9% 11%') >= 0,
    hasGalaxy: bg.indexOf('118deg') >= 0,
    isolation: cs.isolation
  };
})()""")
print("背景层检查:", json.dumps(info, ensure_ascii=False))

shot("dark-bg.png")
ev("window.scrollTo(0, 400)"); time.sleep(0.5)
shot("dark-bg-scrolled.png")
ev("UI.applyTheme('light')"); time.sleep(0.6)
shot("light-bg.png")
