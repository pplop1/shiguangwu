# -*- coding: utf-8 -*-
"""诊断：Cookie 改造后前端是否报错、token getter 是否正常"""
import json, os, shutil, socket, subprocess, sys, time, atexit
import requests, websocket

PROJECT = r"D:\项目\share"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
NODE = shutil.which("node")
TMP = os.path.join(PROJECT, "_tmptest", ".diag-data")

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

srv = proc = None
def cleanup():
    for p in (srv, proc):
        try:
            if p: p.kill()
        except Exception: pass
    shutil.rmtree(TMP, ignore_errors=True)
    shutil.rmtree(os.path.join(PROJECT, "_tmptest", ".diag-chrome"), ignore_errors=True)
atexit.register(cleanup)
cleanup(); os.makedirs(TMP, exist_ok=True)
for n in os.listdir(os.path.join(PROJECT, "data")):
    f = os.path.join(PROJECT, "data", n)
    if os.path.isfile(f): shutil.copy2(f, os.path.join(TMP, n))
sp = os.path.join(TMP, "settings.json")
st = json.load(open(sp, encoding="utf-8"))
st.pop("adminPasswordHash", None); st.pop("adminPasswordEnc", None)
json.dump(st, open(sp, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

APP, CDP = free_port(), free_port()
BASE = "http://127.0.0.1:%d" % APP
srv = subprocess.Popen([NODE, os.path.join(PROJECT, "server", "server.js")], cwd=PROJECT,
                       env=dict(os.environ, PORT=str(APP), DATA_DIR=TMP),
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
s = requests.Session(); s.trust_env = False
for _ in range(80):
    try:
        if s.get(BASE + "/health", timeout=1).ok: break
    except Exception: pass
    time.sleep(0.2)

# 造一条带循环间隔的公告
tok = (s.post(BASE + "/api/login", json={"password": "admin123"}, timeout=5).json().get("data") or {}).get("token", "")
s.post(BASE + "/api/announcements", headers={"X-Admin-Token": tok}, json={
    "title": "诊断公告", "content": "用于诊断", "active": True, "repeatDays": 7}, timeout=5)
utok = (s.post(BASE + "/api/auth/register", json={
    "username": "diaguser", "email": "diag@example.com", "password": "Test-pass-123"},
    timeout=5).json().get("data") or {}).get("token", "")

profile = os.path.join(PROJECT, "_tmptest", ".diag-chrome")
proc = subprocess.Popen([CHROME, "--headless=new", "--hide-scrollbars", "--no-first-run",
                         "--user-data-dir=" + profile, "--remote-debugging-port=%d" % CDP,
                         "--window-size=1440,900", BASE],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
ws_url = None
for _ in range(80):
    try:
        for t in s.get("http://127.0.0.1:%d/json/list" % CDP, timeout=1).json():
            if t.get("type") == "page" and t.get("url", "").startswith(BASE):
                ws_url = t["webSocketDebuggerUrl"]; break
        if ws_url: break
    except Exception: pass
    time.sleep(0.25)

ws = websocket.create_connection(ws_url, suppress_origin=True, timeout=30)
_id = [0]
errors = []

def send(m, p=None):
    _id[0] += 1; mid = _id[0]
    ws.send(json.dumps({"id": mid, "method": m, "params": p or {}}))
    while True:
        r = json.loads(ws.recv())
        # 收集运行时异常
        if r.get("method") == "Runtime.exceptionThrown":
            d = r["params"]["exceptionDetails"]
            errors.append((d.get("text") or "") + " " + str((d.get("exception") or {}).get("description", ""))[:200])
        if r.get("method") == "Runtime.consoleAPICalled" and r["params"].get("type") == "error":
            errors.append("console.error: " + str([a.get("value") for a in r["params"]["args"]])[:200])
        if r.get("id") == mid: return r

def ev(e):
    return send("Runtime.evaluate", {"expression": e, "awaitPromise": True,
                                     "returnByValue": True, "userGesture": True}
                ).get("result", {}).get("result", {}).get("value")

send("Page.enable"); send("Runtime.enable"); time.sleep(0.8)

# 用旧方式"登录"（localStorage 里放 userToken），验证迁移逻辑
ev("localStorage.clear(); localStorage.setItem('userToken', %s)" % json.dumps(utok))
send("Page.navigate", {"url": BASE + "/list"}); time.sleep(3.2)

info = ev("""(() => ({
  hasAPI: typeof API !== 'undefined',
  userToken: typeof API !== 'undefined' ? String(API.userToken).slice(0, 6) : null,
  memTok: typeof API !== 'undefined' ? String(API._tok.user).slice(0, 6) : null,
  lsKeys: Object.keys(localStorage),
  lsUserToken: localStorage.getItem('userToken'),
  notices: (typeof User !== 'undefined' && User.notices) ? User.notices.length : -1,
  noticeOpen: (() => { const m = document.getElementById('noticeModal');
    return !!(m && m.classList.contains('open')); })(),
  lastShown: localStorage.getItem('noticeLastShown')
}))()""")
print("页面状态：", json.dumps(info, ensure_ascii=False, indent=1))
print("运行时错误：", errors if errors else "无")

# 把 lastShown 改成 8 天前，刷新，看是否重弹
ev("""(() => {
  const map = JSON.parse(localStorage.getItem('noticeLastShown') || '{}');
  const old = Date.now() - 8 * 86400000;
  Object.keys(map).forEach(k => { map[k] = old; });
  localStorage.setItem('noticeLastShown', JSON.stringify(map));
  return map;
})()""")
send("Page.reload"); time.sleep(3.2)
after = ev("""(() => ({
  open: document.getElementById('noticeModal').classList.contains('open'),
  notices: (typeof User !== 'undefined' && User.notices) ? User.notices.map(n => ({t: n.title, r: n.repeatDays})) : [],
  lastShown: localStorage.getItem('noticeLastShown'),
  seen: localStorage.getItem('noticeSeen'),
  err: window.__lastErr || ''
}))()""")
print("刷新后：", json.dumps(after, ensure_ascii=False, indent=1))
print("运行时错误：", errors if errors else "无")
