# -*- coding: utf-8 -*-
"""
对照验证（修复不能破坏其它路径）：
A. 站长（owner）登录 → 刷新 → 点击交互正常（owner 路径回归）
B. 协助管理员【首次登录】（不刷新）→ 立即点击交互正常
C. 协助管理员【刷新后】→ 封面图库数据已加载（loadGallery 补齐生效）
隔离数据副本 + 随机端口，不碰正式数据。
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

PORT = free_port()
TMP = tempfile.mkdtemp(prefix="admin_paths_")
shutil.copytree(os.path.join(ROOT, "data"), os.path.join(TMP, "data"))
srv = subprocess.Popen([NODE, "server/server.js"], cwd=ROOT,
    env=dict(os.environ, OBFUSCATE="0", DATA_DIR=os.path.join(TMP, "data"), PORT=str(PORT),
             UPLOAD_DIR=os.path.join(TMP, "uploads"), UPLOAD_URL_PREFIX="/uploads"),
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
def cleanup():
    try: srv.kill()
    except Exception: pass
    try: shutil.rmtree(TMP, ignore_errors=True)
    except Exception: pass
atexit.register(cleanup)

BASE = "http://127.0.0.1:%d" % PORT
for _ in range(40):
    try:
        requests.get(BASE + "/api/site", timeout=1); break
    except Exception: time.sleep(0.25)

r = requests.post(BASE + "/api/admins", json={
    "username": "reload测试", "email": "reload@test.com", "password": "test123456",
    "perms": {"resource": True, "user": True, "notice": True, "footer": True}
}, headers={"X-Admin-Token": "admin123"}, timeout=5)
assert r.ok and r.json().get("ok")

results = []
def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))

def launch_chrome():
    port = free_port(); ud = tempfile.mkdtemp(prefix="cdp_ap_")
    proc = subprocess.Popen([CHROME, "--headless=new", "--disable-gpu", "--no-first-run",
        "--no-default-browser-check", "--remote-allow-origins=*", "--window-size=1366,900",
        "--user-data-dir=" + ud, "--remote-debugging-port=" + str(port), "about:blank"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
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
    threading.Thread(target=lambda: [evs.append(json.loads(ws.recv())) for _ in iter(int, 1)] , daemon=True).start()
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
        rr = m.get("result", {}).get("result", {})
        if rr.get("subtype") == "error": return {"error": rr.get("description", str(rr))}
        return rr.get("value")
    def nav(url):
        send("Runtime.enable"); send("Page.enable")
        send("Page.addScriptToEvaluateOnNewDocument", {"source": """
          window.__errs=[];
          addEventListener('error',e=>window.__errs.push('ERR: '+(e.message||'')));
          addEventListener('unhandledrejection',e=>{var rr=e.reason;window.__errs.push('REJ: '+(rr&&(rr.stack||rr.message)||rr));});
        """})
        send("Page.navigate", {"url": url}); time.sleep(2.5)
    return proc, send, ev, nav

def click_tab(page):
    return """(function(){var t=[...document.querySelectorAll('#adminPages .page-tab')]
      .find(x=>x.dataset.page==='%s'); if(t) t.click();})()""" % page

# ============ A. 站长：登录 → 刷新 → 交互 ============
proc, send, ev, nav = launch_chrome()
nav(BASE + "/mgr-9f2c7e")
ev("""(function(){
  document.getElementById('passwordInput').value='admin123';
  document.getElementById('loginForm').dispatchEvent(new Event('submit',{cancelable:true,bubbles:true}));
})()""")
time.sleep(2.5)
check("A1 站长登录进入面板", ev("document.documentElement.getAttribute('data-boot')") == "panel")
send("Page.reload"); time.sleep(3)
check("A2 站长刷新后仍是登录态", ev("document.documentElement.getAttribute('data-boot')") == "panel")
ev(click_tab("notice")); time.sleep(1.2)
sw = ev("(function(){return {n:!document.getElementById('pageNotice').hidden, d:document.getElementById('pageDashboard').hidden};})()")
check("A3 站长刷新后点「公告」能切换", sw and sw["n"] is True and sw["d"] is True, json.dumps(sw))
t0 = ev("document.documentElement.getAttribute('data-theme')")
ev("document.getElementById('themeBtn').click()"); time.sleep(0.4)
check("A4 站长刷新后主题按钮有响应", ev("document.documentElement.getAttribute('data-theme')") != t0)
ev("document.getElementById('addBtn').click()"); time.sleep(1.0)
mo = ev("(function(){var m=document.getElementById('formModal');return m?m.classList.contains('open'):'no';})()")
check("A5 站长刷新后能打开新增资源弹窗", mo is True, str(mo))
errs = ev("JSON.stringify(window.__errs||[])")
check("A6 站长刷新后无 JS 报错", errs == "[]", str(errs))
try: proc.kill()
except Exception: pass

# ============ B+C. 协助管理员：首登交互 + 刷新后图库 ============
proc, send, ev, nav = launch_chrome()
nav(BASE + "/staff-x3k9d2")
ev("""(function(){
  document.getElementById('staffAccount').value='reload测试';
  document.getElementById('staffPassword').value='test123456';
  document.getElementById('staffForm').dispatchEvent(new Event('submit',{cancelable:true,bubbles:true}));
})()""")
time.sleep(2.5)
check("B1 协助管理员首次登录进入面板", ev("document.documentElement.getAttribute('data-boot')") == "panel")
ev(click_tab("notice")); time.sleep(1.2)
sw = ev("(function(){return {n:!document.getElementById('pageNotice').hidden, d:document.getElementById('pageDashboard').hidden};})()")
check("B2 首次登录（不刷新）点「公告」能切换", sw and sw["n"] is True and sw["d"] is True, json.dumps(sw))
ev("document.getElementById('addBtn').click()"); time.sleep(1.0)
mo = ev("(function(){var m=document.getElementById('formModal');return m?m.classList.contains('open'):'no';})()")
check("B3 首次登录能打开新增资源弹窗", mo is True, str(mo))

# C：刷新后图库数据（loadGallery 补齐验证）
send("Page.reload"); time.sleep(3)
cov = ev("(function(){try{return JSON.stringify({b:(Admin.covers.builtin||[]).length,u:(Admin.covers.uploaded||[]).length})}catch(e){return 'ERR:'+e.message}})()")
check("C1 刷新后封面图库数据已加载（loadGallery 补齐）",
      isinstance(cov, str) and cov.startswith("{") and json.loads(cov)["b"] > 0, str(cov))
ev(click_tab("notice")); time.sleep(1.2)
sw = ev("(function(){return {n:!document.getElementById('pageNotice').hidden, d:document.getElementById('pageDashboard').hidden};})()")
check("C2 刷新后点「公告」仍能切换", sw and sw["n"] is True and sw["d"] is True, json.dumps(sw))
errs = ev("JSON.stringify(window.__errs||[])")
check("C3 全程无 JS 报错", errs == "[]", str(errs))
try: proc.kill()
except Exception: pass

print("=" * 64)
fails = 0
for name, ok, detail in results:
    print(("PASS | " if ok else "FAIL | ") + name + ("  | " + detail if detail else ""))
    if not ok: fails += 1
print("=" * 64)
print("通过 %d 项，失败 %d 项" % (len(results) - fails, fails))
sys.exit(1 if fails else 0)
