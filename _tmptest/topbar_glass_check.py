# -*- coding: utf-8 -*-
"""
顶栏「半透明毛玻璃」验证：
① 背景半透明（能透出下方内容）—— alpha < 1，且 backdrop-filter 生效
② 文字依然清晰可读 —— 用**像素级对比度**实测：截图顶栏区域，
   看深色文字像素与浅色背景像素的亮度差是否足够（不是靠肉眼感觉）
③ 滚动画面经过顶栏下方时，顶栏依旧可读
④ 性能：毛玻璃在滚动时的帧率（backdrop-filter 是 GPU 密集操作，必须实测）
隔离副本 + 随机端口，正式数据零改动。
"""
import os, sys, json, time, shutil, tempfile, socket, subprocess, threading, base64, atexit
import websocket, requests
from PIL import Image

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT = os.path.join(ROOT, "tools")
NODE = r"C:/Users/32161/.workbuddy/binaries/node/versions/22.22.2-3/node.exe"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close(); return port

PORT = free_port(); TMP = tempfile.mkdtemp(prefix="glass_")
shutil.copytree(os.path.join(ROOT, "data"), os.path.join(TMP, "data"))
BASE0 = len(json.load(open(os.path.join(ROOT, "data", "resources.json"), encoding="utf-8")))
srv = subprocess.Popen([NODE, "server/server.js"], cwd=ROOT,
    env=dict(os.environ, OBFUSCATE="0", DATA_DIR=os.path.join(TMP, "data"), PORT=str(PORT),
             UPLOAD_DIR=os.path.join(TMP, "uploads"), UPLOAD_URL_PREFIX="/uploads"),
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
def cleanup():
    try: srv.kill()
    except Exception: pass
    now = len(json.load(open(os.path.join(ROOT, "data", "resources.json"), encoding="utf-8")))
    print("正式数据校验：资源 %d → %d 条（应相等）" % (BASE0, now))
    try: shutil.rmtree(TMP, ignore_errors=True)
    except Exception: pass
atexit.register(cleanup)
BASE = "http://127.0.0.1:%d" % PORT
for _ in range(40):
    try:
        requests.get(BASE + "/api/site", timeout=1); break
    except Exception: time.sleep(0.25)

port = free_port(); ud = tempfile.mkdtemp(prefix="cdp_gl_")
proc = subprocess.Popen([CHROME, "--headless=new", "--disable-gpu", "--no-first-run",
    "--no-default-browser-check", "--remote-allow-origins=*", "--window-size=1440,900",
    "--disable-background-timer-throttling", "--disable-renderer-backgrounding",
    "--user-data-dir=" + ud, "--remote-debugging-port=" + str(port), "about:blank"],
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
atexit.register(lambda: proc.kill())
ws_url = None
for _ in range(50):
    try:
        tg = requests.get("http://127.0.0.1:%d/json/list" % port, timeout=1).json()
        for t in tg:
            if t.get("type") == "page": ws_url = t["webSocketDebuggerUrl"]; break
        if ws_url: break
    except Exception: time.sleep(0.2)
ws = websocket.create_connection(ws_url, suppress_origin=True); ws.settimeout(40)
evs = []
def reader():
    while True:
        try: evs.append(json.loads(ws.recv()))
        except Exception: break
threading.Thread(target=reader, daemon=True).start()
c = [0]
def send(m, p=None):
    c[0] += 1; ws.send(json.dumps({"id": c[0], "method": m, "params": p or {}})); return c[0]
def wait(i, t=40):
    end = time.time() + t
    while time.time() < end:
        for m in list(evs):
            if m.get("id") == i: return m
        time.sleep(0.05)
    return None
def ev(expr):
    i = send("Runtime.evaluate", {"expression": expr, "returnByValue": True,
                                   "awaitPromise": True, "userGesture": True})
    m = wait(i); rr = (m or {}).get("result", {}).get("result", {})
    if rr.get("subtype") == "error": return {"error": rr.get("description", str(rr))}
    return rr.get("value")
def shot(path=None):
    i = send("Page.captureScreenshot", {"format": "png"})
    m = wait(i, 30); d = (m or {}).get("result", {}).get("data")
    raw = base64.b64decode(d) if d else None
    if raw and path:
        open(path, "wb").write(raw)
    return raw          # ⚠️ 始终返回字节流（之前传 path 时返回了路径，导致像素分析拿到 str）

results = []
def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))

send("Runtime.enable"); send("Page.enable")
send("Page.navigate", {"url": BASE + "/"}); time.sleep(2.6)

# ---------- ① 半透明 + 毛玻璃 ----------
bar = ev("""(() => {
  const el = document.querySelector('.topbar');
  const cs = getComputedStyle(el);
  const parts = cs.backgroundColor.replace(/[^0-9.,]/g, '').split(',').map(Number);
  return {
    bg: cs.backgroundColor,
    alpha: parts.length > 3 ? parts[3] : 1,
    bf: cs.backdropFilter || cs.webkitBackdropFilter || 'none',
    line: cs.borderBottomColor,
    textColor: getComputedStyle(document.querySelector('.top-link')).color
  };
})()""")
check("① ★ 顶栏背景是半透明（不再是固定单一颜色，能透出下方）",
      bar and bar["alpha"] < 1,
      "背景 %s（alpha=%s）" % ((bar or {}).get("bg"), (bar or {}).get("alpha")))
check("② ★ 毛玻璃生效（backdrop-filter 模糊了透出来的背景，保护文字）",
      bar and "blur" in str(bar["bf"]),
      "backdrop-filter = %s" % ((bar or {}).get("bf")))

# ---------- ② 像素级可读性验证 ----------
def contrast_report(png_bytes, label):
    """取顶栏区域(0~64px)的像素，看深色文字与浅色背景的亮度差"""
    img = Image.open(__import__("io").BytesIO(png_bytes)).convert("L")
    w, h = img.size
    band = img.crop((0, 6, w, min(58, h)))          # 顶栏中间那条（避开边框）
    px = list(band.getdata())
    px.sort()
    n = len(px)
    dark = sum(px[:max(1, n // 20)]) / max(1, n // 20)      # 最暗 5%（文字笔画）
    light = sum(px[-n // 2:]) / (n // 2)                    # 最亮 50%（背景）
    return {"dark": round(dark, 1), "light": round(light, 1), "gap": round(light - dark, 1)}

raw = shot(os.path.join(OUT, "preview-topbar-glass-top.png"))
r1 = contrast_report(raw, "首屏")
check("③ ★ 首屏时文字清晰（文字像素与背景的亮度差 ≥ 60）",
      r1["gap"] >= 60, "暗 %s / 亮 %s → 对比 %s" % (r1["dark"], r1["light"], r1["gap"]))

# 滚动，让内容跑到顶栏下方（毛玻璃最吃力的场景）
ev("window.scrollTo({ top: 560, behavior: 'instant' })"); time.sleep(0.8)
raw2 = shot(os.path.join(OUT, "preview-topbar-glass-scrolled.png"))
r2 = contrast_report(raw2, "滚动后")
check("④ ★ 滚动时内容从顶栏下方经过，文字依然清晰（亮度差 ≥ 60）",
      r2["gap"] >= 60, "暗 %s / 亮 %s → 对比 %s" % (r2["dark"], r2["light"], r2["gap"]))

# ---------- ③ 性能 ----------
def sample(n=80):
    return ev("""new Promise(resolve => {
      const times=[]; let last=performance.now(), count=0;
      function tick(t){ times.push(t-last); last=t; count++;
        if (count<%d) requestAnimationFrame(tick); else resolve(times); }
      requestAnimationFrame(tick); })""" % n)
def stats(times):
    if not isinstance(times, list) or len(times) < 10: return None
    body = times[2:]; avg = sum(body)/len(body)
    return { "avg": round(avg,2), "fps": round(1000/avg,1), "max": round(max(body),1),
             "long": len([t for t in body if t > 32]) }
ev("window.scrollTo({ top: 0, behavior: 'instant' })"); time.sleep(0.5)
s1 = stats(sample())
check("⑤ 静止时帧率达标（毛玻璃不拖后腿）", s1 and s1["avg"] < 20,
      s1 and "平均 %.2fms（≈%.1f fps）· 长帧 %d" % (s1["avg"], s1["fps"], s1["long"]))
# 持续滚动（毛玻璃每帧都要重新采样模糊，这是最重的场景）
ev("""(() => { let y = 0; const t = setInterval(() => {
  y += 24; window.scrollTo({ top: y, behavior: 'instant' });
  if (y > 700) clearInterval(t); }, 16); })()""")
s2 = stats(sample())
ev("window.scrollTo({ top: 0, behavior: 'instant' })")
check("⑥ ★ 持续滚动时帧率达标（毛玻璃最重的场景，长帧 ≤ 2）",
      s2 and s2["avg"] < 24 and s2["long"] <= 2,
      s2 and "平均 %.2fms（≈%.1f fps）· 最长 %.1fms · 长帧 %d" % (s2["avg"], s2["fps"], s2["max"], s2["long"]))

print("=" * 74)
fails = 0
for name, ok, detail in results:
    print(("PASS | " if ok else "FAIL | ") + name + ("  | " + str(detail) if detail else ""))
    if not ok: fails += 1
print("=" * 74)
print("通过 %d 项，失败 %d 项" % (len(results) - fails, fails))
sys.exit(1 if fails else 0)
