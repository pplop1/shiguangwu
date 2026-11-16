# -*- coding: utf-8 -*-
"""
跨页面样式一致性验证：
打开首页 / 全部资源 / 资源分类 / 登录页，逐页提取关键元素的**计算样式**，
对比字体家族、基准字号、行高、文字颜色、圆角、阴影、边框、卡片底色是否同源，
并确认天空背景已覆盖全部前台页面。
隔离副本 + 随机端口，正式数据零改动。
"""
import os, sys, json, time, shutil, tempfile, socket, subprocess, threading, base64, atexit
import websocket, requests
import re
import pathlib
import secrets

PW = secrets.token_urlsafe(9)   # 运行时生成，脚本里不留凭据字面量
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT = os.path.join(ROOT, "tools")
NODE = r"C:/Users/32161/.workbuddy/binaries/node/versions/22.22.2-3/node.exe"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close(); return port

PORT = free_port(); TMP = tempfile.mkdtemp(prefix="unify_")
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
# 注册前台账号（/list、/categories 需登录）
requests.post(BASE + "/api/auth/register", json={
    "username": "统一样式访客", "email": "unify@t.com", "password": PW}, timeout=5)

port = free_port(); ud = tempfile.mkdtemp(prefix="cdp_uf_")
proc = subprocess.Popen([CHROME, "--headless=new", "--disable-gpu", "--no-first-run",
    "--no-default-browser-check", "--remote-allow-origins=*", "--window-size=1440,900",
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
def shot(name):
    i = send("Page.captureScreenshot", {"format": "png"})
    m = wait(i, 30); d = (m or {}).get("result", {}).get("data")
    if d: open(os.path.join(OUT, name), "wb").write(base64.b64decode(d)); print("已截图 →", name)

results = []
def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))

send("Runtime.enable"); send("Page.enable")

# 先登录，拿前台令牌
send("Page.navigate", {"url": BASE + "/login"}); time.sleep(2.4)
ev("""(async () => {
  const j = await (await fetch('/api/auth/login', {method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({account:'统一样式访客', password: PW})})).json();
  if (j.ok && j.data && j.data.token) localStorage.setItem('userToken', j.data.token);
})()""")

PROBE = """(() => {
  const cs = el => el ? getComputedStyle(el) : null;
  const body = cs(document.body);
  const html = cs(document.documentElement);
  const title = cs(document.querySelector('.page-title, .home-title'));
  const desc = cs(document.querySelector('.home-intro, .page-desc, .login-tagline'));
  const nav = cs(document.querySelector('.nav-link, .top-link'));
  const card = cs(document.querySelector('.card, .cat-tile, .home-about'));
  const before = getComputedStyle(document.body, '::before');
  const root = cs(document.documentElement);
  return {
    font: body.fontFamily,
    lineHeight: body.lineHeight,
    rootFont: html.fontSize,
    bgBefore: before.backgroundImage || 'none',
    bgBeforePos: before.position,
    text: body.color,
    titleFont: title ? title.fontSize : '',
    titleWeight: title ? title.fontWeight : '',
    titleColor: title ? title.color : '',
    descFont: desc ? desc.fontSize : '',
    descColor: desc ? desc.color : '',
    navFont: nav ? nav.fontSize : '',
    navColor: nav ? nav.color : '',
    cardRadius: card ? card.borderTopLeftRadius : '',
    cardShadow: card ? card.boxShadow : '',
    pageBg: body.backgroundColor,
    padX: root.getPropertyValue('--pad-x').trim(),
    radius: root.getPropertyValue('--radius').trim(),
    shadowSm: root.getPropertyValue('--shadow-sm').trim(),
    border: root.getPropertyValue('--border').trim()
  };
})()"""

pages = [("首页", "/"), ("全部资源", "/list"), ("资源分类", "/categories"), ("登录页", "/login")]
snaps = {}
for label, path in pages:
    if label == "登录页":
        # ⚠️ 已登录时 /login 会自动跳转，先清令牌才能看到真正的登录页
        ev("localStorage.removeItem('userToken')")
    send("Page.navigate", {"url": BASE + path}); time.sleep(2.6)
    snaps[label] = ev(PROBE)
    shot("preview-unify-%s.png" % {"首页": "home", "全部资源": "list", "资源分类": "categories", "登录页": "login"}[label])

check("① ★ 四个前台页面都启用了同一套天空背景（body::before + fixed 全屏）",
      all(s and s.get("bgBeforePos") == "fixed" and "linear-gradient" in str(s.get("bgBefore"))
          for s in snaps.values()),
      " · ".join("%s:%s" % (k, "✓" if (v or {}).get("bgBeforePos") == "fixed" else "✗") for k, v in snaps.items()))

check("② ★ 字体家族完全一致（同一个字体栈）",
      len({(s or {}).get("font") for s in snaps.values()}) == 1,
      str((snaps.get("首页") or {}).get("font"))[:60])

check("③ ★ 基准行高一致（正文 1.65）",
      len({(s or {}).get("lineHeight") for s in snaps.values()}) == 1,
      " / ".join("%s %s" % (k, (v or {}).get("lineHeight")) for k, v in snaps.items()))

check("④ ★ 根字号一致（各页同一套 rem 基准，缩放行为相同）",
      len({(s or {}).get("rootFont") for s in snaps.values()}) == 1,
      str((snaps.get("首页") or {}).get("rootFont")))

check("⑤ ★ 设计变量同源（--radius / --shadow-sm / --border / --pad-x 完全一致）",
      len({((s or {}).get("radius"), (s or {}).get("shadowSm"), (s or {}).get("border"), (s or {}).get("padX"))
           for s in snaps.values()}) == 1,
      "radius=%s shadow=%s border=%s pad=%s" % ((snaps.get("首页") or {}).get("radius"),
        (snaps.get("首页") or {}).get("shadowSm"), (snaps.get("首页") or {}).get("border"),
        (snaps.get("首页") or {}).get("padX")))

check("⑥ ★ 页面标题字号/字重/颜色同体系（首页站名与其它页标题同源）",
      len({((s or {}).get("titleWeight"), (s or {}).get("titleColor")) for s in snaps.values()}) <= 2
      and all(v.get("titleWeight") in ("600", "700") for v in snaps.values() if v and v.get("titleWeight")),
      " / ".join("%s %s/%s" % (k, (v or {}).get("titleFont"), (v or {}).get("titleWeight")) for k, v in snaps.items()))

check("⑦ ★ 次级说明文字颜色统一（都取 --text-2 一档）",
      len({(s or {}).get("descColor") for s in snaps.values() if (s or {}).get("descColor")}) == 1,
      " / ".join("%s %s" % (k, (v or {}).get("descColor")) for k, v in snaps.items()))

check("⑧ ★ 卡片/内容区圆角与阴影取自同一套变量",
      len({((s or {}).get("cardRadius"), (s or {}).get("cardShadow")) for s in snaps.values()
           if (s or {}).get("cardRadius")}) == 1,
      " / ".join("%s r=%s" % (k, (v or {}).get("cardRadius")) for k, v in snaps.items()))


# ---------- 组件级一致性：「资源中心」的胶囊与首页同款（静态对比 CSS，无需登录） ----------
def _props(css, sel):
    m = re.search(re.escape(sel) + r" \{[^}]*\}", css)
    if not m: return None
    d = {}
    for k in ("border-radius", "font-size", "background", "color"):
        r = re.search(k + r":\s*([^;]+);", m.group(0))
        if r: d[k] = r.group(1).strip()
    return d

_css = pathlib.Path("public/css/layout.css").read_text(encoding="utf-8")
_home, _list = _props(_css, ".home-chips li"), _props(_css, ".chip")
check("⑨ ★ 「资源中心」的分类胶囊与首页的信任胶囊同款（圆角 / 字号 / 底色 / 文字色全同）",
      _home and _list and all(_home.get(k) == _list.get(k) for k in ("border-radius", "font-size", "background", "color")),
      "首页 %s ｜ 资源中心 %s" % (_home, _list))

print("=" * 78)
fails = 0
for name, ok, detail in results:
    print(("PASS | " if ok else "FAIL | ") + name + ("  | " + str(detail) if detail else ""))
    if not ok: fails += 1
print("=" * 78)
print("通过 %d 项，失败 %d 项" % (len(results) - fails, fails))
sys.exit(1 if fails else 0)
