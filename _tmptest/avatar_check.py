# -*- coding: utf-8 -*-
"""图片头像 + 用户名 1–12 校验验收（隔离数据）"""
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


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


tmp = tempfile.mkdtemp(prefix="avatar-check2-")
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

passed = failed = 0


def log(ok, name, extra=""):
    global passed, failed
    print(("PASS | " if ok else "FAIL | ") + name + (" | " + extra if extra else ""))
    passed += 1 if ok else 0
    failed += 0 if ok else 1


try:
    site = requests.get(BASE + "/api/site", timeout=5).json()["data"]
    avatars = site.get("avatars") or []
    urls = [a["url"] for a in avatars]
    names = {a["url"]: a["name"] for a in avatars}
    log(len(avatars) == 10, "站点返回 10 张内置头像", "数量=%s" % len(avatars))

    uname = "头像" + str(int(time.time()))[-5:]
    reg = requests.post(BASE + "/api/auth/register",
                        json={"username": uname, "email": uname + "@e.com", "password": "avatar123"},
                        timeout=5).json()
    token = reg["data"]["token"]
    first_avatar = reg["data"]["user"].get("avatar", "")
    log(first_avatar in urls, "注册后随机分配图片头像", first_avatar)

    me = requests.get(BASE + "/api/auth/me", headers={"X-User-Token": token}, timeout=5).json()["data"]
    log(me.get("avatar") == first_avatar, "头像随登录态持久返回")

    r = requests.put(BASE + "/api/me/avatar", json={"avatar": "/assets/avatars/av-06.svg"},
                     headers={"X-User-Token": token}, timeout=5)
    log(r.status_code == 200 and r.json()["data"]["avatar"].startswith("/assets/avatars/av-06.svg"),
        "切换到指定内置头像")

    r = requests.put(BASE + "/api/me/avatar", json={"avatar": ""},
                     headers={"X-User-Token": token}, timeout=5)
    log(r.status_code == 400, "不再允许空头像（文字头像已移除）", "HTTP %s" % r.status_code)

    r = requests.put(BASE + "/api/me/avatar", json={"avatar": "https://evil.example/x.png"},
                     headers={"X-User-Token": token}, timeout=5)
    log(r.status_code == 400, "拒绝非内置头像 URL", "HTTP %s" % r.status_code)

    # 用户名边界：1 字符可注册、12 字符可注册、13 字符 400
    one = requests.post(BASE + "/api/auth/register",
                        json={"username": "龘", "email": "one@e.com", "password": "avatar123"},
                        timeout=5)
    log(one.status_code == 200, "1 个字符的用户名可注册", "HTTP %s" % one.status_code)

    twelve = requests.post(BASE + "/api/auth/register",
                           json={"username": "abcdefghijkl", "email": "twelve@e.com", "password": "avatar123"},
                           timeout=5)
    log(twelve.status_code == 200, "12 个字符的用户名可注册", "HTTP %s" % twelve.status_code)

    thirteen = requests.post(BASE + "/api/auth/register",
                             json={"username": "超" * 13, "email": "thirteen@e.com", "password": "avatar123"},
                             timeout=5)
    msg13 = thirteen.json().get("message", "") if thirteen.status_code != 200 else ""
    log(thirteen.status_code == 400 and "1～12" in msg13,
        "13 个字符的用户名被拒绝并给出 1～12 提示", "HTTP %s · %s" % (thirteen.status_code, msg13))

    # 浏览器：登录页前端校验 + 我的中心头像选择
    cdp = free_port()
    profile = tempfile.mkdtemp(prefix="cdp-avatar2-")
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

    def ev(expr):
        return send("Runtime.evaluate", {"expression": expr, "returnByValue": True, "userGesture": True}) \
            .get("result", {}).get("result", {}).get("value")

    def shot(name):
        r = send("Page.captureScreenshot", {"format": "png"}, timeout=8)
        open(os.path.join(ROOT, "_tmptest", name), "wb").write(base64.b64decode(r["result"]["data"]))
        print("saved", name)

    send("Page.enable")
    send("Page.navigate", {"url": BASE + "/login"})
    time.sleep(1.8)
    ev("document.querySelector('[data-auth=\"register\"]').click()")
    time.sleep(0.3)
    ev("""(() => {
      document.getElementById('authUsername').value = '超'.repeat(13);
      document.getElementById('authEmail').value = 'front@e.com';
      document.getElementById('authPassword').value = 'avatar123';
      document.getElementById('authForm').requestSubmit();
    })()""")
    time.sleep(0.5)
    front = ev("""(() => ({
      err: (document.getElementById('authError') || {}).textContent || '',
      hidden: (document.getElementById('authError') || {}).hidden,
      url: location.pathname
    }))()""")
    log(bool(front) and '1～12' in front["err"] and front["hidden"] is False and front["url"] == "/login",
        "前端注册表单拦截超长用户名并显示明确提示", str(front))

    # 登录测试账号，进入我的中心
    ev("localStorage.setItem('userToken', %s)" % json.dumps(token))
    send("Page.navigate", {"url": BASE + "/my"})
    time.sleep(2.0)
    ev("(() => { const m=document.getElementById('noticeModal'); if(m) m.remove(); return true; })()")

    log("/assets/avatars/av-06.svg" in (ev("(document.querySelector('#myAvatar img')||{}).src || ''") or ""),
        "我的中心显示图片头像")
    log("/assets/avatars/av-06.svg" in (ev("(document.querySelector('#userAvatar img')||{}).src || ''") or ""),
        "顶栏显示图片头像")

    ev("document.getElementById('myAvatarBtn').click()")
    time.sleep(0.5)
    pick = ev("""(() => ({
      open: document.getElementById('avatarModal').classList.contains('open'),
      options: document.querySelectorAll('#avatarGrid .avatar-option').length,
      active: (document.querySelector('#avatarGrid .avatar-option.active .avatar-name') || {}).textContent || '',
      letterTiles: document.querySelectorAll('#avatarGrid .avatar-letter, #avatarGrid [data-avatar=""]').length,
      loaded: [...document.querySelectorAll('#avatarGrid img')].every(i => i.complete && i.naturalWidth > 0),
      focus: (document.activeElement || {}).className || ''
    }))()""")
    expected_name = [a["name"] for a in avatars if "av-06" in a["url"]][0]
    log(bool(pick) and pick["open"] and pick["options"] == 10 and pick["active"] == expected_name
        and pick["letterTiles"] == 0 and pick["loaded"] and "modal-panel" in pick["focus"],
        "头像选择器只有 10 张图片、当前项选中、图片加载正常", str(pick))
    shot("avatar-picker2.png")

    ev("document.querySelectorAll('#avatarGrid .avatar-option')[4].click()")  # av-05
    time.sleep(0.9)
    after = ev("""(() => ({
      closed: !document.getElementById('avatarModal').classList.contains('open'),
      my: (document.querySelector('#myAvatar img') || {}).src || '',
      top: (document.querySelector('#userAvatar img') || {}).src || ''
    }))()""")
    log(bool(after) and after["closed"] and "/assets/avatars/av-05.svg" in after["my"]
        and "/assets/avatars/av-05.svg" in after["top"],
        "点选后立即切换并同步顶栏", str(after))

    send("Page.reload"); time.sleep(1.7)
    ev("(() => { const m=document.getElementById('noticeModal'); if(m) m.remove(); return true; })()")
    log("/assets/avatars/av-05.svg" in (ev("(document.querySelector('#myAvatar img')||{}).src || ''") or ""),
        "刷新后头像仍然保留")

    try: chrome.kill()
    except Exception: pass
finally:
    try: srv.kill()
    except Exception: pass
    shutil.rmtree(tmp, ignore_errors=True)

print("\n结果：%d 通过 / %d 失败" % (passed, failed))
raise SystemExit(1 if failed else 0)
