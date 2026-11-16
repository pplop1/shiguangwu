# -*- coding: utf-8 -*-
"""
深色夜空主题验证（隔离副本上跑）：
① 浅色主题完全不受影响（背景仍是白天蓝天、飘落物仍是叶子）
② 深色主题：背景换成夜空（月亮/星点/银河）、飘落物换成雪花
③ 覆盖所有前台页面：首页 / 资源中心 / 登录页
④ 雪花只在深色出现（浅色下不留任何注入元素）
"""
import os, sys, json, time, shutil, tempfile, socket, subprocess, threading, base64, atexit, re
import websocket, requests

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT = os.path.join(ROOT, "tools")
NODE = r"C:/Users/32161/.workbuddy/binaries/node/versions/22.22.2-3/node.exe"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close(); return port

PORT = free_port(); TMP = tempfile.mkdtemp(prefix="night_")
shutil.copytree(os.path.join(ROOT, "data"), os.path.join(TMP, "data"))
srv = subprocess.Popen([NODE, "server/server.js"], cwd=ROOT,
    env=dict(os.environ, OBFUSCATE="0", DATA_DIR=os.path.join(TMP, "data"), PORT=str(PORT),
             UPLOAD_DIR=os.path.join(TMP, "uploads"), UPLOAD_URL_PREFIX="/uploads"),
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
atexit.register(lambda: (srv.kill(), shutil.rmtree(TMP, ignore_errors=True)))
BASE = "http://127.0.0.1:%d" % PORT
for _ in range(40):
    try: requests.get(BASE + "/api/site", timeout=1); break
    except Exception: time.sleep(0.25)

port = free_port(); ud = tempfile.mkdtemp(prefix="cdp_nt_")
proc = subprocess.Popen([CHROME, "--headless=new", "--disable-gpu", "--no-first-run",
    "--remote-allow-origins=*", "--window-size=1440,900", "--user-data-dir=" + ud,
    "--remote-debugging-port=" + str(port), "about:blank"],
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
atexit.register(lambda: proc.kill())
ws_url = None
for _ in range(50):
    try:
        for t in requests.get("http://127.0.0.1:%d/json/list" % port, timeout=1).json():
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
    if d:
        open(os.path.join(OUT, name), "wb").write(base64.b64decode(d)); print("   已截图 →", name)

send("Runtime.enable"); send("Page.enable")
results = []
def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))

def goto_set_theme(path, theme):
    send("Page.navigate", {"url": BASE + path}); time.sleep(2.4)
    ev("document.documentElement.setAttribute('data-theme', %s); localStorage.setItem('theme', %s);"
       % (json.dumps(theme), json.dumps(theme)))
    time.sleep(0.6)

probe = """(() => {
  const bg = getComputedStyle(document.body, '::before').backgroundImage || '';
  const leaves = [...document.querySelectorAll('.leaf')];
  const first = leaves[0];
  const leafBg = first ? (getComputedStyle(first).backgroundImage || '') : '';
  const svgHidden = first ? (getComputedStyle(first.querySelector('svg') || first).display === 'none') : null;
  return {
    theme: document.documentElement.getAttribute('data-theme'),
    hasMoon: bg.indexOf('moon-core') >= 0 || bg.indexOf('253, 251, 242') >= 0 || bg.indexOf('255, 246, 214') >= 0,
    bgLen: bg.length,
    leafCount: leaves.length,
    leafIsSnow: leafBg.indexOf('svg+xml') >= 0,
    leafBgSnippet: leafBg.slice(0, 40),
    svgHidden: svgHidden,
    animName: first ? getComputedStyle(first).animationName : ''
  };
})()"""

# ---------- ① 浅色：保持不变 ----------
goto_set_theme("/", "light")
light_home = ev(probe)
check("① ★ 浅色首页不受影响：飘落物仍是叶子（不是雪花）、背景仍是白天天空",
      light_home and light_home["leafIsSnow"] is False and light_home["hasMoon"] is False,
      "叶子=%s 张 · 是雪花=%s · 有月亮=%s" % ((light_home or {}).get("leafCount"),
        (light_home or {}).get("leafIsSnow"), (light_home or {}).get("hasMoon")))
shot("night-1-light-home.png")

# ---------- ② 深色首页：夜空 + 雪花 ----------
goto_set_theme("/", "dark")
dark_home = ev(probe)
check("② ★ 深色首页：背景换成夜空（月亮 + 星点 + 银河）",
      dark_home and dark_home["hasMoon"] and dark_home["bgLen"] > 600,
      "有月亮=%s · 背景图层长度=%s" % ((dark_home or {}).get("hasMoon"), (dark_home or {}).get("bgLen")))
check("③ ★ 深色首页：落叶已变成雪花（背景是矢量雪花、内部叶形已隐藏）",
      dark_home and dark_home["leafIsSnow"] and dark_home["svgHidden"] is True,
      "雪花=%s 片 · 叶形已隐藏=%s · 动画=%s" % ((dark_home or {}).get("leafCount"),
        (dark_home or {}).get("svgHidden"), (dark_home or {}).get("animName")))
shot("night-2-dark-home.png")

# ---------- ③ 深色列表页：也有雪花 ----------
goto_set_theme("/login", "dark")
time.sleep(0.5)
ev("""(async () => {
  const j = await (await fetch('/api/auth/register', {method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({username: '夜雪游客', email: 'snow@t.com', password: 'Ab' + Math.random().toString(36).slice(2, 10)})})).json();
  if (j.ok && j.data && j.data.token) localStorage.setItem('userToken', j.data.token);
})()""")
time.sleep(0.8)
goto_set_theme("/list", "dark")
time.sleep(1.2)
dark_list = ev(probe)
check("④ ★ 深色资源中心页【不铺雪花】（列表页保持干净，按用户要求）",
      dark_list and dark_list["leafCount"] == 0,
      "飘落物 %s 个（应为 0）" % ((dark_list or {}).get("leafCount")))
shot("night-3-dark-list.png")

# ---------- ④ 浅色列表页：不应该有飘落物 ----------
goto_set_theme("/list", "light")
time.sleep(0.8)
light_list = ev("""(() => ({
  leaves: document.querySelectorAll('.leaf').length,
  box: !!document.getElementById('leaves')
}))()""")
check("⑤ ★ 浅色资源中心页保持原样（没有飘落物、也没有残留的注入容器）",
      light_list and light_list["leaves"] == 0 and light_list["box"] is False,
      "叶片 %s 个 · 容器存在=%s" % ((light_list or {}).get("leaves"), (light_list or {}).get("box")))

# ---------- ⑤ 深色登录页 ----------
goto_set_theme("/login", "dark")
time.sleep(1.0)
dark_login = ev(probe)
check("⑥ ★ 深色登录页：有夜空、但不铺雪花（与资源中心一致，保持页面干净）",
      dark_login and dark_login["hasMoon"] and dark_login["leafCount"] == 0,
      "月亮=%s · 飘落物 %s 个（应为 0）" % ((dark_login or {}).get("hasMoon"), (dark_login or {}).get("leafCount")))
shot("night-4-dark-login.png")

print("=" * 78)
fails = 0
for name, ok, detail in results:
    print(("PASS | " if ok else "FAIL | ") + name + ("  | " + str(detail) if detail else ""))
    if not ok: fails += 1
print("=" * 78)
print("通过 %d 项，失败 %d 项" % (len(results) - fails, fails))
sys.exit(1 if fails else 0)
