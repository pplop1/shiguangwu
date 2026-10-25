# -*- coding: utf-8 -*-
"""临时诊断：未登录点右上角头像 → 跳 /login，看截图请求会不会卡住。
跑： python _tmptest/cdp_login_nav_check.py
"""
import base64, json, os, socket, subprocess, tempfile, time

import requests, websocket

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
BASE = "http://127.0.0.1:3000"


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


CDP = free_port()
profile = tempfile.mkdtemp(prefix="cdp-diag-")
proc = subprocess.Popen([
    CHROME, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
    "--remote-allow-origins=*", "--user-data-dir=" + profile,
    "--remote-debugging-port=%d" % CDP, "--window-size=1440,1000", BASE
], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

ws_url = None
for _ in range(80):
    try:
        for t in requests.get("http://127.0.0.1:%d/json/list" % CDP, timeout=1).json():
            if t.get("type") == "page" and t.get("url", "").startswith(BASE):
                ws_url = t["webSocketDebuggerUrl"]; break
        if ws_url: break
    except Exception:
        pass
    time.sleep(0.25)

print("ws:", bool(ws_url))
ws = websocket.create_connection(ws_url, suppress_origin=True, timeout=8)
i = [0]
logs = []


def send(method, params=None):
    i[0] += 1
    mid = i[0]
    ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
    while True:
        msg = json.loads(ws.recv())
        if "method" in msg:
            if msg["method"] == "Log.entryAdded":
                logs.append(msg["params"]["entry"])
            continue
        if msg.get("id") == mid:
            return msg


def ev(expr):
    r = send("Runtime.evaluate", {"expression": expr, "returnByValue": True, "userGesture": True})
    return r.get("result", {}).get("result", {}).get("value")


send("Page.enable")
send("Runtime.enable")
send("Log.enable")
time.sleep(2.5)

print("origin:", ev("location.origin"))
print("token:", ev("localStorage.getItem('userToken')"))

t0 = time.time()
r = send("Page.captureScreenshot", {"format": "png"})
print("首页截图:", "OK" if r.get("result", {}).get("data") else r, "%.1fs" % (time.time() - t0))

print("点头像:", ev("document.getElementById('userBtn') && (document.getElementById('userBtn').click(), 'clicked')"))
time.sleep(2.5)
print("location:", ev("location.pathname"))
print("readyState:", ev("document.readyState"))

for n in range(3):
    t0 = time.time()
    try:
        r = send("Page.captureScreenshot", {"format": "png"})
        ok = bool(r.get("result", {}).get("data"))
        print("跳转后截图#%d:" % (n + 1), "OK" if ok else r, "%.1fs" % (time.time() - t0))
    except Exception as e:
        print("跳转后截图#%d 失败:" % (n + 1), type(e).__name__, e)
        break
    time.sleep(0.3)

print("--- 控制台/网络错误 ---")
for e in logs[-12:]:
    print(e.get("level"), e.get("text"), e.get("url", ""))
print("--- 页面元素 ---")
print(ev("JSON.stringify({card:!!document.querySelector('.login-card'),form:!!document.querySelector('#authForm')})"))

try:
    proc.kill()
except Exception:
    pass
