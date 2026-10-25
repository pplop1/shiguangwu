# -*- coding: utf-8 -*-
"""站点信息可编辑 + 页面文字入口精简（隔离数据）

跑：python _tmptest/site_meta_check.py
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
cfg = open(os.path.join(ROOT, "server", "config.js"), encoding="utf-8").read()
PWD = cfg.split("adminPassword: '")[1].split("'")[0]


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


tmp = tempfile.mkdtemp(prefix="site-meta-")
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


H = {"X-Admin-Token": PWD}
try:
    site0 = requests.get(BASE + "/api/site", timeout=5).json()["data"]
    log(all(k in site0 for k in ("siteName", "siteTitle", "siteIcon")),
        "站点接口返回可编辑字段", str({k: site0.get(k) for k in ("siteName", "siteTitle", "siteIcon")}))
    html_default = requests.get(BASE + "/", timeout=5).text
    html_my = requests.get(BASE + "/my", timeout=5).text
    html_admin = requests.get(BASE + "/mgr-9f2c7e", timeout=5).text
    log("<title>拾光坞</title>" in html_default and "<title>拾光坞</title>" in html_my
        and "<title>拾光坞</title>" in html_admin,
        "前后台默认标签页标题为站点名称（非空、不含 IP）")

    r = requests.put(BASE + "/api/settings",
                     json={"siteName": "测试站", "siteTitle": "测试标签标题", "siteIcon": "/assets/covers/default.svg"},
                     headers=H, timeout=5)
    log(r.status_code == 200, "保存站点名称/标题/图标", "HTTP %s" % r.status_code)

    html = requests.get(BASE + "/", timeout=5).text
    html_admin2 = requests.get(BASE + "/mgr-9f2c7e", timeout=5).text
    log("<title>测试标签标题</title>" in html and 'href="/assets/covers/default.svg"' in html,
        "服务端把标签页标题与图标注入前台 HTML")
    log("<title>测试标签标题</title>" in html_admin2, "后台标签页使用同一个站点标题")

    site = requests.get(BASE + "/api/site", timeout=5).json()["data"]
    log(site.get("siteName") == "测试站" and site.get("siteTitle") == "测试标签标题"
        and site.get("siteIcon") == "/assets/covers/default.svg",
        "公开站点接口同步新值", str({k: site.get(k) for k in ("siteName", "siteTitle", "siteIcon")}))

    # 上传图标接口
    png = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Y9ZQmcAAAAASUVORK5CYII=")
    r = requests.post(BASE + "/api/settings/site-icon", files={"file": ("icon.png", png, "image/png")},
                      headers=H, timeout=5)
    up = (r.json().get("data") or {}) if r.status_code == 200 else {}
    log(r.status_code == 200 and str(up.get("url", "")).startswith("/uploads/"),
        "站点图标可以上传", "HTTP %s · %s" % (r.status_code, up.get("url")))
    if up.get("url"):
        requests.put(BASE + "/api/settings", json={"siteIcon": up["url"]}, headers=H, timeout=5)

    # 注册普通用户，看列表 / 我的中心页面
    uname = "meta" + str(int(time.time()))[-5:]
    reg = requests.post(BASE + "/api/auth/register",
                        json={"username": uname, "email": uname + "@e.com", "password": "meta12345"},
                        timeout=5).json()
    token = reg["data"]["token"]

    cdp = free_port()
    profile = tempfile.mkdtemp(prefix="cdp-meta-")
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

    send("Page.enable")
    send("Page.navigate", {"url": BASE + "/"})
    time.sleep(1.2)
    ev("localStorage.setItem('userToken', %s)" % json.dumps(token))
    send("Page.reload")
    time.sleep(2.2)
    ev("(() => { const m=document.getElementById('noticeModal'); if(m) m.remove(); return true; })()")

    brand = ev("""(() => ({
      title: document.title,
      name: (document.getElementById('siteName') || {}).textContent || '',
      icon: (document.querySelector('#brandMark img') || {}).src || ''
    }))()""")
    log(bool(brand) and brand["title"] == "测试标签标题" and brand["name"] == "测试站" and "/uploads/" in brand["icon"],
        "顶栏与浏览器标签页同步自定义名称/图标", str(brand))

    for path, label, expect in [("/list", "列表页", "全部资源"), ("/my", "我的中心", "我的中心")]:
        send("Page.navigate", {"url": BASE + path})
        time.sleep(1.8)
        ev("(() => { const m=document.getElementById('noticeModal'); if(m) m.remove(); return true; })()")
        state = ev("""(() => ({
          items: [...document.querySelectorAll('.side-nav .nav-link')].map(a => a.textContent.trim()),
          title: (document.querySelector('.page-title') || {}).textContent || '',
          tab: document.title
        }))()""")
        log(bool(state) and state["items"] == ["全部资源", "我的中心"] and state["title"] == expect,
            "%s保留侧栏与页头，浏览器标签页标题不拼页面名" % label,
            "侧栏=%s · 页头=%s · tab=%s" % ((state or {}).get("items"), (state or {}).get("title"), (state or {}).get("tab")))

    # 后台「站点设置」页
    ev("localStorage.setItem('adminToken', %s)" % json.dumps(PWD))
    send("Page.navigate", {"url": BASE + "/mgr-9f2c7e"})
    time.sleep(2.4)
    ev("document.querySelector('#adminPages [data-page=\"footer\"]').click()")
    time.sleep(1.0)
    admin = ev("""(() => ({
      name: (document.getElementById('siteNameInput') || {}).value || '',
      title: (document.getElementById('siteTitleInput') || {}).value || '',
      preview: (document.getElementById('siteIconPreview') || {}).src || '',
      head: (document.querySelector('#pageFooter .admin-title') || {}).textContent || '',
      tab: document.title
    }))()""")
    log(bool(admin) and admin["name"] == "测试站" and admin["title"] == "测试标签标题"
        and "/uploads/" in admin["preview"] and admin["head"] == "站点设置"
        and admin["tab"] == "测试标签标题",
        "后台站点设置可读取/编辑名称、标题与图标，标签页标题与前台一致", str(admin))

    try: chrome.kill()
    except Exception: pass

    # 清理（临时数据）
    requests.put(BASE + "/api/settings", json={"siteName": "", "siteTitle": "", "siteIcon": ""},
                 headers=H, timeout=5)
finally:
    try: srv.kill()
    except Exception: pass
    shutil.rmtree(tmp, ignore_errors=True)

print("\n结果：%d 通过 / %d 失败" % (passed, failed))
raise SystemExit(1 if failed else 0)
