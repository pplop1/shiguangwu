# -*- coding: utf-8 -*-
"""
首页背景验证：
① 纯代码实现（CSS 渐变），**不含任何图片资源**
② 全区域完整显示、无缺失 —— 页脚那一段同样在背景之上（这是原先的毛病）
③ 各种屏幕尺寸下都正常铺满（桌面 / 手机 / 超宽屏）
④ 滚动到哪里背景都在（fixed 全屏层，不随内容伸缩）
⑤ 深色模式同样正常
隔离副本 + 随机端口，正式数据零改动。
"""
import os, sys, json, time, shutil, tempfile, socket, subprocess, threading, base64, atexit, io
import websocket, requests
from PIL import Image

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT = os.path.join(ROOT, "tools")
NODE = r"C:/Users/32161/.workbuddy/binaries/node/versions/22.22.2-3/node.exe"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close(); return port

PORT = free_port(); TMP = tempfile.mkdtemp(prefix="bg_")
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

port = free_port(); ud = tempfile.mkdtemp(prefix="cdp_bg_")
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
    if raw and path: open(path, "wb").write(raw)
    return raw

results = []
def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))

send("Runtime.enable"); send("Page.enable")
send("Page.navigate", {"url": BASE + "/"}); time.sleep(2.6)

# ---------- ① 纯代码 + 无图片 ----------
pure = ev("""(() => {
  const cs = getComputedStyle(document.body, '::before');
  const bodyCls = document.body.className;
  const footBg = getComputedStyle(document.querySelector('.site-footer')).backgroundColor;
  const nv = document.querySelector('.leaves');
  return {
    bodyCls: bodyCls,
    beforeImg: cs.backgroundImage || 'none',
    beforePos: cs.position, z: cs.zIndex, pe: cs.pointerEvents,
    top: cs.top, right: cs.right, bottom: cs.bottom, left: cs.left,
    w: cs.width, h: cs.height,
    footBg: footBg,
    leafImg: nv ? getComputedStyle(nv).backgroundImage : 'none'
  };
})()""")
check("① ★ 背景是纯代码绘制（CSS 渐变），不含任何图片资源",
      pure and "linear-gradient" in str(pure["beforeImg"]) and "url(" not in str(pure["beforeImg"]),
      str((pure or {}).get("beforeImg"))[:78])
check("② ★ 背景层是 fixed 全屏（inset:0 + z-index:-1 + 不吃点击）",
      pure and pure["beforePos"] == "fixed" and pure["pe"] == "none" and pure["z"] == "-1"
      and pure["top"] == "0px" and pure["left"] == "0px" and pure["bottom"] == "0px" and pure["right"] == "0px",
      "position=%s · z=%s · inset=%s/%s/%s/%s" % ((pure or {}).get("beforePos"), (pure or {}).get("z"),
        (pure or {}).get("top"), (pure or {}).get("right"), (pure or {}).get("bottom"), (pure or {}).get("left")))

# ---------- ② 全区域无缺失：页脚也透出天空 ----------
check("③ ★ 页脚区域不再露出底色（页脚背景透明 → 同样透出天空层）",
      pure and pure["footBg"] in ("rgba(0, 0, 0, 0)", "transparent"),
      "页脚背景 = %s（透明说明透出了天空层）" % ((pure or {}).get("footBg")))

# 滚到最底部，截图采样最下方像素：应是天空的浅色（不是灰底）
ev("window.scrollTo({ top: document.documentElement.scrollHeight, behavior: 'instant' })")
time.sleep(0.8)
raw = shot(os.path.join(OUT, "preview-bg-bottom.png"))
img = Image.open(io.BytesIO(raw)).convert("RGB")
w, h = img.size
samples = {
    "顶部": img.getpixel((w // 2, 3)),
    "中部": img.getpixel((w // 2, h // 2)),
    "底部": img.getpixel((w // 2, h - 4)),
    "左下": img.getpixel((4, h - 4)),
    # ⚠️ 右下角有"回到顶部"按钮，采样会拍到它 → 避开
    "右下偏内": img.getpixel((int(w * 0.72), h - 4)),
}
vals = list(samples.values())
bright = all(sum(v) / 3 >= 200 for v in vals)                    # 天空各段都很亮
flat = max(max(c) - min(c) for c in zip(*vals)) <= 12             # 各采样点之间过渡平缓（均匀）
check("④ ★ 滚到页面底部后，四角与中部都是同一片天空（无缺失、过渡均匀）",
      bright and flat, "%s · 最大通道差 %s" % (" ".join("%s%s" % (k, v) for k, v in samples.items()),
        max(max(c) - min(c) for c in zip(*vals))))
ev("window.scrollTo({ top: 0, behavior: 'instant' })"); time.sleep(0.5)

# ---------- ③ 多屏幕尺寸 ----------
sizes = [("桌面 1440x900", 1440, 900, 1), ("手机 390x844", 390, 844, 2), ("超宽 2560x1440", 2560, 1440, 1)]
size_ok, size_detail = True, []
for label, sw, sh, dpr in sizes:
    send("Emulation.setDeviceMetricsOverride", {"width": sw, "height": sh, "deviceScaleFactor": dpr, "mobile": dpr > 1})
    time.sleep(0.7)
    dim = ev("""(() => {
      const cs = getComputedStyle(document.body, '::before');
      return { w: cs.width, h: cs.height, vw: window.innerWidth, vh: window.innerHeight,
               img: cs.backgroundImage.indexOf('linear-gradient') > -1,
               scrollW: document.documentElement.scrollWidth };
    })()""")
    ok = bool(dim) and dim["img"] and dim["scrollW"] <= dim["vw"] + 1
    size_ok = size_ok and ok
    size_detail.append("%s: 层 %sx%s / 视口 %sx%s%s" % (label, (dim or {}).get("w"), (dim or {}).get("h"),
                                                      (dim or {}).get("vw"), (dim or {}).get("vh"),
                                                      "" if ok else " ✗"))
    if label.startswith("手机"):
        r = shot(os.path.join(OUT, "preview-bg-mobile.png"))
send("Emulation.clearDeviceMetricsOverride"); time.sleep(0.6)
check("⑤ ★ 各种屏幕尺寸下都铺满且不产生横向溢出", size_ok, " | ".join(size_detail))

# ---------- ④ 滚动时背景不动（fixed） ----------
pos = ev("""(() => {
  const a = getComputedStyle(document.body, '::before').position;
  window.scrollTo({ top: 600, behavior: 'instant' });
  const b = getComputedStyle(document.body, '::before').position;
  const sc = Math.round(window.scrollY);
  window.scrollTo({ top: 0, behavior: 'instant' });
  return { a: a, b: b, sc: sc };
})()""")
check("⑥ ★ 滚动时背景层保持固定（天空不跟着内容跑，画面不断层）",
      pos and pos["a"] == "fixed" and pos["b"] == "fixed" and pos["sc"] >= 500,
      "position=%s/%s · 已滚 %s px" % ((pos or {}).get("a"), (pos or {}).get("b"), (pos or {}).get("sc")))

# ---------- ⑤ 深色模式 ----------
dark = ev("""(() => {
  document.documentElement.setAttribute('data-theme', 'dark');
  const cs = getComputedStyle(document.body, '::before');
  const out = { img: cs.backgroundImage.indexOf('linear-gradient') > -1, url: cs.backgroundImage.indexOf('url(') > -1 };
  document.documentElement.setAttribute('data-theme', 'light');
  return out;
})()""")
check("⑦ 深色模式下背景同样是纯代码渐变（夜空）",
      dark and dark["img"] and not dark["url"],
      "深色渐变=%s · 含图片=%s" % ((dark or {}).get("img"), (dark or {}).get("url")))

print("=" * 76)
fails = 0
for name, ok, detail in results:
    print(("PASS | " if ok else "FAIL | ") + name + ("  | " + str(detail) if detail else ""))
    if not ok: fails += 1
print("=" * 76)
print("通过 %d 项，失败 %d 项" % (len(results) - fails, fails))
sys.exit(1 if fails else 0)
