# -*- coding: utf-8 -*-
"""「改了后端没重启」自动检测验证

跑法：python _tmptest/build_guard_check.py
做法：起一个隔离服务 → 页面应无提示 → 改动 server/*.js 的时间戳（模拟改了代码）
      → 刷新页面应出现醒目提示条 → 说明这套自查机制有效。
"""
import json, os, shutil, socket, subprocess, sys, time, atexit, base64
import requests, websocket

PROJECT = r"D:\项目\share"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
TMP_DATA = os.path.join(PROJECT, "_tmptest", ".build-data")
SHOTS = os.path.join(PROJECT, "tools")
NODE = shutil.which("node")

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

APP_PORT, CDP_PORT = free_port(), free_port()
BASE = "http://127.0.0.1:%d" % APP_PORT
report, fails = [], 0

def log(ok, name, extra=""):
    global fails
    if not ok: fails += 1
    line = "%s | %s%s" % ("PASS" if ok else "FAIL", name, (" | " + str(extra)) if extra else "")
    report.append(line); print(line)

srv = proc = None
def cleanup():
    for p in (srv, proc):
        try:
            if p: p.kill()
        except Exception: pass
    if os.path.isdir(TMP_DATA):
        for n in os.listdir(TMP_DATA):
            try: os.unlink(os.path.join(TMP_DATA, n))
            except Exception: pass
        try: os.rmdir(TMP_DATA)
        except Exception: pass
    shutil.rmtree(os.path.join(PROJECT, "_tmptest", ".build-chrome"), ignore_errors=True)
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
for _ in range(60):
    try:
        if s.get(BASE + "/health", timeout=1).ok: break
    except Exception: pass
    time.sleep(0.2)

health = s.get(BASE + "/health", timeout=3).json()
site = s.get(BASE + "/api/site", timeout=3).json()["data"]
html = s.get(BASE + "/", timeout=5).text
log(bool(health.get("build")), "/health 返回进程代码版本", health.get("build"))
log(health.get("build") == site.get("build"), "进程版本在 /health 与 /api/site 一致")
log("window.__BUILD__" in html, "页面里注入了磁盘代码版本")
disk = html.split("window.__BUILD__=")[1].split(";")[0].strip('"') if "window.__BUILD__" in html else ""
log(disk == health.get("build"), "页面版本与进程版本一致（正常情况不该提示）", "%s / %s" % (disk, health.get("build")))

# 浏览器：正常应没有提示条
profile = os.path.join(PROJECT, "_tmptest", ".build-chrome")
proc = subprocess.Popen([CHROME, "--headless=new", "--hide-scrollbars", "--no-first-run",
                         "--user-data-dir=" + profile, "--remote-debugging-port=%d" % CDP_PORT,
                         "--window-size=1280,900", BASE],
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
    log(False, "连接 Chrome 调试端口"); sys.exit(1)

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

send("Page.enable"); send("Runtime.enable"); time.sleep(1.2)
send("Page.navigate", {"url": BASE + "/"}); time.sleep(2.6)
log(ev("!document.getElementById('buildWarn')"), "正常情况下没有「服务端没重启」提示条")

# 模拟：改了 server/ 但没重启（改 mtime 即可，指纹就是按 mtime+size 算的）
future = time.time() + 5
os.utime(os.path.join(PROJECT, "server", "server.js"), (future, future))
time.sleep(1.2)   # 等 diskBuild 的 1 秒缓存过期

send("Page.navigate", {"url": BASE + "/"}); time.sleep(2.6)
warn = ev("""(() => { const w = document.getElementById('buildWarn');
  return w ? { text: w.textContent.trim(), fix: getComputedStyle(w).position } : null; })()""")
log(bool(warn) and '重启' in (warn or {}).get("text", ""), "改了后端没重启时，页面出现醒目提示",
    (warn or {}).get("text", "")[:60])
log(bool(warn) and warn.get("fix") == "fixed", "提示条固定在页面顶部（不会被滚动带走）")
shot = send("Page.captureScreenshot", {"format": "png"})
if shot.get("result", {}).get("data"):
    open(os.path.join(SHOTS, "build-warn.png"), "wb").write(base64.b64decode(shot["result"]["data"]))

# 未登录访问新接口也不该再让人猜：404 文案要带重启提示
r = s.get(BASE + "/api/definitely-not-exist", timeout=5)
log(r.status_code == 404 and '重启' in r.text, '未知接口 404 文案带「请重启」提示', r.text[:80])

print("\n===== 通过 %d 项，失败 %d 项 =====" % (len(report) - fails, fails))
open(os.path.join(PROJECT, "_tmptest", "build-guard-report.txt"), "w", encoding="utf-8").write("\n".join(report))
sys.exit(1 if fails else 0)
