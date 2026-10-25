# -*- coding: utf-8 -*-
"""主题开关 / 详情关闭按钮预览（隔离数据）

跑：python _tmptest/theme_close_preview.py
输出：theme-light / theme-dark / theme-mobile / close-desktop / close-mobile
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


tmp = tempfile.mkdtemp(prefix="theme-preview-")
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

reg = requests.post(BASE + "/api/auth/register",
                    json={"username": "预览用户", "email": "preview@example.com", "password": "preview123"},
                    timeout=5).json()
TOKEN = reg["data"]["token"]

cdp = free_port()
profile = tempfile.mkdtemp(prefix="cdp-theme-")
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
send("Page.navigate", {"url": BASE + "/"})
time.sleep(1.2)
ev("localStorage.setItem('userToken', %s)" % json.dumps(TOKEN))
send("Page.reload")
time.sleep(2.4)
ev("(() => { const m=document.getElementById('noticeModal'); if(m) m.remove(); return true; })()")
print("switch size:", ev("""(() => {
  const r=document.getElementById('themeBtn').getBoundingClientRect();
  return [Math.round(r.width), Math.round(r.height)];
})()"""))
shot("theme-light.png")

ev("document.getElementById('themeBtn').click()")
time.sleep(0.5)
print("theme:", ev("document.documentElement.getAttribute('data-theme')"))
shot("theme-dark.png")
ev("document.getElementById('themeBtn').click()")
time.sleep(0.4)

# 手机宽度
send("Emulation.setDeviceMetricsOverride", {"width": 390, "height": 844, "deviceScaleFactor": 1, "mobile": True})
time.sleep(0.5)
shot("theme-mobile.png")

# 详情弹窗
send("Emulation.setDeviceMetricsOverride", {"width": 1440, "height": 1000, "deviceScaleFactor": 1, "mobile": False})
send("Page.navigate", {"url": BASE + "/list"})
time.sleep(2.2)
ev("(() => { const m=document.getElementById('noticeModal'); if(m) m.remove(); return true; })()")
ev("document.querySelector('#resourceGrid .card').click()")
time.sleep(1.0)
print("modal open:", ev("document.getElementById('modal').classList.contains('open')"))
shot("close-desktop.png")

send("Emulation.setDeviceMetricsOverride", {"width": 390, "height": 844, "deviceScaleFactor": 1, "mobile": True})
time.sleep(0.6)
shot("close-mobile.png")

try: chrome.kill()
except Exception: pass
try: srv.kill()
except Exception: pass
shutil.rmtree(tmp, ignore_errors=True)
