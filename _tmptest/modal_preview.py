# -*- coding: utf-8 -*-
"""资源详情弹窗视觉预览（隔离数据 + 随机端口，不碰正式数据）

跑：python _tmptest/modal_preview.py
输出：_tmptest/mdl-desktop.png / mdl-dark.png / mdl-mobile.png
"""
import base64
import json
import os
import random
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
REAL_DATA = os.path.join(ROOT, "data")
OUT = os.path.join(ROOT, "_tmptest")

DEMO = [{
    "id": "demo-photoshop",
    "title": "Adobe Photoshop 2024 中文完整版（Win / macOS 双平台）",
    "description": "内置 Camera Raw 与 Neural Filters，安装包已解锁全部功能，解压即用。\n包含 Windows 与 macOS 两个版本，附赠 1200 套笔刷和 60 个常用动作预设；安装说明放在压缩包内的「先看我.txt」。\n如果打开提示缺少运行库，先安装包内的 vc_redist 再试一次。",
    "category": "software",
    "tags": ["设计", "修图", "Windows", "macOS"],
    "cover": "/assets/covers/designpack.svg",
    "links": [
        {"netdisk": "百度网盘", "link": "https://pan.baidu.com/s/1demo", "code": "ps24", "size": "3.24 GB"},
        {"netdisk": "夸克网盘", "link": "https://pan.quark.cn/s/demo", "code": "8x2k", "size": "3.24 GB"},
        {"netdisk": "阿里云盘", "link": "https://www.aliyundrive.com/s/demo", "code": "", "size": "3.24 GB"}
    ],
    "version": "2024 v25.3.1",
    "views": 1280, "likes": 86, "featured": True,
    "createdAt": "2026-09-12T03:07:01.606Z", "updatedAt": "2026-10-18T09:22:00.000Z", "rev": 3
}]


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


tmp = tempfile.mkdtemp(prefix="mdl-preview-")
data_dir = os.path.join(tmp, "data")
shutil.copytree(REAL_DATA, data_dir)
open(os.path.join(data_dir, "resources.json"), "w", encoding="utf-8").write(
    json.dumps(DEMO, ensure_ascii=False, indent=2))

port = free_port()
env = dict(os.environ)
env.update({"PORT": str(port), "DATA_DIR": data_dir,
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

# 注册一个临时用户：/list 需要登录
uname = "预览用户" + str(random.randint(1000, 9999))
reg = requests.post(BASE + "/api/auth/register",
                    json={"username": uname, "email": uname + "@example.com", "password": "preview123"},
                    timeout=5).json()
TOKEN = reg["data"]["token"]

cdp = free_port()
profile = tempfile.mkdtemp(prefix="cdp-mdl-")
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

ws = websocket.create_connection(ws_url, suppress_origin=True, timeout=15)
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
    r = send("Runtime.evaluate", {"expression": expr, "returnByValue": True, "userGesture": True})
    return r.get("result", {}).get("result", {}).get("value")


def shot(name):
    try:
        r = send("Page.captureScreenshot", {"format": "png"}, timeout=8)
        d = r.get("result", {}).get("data")
        if d:
            open(os.path.join(OUT, name), "wb").write(base64.b64decode(d))
            print("saved", name)
    except Exception as e:
        print("shot failed", name, e)


def open_modal():
    ev("document.querySelector('#resourceGrid .card').click()")
    time.sleep(1.2)


send("Page.enable")
send("Runtime.enable")

# 登录态 + 深链接进入（同时验证 /list?open=id 会自动弹窗）
send("Page.navigate", {"url": BASE + "/"})
time.sleep(1.2)
ev("localStorage.setItem('userToken', %s)" % json.dumps(TOKEN))
send("Page.navigate", {"url": BASE + "/list"})
time.sleep(2.2)

send("Emulation.setDeviceMetricsOverride", {"width": 1440, "height": 1000, "deviceScaleFactor": 1, "mobile": False})
open_modal()
print("modal open:", ev("document.getElementById('modal').classList.contains('open')"))
shot("mdl-desktop.png")

# 深色
send("Page.navigate", {"url": BASE + "/list"})
time.sleep(1.5)
ev("localStorage.setItem('theme','dark')")
send("Page.reload")
time.sleep(2.0)
open_modal()
shot("mdl-dark.png")
ev("localStorage.setItem('theme','light')")

# 手机
send("Emulation.setDeviceMetricsOverride", {"width": 390, "height": 844, "deviceScaleFactor": 1, "mobile": True})
send("Page.navigate", {"url": BASE + "/list"})
time.sleep(2.0)
open_modal()
shot("mdl-mobile.png")

try: chrome.kill()
except Exception: pass
try: srv.kill()
except Exception: pass
shutil.rmtree(tmp, ignore_errors=True)
