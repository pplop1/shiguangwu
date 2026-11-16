# -*- coding: utf-8 -*-
"""前端修复验证（隔离服务 + headless Chrome，绝不碰正式数据）
1. 搜索框「清空 ×」真的会清掉列表筛选和网址里的 keyword
2. 资源卡片可聚焦（role=button / tabindex=0），Enter 能打开详情
3. 结果计数是 aria-live 区域（读屏能听到「结果变了」）
4. 深色模式下主按钮文字改成深色（对比度达标）
5. 后台弹窗有 dialog 语义（role=aria-modal）
"""
import json, os, re, shutil, socket, subprocess, sys, time, atexit, base64
import requests, websocket

PROJECT = r"D:\项目\share"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
TMP_DATA = os.path.join(PROJECT, "_tmptest", ".a11y-data")
NODE = shutil.which("node")

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

APP_PORT, CDP_PORT = free_port(), free_port()
BASE = "http://127.0.0.1:%d" % APP_PORT
report, fails = [], []

def log(ok, name, extra=""):
    if not ok: fails.append(name)
    line = "%s | %s%s" % ("PASS" if ok else "FAIL", name, (" | " + str(extra)) if extra else "")
    report.append(line); print(line)

srv = proc = None
def cleanup():
    for p in (srv, proc):
        try:
            if p: p.kill()
        except Exception: pass
    shutil.rmtree(TMP_DATA, ignore_errors=True)
    shutil.rmtree(os.path.join(PROJECT, "_tmptest", ".a11y-chrome"), ignore_errors=True)
atexit.register(cleanup)

cleanup()
os.makedirs(TMP_DATA, exist_ok=True)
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
    "username": "a11yuser", "email": "a11y@example.com", "password": "Test-pass-123"
}, timeout=5).json().get("data") or {}).get("token", "")

profile = os.path.join(PROJECT, "_tmptest", ".a11y-chrome")
proc = subprocess.Popen([CHROME, "--headless=new", "--hide-scrollbars", "--no-first-run",
                         "--user-data-dir=" + profile, "--remote-debugging-port=%d" % CDP_PORT,
                         "--window-size=1440,1000", BASE],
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
    log(False, "连接 Chrome 调试端口"); sys.exit(1)

ws = websocket.create_connection(ws_url, suppress_origin=True, timeout=30)
_id = [0]
def send(m, p=None):
    _id[0] += 1; mid = _id[0]
    ws.send(json.dumps({"id": mid, "method": m, "params": p or {}}))
    while True:
        r = json.loads(ws.recv())
        if r.get("id") == mid: return r
def ev(e, wait=True):
    r = send("Runtime.evaluate", {"expression": e, "awaitPromise": wait,
                                  "returnByValue": True, "userGesture": True})
    return r.get("result", {}).get("result", {}).get("value")

send("Page.enable"); send("Runtime.enable"); time.sleep(1)

ev("localStorage.setItem('userToken', %s)" % json.dumps(utok))
send("Page.navigate", {"url": BASE + "/list"}); time.sleep(3.0)
ev("""(() => { const b=[...document.querySelectorAll('#noticeModal button')]
  .find(x=>x.textContent.trim()==='我知道了'); if(b) b.click(); })()""")
time.sleep(0.5)

# ---- 1) 搜索清空按钮 ----
before = ev("document.querySelectorAll('#resourceGrid .card').length")
ev("""(() => { const i=document.getElementById('searchInput'); i.value='zzz没有这个词zzz';
  i.dispatchEvent(new Event('input',{bubbles:true})); })()""")
time.sleep(1.4)
filtered = ev("""(() => ({ n: document.querySelectorAll('#resourceGrid .card').length,
  url: location.search }))()""")
ev("""(() => { const b=document.getElementById('searchClear'); b.hidden=false; b.click(); })()""")
time.sleep(1.6)
after = ev("""(() => ({ n: document.querySelectorAll('#resourceGrid .card').length,
  url: location.search, input: (document.getElementById('searchInput')||{}).value }))()""")
log(after["n"] > filtered["n"], "点「清空 ×」后列表恢复（不再停留在旧筛选结果）",
    "%s → %s 张卡片" % (filtered["n"], after["n"]))
log("keyword" not in (after["url"] or ""), "清空后网址里的 keyword 也被去掉", after["url"] or "(空)")

# ---- 2) 卡片可聚焦 + Enter 打开 ----
card = ev("""(() => { const c=document.querySelector('#resourceGrid .card');
  return c ? { role: c.getAttribute('role'), tab: c.getAttribute('tabindex'), label: c.getAttribute('aria-label') } : null; })()""")
log(bool(card) and card["role"] == "button" and card["tab"] == "0",
    "资源卡片可被键盘聚焦（role=button / tabindex=0）", card)
opened = ev("""(async () => {
  const c = document.querySelector('#resourceGrid .card');
  if (!c) return false;
  c.focus();
  c.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
  await new Promise(r => setTimeout(r, 1200));
  return document.getElementById('modal').classList.contains('open');
})()""")
log(bool(opened), "按 Enter 能打开资源详情弹窗", "弹窗打开=%s" % opened)
ev("""(() => { const m=document.getElementById('modal'); m.classList.remove('open'); })()""")

# ---- 3) aria-live ----
al = ev("""(() => { const el=document.getElementById('resultCount');
  return el ? { role: el.getAttribute('role'), live: el.getAttribute('aria-live') } : null; })()""")
log(bool(al) and al["role"] == "status" and al["live"] == "polite",
    "结果计数是 aria-live 区域（筛选后读屏会播报）", al)

# ---- 4) 深色模式主按钮对比度 ----
# ⚠️ 必须分两步：设完 data-theme 要等一次样式重算，否则 getComputedStyle 拿到还是旧值
ev("document.documentElement.setAttribute('data-theme','dark')")
time.sleep(0.4)
dark = ev("""(() => {
  const b = document.querySelector('.btn-primary') || document.querySelector('.search-submit');
  if (!b) return null;
  return { color: getComputedStyle(b).color, bg: getComputedStyle(b).backgroundColor,
           theme: document.documentElement.getAttribute('data-theme') };
})()""")
log(bool(dark) and dark["color"].replace(" ", "") in ("rgb(11,18,32)", "rgb(11, 18, 32)"),
    "深色模式主按钮改用深色文字（对比度从 3.02:1 提到约 6.7:1）", dark)
ev("document.documentElement.setAttribute('data-theme','light')")

# ---- 5) 后台弹窗 dialog 语义 ----
send("Page.navigate", {"url": BASE + "/mgr-9f2c7e"}); time.sleep(2.2)
dlg = ev("""(() => { const m=document.querySelector('.modal');
  return m ? { role: m.getAttribute('role'), modal: m.getAttribute('aria-modal') } : null; })()""")
log(bool(dlg) and dlg["role"] == "dialog" and dlg["modal"] == "true",
    "后台弹窗有 dialog 语义（读屏能识别为对话框）", dlg)

print()
print("===== 通过 %d 项，失败 %d 项 =====" % (len(report) - len(fails), len(fails)))
open(os.path.join(PROJECT, "_tmptest", "a11y-report.txt"), "w", encoding="utf-8").write("\n".join(report))
sys.exit(1 if fails else 0)
