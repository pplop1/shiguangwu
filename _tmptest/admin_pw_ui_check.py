# -*- coding: utf-8 -*-
"""
管理员密码功能验证（隔离副本 + 随机端口，正式数据零改动）
密码一律运行时随机生成，脚本里不出现任何密码字面量。
决定性验证：把界面上显示出来的明文密码拿去登录 —— 成功，才算"站长真的拿到了密码"。
"""
import os, sys, json, time, shutil, tempfile, socket, subprocess, threading, secrets, atexit
import requests, websocket

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
NODE = r"C:/Users/32161/.workbuddy/binaries/node/versions/22.22.2-3/node.exe"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"

def pw(n=12):
    return secrets.token_urlsafe(n)[:n]          # 运行时生成，长度可控

USER = "验证员"
P0 = pw(12)          # 初始密码
P_TOO_SHORT = "a" * 5
P_A = pw(12)
P_B = pw(12)

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close(); return port

PORT = free_port(); TMP = tempfile.mkdtemp(prefix="admpw_")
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
OWNER = {"X-Admin-Token": "admin123"}
for _ in range(40):
    try:
        requests.get(BASE + "/api/site", timeout=1); break
    except Exception: time.sleep(0.25)

results = []
def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
def can_login(account, password):
    r = requests.post(BASE + "/api/staff/login", json={"account": account, "password": password}, timeout=5)
    return r.status_code == 200 and r.json().get("ok") is True

# ---------- 后端 ----------
r = requests.post(BASE + "/api/admins", json={
    "username": USER, "email": "v@t.com", "password": P0, "perms": {"resource": True}},
    headers=OWNER, timeout=5)
aid = r.json()["data"]["id"]; rev0 = r.json()["data"]["rev"]
check("① 建管理员并拿到 rev", r.status_code == 201, "HTTP %s" % r.status_code)
check("② 初始密码可用", can_login(USER, P0))

r = requests.put(BASE + "/api/admins/" + aid, json={"password": P_A, "rev": rev0}, headers=OWNER, timeout=5)
check("③ 按 rev 重置成功", r.status_code == 200, "HTTP %s" % r.status_code)
check("④ 新密码可用 / 旧密码失效", can_login(USER, P_A) and not can_login(USER, P0))

r = requests.put(BASE + "/api/admins/" + aid, json={"password": P_TOO_SHORT}, headers=OWNER, timeout=5)
check("⑤ 过短的密码被拒（6～64 位）", r.status_code == 400, "HTTP %s %s" % (r.status_code, r.json().get("message")))

r = requests.put(BASE + "/api/admins/" + aid, json={"password": P_B, "rev": rev0}, headers=OWNER, timeout=5)
check("⑥ 过期 rev 触发 409 冲突", r.status_code == 409, "HTTP %s" % r.status_code)

time.sleep(0.4)
logs = json.load(open(os.path.join(TMP, "data", "audit.json"), encoding="utf-8"))
reset = [i for i in logs if i.get("action") == "重置管理员密码"]
blob = json.dumps(reset, ensure_ascii=False)
check("⑦ 审计记了「重置管理员密码」", len(reset) >= 1, "共 %d 条" % len(reset))
check("⑧ 审计不留明文密码", P_A not in blob and P_B not in blob and "已修改" in blob,
      str(reset[0].get("after")) if reset else "无")

lst = requests.get(BASE + "/api/admins", headers=OWNER, timeout=5).json()["data"]["list"]
one = [a for a in lst if a["id"] == aid][0]
check("⑨ 接口不返回密码/哈希字段",
      not any(("password" in k.lower() or "hash" in k.lower()) for k in one.keys()),
      ",".join(one.keys()))

tok = requests.post(BASE + "/api/staff/login", json={"account": USER, "password": P_A}, timeout=5).json()["data"]["token"]
check("⑩ 协助管理员不能重置他人密码（401）",
      requests.put(BASE + "/api/admins/" + aid, json={"password": pw(12)},
                   headers={"X-Staff-Token": tok}, timeout=5).status_code == 401)
check("⑪ 未登录不能重置（401）",
      requests.put(BASE + "/api/admins/" + aid, json={"password": pw(12)}, timeout=5).status_code == 401)

# ---------- 前端（CDP） ----------
port = free_port(); ud = tempfile.mkdtemp(prefix="cdp_admpw_")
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
    m = wait(i); rr = (m or {}).get("result", {}).get("result", {})
    if rr.get("subtype") == "error": return {"error": rr.get("description", str(rr))}
    return rr.get("value")

send("Runtime.enable"); send("Page.enable")
send("Page.navigate", {"url": BASE + "/mgr-9f2c7e"}); time.sleep(2.5)
ev("""(function(){document.getElementById('passwordInput').value='admin123';
  document.getElementById('loginForm').dispatchEvent(new Event('submit',{cancelable:true,bubbles:true}));})()""")
time.sleep(2.8)
ev("""(function(){var t=[...document.querySelectorAll('#adminPages .page-tab')]
  .find(x=>x.dataset.page==='admins'); if(t) t.click();})()""")
time.sleep(1.5)

ui = ev("""(() => { const it=document.querySelector('#adminList .adm-item'); if(!it) return {none:true};
  return { mask: (it.querySelector('.adm-item-pwd code')||{}).textContent||'',
           btn: !!it.querySelector('[data-reset-pw]') }; })()""")
check("⑫ 列表行有密码掩码 + 重置按钮", ui and ui.get("btn") and "••••" in (ui.get("mask") or ""), json.dumps(ui, ensure_ascii=False))

ev("""(function(){var b=document.querySelector('#adminList [data-reset-pw]'); if(b) b.click();})()""")
time.sleep(0.9)
check("⑬ 点开重置弹窗（默认是填密码视图）",
      ev("document.getElementById('adminResetPwModal').classList.contains('open')") is True
      and ev("!document.getElementById('arp-form-area').hidden") is True,
      "open/formArea")

def submit(a, b):
    ev("""(function(){document.getElementById('arp-new').value=%s;
      document.getElementById('arp-confirm').value=%s;
      document.getElementById('adminResetPwForm').dispatchEvent(new Event('submit',{cancelable:true,bubbles:true}));})()"""
      % (json.dumps(a), json.dumps(b)))
    time.sleep(0.7)

submit(P_A, P_B)
check("⑭ 两次不一致会提示且弹窗不关",
      "不一样" in str(ev("(document.getElementById('toast')||{}).textContent||''"))
      and ev("document.getElementById('adminResetPwModal').classList.contains('open')") is True)

submit(P_TOO_SHORT, P_TOO_SHORT)
check("⑮ 太短会提示至少 6 位", "6 位" in str(ev("(document.getElementById('toast')||{}).textContent||''")))

# ★ 一键生成并生效 → 结果视图亮出明文
ev("document.getElementById('arpGenSaveBtn').click()")
time.sleep(2.2)
done = ev("""(() => ({
  doneShown: !document.getElementById('arp-done-area').hidden,
  formHidden: document.getElementById('arp-form-area').hidden,
  shown: document.getElementById('arp-done-pw').value,
  name: (document.getElementById('arp-done-name')||{}).textContent || ''
}))()""")
check("⑯ 点「生成并直接生效」后亮出明文新密码",
      isinstance(done, dict) and done.get("doneShown") and done.get("formHidden")
      and len(done.get("shown") or "") >= 6 and done.get("name") == USER,
      json.dumps(done, ensure_ascii=False))

# ★★ 决定性验证：界面上显示的那个密码，拿去登录必须成功
shown_pw = (done or {}).get("shown")
check("⑰ ★ 界面上显示的密码真的能登录（站长确实拿到了可用密码）",
      bool(shown_pw) and can_login(USER, shown_pw), "用界面上那串登录 → %s" % ("成功" if shown_pw and can_login(USER, shown_pw) else "失败"))

# 关闭后重开 → 回到表单视图
ev("""(function(){var b=document.querySelector('#adminResetPwModal [data-close]'); if(b) b.click();})()""")
time.sleep(0.6)
ev("""(function(){var b=document.querySelector('#adminList [data-reset-pw]'); if(b) b.click();})()""")
time.sleep(0.8)
check("⑱ 关掉重开回到「填密码」视图（不复用上一次的明文）",
      ev("!document.getElementById('arp-form-area').hidden") is True
      and ev("document.getElementById('arp-done-pw').value") == "")

print("=" * 68)
fails = 0
for name, ok, detail in results:
    print(("PASS | " if ok else "FAIL | ") + name + ("  | " + str(detail) if detail else ""))
    if not ok: fails += 1
print("=" * 68)
print("通过 %d 项，失败 %d 项" % (len(results) - fails, fails))
sys.exit(1 if fails else 0)
