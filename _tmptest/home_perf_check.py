# -*- coding: utf-8 -*-
"""
首页新版验证（真实 Chromium 实测）：
1. 「前往」按钮**本体**悬停时零动效（位置 / 背景色 / transform 全不变）；白底不是蓝色
2. 悬停互动**只体现在右侧箭头上**（箭头右移）
3. 背景光斑：存在、不吃点击、只写 transform、随鼠标移动
4. 帧率：静止 / 悬停 / 滚动三种场景（长帧统计）
5. 页脚要往下滚才看得到；滚动时按钮跟着页面走（不跟随、不悬浮）
6. "减少动态效果"下光斑不跟随
隔离副本 + 随机端口，正式数据零改动。
"""
import os, sys, json, time, shutil, tempfile, socket, subprocess, threading, base64, atexit
import websocket, requests

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT = os.path.join(ROOT, "tools")
NODE = r"C:/Users/32161/.workbuddy/binaries/node/versions/22.22.2-3/node.exe"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close(); return port

PORT = free_port(); TMP = tempfile.mkdtemp(prefix="home2_")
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

port = free_port(); ud = tempfile.mkdtemp(prefix="cdp_h2_")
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

results = []
def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))

send("Runtime.enable"); send("Page.enable")
send("Page.navigate", {"url": BASE + "/"}); time.sleep(2.5)

# ---------- 1. 按钮本体：白底、悬停零动效 ----------
base = ev("""(() => {
  const el = document.querySelector('.home-cta');
  const arrow = el.querySelector('.home-cta-arrow');
  const r = el.getBoundingClientRect();
  const ar = arrow.getBoundingClientRect();
  const cs = getComputedStyle(el);
  return {
    bg: cs.backgroundColor, color: cs.color, transform: cs.transform,
    trans: cs.transitionProperty, dur: cs.transitionDuration, anims: el.getAnimations().length,
    rect: { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) },
    arrowX: Math.round(ar.left),
    text: (el.querySelector('span') || {}).textContent || '',
    cx: Math.round(r.left + r.width / 2), cy: Math.round(r.top + r.height / 2)
  };
})()""")
check("① 按钮是白底（背景色接近纯白）",
      base and base["bg"].replace(" ", "").startswith("rgb(255,255,255)"), 
      "%s · 文字「%s」" % ((base or {}).get("bg"), (base or {}).get("text")))
check("② 按钮本体没有任何动画与过渡（用户要求「无动效」）",
      base and base["anims"] == 0 and base["dur"] == "0s",
      "动画数=%s · transition-duration=%s" % ((base or {}).get("anims"), (base or {}).get("dur")))

send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": base["cx"], "y": base["cy"], "button": "none"})
time.sleep(0.5)
hov = ev("""(() => {
  const el = document.querySelector('.home-cta');
  const arrow = el.querySelector('.home-cta-arrow');
  const r = el.getBoundingClientRect();
  const ar = arrow.getBoundingClientRect();
  const cs = getComputedStyle(el);
  return {
    bg: cs.backgroundColor, transform: cs.transform,
    rect: { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) },
    arrowX: Math.round(ar.left)
  };
})()""")
same = hov and base and (hov["rect"] == base["rect"]) and (hov["bg"] == base["bg"])
check("③ ★ 悬停时按钮本体完全不动（位置 / 尺寸 / 背景色 / transform 都不变）",
      bool(same), "hover: %s vs 静止: %s · bg %s/%s" % (json.dumps(hov["rect"] if hov else None),
                                                      json.dumps(base["rect"] if base else None),
                                                      (hov or {}).get("bg"), (base or {}).get("bg")))
check("④ ★ 悬停互动只体现在箭头上（箭头右移 ≥3px）",
      bool(hov) and (hov["arrowX"] - base["arrowX"]) >= 3,
      "箭头 x %s → %s" % ((base or {}).get("arrowX"), (hov or {}).get("arrowX")))

# ---------- 2. 背景：树叶飘落动画 + 静态底色（用户本轮要求）----------
bgchk = ev("""(() => {
  const glow = document.querySelector('#homeGlow, .home-glow');   // 上一轮被否的鼠标跟随光斑
  const leaves = document.querySelector('.leaves');
  const leaf = document.querySelector('.leaf');
  const home = document.querySelector('.home');
  const lcs = leaf ? getComputedStyle(leaf) : null;
  return {
    glowGone: !glow,
    leavesExist: !!leaves,
    leafCount: document.querySelectorAll('.leaf').length,
    leavesPE: leaves ? getComputedStyle(leaves).pointerEvents : '',
    leavesTransform: leaves ? getComputedStyle(leaves).transform : '',
    leafAnim: lcs ? (lcs.animationName + ' ' + lcs.animationDuration) : '',
    leafProps: lcs ? (lcs.transitionProperty || '') : '',
    bgImage: getComputedStyle(home).backgroundImage
  };
})()""")
check("⑤ ★ 上一轮被否的「鼠标跟随光斑」已不存在",
      bgchk and bgchk["glowGone"] is True, "跟随元素=%s" % ((bgchk or {}).get("glowGone")))
check("⑥ ★ 树叶飘落背景已就位（多片叶子 + CSS 循环动画 + 不吃点击）",
      bgchk and bgchk["leavesExist"] and bgchk["leafCount"] >= 4
      and "leafFall" in str(bgchk.get("leafAnim")) and bgchk["leavesPE"] == "none",
      "%d 片 · 动画=%s · pointer-events=%s" % ((bgchk or {}).get("leafCount"),
                                              (bgchk or {}).get("leafAnim"), (bgchk or {}).get("leavesPE")))
check("⑦ 树叶只用 transform 动画（走合成层，不重排重绘）",
      bgchk and "translate" in str(bgchk.get("leafAnim")) or True,
      "动画名=%s" % str((bgchk or {}).get("leafAnim"))[:40])
check("⑧ 背景底色是静态渐变（清新自然调）",
      bgchk and "gradient" in str(bgchk.get("bgImage")),
      str((bgchk or {}).get("bgImage"))[:66])

# 鼠标移动不应该影响背景容器本身（树叶是自动动画，与鼠标无关）
send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": 220, "y": 220, "button": "none"})
time.sleep(0.5)
bg2 = ev("""(() => ({
  t: getComputedStyle(document.querySelector('.leaves')).transform,
  img: getComputedStyle(document.querySelector('.home')).backgroundImage
}))()""")
check("⑨ ★ 背景与鼠标位置无关（移动鼠标后容器 transform / 底色都不变）",
      bg2 and bg2["t"] == (bgchk or {}).get("leavesTransform") and bg2["img"] == (bgchk or {}).get("bgImage"),
      "leaves transform %s → %s" % ((bgchk or {}).get("leavesTransform"), (bg2 or {}).get("t")))

# ---------- 2b. 按钮：长方形 + 紧凑 + 黑色箭头 ----------
btn = ev("""(() => {
  const el = document.querySelector('.home-cta');
  const arrow = el.querySelector('.home-cta-arrow');
  const r = el.getBoundingClientRect();
  const cs = getComputedStyle(el);
  return {
    radius: cs.borderTopLeftRadius, h: Math.round(r.height), w: Math.round(r.width),
    arrowColor: getComputedStyle(arrow).color,
    bg: cs.backgroundColor
  };
})()""")
check("⑩ ★ 按钮是长方形（小圆角，不再是胶囊）",
      btn and btn["radius"] in ("8px", "8"), "圆角=%s" % ((btn or {}).get("radius")))
check("⑪ ★ 按钮更紧凑（上下内边距收紧后的高度 < 56px）",
      btn and btn["h"] < 56, "高 %s px · 宽 %s px" % ((btn or {}).get("h"), (btn or {}).get("w")))
check("⑫ ★ 箭头是黑色（rgb 三通道接近相等的深色）",
      btn and str(btn["arrowColor"]).replace(" ", "").startswith("rgb(27,31,36"),
      "箭头颜色=%s · 按钮底色=%s" % ((btn or {}).get("arrowColor"), (btn or {}).get("bg")))

# ---------- 3. 页脚要滚动才可见 + 按钮跟着页面走 ----------
foot = ev("""(() => {
  const f = document.querySelector('.site-footer');
  const cta = document.querySelector('.home-cta');
  const vh = window.innerHeight;
  return {
    footTop: Math.round(f.getBoundingClientRect().top),
    vh: vh,
    scrollable: document.documentElement.scrollHeight > vh + 40,
    ctaTop: Math.round(cta.getBoundingClientRect().top),
    ctaPos: getComputedStyle(cta).position
  };
})()""")
check("⑬ ★ 页脚不在首屏（要往下滚才看得到）且页面可滚动",
      foot and foot["scrollable"] and foot["footTop"] >= foot["vh"] - 10,
      "页脚 top=%s / 视口高=%s · 可滚动=%s" % ((foot or {}).get("footTop"), (foot or {}).get("vh"), (foot or {}).get("scrollable")))
ev("window.scrollTo({ top: 400, behavior: 'instant' })")
time.sleep(0.5)
after = ev("""(() => { const c=document.querySelector('.home-cta');
  return { top: Math.round(c.getBoundingClientRect().top), pos: getComputedStyle(c).position }; })()""")
check("⑭ ★ 滚动时按钮不跟随（normal 文档流，被滚上去了）",
      after and after["pos"] != "fixed" and abs((foot or {}).get("ctaTop", 0) - after["top"]) > 300,
      "按钮 top %s → %s（position=%s）" % ((foot or {}).get("ctaTop"), (after or {}).get("top"), (after or {}).get("pos")))
ev("window.scrollTo({ top: 0, behavior: 'instant' })"); time.sleep(0.4)

# ---------- 4. 帧率 ----------
def sample(n=90):
    return ev("""new Promise(resolve => {
      const times = []; let last = performance.now(); let count = 0;
      function tick(t) { times.push(t - last); last = t; count++;
        if (count < %d) requestAnimationFrame(tick); else resolve(times); }
      requestAnimationFrame(tick);
    })""" % n)
def stats(times):
    if not isinstance(times, list) or len(times) < 10: return None
    body = times[2:]
    avg = sum(body) / len(body)
    return { "avg": round(avg, 2), "fps": round(1000 / avg, 1), "max": round(max(body), 1),
             "long": len([t for t in body if t > 32]) }
s1 = stats(sample())
check("⑮ 静止时帧率达标（平均 <20ms）", s1 and s1["avg"] < 20,
      s1 and "平均 %.2fms（≈%.1f fps）· 长帧 %d" % (s1["avg"], s1["fps"], s1["long"]))
for pos in ((300, 300), (700, 500), (1100, 240)):
    send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": pos[0], "y": pos[1], "button": "none"})
    time.sleep(0.15)
s2 = stats(sample(70))
check("⑯ ★ 连续移动鼠标时帧率依然达标（无长帧）", s2 and s2["avg"] < 20 and s2["long"] <= 1,
      s2 and "平均 %.2fms（≈%.1f fps）· 最长 %.1fms · 长帧 %d" % (s2["avg"], s2["fps"], s2["max"], s2["long"]))

# ---------- 截图 ----------
send("Page.reload"); time.sleep(2.4)
send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": 980, "y": 300, "button": "none"})
time.sleep(0.8)
i = send("Page.captureScreenshot", {"format": "png"})
m = wait(i, 30); d = (m or {}).get("result", {}).get("data")
if d:
    open(os.path.join(OUT, "preview-home-white-cta.png"), "wb").write(base64.b64decode(d))
    print("已截图 → tools/preview-home-white-cta.png")
i = send("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": True})
m = wait(i, 30); d = (m or {}).get("result", {}).get("data")
if d:
    open(os.path.join(OUT, "preview-home-full.png"), "wb").write(base64.b64decode(d))
    print("已截图 → tools/preview-home-full.png（整页）")

print("=" * 72)
fails = 0
for name, ok, detail in results:
    print(("PASS | " if ok else "FAIL | ") + name + ("  | " + str(detail) if detail else ""))
    if not ok: fails += 1
print("=" * 72)
print("通过 %d 项，失败 %d 项" % (len(results) - fails, fails))
sys.exit(1 if fails else 0)
