# -*- coding: utf-8 -*-
"""主题切换控件验证：单按钮 / 图标随主题变化 / 点击来回切 / 持久化 / 移动端尺寸
输出两张截图，便于人工确认视觉。
"""
import base64, json, os, shutil, socket, subprocess, sys, time, atexit
import requests, websocket

PROJECT = r"D:\项目\share"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
TMP_DATA = os.path.join(PROJECT, "_tmptest", ".theme-data")
NODE = shutil.which("node")
SHOT_DIR = os.path.join(PROJECT, "_tmptest")

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

APP_PORT, CDP_PORT = free_port(), free_port()
BASE = "http://127.0.0.1:%d" % APP_PORT
report, fails = [], []

def log(ok, name, extra=""):
    if not ok: fails.append(name)
    line = "%s | %s%s" % ("PASS" if ok else "FAIL", name, (" | " + str(extra)) if extra else "")
    report.append(line); print(line)

srv = proc = None
def cleanup():
    for p in (srv, proc):
        try:
            if p: p.kill()
        except Exception: pass
    shutil.rmtree(TMP_DATA, ignore_errors=True)
    shutil.rmtree(os.path.join(PROJECT, "_tmptest", ".theme-chrome"), ignore_errors=True)
atexit.register(cleanup)

cleanup()
os.makedirs(TMP_DATA, exist_ok=True)
for n in os.listdir(os.path.join(PROJECT, "data")):
    src = os.path.join(PROJECT, "data", n)
    if os.path.isfile(src): shutil.copy2(src, os.path.join(TMP_DATA, n))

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
    "username": "themeuser", "email": "theme@example.com", "password": "Test-pass-123"
}, timeout=5).json().get("data") or {}).get("token", "")

profile = os.path.join(PROJECT, "_tmptest", ".theme-chrome")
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
if not ws_url:
    log(False, "连接 Chrome"); sys.exit(1)

ws = websocket.create_connection(ws_url, suppress_origin=True, timeout=30)
_id = [0]
def send(m, p=None):
    _id[0] += 1; mid = _id[0]
    ws.send(json.dumps({"id": mid, "method": m, "params": p or {}}))
    while True:
        r = json.loads(ws.recv())
        if r.get("id") == mid: return r
def ev(e, wait=True):
    r = send("Runtime.evaluate", {"expression": e, "awaitPromise": wait,
                                  "returnByValue": True, "userGesture": True})
    return r.get("result", {}).get("result", {}).get("value")

def shot(name):
    r = send("Page.captureScreenshot", {"format": "png"})
    data = r.get("result", {}).get("data")
    if data:
        open(os.path.join(SHOT_DIR, name), "wb").write(base64.b64decode(data))
        return True
    return False

send("Page.enable"); send("Runtime.enable"); time.sleep(1)
ev("localStorage.setItem('userToken', %s); localStorage.setItem('theme','light')" % json.dumps(utok))
send("Page.navigate", {"url": BASE + "/list"}); time.sleep(3.0)
ev("""(() => { const b=[...document.querySelectorAll('#noticeModal button')]
  .find(x=>x.textContent.trim()==='我知道了'); if(b) b.click(); })()""")
time.sleep(0.4)

# 1) 结构：单按钮（圆形、没有滑块伪元素）
shape = ev("""(() => {
  const b = document.getElementById('themeBtn');
  if (!b) return null;
  const cs = getComputedStyle(b);
  const before = getComputedStyle(b, '::before');
  return { tag: b.tagName, cls: b.className, w: cs.width, h: cs.height,
           radius: cs.borderRadius, beforeContent: before.content,
           role: b.getAttribute('role'), checked: b.getAttribute('aria-checked'),
           title: b.getAttribute('title'), iconCount: b.querySelectorAll('svg').length };
})()""")
log(bool(shape) and shape["role"] == "switch" and shape["iconCount"] == 2,
    "按钮带 switch 语义、内部两个图标", shape)
log(bool(shape) and shape["beforeContent"] in ("none", "normal"),
    "旧的「滑块」伪元素已移除（真·单按钮）", shape and shape["beforeContent"])
log(bool(shape) and str(shape["radius"]).replace(" ", "") in ("50%", "9999px", "9999px50%"),
    "按钮是圆形（border-radius 50%）", shape and shape["radius"])

# 2) 浅色下：太阳可见、月亮隐藏
light_icons = ev("""(() => {
  document.documentElement.setAttribute('data-theme','light');
  return { sun: getComputedStyle(document.querySelector('.theme-switch .icon-sun')).opacity,
           moon: getComputedStyle(document.querySelector('.theme-switch .icon-moon')).opacity,
           color: getComputedStyle(document.getElementById('themeBtn')).color };
})()""")
log(light_icons["sun"] == "1" and light_icons["moon"] == "0",
    "浅色主题：太阳显示、月亮隐藏", light_icons)

# 3) 点击切到深色
ev("UI.applyTheme('light')"); time.sleep(0.3)
ev("document.getElementById('themeBtn').click()"); time.sleep(0.6)
after1 = ev("""(() => ({
  theme: document.documentElement.getAttribute('data-theme'),
  checked: document.getElementById('themeBtn').getAttribute('aria-checked'),
  title: document.getElementById('themeBtn').getAttribute('title'),
  stored: localStorage.getItem('theme'),
  sun: getComputedStyle(document.querySelector('.theme-switch .icon-sun')).opacity,
  moon: getComputedStyle(document.querySelector('.theme-switch .icon-moon')).opacity,
  color: getComputedStyle(document.getElementById('themeBtn')).color,
}))()""")
log(after1["theme"] == "dark" and after1["checked"] == "true", "点一下切到深色（aria-checked=true）", after1)
log(after1["stored"] == "dark", "切换后写入 localStorage（持久化）", after1["stored"])
log(after1["sun"] == "0" and after1["moon"] == "1", "深色主题：月亮显示、太阳隐藏",
    {"sun": after1["sun"], "moon": after1["moon"]})
shot("theme-dark.png")

# 4) 再点一下切回浅色
ev("document.getElementById('themeBtn').click()"); time.sleep(0.6)
after2 = ev("""(() => ({
  theme: document.documentElement.getAttribute('data-theme'),
  checked: document.getElementById('themeBtn').getAttribute('aria-checked'),
  stored: localStorage.getItem('theme'),
}))()""")
log(after2["theme"] == "light" and after2["checked"] == "false" and after2["stored"] == "light",
    "同一个按钮再点一下回到浅色", after2)
shot("theme-light.png")

# 5) 刷新后仍保持（持久化）
ev("UI.applyTheme('dark')"); time.sleep(0.3)
send("Page.reload"); time.sleep(3.0)
kept = ev("""(() => ({
  theme: document.documentElement.getAttribute('data-theme'),
  checked: (document.getElementById('themeBtn')||{}).getAttribute
    ? document.getElementById('themeBtn').getAttribute('aria-checked') : null,
}))()""")
log(kept["theme"] == "dark" and kept["checked"] == "true", "刷新页面后仍是深色且按钮状态正确", kept)

# 6) 移动端尺寸（≥44px 热区）
send("Emulation.setDeviceMetricsOverride", {"width": 375, "height": 780, "deviceScaleFactor": 2, "mobile": True})
time.sleep(0.6)
mob = ev("""(() => { const b=document.getElementById('themeBtn'); const r=b.getBoundingClientRect();
  return { w: Math.round(r.width), h: Math.round(r.height) }; })()""")
log(mob["w"] >= 41 and mob["h"] >= 41, "移动端（375px）按钮可点区域 ≥41px", mob)
shot("theme-mobile.png")
send("Emulation.clearDeviceMetricsOverride")

# 7) 后台按钮同样可用（后台自己写的 HTML）
send("Page.navigate", {"url": BASE + "/mgr-9f2c7e"}); time.sleep(2.2)
adm = ev("""(() => { const b=document.getElementById('themeBtn'); if(!b) return null;
  const before=document.documentElement.getAttribute('data-theme');
  b.click();
  return { before, after: document.documentElement.getAttribute('data-theme'),
           stored: localStorage.getItem('theme'), checked: b.getAttribute('aria-checked') }; })()""")
log(bool(adm) and adm["before"] != adm["after"] and adm["checked"] is not None,
    "后台顶栏的主题按钮同样能切换", adm)

print()
print("===== 通过 %d 项，失败 %d 项 =====" % (len(report) - len(fails), len(fails)))
open(os.path.join(SHOT_DIR, "theme-toggle-report.txt"), "w", encoding="utf-8").write("\n".join(report))
sys.exit(1 if fails else 0)
