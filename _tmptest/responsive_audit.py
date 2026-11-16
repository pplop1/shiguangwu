# -*- coding: utf-8 -*-
"""响应式体检：多尺寸 × 多页面，检测横向溢出 / 网格列数 / 小可点目标 / 文字溢出"""
import base64, json, os, shutil, socket, subprocess, sys, time, atexit
import requests, websocket

PROJECT = r"D:\项目\share"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
TMP_DATA = os.path.join(PROJECT, "_tmptest", ".rsp-data")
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
    shutil.rmtree(os.path.join(OUT, ".rsp-chrome"), ignore_errors=True)
atexit.register(cleanup)

cleanup(); os.makedirs(TMP_DATA, exist_ok=True)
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
    "username": "rspuser", "email": "rsp@example.com", "password": "Test-pass-123"
}, timeout=5).json().get("data") or {}).get("token", "")

profile = os.path.join(OUT, ".rsp-chrome")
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
    print("连接失败"); sys.exit(1)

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

PROBE = """(() => {
  const se = document.scrollingElement;
  const over = [];
  // 在「可横向滚动」的容器内部，元素超出视口是正常的（滚动才能看到），不算页面溢出
  const inScroller = el => {
    let p = el.parentElement;
    while (p && p !== document.body) {
      const cs = getComputedStyle(p);
      if (/(auto|scroll)/.test(cs.overflowX)) return true;
      p = p.parentElement;
    }
    return false;
  };
  const small = [];
  document.querySelectorAll('body *').forEach(el => {
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden' || !el.offsetParent && cs.position !== 'fixed') return;
    const r = el.getBoundingClientRect();
    if (r.width > 0 && r.right > window.innerWidth + 1.5 && !inScroller(el)) {
      const tag = el.tagName.toLowerCase();
      const id = el.id ? '#' + el.id : '';
      const cls = typeof el.className === 'string' && el.className ? '.' + el.className.trim().split(/\\s+/)[0] : '';
      if (over.length < 6) over.push({ sel: tag + id + cls, right: Math.round(r.right), w: Math.round(r.width) });
    }
    if ((tag2 => tag2 === 'button' || tag2 === 'a' || tag2 === 'input' || tag2 === 'select')(el.tagName) &&
        r.width > 0 && r.height > 0 && (r.height < 34 || r.width < 26) && !el.closest('.skip-link')) {
      const tag = el.tagName.toLowerCase();
      if (small.length < 6) small.push({ sel: tag + (el.id ? '#' + el.id : '') + (el.className ? '.' + String(el.className).trim().split(/\\s+/)[0] : ''),
                                         w: Math.round(r.width), h: Math.round(r.height) });
    }
  });
  const grid = document.getElementById('resourceGrid');
  const side = document.querySelector('.site-side');
  const topbar = document.querySelector('.topbar');
  return {
    vw: window.innerWidth,
    docW: se.scrollWidth,
    overflowX: se.scrollWidth - window.innerWidth,
    over,
    small,
    cols: grid ? getComputedStyle(grid).gridTemplateColumns.split(' ').filter(Boolean).length : 0,
    sideDisplay: side ? getComputedStyle(side).display : 'none',
    sidePos: side ? getComputedStyle(side).position : '-',
    sideRect: side ? (r => ({ top: Math.round(r.top), h: Math.round(r.height), w: Math.round(r.width) }))(side.getBoundingClientRect()) : null,
    topH: topbar ? Math.round(topbar.getBoundingClientRect().height) : 0,
    rootFont: getComputedStyle(document.documentElement).fontSize
  };
})()"""

WIDTHS = [320, 360, 390, 430, 480, 640, 768, 900, 1024, 1280, 1440, 1920]
PAGES = [("/list", "list"), ("/", "home"), ("/my", "my")]

send("Page.enable"); send("Runtime.enable"); time.sleep(1)
ev("localStorage.setItem('userToken', %s)" % json.dumps(utok))
send("Page.navigate", {"url": BASE + "/list"}); time.sleep(3.0)
ev("""(() => { const b=[...document.querySelectorAll('#noticeModal button')]
  .find(x=>x.textContent.trim()==='我知道了'); if(b) b.click(); })()""")
time.sleep(0.4)

print("%-6s %-5s %5s %6s %5s %-8s %-7s %s" % ("页面", "宽", "横向", "网格", "顶栏", "侧栏", "rem", "超宽元素"))
for path, name in PAGES:
    send("Page.navigate", {"url": BASE + path}); time.sleep(2.4)
    ev("""(() => { const b=[...document.querySelectorAll('#noticeModal button')]
      .find(x=>x.textContent.trim()==='我知道了'); if(b) b.click(); })()""")
    time.sleep(0.3)
    for w in WIDTHS:
        send("Emulation.setDeviceMetricsOverride",
             {"width": w, "height": 900, "deviceScaleFactor": 2, "mobile": w < 700})
        time.sleep(0.55)
        r = ev(PROBE)
        flag = "⚠️" if r["overflowX"] > 1 else "  "
        over_str = ", ".join("%s(+%d)" % (o["sel"], o["right"] - w) for o in r["over"]) or "-"
        print("%s%-5s %5d %6d %5d %-9s %-9s %-7s %s" % (
            flag, name, w, r["overflowX"], r["cols"], str(r["topH"]) + "px",
            r["sideDisplay"] + "/" + r["sidePos"], r["rootFont"], over_str))
        if r["small"]:
            print("        ↳ 小可点目标: %s" % ", ".join("%s %dx%d" % (x["sel"], x["w"], x["h"]) for x in r["small"]))
    if name in ("list", "my", "home"):
        for w, tag in [(320, "xs"), (390, "sm"), (768, "tab"), (1440, "desk")]:
            send("Emulation.setDeviceMetricsOverride",
                 {"width": w, "height": 900, "deviceScaleFactor": 2, "mobile": w < 700})
            time.sleep(0.5)
            shot("rsp-%s-%s.png" % (name, tag))
        send("Emulation.clearDeviceMetricsOverride")
        time.sleep(0.4)
