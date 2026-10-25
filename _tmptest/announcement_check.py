# -*- coding: utf-8 -*-
"""公告标题选填 / 正文必填 + 前台空标题、空正文兜底（隔离数据）

跑：python _tmptest/announcement_check.py
"""
import json
import os
import re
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
cfg = open(os.path.join(ROOT, "server", "config.js"), encoding="utf-8").read()
PWD = cfg.split("adminPassword: '")[1].split("'")[0]

# 一条无标题有正文、一条老数据空正文
NOTICES = [
    {"id": "n1", "title": "", "content": "这是第一条正文。", "active": True,
     "pinned": False, "createdAt": "2026-10-18T09:00:00.000Z", "updatedAt": "2026-10-20T10:00:00.000Z"},
    {"id": "n2", "title": "", "content": "", "active": True,
     "pinned": False, "createdAt": "2026-10-12T08:00:00.000Z", "updatedAt": "2026-10-12T08:00:00.000Z"}
]


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


tmp = tempfile.mkdtemp(prefix="announce-check-")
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

passed = failed = 0


def log(ok, name, extra=""):
    global passed, failed
    print(("PASS | " if ok else "FAIL | ") + name + (" | " + extra if extra else ""))
    passed += 1 if ok else 0
    failed += 0 if ok else 1


H = {"X-Admin-Token": PWD}


def ev(expr):
    r = send("Runtime.evaluate", {"expression": expr, "returnByValue": True, "userGesture": True})
    return r.get("result", {}).get("result", {}).get("value")


try:
    # ---------- 接口校验 ----------
    r = requests.post(BASE + "/api/announcements",
                      json={"title": "", "content": "没有标题也可以发布", "active": True},
                      headers=H, timeout=5)
    created = (r.json().get("data") or {}) if r.status_code == 200 else {}
    log(r.status_code == 200 and created.get("title") == "",
        "标题留空也能创建公告", "HTTP %s" % r.status_code)
    nid = created.get("id") or ""

    r = requests.post(BASE + "/api/announcements",
                      json={"title": "只有标题", "content": "   ", "active": True}, headers=H, timeout=5)
    log(r.status_code == 400 and "不能为空" in (r.json().get("message") or ""),
        "正文为空会被拒绝（创建）", "HTTP %s · %s" % (r.status_code, r.json().get("message")))

    r = requests.put(BASE + "/api/announcements/" + nid,
                     json={"title": "临时标题", "content": "正文有了"}, headers=H, timeout=5)
    log(r.status_code == 200 and (r.json().get("data") or {}).get("title") == "临时标题",
        "标题可以正常填写", "HTTP %s" % r.status_code)

    r = requests.put(BASE + "/api/announcements/" + nid,
                     json={"title": "", "content": "正文还在"}, headers=H, timeout=5)
    log(r.status_code == 200 and (r.json().get("data") or {}).get("title") == "",
        "编辑时可以把标题清空", "HTTP %s" % r.status_code)

    r = requests.put(BASE + "/api/announcements/" + nid,
                     json={"content": "  "}, headers=H, timeout=5)
    log(r.status_code == 400, "正文为空会被拒绝（编辑）", "HTTP %s" % r.status_code)

    # 后台表单：标题无 required，正文有 required
    html = requests.get(BASE + "/mgr-9f2c7e", timeout=5).text
    title_tag = re.search(r'<input[^>]*id="n-title"[^>]*>', html)
    content_tag = re.search(r'<textarea[^>]*id="n-content"[^>]*>', html)
    log(bool(title_tag) and "required" not in title_tag.group(0),
        "后台标题输入框不再强制必填")
    log(bool(content_tag) and "required" in content_tag.group(0),
        "后台正文输入框标记为必填")

    # ---------- 前端兜底 ----------
    cdp = free_port()
    profile = tempfile.mkdtemp(prefix="cdp-announce-")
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

    def send(method, params=None, timeout=10):
        _id[0] += 1
        mid = _id[0]
        ws.settimeout(timeout)
        ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
        while True:
            msg = json.loads(ws.recv())
            if msg.get("id") == mid:
                return msg

    send("Page.enable")
    send("Page.navigate", {"url": BASE + "/"})
    for _ in range(40):
        if ev("document.getElementById('noticeModal') && document.getElementById('noticeModal').classList.contains('open')"):
            break
        time.sleep(0.2)

    labels = ev("[...document.querySelectorAll('#noticeTabs .notice-tab')].map(t => t.textContent.trim())")
    log(labels == ["公告 1", "公告 2", "公告 3"], "无标题的标签用「公告 N」兜底", str(labels))

    h3 = ev("(document.querySelector('#noticeBody .notice-doc-head h3')||{}).textContent||''")
    text = ev("(document.querySelector('#noticeBody .notice-doc-text')||{}).textContent||''")
    log(h3 == "站点公告" and "正文还在" in text,
        "无标题时用「站点公告」兜底，正文照常展示", "%s / %s" % (h3, text.strip()[:16]))

    rect_before = ev("(() => { const b=document.querySelector('#noticeModal .modal-panel').getBoundingClientRect(); return [Math.round(b.width), Math.round(b.height)]; })()")

    # 第二条（无标题、有正文）
    ev("document.querySelectorAll('#noticeTabs .notice-tab')[1].click()")
    time.sleep(0.3)
    h3b = ev("(document.querySelector('#noticeBody .notice-doc-head h3')||{}).textContent||''")
    txtb = ev("(document.querySelector('#noticeBody .notice-doc-text')||{}).textContent||''")
    log(h3b == "站点公告" and "这是第一条正文" in txtb, "切换后无标题公告仍正常", "%s / %s" % (h3b, txtb.strip()[:16]))

    # 第三条（老数据、正文为空）
    ev("document.querySelectorAll('#noticeTabs .notice-tab')[2].click()")
    time.sleep(0.3)
    empty = ev("(document.querySelector('#noticeBody .notice-doc-empty')||{}).textContent||''")
    log("没有正文" in empty, "正文为空时显示兜底文案", empty)
    log(ev("!!document.querySelector('#noticeBody .notice-doc-time')")
        and ev("!!document.querySelector('#noticeBody .notice-doc-head h3')"),
        "空正文时标题行、日期和结构仍在")

    rect_after = ev("(() => { const b=document.querySelector('#noticeModal .modal-panel').getBoundingClientRect(); return [Math.round(b.width), Math.round(b.height)]; })()")
    log(rect_before == rect_after, "切换不同内容时弹窗尺寸保持不变", "%s → %s" % (rect_before, rect_after))

    try: chrome.kill()
    except Exception: pass
finally:
    try: srv.kill()
    except Exception: pass
    shutil.rmtree(tmp, ignore_errors=True)

print("\n结果：%d 通过 / %d 失败" % (passed, failed))
raise SystemExit(1 if failed else 0)
