# -*- coding: utf-8 -*-
import os, json, time, shutil, tempfile, socket, subprocess, threading, atexit
import websocket, requests
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
NODE = r"C:/Users/32161/.workbuddy/binaries/node/versions/22.22.2-3/node.exe"
CHROME = r"C:/Program Files/Google/Chrome/Application/chrome.exe"
def fp():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p
PORT = fp(); TMP = tempfile.mkdtemp(prefix="ds_")
shutil.copytree(os.path.join(ROOT, "data"), os.path.join(TMP, "data"))
srv = subprocess.Popen([NODE, "server/server.js"], cwd=ROOT,
    env=dict(os.environ, OBFUSCATE="0", DATA_DIR=os.path.join(TMP, "data"), PORT=str(PORT),
             UPLOAD_DIR=os.path.join(TMP, "uploads"), UPLOAD_URL_PREFIX="/uploads"),
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
atexit.register(lambda: (srv.kill(), shutil.rmtree(TMP, ignore_errors=True)))
BASE = "http://127.0.0.1:%d" % PORT
for _ in range(40):
    try: requests.get(BASE + "/api/site", timeout=1); break
    except Exception: time.sleep(0.25)
port = fp(); ud = tempfile.mkdtemp(prefix="cdp_ds_")
proc = subprocess.Popen([CHROME, "--headless=new", "--disable-gpu", "--window-size=1440,900",
    "--remote-allow-origins=*", "--user-data-dir=" + ud, "--remote-debugging-port=" + str(port), "about:blank"],
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
atexit.register(lambda: proc.kill())
ws_url = None
for _ in range(50):
    try:
        for t in requests.get("http://127.0.0.1:%d/json/list" % port, timeout=1).json():
            if t.get("type") == "page": ws_url = t["webSocketDebuggerUrl"]; break
        if ws_url: break
    except Exception: time.sleep(0.2)
ws = websocket.create_connection(ws_url, suppress_origin=True); ws.settimeout(30)
evs = []
threading.Thread(target=lambda: [None for _ in iter(lambda: (evs.append(json.loads(ws.recv())) if True else None), None)], daemon=True).start()
c = [0]
def send(m, p=None):
    c[0] += 1; ws.send(json.dumps({"id": c[0], "method": m, "params": p or {}})); return c[0]
def wait(i, t=30):
    end = time.time() + t
    while time.time() < end:
        for m in list(evs):
            if m.get("id") == i: return m
        time.sleep(0.05)
    return None
def ev(e):
    i = send("Runtime.evaluate", {"expression": e, "returnByValue": True, "awaitPromise": True})
    m = wait(i); r = (m or {}).get("result", {}).get("result", {})
    return r.get("value") if r.get("subtype") != "error" else {"error": r.get("description")}
send("Runtime.enable"); send("Page.enable")
send("Page.navigate", {"url": BASE + "/login"}); time.sleep(2.6)
print("登录页初始：", ev("""(() => ({
  theme: document.documentElement.getAttribute('data-theme'),
  stored: localStorage.getItem('theme'),
  hasSnowScript: [...document.scripts].some(s => s.src.indexOf('snow.js') >= 0),
  leafCount: document.querySelectorAll('.leaf').length
}))()"""))
ev("document.documentElement.setAttribute('data-theme','dark')")
time.sleep(1.2)
print("切深色后：", ev("""(() => ({
  theme: document.documentElement.getAttribute('data-theme'),
  leafCount: document.querySelectorAll('.leaf').length,
  box: !!document.getElementById('leaves'),
  bodyClass: document.body.className
}))()"""))
