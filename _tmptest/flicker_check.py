# -*- coding: utf-8 -*-
"""切页闪烁修复验证
1. 切页过程中顶栏 / 侧栏节点保持同一引用（不被 body.innerHTML 重建）
2. 切页首屏期间卡片不播 fadeUp（animationName = none）
3. 首屏渲染完后 data-soft-nav 被移除
4. 之后再翻页 / 筛选，新卡片照常淡入（动画恢复正常）
5. 切页后滚动归零、页面宽度不抖
"""
import base64, json, os, shutil, socket, subprocess, sys, time, atexit
import requests, websocket

PROJECT = r"D:\项目\share"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
TMP_DATA = os.path.join(PROJECT, "_tmptest", ".flkfix-data")
NODE = shutil.which("node")
OUT = os.path.join(PROJECT, "_tmptest")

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
    shutil.rmtree(os.path.join(OUT, ".flkfix-chrome"), ignore_errors=True)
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
    "username": "flkfix", "email": "flkfix@example.com", "password": "Test-pass-123"
}, timeout=5).json().get("data") or {}).get("token", "")

profile = os.path.join(OUT, ".flkfix-chrome")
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
    return send("Runtime.evaluate", {"expression": e, "awaitPromise": wait,
                                     "returnByValue": True, "userGesture": True}
                ).get("result", {}).get("result", {}).get("value")
def shot(name):
    d = send("Page.captureScreenshot", {"format": "png"}).get("result", {}).get("data")
    if d: open(os.path.join(OUT, name), "wb").write(base64.b64decode(d))

send("Page.enable"); send("Runtime.enable"); time.sleep(1)
ev("localStorage.setItem('userToken', %s)" % json.dumps(utok))
send("Page.navigate", {"url": BASE + "/list"}); time.sleep(3.0)
ev("""(() => { const b=[...document.querySelectorAll('#noticeModal button')]
  .find(x=>x.textContent.trim()==='我知道了'); if(b) b.click(); })()""")
time.sleep(0.4)
ev("window.scrollTo(0, 500)"); time.sleep(0.4)

# 开始逐帧记录
ev("""(() => {
  window.__ref = { side: document.getElementById('sideNavHost'),
                   top: document.querySelector('.topbar'),
                   w: document.documentElement.scrollWidth };
  window.__trace = [];
  const loop = t => {
    const card = document.querySelector('#resourceGrid .card');
    window.__trace.push({
      t: Math.round(t),
      sideSame: document.getElementById('sideNavHost') === window.__ref.side,
      topSame: document.querySelector('.topbar') === window.__ref.top,
      anim: card ? getComputedStyle(card).animationName : '-',
      softNav: document.body.dataset.softNav === '1',
      y: Math.round(window.scrollY),
      w: document.documentElement.scrollWidth
    });
    if (window.__trace.length < 200) requestAnimationFrame(loop);
  };
  requestAnimationFrame(loop);
})()""")

# 切到「精选」
shot("flkfix-before.png")
ev("""(() => { const a=[...document.querySelectorAll('.side-nav a')]
  .find(x=>x.getAttribute('href')==='/featured'); if(a) a.click(); })()""")
time.sleep(0.15)
shot("flkfix-early.png")
time.sleep(1.4)
shot("flkfix-after.png")

trace = ev("window.__trace") or []
log(len(trace) > 30, "采集到切页过程帧", len(trace))

side_breaks = [f for f in trace if not f["sideSame"]]
top_breaks = [f for f in trace if not f["topSame"]]
log(len(side_breaks) == 0, "切页过程中侧栏节点从未被重建", len(side_breaks))
log(len(top_breaks) == 0, "切页过程中顶栏节点从未被重建", len(top_breaks))

soft_frames = [f for f in trace if f["softNav"]]
animated = [f for f in soft_frames if f["anim"] not in ("none", "-")]
log(len(soft_frames) > 0, "切页后确实打了 data-soft-nav 标记", len(soft_frames))
log(len(animated) == 0, "首屏期间的卡片不播入场动画（不会整屏闪）",
    [f["anim"] for f in animated][:3])

after = trace[-1]
log(not after["softNav"], "首屏渲染完后标记已移除（动画恢复）", after["softNav"])
log(all(f["w"] == trace[0]["w"] for f in trace), "切页过程页面宽度不抖",
    sorted({f["w"] for f in trace}))

# 切页完成后：翻页/筛选时新卡片要照常淡入
ev("""(() => { const b=document.querySelector('#pagination .page-btn:not([disabled])');
  if (b) b.click(); })()""")
time.sleep(0.08)
anim2 = ev("""(() => { const c=document.querySelector('#resourceGrid .card');
  return c ? getComputedStyle(c).animationName : null; })()""")
log(anim2 == "fadeUp", "之后的翻页仍保留卡片淡入（没把动画永久关掉）", anim2)
time.sleep(1.2)

# 再切回 /list（含侧栏 → 侧栏复用），确认仍然正常
ev("""(() => { const a=[...document.querySelectorAll('.side-nav a')]
  .find(x=>x.getAttribute('href')==='/list'); if(a) a.click(); })()""")
time.sleep(1.8)
back = ev("""(() => ({
  page: document.body.dataset.page,
  softNav: document.body.dataset.softNav === '1',
  cards: document.querySelectorAll('#resourceGrid .card').length,
  sideN: document.querySelectorAll('#sideNavHost').length,
  y: Math.round(window.scrollY)
}))()""")
log(back["page"] == "list" and back["cards"] > 0, "切回列表页正常渲染", back)
log(back["sideN"] == 1, "侧栏没有被复制成两份", back["sideN"])
log(back["y"] == 0, "切页后回到顶部", back["y"])

print()
print("===== 通过 %d 项，失败 %d 项 =====" % (len(report) - len(fails), len(fails)))
open(os.path.join(OUT, "flicker-report.txt"), "w", encoding="utf-8").write("\n".join(report))
sys.exit(1 if fails else 0)
