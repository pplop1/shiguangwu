# -*- coding: utf-8 -*-
"""公告弹窗行为自测：标签切换 / 今日不再提示 / 我知道了 / 单条时隐藏标签。

跑：python _tmptest/notice_behavior_check.py
"""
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

NOTICES = [
    {"id": "n1", "title": "第一条公告", "content": "【标题一】\n正文一", "active": True,
     "pinned": True, "createdAt": "2026-10-18T09:00:00.000Z", "updatedAt": "2026-10-20T10:00:00.000Z"},
    {"id": "n2", "title": "第二条公告", "content": "【标题二】\n正文二", "active": True,
     "pinned": False, "createdAt": "2026-10-12T08:00:00.000Z", "updatedAt": "2026-10-12T08:00:00.000Z"}
]


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


tmp = tempfile.mkdtemp(prefix="notice-check-")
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
profile = tempfile.mkdtemp(prefix="cdp-notice-check-")
chrome = subprocess.Popen([
    CHROME, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
    "--remote-allow-origins=*", "--hide-scrollbars",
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
passed = failed = 0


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


def log(ok, name, extra=""):
    global passed, failed
    print(("PASS | " if ok else "FAIL | ") + name + (" | " + extra if extra else ""))
    passed += 1 if ok else 0
    failed += 0 if ok else 1


def is_open():
    return ev("!!document.getElementById('noticeModal') && document.getElementById('noticeModal').classList.contains('open')")


def wait_open(timeout=8):
    end = time.time() + timeout
    while time.time() < end:
        if is_open():
            return True
        time.sleep(0.2)
    return False


try:
    send("Page.enable")
    send("Page.navigate", {"url": BASE + "/"})
    log(wait_open(8), "进站自动弹出公告")

    n_tabs = ev("document.querySelectorAll('#noticeTabs .notice-tab').length")
    log(n_tabs == 2, "两条公告渲染出两个标签", str(n_tabs))
    first = ev("(document.querySelector('#noticeBody .notice-doc-head h3')||{}).textContent||''")
    log(first == "第一条公告", "默认显示第一条", first)

    ev("document.querySelectorAll('#noticeTabs .notice-tab')[1].click()")
    time.sleep(0.4)
    second = ev("(document.querySelector('#noticeBody .notice-doc-head h3')||{}).textContent||''")
    log(second == "第二条公告", "点第二个标签切到第二条", second)
    log(ev("document.querySelectorAll('#noticeTabs .notice-tab')[1].classList.contains('active')"),
        "标签选中态跟着切")

    # 今日不再提示
    ev("document.getElementById('noticeSnooze').click()")
    time.sleep(0.4)
    log(not is_open(), "「今日不再提示」会关掉公告")
    log(ev("!!localStorage.getItem('noticeSnooze')") is True, "写入了今日免打扰记录")
    log(ev("!localStorage.getItem('noticeSeen')") is True, "不会误写成永久已读")

    send("Page.reload")
    time.sleep(2.4)
    log(not is_open(), "当天刷新不会再弹")

    # 清掉免打扰，改用「我知道了」
    ev("localStorage.removeItem('noticeSnooze'); localStorage.removeItem('noticeSeen')")
    send("Page.reload")
    log(wait_open(8), "清掉记录后重新弹出")
    ev("document.querySelector('#noticeModal .notice-foot .btn-primary').click()")
    time.sleep(0.4)
    log(not is_open(), "「我知道了」会关掉公告")
    log(ev("!!localStorage.getItem('noticeSeen')") is True, "写入了永久已读")
    send("Page.reload")
    time.sleep(2.2)
    log(not is_open(), "永久已读后不再弹")

    # 只剩一条时隐藏标签
    ev("""(() => {
      localStorage.removeItem('noticeSeen');
      const orig = API.getNotices;
      API.getNotices = async () => [User.notices[0]];   // 只返回一条，模拟单公告场景
      User.loadNotices().then(() => { API.getNotices = orig; });
      return true;
    })()""")
    time.sleep(0.8)
    log(ev("document.getElementById('noticeTabs').hidden") is True, "只有一条公告时隐藏标签栏")
    log(ev("document.querySelectorAll('#noticeTabs .notice-tab').length") == 0, "标签栏内容已清空")
finally:
    try: chrome.kill()
    except Exception: pass
    try: srv.kill()
    except Exception: pass
    shutil.rmtree(tmp, ignore_errors=True)

print("\n结果：%d 通过 / %d 失败" % (passed, failed))
raise SystemExit(1 if failed else 0)
