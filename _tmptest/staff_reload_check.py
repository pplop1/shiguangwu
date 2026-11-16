# -*- coding: utf-8 -*-
"""
复现/验证：协助管理员「登录 → 刷新页面 → 界面卡死点不动」
在隔离数据副本 + 随机端口上跑，不碰正式数据。
用法：python staff_reload_check.py   （修复前后各跑一次，对比结果）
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
TMP = tempfile.mkdtemp(prefix="staff_reload_")
# 隔离数据副本
shutil.copytree(os.path.join(ROOT, "data"), os.path.join(TMP, "data"))
BASE0 = len(json.load(open(os.path.join(TMP, "data", "resources.json"), encoding="utf-8")))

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
# 等服务起来
for _ in range(40):
    try:
        requests.get(BASE + "/api/site", timeout=1); break
    except Exception: time.sleep(0.25)

# 用站长令牌建一个临时协助管理员（全部权限，方便逐页点）
r = requests.post(BASE + "/api/admins", json={
    "username": "reload测试", "email": "reload@test.com", "password": "test123456",
    "perms": {"resource": True, "user": True, "notice": True, "footer": True}
}, headers={"X-Admin-Token": "admin123"}, timeout=5)
assert r.ok and r.json().get("ok"), "建临时管理员失败: " + r.text

# ---------------- CDP ----------------
port = free_port(); ud = tempfile.mkdtemp(prefix="cdp_sr_")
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
events = []
def reader():
    while True:
        try: events.append(json.loads(ws.recv()))
        except Exception: break
threading.Thread(target=reader, daemon=True).start()
c = [0]
def send(m, p=None):
    c[0] += 1; ws.send(json.dumps({"id": c[0], "method": m, "params": p or {}})); return c[0]
def wait(i, t=25):
    end = time.time() + t
    while time.time() < end:
        for m in list(events):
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
send("Page.addScriptToEvaluateOnNewDocument", {"source": """
  window.__errs=[];
  addEventListener('error',e=>window.__errs.push('ERR: '+(e.message||'')));
  addEventListener('unhandledrejection',e=>{var r=e.reason;window.__errs.push('REJ: '+(r&&(r.stack||r.message)||r));});
"""})

results = []
def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))

STAFF_URL = BASE + "/staff-x3k9d2"

# ---- 1. staff 登录 ----
send("Page.navigate", {"url": STAFF_URL}); time.sleep(2.5)
ev("""(function(){
  document.getElementById('staffAccount').value='reload测试';
  document.getElementById('staffPassword').value='test123456';
  document.getElementById('staffForm').dispatchEvent(new Event('submit',{cancelable:true,bubbles:true}));
})()""")
time.sleep(2.5)
boot = ev("document.documentElement.getAttribute('data-boot')")
check("协助管理员登录进入面板", boot == "panel", "data-boot=" + str(boot))

# ---- 2. 刷新页面（bug 场景）----
send("Page.reload"); time.sleep(3)
boot2 = ev("document.documentElement.getAttribute('data-boot')")
check("刷新后仍是登录态（面板显示）", boot2 == "panel", "data-boot=" + str(boot2))

# ---- 3. 刷新后逐项点击，看界面是否响应 ----
# ⚠️ 断言全部用「点击前后状态对比」，不能用初始状态充数：
#    默认落地页是数据看板、表格是加载时就填好的 —— 直接查状态会是假阳性。
# 3a. 主题按钮
t0 = ev("document.documentElement.getAttribute('data-theme')")
ev("document.getElementById('themeBtn').click()"); time.sleep(0.4)
t1 = ev("document.documentElement.getAttribute('data-theme')")
check("刷新后点主题按钮有响应", t0 != t1, "%s → %s" % (t0, t1))

# 3b. 点「公告」分页：公告显示 且 看板隐藏（当前默认就在看板，状态必须翻转）
ev("""(function(){var t=[...document.querySelectorAll('#adminPages .page-tab')]
  .find(x=>x.dataset.page==='notice'); if(t) t.click();})()""")
time.sleep(1.2)
sw = ev("""(function(){return {
  notice: !document.getElementById('pageNotice').hidden,
  dash: document.getElementById('pageDashboard').hidden };})()""")
check("刷新后点「公告」分页能切换（公告显示且看板隐藏）",
      sw and sw["notice"] is True and sw["dash"] is True, json.dumps(sw))

# 3c. 再点「数据看板」切回来
ev("""(function(){var t=[...document.querySelectorAll('#adminPages .page-tab')]
  .find(x=>x.dataset.page==='dashboard'); if(t) t.click();})()""")
time.sleep(1.2)
sw2 = ev("""(function(){return {
  dash: !document.getElementById('pageDashboard').hidden,
  notice: document.getElementById('pageNotice').hidden };})()""")
check("刷新后点「数据看板」能切回来", sw2 and sw2["dash"] is True and sw2["notice"] is True, json.dumps(sw2))

# 3d. 点「资源列表」分页 → 页面显示且表格有行
ev("""(function(){var t=[...document.querySelectorAll('#adminPages .page-tab')]
  .find(x=>x.dataset.page==='resources'); if(t) t.click();})()""")
time.sleep(1.5)
resShown = ev("!document.getElementById('pageResources').hidden")
rows = ev("document.querySelectorAll('#tableBody tr').length")
check("刷新后点「资源列表」能切换并加载表格", resShown is True and (rows or 0) > 0,
      "显示=%s 行数=%s" % (resShown, rows))

# 3e. 点左侧某个具体分类 → 高亮从「全部资源」变成那个分类（前后对比）
before = ev("(document.querySelector('#sideCategories .side-item.active')||{}).textContent || ''")
ev("""(function(){var b=[...document.querySelectorAll('#sideCategories .side-item')]
  .find(function(x){return x.dataset.cat && x.dataset.cat!=='all';}); if(b) b.click();})()""")
time.sleep(1.2)
after = ev("(document.querySelector('#sideCategories .side-item.active')||{}).textContent || ''")
check("刷新后点左侧分类高亮会切换", bool(before) and bool(after) and before.strip() != after.strip(),
      "%s → %s" % (before.strip()[:12], after.strip()[:12]))

# 3f. 弹窗能开能关（新增资源：#formModal）
ev("""(function(){var b=document.getElementById('addBtn'); if(b) b.click();})()""")
time.sleep(1.0)
modalOpen = ev("""(function(){var m=document.getElementById('formModal');
  return m ? m.classList.contains('open') : 'no-modal';})()""")
if modalOpen is True:
    ev("""(function(){var b=document.querySelector('#formModal [data-close]'); if(b) b.click();})()""")
    time.sleep(0.6)
    modalClosed = ev("!document.getElementById('formModal').classList.contains('open')")
    check("刷新后弹窗能开也能关", modalClosed is True, str(modalClosed))
else:
    check("刷新后弹窗能开也能关", False, "弹窗没打开: " + str(modalOpen))

# 3g. 无 JS 报错
errs = ev("JSON.stringify(window.__errs||[])")
check("刷新后全程无 JS 报错", errs == "[]", str(errs))

# ---- 汇总 ----
print("=" * 64)
fails = 0
for name, ok, detail in results:
    print(("PASS | " if ok else "FAIL | ") + name + ("  | " + detail if detail else ""))
    if not ok: fails += 1
print("=" * 64)
print("通过 %d 项，失败 %d 项" % (len(results) - fails, fails))
sys.exit(1 if fails else 0)
