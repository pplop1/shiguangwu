# -*- coding: utf-8 -*-
"""类名指纹化（F12 形态）验证
生产模式：类名带 6 位指纹、无中文类名、HTML/CSS/JS 三处一致、HTML 注释已删、页面无报错
开关模式：OBFUSCATE=0 时恢复原始类名
"""
import base64, json, os, re, shutil, socket, subprocess, sys, time, atexit
import requests, websocket

PROJECT = r"D:\项目\share"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
NODE = shutil.which("node")
TMP = os.path.join(PROJECT, "_tmptest", ".obf-data")
OUT = os.path.join(PROJECT, "_tmptest")
report, fails = [], []

def log(ok, name, extra=""):
    if not ok: fails.append(name)
    line = "%s | %s%s" % ("PASS" if ok else "FAIL", name, (" | " + str(extra)) if extra else "")
    report.append(line); print(line)

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

srv = proc = None
def cleanup():
    for p in (srv, proc):
        try:
            if p: p.kill()
        except Exception: pass
    shutil.rmtree(TMP, ignore_errors=True)
    shutil.rmtree(os.path.join(OUT, ".obf-chrome"), ignore_errors=True)
atexit.register(cleanup)

def start(extra_env=None):
    global srv
    cleanup(); os.makedirs(TMP, exist_ok=True)
    for n in os.listdir(os.path.join(PROJECT, "data")):
        f = os.path.join(PROJECT, "data", n)
        if os.path.isfile(f): shutil.copy2(f, os.path.join(TMP, n))
    env = dict(os.environ, PORT=str(APP), DATA_DIR=TMP)
    env.pop("OBFUSCATE", None)          # 生产形态：指纹化开启
    if extra_env: env.update(extra_env)
    srv = subprocess.Popen([NODE, os.path.join(PROJECT, "server", "server.js")], cwd=PROJECT,
                           env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(80):
        try:
            if requests.get(BASE + "/health", timeout=1, proxies={"http": None}).ok: return True
        except Exception: pass
        time.sleep(0.2)
    return False

APP, CDP = free_port(), free_port()
BASE = "http://127.0.0.1:%d" % APP
s = requests.Session(); s.trust_env = False

# ---------- 生产形态 ----------
log(start(), "隔离服务启动（指纹化开启）")

cls = set()
for url in ["/", "/list", "/featured"]:
    html = s.get(BASE + url, timeout=5).text
    for m in re.finditer(r'class="([^"]*)"', html):
        for c in m.group(1).split():
            if c: cls.add(c)

finger = [c for c in cls if re.search(r'-[A-Za-z0-9]{6}$', c)]
log(len(finger) >= len(cls) * 0.8,
    "绝大多数类名带 6 位指纹（形如 container-SyWl9T）",
    "%d/%d" % (len(finger), len(cls)))
log(not [c for c in cls if re.search(r'[\u4e00-\u9fa5]', c)], "类名里没有中文")
log("card" not in cls and "toolbar-right" not in cls, "原始语义类名已不在下发内容里",
    [c for c in cls if c in ("card", "toolbar-right")] or "无")

# 样式链：HTML 用到的类必须能在 CSS 里找到（leaf-defs 是 SVG 定义，本来无样式）
css = ""
for f in ["base.css", "layout.css", "components.css", "responsive.css", "my.css"]:
    css += s.get(BASE + "/css/" + f, timeout=5).text
css_cls = set(re.findall(r'\.(-?[_a-zA-Z][\w-]*)', css))
missing = sorted(cls - css_cls - {"leaf-defs"})
log(not missing, "HTML 类名全部能在 CSS 里命中（样式不会断链）", missing[:6] or "全部命中")

# JS 里的选择器类名也必须是映射后的
js = s.get(BASE + "/js/layout.js", timeout=5).text
js_cls = set(re.findall(r"'\.([a-zA-Z][\w-]*)'", js))
stale = sorted(c for c in js_cls if c in ("site-footer", "topbar", "brand-name"))
log(not stale, "JS 选择器里的类名已同步改写", stale or "无残留旧名")

html_list = s.get(BASE + "/list", timeout=5).text
log(html_list.count("<!--") == 0, "HTML 注释已清除（不再暴露中文说明）")
log("类名" in html_list or "样式" in html_list, "页面正文中文文案保留（只去注释，不影响界面）")

# ---------- 页面是否真的正常 ----------
profile = os.path.join(OUT, ".obf-chrome")
proc = subprocess.Popen([CHROME, "--headless=new", "--hide-scrollbars", "--no-first-run",
                         "--user-data-dir=" + profile, "--remote-debugging-port=%d" % CDP,
                         "--window-size=1440,900", BASE + "/list"],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
ws_url = None
for _ in range(80):
    try:
        for t in requests.get("http://127.0.0.1:%d/json/list" % CDP, timeout=1,
                              proxies={"http": None}).json():
            if t.get("type") == "page": ws_url = t["webSocketDebuggerUrl"]; break
        if ws_url: break
    except Exception: pass
    time.sleep(0.25)

errors = []
if ws_url:
    ws = websocket.create_connection(ws_url, suppress_origin=True, timeout=30)
    _id = [0]
    def send(m, p=None):
        _id[0] += 1; mid = _id[0]
        ws.send(json.dumps({"id": mid, "method": m, "params": p or {}}))
        while True:
            r = json.loads(ws.recv())
            if r.get("method") == "Runtime.exceptionThrown":
                d = r["params"]["exceptionDetails"]
                errors.append((d.get("text") or "") + " " + str((d.get("exception") or {}).get("description", ""))[:160])
            if r.get("id") == mid: return r
    def ev(e):
        return send("Runtime.evaluate", {"expression": e, "awaitPromise": True,
                                         "returnByValue": True, "userGesture": True}
                    ).get("result", {}).get("result", {}).get("value")
    send("Page.enable"); send("Runtime.enable"); time.sleep(1.2)
    send("Page.reload"); time.sleep(3.0)

    info = ev("""(() => ({
      cards: document.querySelectorAll('[class*="card-"]').length,
      rows: document.querySelectorAll('.grid, [class*="grid-"]').length,
      styled: (() => {
        const el = document.querySelector('[class*="card-"]');
        if (!el) return null;
        const cs = getComputedStyle(el);
        return { radius: cs.borderRadius, shadow: cs.boxShadow.slice(0, 20) };
      })()
    }))()""")
    log(not errors, "页面加载没有 JS 异常", errors[:2] or "无")
    log(info and info["cards"] > 0, "卡片仍然渲染出来了", (info or {}).get("cards"))
    log(info and info["styled"] and info["styled"]["radius"] not in ("0px", "none", ""),
        "卡片样式生效（说明 CSS 类名对得上）", (info or {}).get("styled"))

    d = send("Page.captureScreenshot", {"format": "png"}).get("result", {}).get("data")
    if d: open(os.path.join(OUT, "obfuscated-page.png"), "wb").write(base64.b64decode(d))
else:
    log(False, "连接 Chrome")

# ---------- 开关：OBFUSCATE=0 应恢复原名 ----------
proc.kill(); proc = None
log(start({"OBFUSCATE": "0"}), "关闭开关后服务重启")
plain = s.get(BASE + "/list", timeout=5).text
log('class="sky-bg"' in plain, "OBFUSCATE=0 时类名恢复原样（可排查样式问题）")

print()
print("===== 通过 %d 项，失败 %d 项 =====" % (len(report) - len(fails), len(fails)))
open(os.path.join(OUT, "obfuscate-report.txt"), "w", encoding="utf-8").write("\n".join(report))
sys.exit(1 if fails else 0)
