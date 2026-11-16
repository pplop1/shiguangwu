# -*- coding: utf-8 -*-
"""后台用户管理：按 UID / 用户名 / 邮箱搜索"""
import base64, json, os, shutil, socket, subprocess, sys, time, atexit
import requests, websocket

PROJECT = r"D:\项目\share"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
NODE = shutil.which("node")
TMP = os.path.join(PROJECT, "_tmptest", ".us-data")
OUT = os.path.join(PROJECT, "_tmptest")
report, fails = [], []

def log(ok, name, extra=""):
    if not ok: fails.append(name)
    line = "%s | %s%s" % ("PASS" if ok else "FAIL", name, (" | " + str(extra)) if extra else "")
    report.append(line); print(line)

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

srv = proc = None
def cleanup():
    for p in (srv, proc):
        try:
            if p: p.kill()
        except Exception: pass
    shutil.rmtree(TMP, ignore_errors=True)
    shutil.rmtree(os.path.join(OUT, ".us-chrome"), ignore_errors=True)
atexit.register(cleanup)
cleanup(); os.makedirs(TMP, exist_ok=True)
for n in os.listdir(os.path.join(PROJECT, "data")):
    f = os.path.join(PROJECT, "data", n)
    if os.path.isfile(f): shutil.copy2(f, os.path.join(TMP, n))
sp = os.path.join(TMP, "settings.json")
st = json.load(open(sp, encoding="utf-8"))
st.pop("adminPasswordHash", None); st.pop("adminPasswordEnc", None)
json.dump(st, open(sp, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
# 清空用户，造 3 个测试账号
json.dump([], open(os.path.join(TMP, "users.json"), "w", encoding="utf-8"))

APP, CDP = free_port(), free_port()
BASE = "http://127.0.0.1:%d" % APP
srv = subprocess.Popen([NODE, os.path.join(PROJECT, "server", "server.js")], cwd=PROJECT,
                       env=dict(os.environ, OBFUSCATE="0", PORT=str(APP), DATA_DIR=TMP),
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
s = requests.Session(); s.trust_env = False
for _ in range(80):
    try:
        if s.get(BASE + "/health", timeout=1).ok: break
    except Exception: pass
    time.sleep(0.2)

for i, (name, mail) in enumerate([("alice", "alice@example.com"),
                                  ("bob", "bob@example.com"),
                                  ("carol", "carol@example.com")]):
    s.post(BASE + "/api/auth/register", json={"username": name, "email": mail,
                                              "password": "Test-pass-123"}, timeout=5)
users = json.load(open(os.path.join(TMP, "users.json"), encoding="utf-8"))
uids = [str(u.get("uid")) for u in users]
log(len(users) == 3 and all(uids), "造了 3 个带 UID 的用户", uids)

tok = (s.post(BASE + "/api/login", json={"password": "admin123"}, timeout=5).json().get("data") or {}).get("token", "")
log(bool(tok), "管理员登录")

profile = os.path.join(OUT, ".us-chrome")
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
if not ws_url:
    log(False, "连接 Chrome"); sys.exit(1)

ws = websocket.create_connection(ws_url, suppress_origin=True, timeout=30)
_id = [0]
def send(m, p=None):
    _id[0] += 1; mid = _id[0]
    ws.send(json.dumps({"id": mid, "method": m, "params": p or {}}))
    while True:
        r = json.loads(ws.recv())
        if r.get("id") == mid: return r
def ev(e):
    return send("Runtime.evaluate", {"expression": e, "awaitPromise": True,
                                     "returnByValue": True, "userGesture": True}
                ).get("result", {}).get("result", {}).get("value")

PROBE = """(() => {
  const rows = [...document.querySelectorAll('#userTableBody tr')];
  const cells = rows.map(r => (r.querySelector('.cell-regno') || {}).textContent || '');
  return { rows: rows.length, uids: cells,
           count: (document.getElementById('userCount')||{}).textContent || '',
           empty: (document.querySelector('#userTableBody td[colspan]')||{}).textContent || '' };
})()"""

def search(kw):
    ev("""(() => { const el=document.getElementById('userSearch');
      el.value=%s; el.dispatchEvent(new Event('input',{bubbles:true})); })()""" % json.dumps(kw))
    time.sleep(0.85)
    return ev(PROBE)

send("Page.enable"); send("Runtime.enable"); time.sleep(1)
ev("localStorage.setItem('adminToken', %s)" % json.dumps(tok))
send("Page.navigate", {"url": BASE + "/mgr-9f2c7e"}); time.sleep(3.4)
ev("""(() => { const b=[...document.querySelectorAll('.page-tab')].find(x=>x.dataset.page==='users'); if(b) b.click(); })()""")
time.sleep(1.8)

ph = ev("(document.getElementById('userSearch')||{}).placeholder")
log("UID" in (ph or ""), "搜索框提示里写明可搜 UID", ph)

base = ev(PROBE)
log(base["rows"] == 3 and base["count"] == "共 3 个用户", "初始列出全部用户", base["count"])

# 1) 完整 UID
full = search(uids[0])
_d = send("Page.captureScreenshot", {"format": "png"}).get("result", {}).get("data")
if _d: open(os.path.join(OUT, "user-search.png"), "wb").write(base64.b64decode(_d))
log(full["rows"] == 1 and full["uids"] == [uids[0]], "按完整 UID 精确命中", full["uids"])
log("找到 1 个（共 3）" in full["count"], "统计显示「找到 N 个（共 M）」", full["count"])

# 2) UID 前缀（3 个 UID 通常同前缀，取前 4 位）
prefix = uids[0][:4]
pre = search(prefix)
expect = len([u for u in uids if u.startswith(prefix)])
log(pre["rows"] == expect, "按 UID 前缀搜索（%s → %d 条）" % (prefix, expect), pre["uids"])

# 3) 用户名
byname = search("alice")
log(byname["rows"] == 1 and byname["uids"] == [uids[0]], "按用户名搜索", byname["uids"])

# 4) 邮箱
bymail = search("bob@example")
log(bymail["rows"] == 1 and bymail["uids"] == [uids[1]], "按邮箱片段搜索", bymail["uids"])

# 5) 不存在的 UID → 友好提示
none = search("999999")
log(none["rows"] == 1 and "没有 UID" in (none["empty"] or ""), "查不到的 UID 给出针对性提示",
    (none["empty"] or "").strip()[:40])

# 6) 清空恢复
back = search("")
log(back["rows"] == 3 and back["count"] == "共 3 个用户", "清空关键词恢复全部", back["count"])

print()
print("===== 通过 %d 项，失败 %d 项 =====" % (len(report) - len(fails), len(fails)))
open(os.path.join(OUT, "user-search-report.txt"), "w", encoding="utf-8").write("\n".join(report))
sys.exit(1 if fails else 0)
