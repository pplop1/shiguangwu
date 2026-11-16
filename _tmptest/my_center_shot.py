# -*- coding: utf-8 -*-
"""我的中心截图：桌面 / 深色 / 移动 + 编辑资料弹窗"""
import base64, json, os, shutil, socket, subprocess, sys, time, atexit
import requests, websocket

PROJECT = r"D:\项目\share"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
TMP_DATA = os.path.join(PROJECT, "_tmptest", ".myshot-data")
NODE = shutil.which("node")
OUT = os.path.join(PROJECT, "_tmptest")

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

APP_PORT, CDP_PORT = free_port(), free_port()
BASE = "http://127.0.0.1:%d" % APP_PORT

srv = proc = None
def cleanup():
    for p in (srv, proc):
        try:
            if p: p.kill()
        except Exception: pass
    shutil.rmtree(TMP_DATA, ignore_errors=True)
    shutil.rmtree(os.path.join(OUT, ".myshot-chrome"), ignore_errors=True)
atexit.register(cleanup)

cleanup()
os.makedirs(TMP_DATA, exist_ok=True)
for n in os.listdir(os.path.join(PROJECT, "data")):
    src = os.path.join(PROJECT, "data", n)
    if os.path.isfile(src): shutil.copy2(src, os.path.join(TMP_DATA, n))

_now = "2026-10-30T02:00:00.000Z"
RES = os.path.join(TMP_DATA, "resources.json")
items = json.load(open(RES, encoding="utf-8"))
items = [x for x in items if x.get("id") != "myshot-res"]
items.insert(0, {
    "id": "myshot-res", "title": "周杰伦无损音乐合集（2000-2024）", "description": "整理自公开分享。",
    "category": "movie", "tags": ["音乐"], "cover": "",
    "links": [{"netdisk": "夸克网盘", "link": "https://pan.quark.cn/s/abc123", "code": "qk8f", "size": ""}],
    "version": "", "views": 12, "likes": 3, "featured": True,
    "createdAt": _now, "updatedAt": _now, "rev": 1
})
json.dump(items, open(RES, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

ANN = os.path.join(TMP_DATA, "announcements.json")
anns = json.load(open(ANN, encoding="utf-8"))
_ann_content = (
    "最近给站点换了一台更快的机器，加载速度提升明显。\n\n"
    "【本次改动】\n"
    "1. 列表页首屏更快\n"
    "2. 图片改为懒加载，流量更省\n"
    "3. 移动端按钮更好点\n\n"
    "如果还有哪里卡，欢迎直接在资源里点「链接失效？」告诉我们。"
)
anns.insert(0, {"id": "myshot-ann", "title": "站点速度优化完成，欢迎反馈",
                "content": _ann_content, "active": True, "pinned": True,
                "createdAt": _now, "updatedAt": _now, "rev": 1})
json.dump(anns, open(ANN, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

srv = subprocess.Popen([NODE, os.path.join(PROJECT, "server", "server.js")], cwd=PROJECT,
                       env=dict(os.environ, OBFUSCATE="0", PORT=str(APP_PORT), DATA_DIR=TMP_DATA),
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
s = requests.Session(); s.trust_env = False
for _ in range(80):
    try:
        if s.get(BASE + "/health", timeout=1).ok: break
    except Exception: pass
    time.sleep(0.2)

utok = (s.post(BASE + "/api/auth/register", json={
    "username": "拾光小助手", "email": "hello@example.com", "password": "Test-pass-123"
}, timeout=5).json().get("data") or {}).get("token", "")
s.post(BASE + "/api/reports", headers={"X-User-Token": utok},
       json={"resourceId": "myshot-res", "netdisk": "夸克网盘"}, timeout=5)

profile = os.path.join(OUT, ".myshot-chrome")
proc = subprocess.Popen([CHROME, "--headless=new", "--hide-scrollbars", "--no-first-run",
                         "--user-data-dir=" + profile, "--remote-debugging-port=%d" % CDP_PORT,
                         "--window-size=1440,1200", BASE],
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
        print("已保存", name)

send("Page.enable"); send("Runtime.enable"); time.sleep(1)
ev("localStorage.setItem('userToken', %s); localStorage.setItem('theme','light')" % json.dumps(utok))
send("Page.navigate", {"url": BASE + "/my"}); time.sleep(3.2)
ev("""(() => { const b=[...document.querySelectorAll('#noticeModal button')]
  .find(x=>x.textContent.trim()==='我知道了'); if(b) b.click(); })()""")
time.sleep(0.6)
shot("my-light.png", {"x": 0, "y": 0, "width": 1440, "height": 900, "scale": 1})

ev("UI.applyTheme('dark')"); time.sleep(0.7)
shot("my-dark.png", {"x": 0, "y": 0, "width": 1440, "height": 900, "scale": 1})
ev("UI.applyTheme('light')")

# 编辑资料（PC）
ev("document.getElementById('myEditBtn').click()"); time.sleep(0.9)
shot("my-profile.png", {"x": 400, "y": 150, "width": 640, "height": 620, "scale": 1})
ev("document.getElementById('profileModal').classList.remove('open')"); time.sleep(0.3)

# 公告详情（PC）
ev("document.querySelectorAll('#myNoticeList [data-notice]')[0].click()"); time.sleep(0.9)
shot("my-notice.png", {"x": 330, "y": 90, "width": 780, "height": 680, "scale": 1})
ev("document.getElementById('noticeDetailModal').classList.remove('open')"); time.sleep(0.3)

send("Emulation.setDeviceMetricsOverride", {"width": 390, "height": 844, "deviceScaleFactor": 2, "mobile": True})
time.sleep(1.0)
shot("my-mobile.png")

# 手机端：编辑资料抽屉
ev("document.getElementById('myEditBtn').click()"); time.sleep(1.0)
shot("my-mobile-profile.png")
ev("document.getElementById('profileModal').classList.remove('open')"); time.sleep(0.4)

# 手机端：公告详情抽屉
ev("document.querySelectorAll('#myNoticeList [data-notice]')[0].click()"); time.sleep(1.0)
shot("my-mobile-notice.png")
ev("document.getElementById('noticeDetailModal').classList.remove('open')")

send("Emulation.clearDeviceMetricsOverride")
print("完成")
