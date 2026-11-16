# -*- coding: utf-8 -*-
"""
动效优化验证：用真实 Chromium 测量（不靠肉眼看截图）
1. 卡片入场动画确实在跑（document.getAnimations 里有 fadeUp）
2. 悬停卡片：transform 真的位移了（translateY -3px）
3. 滚动态：顶栏拿到 is-scrolled 类 + 出现阴影
4. 按钮按下有 1px 反馈
5. 系统"减少动态效果"时动画被降级（无障碍）
隔离副本 + 随机端口，官方数据零改动。
"""
import os, sys, json, time, shutil, tempfile, socket, subprocess, threading, atexit
import websocket, requests

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
NODE = r"C:/Users/32161/.workbuddy/binaries/node/versions/22.22.2-3/node.exe"
CHROME = None
for p in [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
          r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"]:
    if os.path.isfile(p): CHROME = p; break

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close(); return port

PORT = free_port(); TMP = tempfile.mkdtemp(prefix="motion_")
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

# 注册一个前台账号（/list 需要登录）
requests.post(BASE + "/api/auth/register", json={
    "username": "动效测试", "email": "motion@t.com", "password": "abc123456"}, timeout=5)

port = free_port(); ud = tempfile.mkdtemp(prefix="cdp_mo_")
proc = subprocess.Popen([CHROME, "--headless=new", "--disable-gpu", "--no-first-run",
    "--no-default-browser-check", "--remote-allow-origins=*", "--window-size=1366,900",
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
ws = websocket.create_connection(ws_url, suppress_origin=True); ws.settimeout(30)
evs = []
def reader():
    while True:
        try: evs.append(json.loads(ws.recv()))
        except Exception: break
threading.Thread(target=reader, daemon=True).start()
c = [0]
def send(m, p=None):
    c[0] += 1; ws.send(json.dumps({"id": c[0], "method": m, "params": p or {}})); return c[0]
def wait(i, t=25):
    end = time.time() + t
    while time.time() < end:
        for m in list(evs):
            if m.get("id") == i: return m
        time.sleep(0.05)
    return None
def ev(expr):
    i = send("Runtime.evaluate", {"expression": expr, "returnByValue": True,
                                   "awaitPromise": True, "userGesture": True})
    m = wait(i)
    if not m: return {"error": "no resp"}
    r = m.get("result", {}).get("result", {})
    if r.get("subtype") == "error": return {"error": r.get("description", str(r))}
    return r.get("value")

send("Runtime.enable"); send("Page.enable")
results = []
def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))

# 先登录（把 token 写进 localStorage）
send("Page.navigate", {"url": BASE + "/login"}); time.sleep(2.5)
ev("""(async () => {
  const j = await (await fetch('/api/auth/login', {method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({account:'动效测试', password:'abc123456'})})).json();
  if (j.ok && j.data && j.data.token) localStorage.setItem('userToken', j.data.token);
})()""")

# ---- 1) 卡片入场动画 ----
send("Page.navigate", {"url": BASE + "/list"}); time.sleep(0.35)   # 刚加载就抓，动画应还在跑
anim = ev("""(() => {
  const card = document.querySelector('.grid .card');
  if (!card) return { none: true };
  const anims = card.getAnimations().map(a => a.animationName || (a.effect && a.effect.getKeyframes && 'kf'));
  const cs = getComputedStyle(card);
  return { names: anims, opacity: cs.opacity, duration: cs.animationDuration };
})()""")
check("① 资源卡片有入场动画（fadeUp 在跑）",
      isinstance(anim, dict) and "fadeUp" in (anim.get("names") or []),
      json.dumps(anim, ensure_ascii=False))

# ---- 2) 悬停位移 ----
time.sleep(1.0)          # 等动画结束
box = ev("""(() => { const c=document.querySelector('.grid .card'); const r=c.getBoundingClientRect();
  return { x: Math.round(r.left + r.width/2), y: Math.round(r.top + r.height/2) }; })()""")
t_before = ev("getComputedStyle(document.querySelector('.grid .card')).transform")
send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": box["x"], "y": box["y"], "button": "none"})
time.sleep(0.45)
t_after = ev("getComputedStyle(document.querySelector('.grid .card')).transform")
# translateY(-3px) 会体现在 matrix 的最后一个分量
def shift(t):
    if not t or t == "none": return 0.0
    try: return float(t.split(",")[-1].strip().rstrip(")"))
    except Exception: return 0.0
check("② 悬停卡片会轻微上浮（translateY ≈ -3px）",
      abs(shift(t_after) + 3) < 1.2, "%s → %s" % (t_before, t_after))

cover = ev("""(() => { const i=document.querySelector('.grid .card .card-cover img');
  return i ? getComputedStyle(i).transform : 'none'; })()""")
check("③ 悬停时封面轻微放大", cover and cover != "none" and "matrix" in cover, str(cover))

# ---- 3) 顶栏滚动阴影 ----
ev("window.scrollTo(0, 400)"); time.sleep(0.5)
bar = ev("""(() => { const b=document.querySelector('.topbar');
  return { cls: b.className, shadow: getComputedStyle(b).boxShadow }; })()""")
check("④ 滚动后顶栏浮起（is-scrolled + 有阴影）",
      bar and "is-scrolled" in bar.get("cls", "") and bar.get("shadow", "none") != "none",
      json.dumps(bar, ensure_ascii=False))
ev("window.scrollTo(0, 0)"); time.sleep(0.4)
bar0 = ev("document.querySelector('.topbar').className")
check("⑤ 回到顶部后阴影收起", "is-scrolled" not in str(bar0), str(bar0))

# ---- 4) 按钮按压反馈 ----
ev("""(() => { const b=document.querySelector('.toolbar .btn, .btn-primary'); if (b) b.classList.add('__probe'); })()""")
press = ev("""(() => { const b=document.querySelector('.__probe'); if (!b) return null;
  const t = getComputedStyle(b).transitionProperty || '';
  return { props: t }; })()""")
check("⑥ 按钮过渡包含 transform（按压反馈已接入）",
      press and "transform" in (press.get("props") or ""), str(press))

# ---- 5) prefers-reduced-motion 降级 ----
send("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-reduced-motion", "value": "reduce"}]})
time.sleep(0.3)
rm = ev("""(() => { const c=document.querySelector('.grid .card');
  const cs=getComputedStyle(c); return { dur: cs.animationDuration, tr: cs.transitionDuration }; })()""")
# ⚠️ 浏览器会把 0.001ms 序列化成科学计数法 "1e-06s"，所以按"极短"判断而不是比字符串
def tiny(v):
    s = str(v or "")
    if s.endswith("ms"): return float(s[:-2]) < 0.01
    if s.endswith("s"):
        try: return float(s[:-1]) < 1e-4
        except Exception: return False
    return False
check("⑦ 系统开了「减少动态效果」时动画降级为近乎无",
      rm and tiny(rm.get("dur")) and tiny(rm.get("tr")),
      json.dumps(rm, ensure_ascii=False))
send("Emulation.setEmulatedMedia", {"features": []})

print("=" * 64)
fails = 0
for name, ok, detail in results:
    print(("PASS | " if ok else "FAIL | ") + name + ("  | " + detail if detail else ""))
    if not ok: fails += 1
print("=" * 64)
print("通过 %d 项，失败 %d 项" % (len(results) - fails, fails))
sys.exit(1 if fails else 0)
