# -*- coding: utf-8 -*-
"""登录后账号区预览（隔离数据 + 随机端口）

跑：python _tmptest/account_preview.py
输出：account-desktop / account-menu / account-mobile / account-dark
"""
import base64
import json
import os
import shutil
import socket
import subprocess
import tempfile
import time

import requests
import websocket

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE = r"C:\Users\32161\.workbuddy\binaries\node\versions\22.22.2-6\node.exe"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
OUT = os.path.join(ROOT, "_tmptest")


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


tmp = tempfile.mkdtemp(prefix="account-preview-")
data = os.path.join(tmp, "data")
shutil.copytree(os.path.join(ROOT, "data"), data)
port = free_port()
env = dict(os.environ)
env.update({"PORT": str(port), "DATA_DIR": data,
            "UPLOAD_DIR": os.path.join(tmp, "uploads"), "UPLOAD_URL_PREFIX": "/uploads"})
srv = subprocess.Popen([NODE, os.path.join(ROOT, "server", "server.js")],
                       cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
BASE = "http://127.0.0.1:%d" % port
for _ in range(80):
    try:
        if requests.get(BASE + "/api/site", timeout=1).status_code == 200:
            break
    except Exception:
        pass
    time.sleep(0.25)

uname = "林小满"
reg = requests.post(BASE + "/api/auth/register",
                    json={"username": uname, "email": "lin@example.com", "password": "preview123"},
                    timeout=5).json()
TOKEN = reg["data"]["token"]

cdp = free_port()
profile = tempfile.mkdtemp(prefix="cdp-account-")
chrome = subprocess.Popen([
    CHROME, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
    "--remote-allow-origins=*", "--hide-scrollbars", "--force-device-scale-factor=1",
    "--user-data-dir=" + profile, "--remote-debugging-port=%d" % cdp,
    "--window-size=1440,1000", BASE
], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

ws_url = None
for _ in range(80):
    try:
        for t in requests.get("http://127.0.0.1:%d/json/list" % cdp, timeout=1).json():
            if t.get("type") == "page" and t.get("url", "").startswith(BASE):
                ws_url = t["webSocketDebuggerUrl"]; break
        if ws_url:
            break
    except Exception:
        pass
    time.sleep(0.25)

ws = websocket.create_connection(ws_url, suppress_origin=True, timeout=12)
_id = [0]


def send(method, params=None, timeout=10):
    _id[0] += 1
    mid = _id[0]
    ws.settimeout(timeout)
    ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
    while True:
        msg = json.loads(ws.recv())
        if msg.get("id") == mid:
            return msg


def ev(expr):
    return send("Runtime.evaluate", {"expression": expr, "returnByValue": True, "userGesture": True}) \
        .get("result", {}).get("result", {}).get("value")


def shot(name):
    try:
        r = send("Page.captureScreenshot", {"format": "png"}, timeout=8)
        d = r.get("result", {}).get("data")
        if d:
            open(os.path.join(OUT, name), "wb").write(base64.b64decode(d))
            print("saved", name)
    except Exception as e:
        print("shot failed", name, e)


send("Page.enable")
send("Runtime.enable")

send("Page.navigate", {"url": BASE + "/"})
time.sleep(1.2)
ev("localStorage.setItem('userToken', %s); localStorage.setItem('noticeSeen', 'x')" % json.dumps(TOKEN))
send("Page.reload")
time.sleep(2.4)
ev("(() => { const m=document.getElementById('noticeModal'); if(m) m.remove(); return true; })()")

print("name:", ev("document.getElementById('userName').textContent"))
print("size:", ev("""(() => {
  const b=document.getElementById('userBtn').getBoundingClientRect();
  const a=document.getElementById('userAvatar').getBoundingClientRect();
  const n=document.getElementById('userName').getBoundingClientRect();
  return {btn:[Math.round(b.width),Math.round(b.height)], avatar:[Math.round(a.width),Math.round(a.height)],
          name:[Math.round(n.width),Math.round(n.height)], aria:document.getElementById('userBtn').getAttribute('aria-label')};
})()"""))
shot("account-desktop.png")

# 悬停
rect = ev("(() => { const r=document.getElementById('userBtn').getBoundingClientRect(); return {x:r.x+r.width/2,y:r.y+r.height/2}; })()")
send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": rect["x"], "y": rect["y"]})
time.sleep(0.4)
shot("account-hover.png")

# 下拉
ev("document.getElementById('userBtn').click()")
time.sleep(0.5)
print("expanded:", ev("document.getElementById('userBtn').getAttribute('aria-expanded')"))
shot("account-menu.png")
ev("document.getElementById('userBtn').click()")
time.sleep(0.3)

# 手机
send("Emulation.setDeviceMetricsOverride", {"width": 390, "height": 844, "deviceScaleFactor": 1, "mobile": True})
time.sleep(0.6)
print("mobile overflow:", ev("document.documentElement.scrollWidth - window.innerWidth"))
shot("account-mobile.png")

# 深色
ev("localStorage.setItem('theme','dark')")
send("Page.reload")
time.sleep(2.2)
ev("(() => { const m=document.getElementById('noticeModal'); if(m) m.remove(); return true; })()")
shot("account-dark.png")

try: chrome.kill()
except Exception: pass
try: srv.kill()
except Exception: pass
shutil.rmtree(tmp, ignore_errors=True)
