# -*- coding: utf-8 -*-
"""改后台密码后，站长会话不能断（隔离数据 + 随机端口）

跑：python _tmptest/admin_pw_session_check.py
"""
import base64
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
PWD = re.search(r"adminPassword:\s*'([^']*)'", cfg).group(1)
NEWP = "tmpPw" + str(int(time.time()))[-6:]


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


tmp = tempfile.mkdtemp(prefix="pwcheck-")
data_dir = os.path.join(tmp, "data")
shutil.copytree(REAL_DATA, data_dir)
# 确保测试从 config 的密码开始（settings 里可能已被改过）
st = json.load(open(os.path.join(data_dir, "settings.json"), encoding="utf-8"))
st["adminPassword"] = ""
json.dump(st, open(os.path.join(data_dir, "settings.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)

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


cdp = free_port()
profile = tempfile.mkdtemp(prefix="cdp-pw-")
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
        if ws_url: break
    except Exception:
        pass
    time.sleep(0.25)

ws = websocket.create_connection(ws_url, suppress_origin=True, timeout=10)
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


def ev(expr, wait=True):
    r = send("Runtime.evaluate", {"expression": expr, "awaitPromise": wait,
                                  "returnByValue": True, "userGesture": True})
    return r.get("result", {}).get("result", {}).get("value")


try:
    send("Page.enable")
    send("Runtime.enable")

    # 用真实的登录表单登录（顺便验一下登录后存的是随机会话令牌，不是密码本身）
    send("Page.navigate", {"url": BASE + "/mgr-9f2c7e"})
    time.sleep(2.2)
    log(ev("!document.getElementById('loginView').hidden"), "未登录先看到登录页")
    ev("""(() => {
      document.getElementById('passwordInput').value = %s;
      document.getElementById('loginForm').requestSubmit();
      return true;
    })()""" % json.dumps(PWD))
    time.sleep(1.8)
    log(ev("!document.getElementById('panelView').hidden"), "站长进入管理面板")
    tok0 = ev("localStorage.getItem('adminToken')") or ""
    log(len(tok0) >= 32 and tok0 != PWD, "登录后存的是随机会话令牌", tok0[:8] + "…")

    # 刷新：会话恢复改走 getSync 校验令牌，不能把令牌当密码再登录一遍
    send("Page.reload")
    time.sleep(2.4)
    log(ev("!document.getElementById('panelView').hidden"), "刷新后仍是登录态（会话令牌有效）")

    # 调后台自己的改密方法（和点「保存」走同一条路径）
    ev("""(() => {
      document.getElementById('ap-old').value = %s;
      document.getElementById('ap-new').value = %s;
      document.getElementById('ap-confirm').value = %s;
      Admin.saveAdminPw();
      return true;
    })()""" % (json.dumps(PWD), json.dumps(NEWP), json.dumps(NEWP)))
    time.sleep(1.6)

    token_now = ev("localStorage.getItem('adminToken')") or ""
    log(len(token_now) >= 32 and token_now != NEWP,
        "改密后换成了随机会话令牌（不再是密码本身）", token_now[:8] + "…")

    # 文件里不能再出现明文密码
    st_now = json.load(open(os.path.join(data_dir, "settings.json"), encoding="utf-8"))
    raw = json.dumps(st_now, ensure_ascii=False)
    log(NEWP not in raw and bool(st_now.get("adminPasswordHash")),
        "settings.json 里只有密码哈希，没有明文")

    # 用页面里的 API 再打一个需要站长的接口：令牌没换的话这里会 401
    check = ev("""(async () => {
      try { await API.getAudit({ page: 1 }); return 'ok'; }
      catch (e) { return 'fail:' + e.message; }
    })()""")
    log(check == "ok", "改密后后台接口仍可正常调用", str(check))

    r_old = requests.post(BASE + "/api/login", json={"password": PWD}, timeout=5)
    r_new = requests.post(BASE + "/api/login", json={"password": NEWP}, timeout=5)
    log(r_old.status_code == 401 and r_new.status_code == 200,
        "旧密码失效、新密码可登录", "旧=%s 新=%s" % (r_old.status_code, r_new.status_code))
finally:
    try: chrome.kill()
    except Exception: pass
    try: srv.kill()
    except Exception: pass
    shutil.rmtree(tmp, ignore_errors=True)

print("\n结果：%d 通过 / %d 失败" % (passed, failed))
raise SystemExit(1 if failed else 0)
