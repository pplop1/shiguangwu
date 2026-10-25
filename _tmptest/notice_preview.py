# -*- coding: utf-8 -*-
"""公告框视觉预览（隔离数据 + 随机端口）

跑：python _tmptest/notice_preview.py
输出：_tmptest/notice-desktop.png / notice-dark.png / notice-mobile.png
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
REAL_DATA = os.path.join(ROOT, "data")
OUT = os.path.join(ROOT, "_tmptest")

NOTICES = [
    {
        "id": "n-demo-1",
        "title": "站点更新说明（2026 年 10 月）",
        "content": "【站点重要公告】\n"
                   "为保证资源可用性，本站对资源详情与后台管理做了一轮调整，请留意以下说明。\n\n"
                   "一、资源详情的查看方式\n"
                   "现在点击任意资源卡片即可在弹窗中查看网盘、提取码与文件大小，不再跳转独立页面。\n"
                   "如果链接打不开，可以直接在弹窗底部点「链接失效」，我会尽快核实并更换。\n\n"
                   "二、资源收录与更新\n"
                   "新增资源会优先补充百度网盘与夸克网盘的备用链接；同一资源有多个网盘时，任选其一即可。\n"
                   "影视、教程类资源更新较慢，请以列表页的「更新时间」为准。\n\n"
                   "三、账号与反馈\n"
                   "浏览资源需要先登录；点赞、收藏会记在你的账号下。\n"
                   "遇到问题可以通过页脚的说明联系我，感谢还在用这个站的朋友。",
        "active": True,
        "pinned": True,
        "createdAt": "2026-10-18T09:00:00.000Z",
        "updatedAt": "2026-10-20T10:30:00.000Z"
    },
    {
        "id": "n-demo-2",
        "title": "部分网盘链接失效的说明",
        "content": "最近夸克网盘对公开分享做了一轮清理，部分老链接可能已经失效。\n"
                   "看到失效提示可以直接反馈，我会优先补百度网盘或阿里云盘的备用链接。",
        "active": True,
        "pinned": False,
        "createdAt": "2026-10-12T08:00:00.000Z",
        "updatedAt": "2026-10-12T08:00:00.000Z"
    }
]



def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


tmp = tempfile.mkdtemp(prefix="notice-preview-")
data_dir = os.path.join(tmp, "data")
shutil.copytree(REAL_DATA, data_dir)
open(os.path.join(data_dir, "announcements.json"), "w", encoding="utf-8").write(
    json.dumps(NOTICES, ensure_ascii=False, indent=2))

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

cdp = free_port()
profile = tempfile.mkdtemp(prefix="cdp-notice-")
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


send("Page.enable")
send("Runtime.enable")

# 桌面
send("Emulation.setDeviceMetricsOverride", {"width": 1440, "height": 1000, "deviceScaleFactor": 1, "mobile": False})
send("Page.navigate", {"url": BASE + "/"})
time.sleep(3.0)
print("notice open:", ev("document.getElementById('noticeModal').classList.contains('open')"))
print("panel:", ev("(() => { const b=document.getElementById('noticeModal').querySelector('.modal-panel').getBoundingClientRect(); return [Math.round(b.width), Math.round(b.height)]; })()"))
shot("notice-desktop.png")

# 深色（重载后公告还会再弹，因为没点“我知道了”）
ev("localStorage.setItem('theme','dark')")
send("Page.reload")
time.sleep(2.8)
shot("notice-dark.png")
ev("localStorage.setItem('theme','light')")

# 手机
send("Emulation.setDeviceMetricsOverride", {"width": 390, "height": 844, "deviceScaleFactor": 1, "mobile": True})
send("Page.navigate", {"url": BASE + "/"})
time.sleep(2.8)
print("mobile panel:", ev("(() => { const b=document.getElementById('noticeModal').querySelector('.modal-panel').getBoundingClientRect(); return [Math.round(b.width), Math.round(b.height)]; })()"))
shot("notice-mobile.png")

try: chrome.kill()
except Exception: pass
try: srv.kill()
except Exception: pass
shutil.rmtree(tmp, ignore_errors=True)
