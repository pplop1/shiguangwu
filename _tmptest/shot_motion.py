# -*- coding: utf-8 -*-
"""动效优化后的效果截图（隔离数据副本 + 随机端口）：列表页悬停态 / 首页 / 后台"""
import os, json, time, shutil, tempfile, socket, subprocess, threading, base64, atexit
import websocket, requests

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT = os.path.join(ROOT, "tools")
NODE = r"C:/Users/32161/.workbuddy/binaries/node/versions/22.22.2-3/node.exe"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close(); return port

PORT = free_port(); TMP = tempfile.mkdtemp(prefix="shotm_")
shutil.copytree(os.path.join(ROOT, "data"), os.path.join(TMP, "data"))
srv = subprocess.Popen([NODE, "server/server.js"], cwd=ROOT,
    env=dict(os.environ, OBFUSCATE="0", DATA_DIR=os.path.join(TMP, "data"), PORT=str(PORT),
             UPLOAD_DIR=os.path.join(TMP, "uploads"), UPLOAD_URL_PREFIX="/uploads"),
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
def cleanup():
    try: srv.kill()
    except Exception: pass
    try: shutil.rmtree(TMP, ignore_errors=True)
    except Exception: pass
atexit.register(cleanup)
BASE = "http://127.0.0.1:%d" % PORT
for _ in range(40):
    try:
        requests.get(BASE + "/api/site", timeout=1); break
    except Exception: time.sleep(0.25)
requests.post(BASE + "/api/auth/register", json={
    "username": "截图访客", "email": "shot@t.com", "password": "abc123456"}, timeout=5)

port = free_port(); ud = tempfile.mkdtemp(prefix="cdp_sm_")
proc = subprocess.Popen([CHROME, "--headless=new", "--disable-gpu", "--no-first-run",
    "--no-default-browser-check", "--remote-allow-origins=*", "--window-size=1440,900",
    "--user-data-dir=" + ud, "--remote-debugging-port=" + str(port), "about:blank"],
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
atexit.register(lambda: proc.kill())
ws_url = None
for _ in range(50):
    try:
        tg = requests.get("http://127.0.0.1:%d/json/list" % port, timeout=1).json()
        for t in tg:
            if t.get("type") == "page": ws_url = t["webSocketDebuggerUrl"]; break
        if ws_url: break
    except Exception: time.sleep(0.2)
ws = websocket.create_connection(ws_url, suppress_origin=True); ws.settimeout(30)
evs = []
def reader():
    while True:
        try: evs.append(json.loads(ws.recv()))
        except Exception: break
threading.Thread(target=reader, daemon=True).start()
c = [0]
def send(m, p=None):
    c[0] += 1; ws.send(json.dumps({"id": c[0], "method": m, "params": p or {}})); return c[0]
def wait(i, t=25):
    end = time.time() + t
    while time.time() < end:
        for m in list(evs):
            if m.get("id") == i: return m
        time.sleep(0.05)
    return None
def ev(expr):
    i = send("Runtime.evaluate", {"expression": expr, "returnByValue": True,
                                   "awaitPromise": True, "userGesture": True})
    m = wait(i); r = (m or {}).get("result", {}).get("result", {})
    return r.get("value")
def shot(name):
    i = send("Page.captureScreenshot", {"format": "png"})
    m = wait(i, 30)
    d = (m or {}).get("result", {}).get("data")
    if d:
        open(os.path.join(OUT, name), "wb").write(base64.b64decode(d))
        print("已截图 →", name)

send("Runtime.enable"); send("Page.enable")
send("Page.navigate", {"url": BASE + "/login"}); time.sleep(2.2)
ev("""(async () => {
  const j = await (await fetch('/api/auth/login', {method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({account:'截图访客', password:'abc123456'})})).json();
  if (j.ok && j.data && j.data.token) localStorage.setItem('userToken', j.data.token);
})()""")

# 首页（等错峰动画播完）
send("Page.navigate", {"url": BASE + "/"}); time.sleep(2.2)
shot("preview-new-home.png")

# 列表页 + 悬停第 2 张卡片（展示上浮 / 阴影 / 封面放大）
send("Page.navigate", {"url": BASE + "/list"}); time.sleep(2.5)
box = ev("""(() => { const cs=[...document.querySelectorAll('.grid .card')];
  const c=cs[1]||cs[0]; const r=c.getBoundingClientRect();
  return { x: Math.round(r.left+r.width/2), y: Math.round(r.top+r.height/2) }; })()""")
send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": box["x"], "y": box["y"], "button": "none"})
time.sleep(0.6)
shot("preview-new-list-hover.png")

# 后台资源页
send("Page.navigate", {"url": BASE + "/mgr-9f2c7e"}); time.sleep(2.5)
ev("""(function(){var e=document.getElementById('passwordInput');e.value='admin123';
  document.getElementById('loginForm').dispatchEvent(new Event('submit',{cancelable:true,bubbles:true}));})()""")
time.sleep(3)
shot("preview-new-admin.png")
print("完成")
