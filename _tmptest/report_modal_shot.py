# -*- coding: utf-8 -*-
"""只为截图：反馈弹窗（浅色/深色/移动）+ 后台反馈列表（含网盘标签）"""
import base64, json, os, re, shutil, socket, subprocess, sys, time, atexit
import requests, websocket

PROJECT = r"D:\项目\share"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
TMP_DATA = os.path.join(PROJECT, "_tmptest", ".shot-data")
NODE = shutil.which("node")
OUT = os.path.join(PROJECT, "_tmptest")

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

APP_PORT, CDP_PORT = free_port(), free_port()
BASE = "http://127.0.0.1:%d" % APP_PORT
TEMP_PWD = "Shot-temp-2026"

srv = proc = None
def cleanup():
    for p in (srv, proc):
        try:
            if p: p.kill()
        except Exception: pass
    shutil.rmtree(TMP_DATA, ignore_errors=True)
    shutil.rmtree(os.path.join(OUT, ".shot-chrome"), ignore_errors=True)
atexit.register(cleanup)

cleanup()
os.makedirs(TMP_DATA, exist_ok=True)
for n in os.listdir(os.path.join(PROJECT, "data")):
    src = os.path.join(PROJECT, "data", n)
    if os.path.isfile(src): shutil.copy2(src, os.path.join(TMP_DATA, n))

# 在副本里设一个已知的后台密码（只影响隔离环境）
subprocess.run([NODE, "-e", """
const s = require('%s/server/settings.js');
s.setAdminPassword(%s);
""" % (PROJECT.replace("\\", "/"), json.dumps(TEMP_PWD))],
    cwd=PROJECT, env=dict(os.environ, OBFUSCATE="0", DATA_DIR=TMP_DATA), check=True,
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

# 造资源
THREE = "shot-three"
RES = os.path.join(TMP_DATA, "resources.json")
items = json.load(open(RES, encoding="utf-8"))
items = [x for x in items if x.get("id") != THREE]
items.insert(0, {
    "id": THREE, "title": "周杰伦无损音乐合集（2000-2024）", "description": "整理自公开分享，含全部录音室专辑。",
    "category": "movie", "tags": ["音乐", "无损", "华语"], "cover": "",
    "links": [
        {"netdisk": "夸克网盘", "link": "https://pan.quark.cn/s/8f3c2d1a", "code": "qk8f", "size": ""},
        {"netdisk": "百度网盘", "link": "https://pan.baidu.com/s/1AbCdEfGh", "code": "b2k9", "size": ""},
        {"netdisk": "阿里云盘", "link": "https://www.alipan.com/s/XyZ123abc", "code": "", "size": ""}
    ],
    "version": "", "views": 12, "likes": 3, "featured": True,
    "createdAt": "2026-10-29T10:00:00.000Z", "updatedAt": "2026-10-29T10:00:00.000Z", "rev": 1
})
json.dump(items, open(RES, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

srv = subprocess.Popen([NODE, os.path.join(PROJECT, "server", "server.js")], cwd=PROJECT,
                       env=dict(os.environ, OBFUSCATE="0", PORT=str(APP_PORT), DATA_DIR=TMP_DATA),
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
s = requests.Session(); s.trust_env = False
for _ in range(80):
    try:
        if s.get(BASE + "/health", timeout=1).ok: break
    except Exception: pass
    time.sleep(0.2)

# 造两条反馈（一条百度、一条夸克），让后台列表有内容
otok = s.post(BASE + "/api/login", json={"password": TEMP_PWD}, timeout=5).json()["data"]["token"]
utok = (s.post(BASE + "/api/auth/register", json={
    "username": "shotuser", "email": "shot@example.com", "password": "Test-pass-123"
}, timeout=5).json().get("data") or {}).get("token", "")
s.post(BASE + "/api/reports", headers={"X-User-Token": utok},
       json={"resourceId": THREE, "netdisk": "百度网盘"}, timeout=5)

profile = os.path.join(OUT, ".shot-chrome")
proc = subprocess.Popen([CHROME, "--headless=new", "--hide-scrollbars", "--no-first-run",
                         "--user-data-dir=" + profile, "--remote-debugging-port=%d" % CDP_PORT,
                         "--window-size=1440,900", BASE],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
ws_url = None
for _ in range(80):
    try:
        for t in s.get("http://127.0.0.1:%d/json/list" % CDP_PORT, timeout=1).json():
            if t.get("type") == "page" and t.get("url", "").startswith(BASE):
                ws_url = t["webSocketDebuggerUrl"]; break
        if ws_url: break
    except Exception: pass
    time.sleep(0.25)

ws = websocket.create_connection(ws_url, suppress_origin=True, timeout=30)
_id = [0]
def send(m, p=None):
    _id[0] += 1; mid = _id[0]
    ws.send(json.dumps({"id": mid, "method": m, "params": p or {}}))
    while True:
        r = json.loads(ws.recv())
        if r.get("id") == mid: return r
def ev(e):
    return send("Runtime.evaluate", {"expression": e, "awaitPromise": True,
                                     "returnByValue": True, "userGesture": True}
                ).get("result", {}).get("result", {}).get("value")
def shot(name, clip=None):
    p = {"format": "png"}
    if clip: p["clip"] = clip
    d = send("Page.captureScreenshot", p).get("result", {}).get("data")
    if d:
        open(os.path.join(OUT, name), "wb").write(base64.b64decode(d))
        print("已保存", name, "→", clip or "整页")

send("Page.enable"); send("Runtime.enable"); time.sleep(1)
ev("localStorage.setItem('userToken', %s); localStorage.setItem('theme','light')" % json.dumps(utok))
send("Page.navigate", {"url": BASE + "/list?open=" + THREE}); time.sleep(3.2)
ev("""(() => { const b=[...document.querySelectorAll('#noticeModal button')]
  .find(x=>x.textContent.trim()==='我知道了'); if(b) b.click(); })()""")
time.sleep(0.5)
ev("""(() => { const b=document.querySelector('[data-report]'); if(b) b.click(); })()""")
time.sleep(0.9)
shot("report-light.png", {"x": 390, "y": 170, "width": 660, "height": 560, "scale": 1})

ev("UI.applyTheme('dark')"); time.sleep(0.7)
shot("report-dark.png", {"x": 390, "y": 170, "width": 660, "height": 560, "scale": 1})
ev("UI.applyTheme('light')")

send("Emulation.setDeviceMetricsOverride", {"width": 390, "height": 844, "deviceScaleFactor": 2, "mobile": True})
time.sleep(0.8)
shot("report-mobile.png")
send("Emulation.clearDeviceMetricsOverride")

# 后台反馈列表
ev("localStorage.setItem('adminToken', %s)" % json.dumps(otok))
send("Page.navigate", {"url": BASE + "/mgr-9f2c7e"}); time.sleep(2.5)
ev("""(() => { const a=document.querySelector('[data-page="reports"]');
  if(a) a.click(); })()""")
time.sleep(2.0)
shot("report-admin.png", {"x": 240, "y": 90, "width": 900, "height": 420, "scale": 1})
print("完成")
