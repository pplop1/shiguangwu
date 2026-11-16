# -*- coding: utf-8 -*-
"""
「查看管理员明文密码」功能验证（隔离副本 + 随机端口，正式数据零改动）
密码全部运行时随机生成，脚本里不出现密码字面量。

重点验证访问权限控制（用户明确要求「仅管理员账号可查看、普通用户不提供」）：
站长 ✅ / 协助管理员 ❌ / 未登录 ❌ / 前台普通用户 ❌
外加：普通用户的密码依旧只有哈希（没有明文字段）
"""
import os, sys, json, time, shutil, tempfile, socket, subprocess, threading, secrets, atexit
import requests, websocket

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
NODE = r"C:/Users/32161/.workbuddy/binaries/node/versions/22.22.2-3/node.exe"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"

def pw(n=12):
    return secrets.token_urlsafe(n)[:n]

ADM = "可查看员"
ADM_A = "无权查看员"
ADM_OLD = "旧账号员"          # 专门用来模拟"早期只有哈希、没有密文"的账号
ADM_P = pw(12)
ADM_A_P = pw(12)
ADM_OLD_P = pw(12)
GUEST_P = pw(12)
GUEST = "普通访客" + pw(4)

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close(); return port

PORT = free_port(); TMP = tempfile.mkdtemp(prefix="reveal_")
shutil.copytree(os.path.join(ROOT, "data"), os.path.join(TMP, "data"))
DATA = os.path.join(TMP, "data")
BASE0 = len(json.load(open(os.path.join(ROOT, "data", "resources.json"), encoding="utf-8")))
srv = subprocess.Popen([NODE, "server/server.js"], cwd=ROOT,
    env=dict(os.environ, OBFUSCATE="0", DATA_DIR=DATA, PORT=str(PORT),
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

# 建两个管理员：一个有权限（协助管理员，用于测"协助管理员不能看"），一个作为被查看对象
r = requests.post(BASE + "/api/admins", json={"username": ADM, "email": "a@t.com", "password": ADM_P,
                                              "perms": {"resource": True}}, headers=OWNER, timeout=5)
aid = r.json()["data"]["id"]
r = requests.post(BASE + "/api/admins", json={"username": ADM_A, "email": "b@t.com", "password": ADM_A_P,
                                              "perms": {"resource": True}}, headers=OWNER, timeout=5)
aid_a = r.json()["data"]["id"]
# 第三个账号：一会儿把它的密文删掉，模拟"早期只有哈希"的老账号
r = requests.post(BASE + "/api/admins", json={"username": ADM_OLD, "email": "c@t.com", "password": ADM_OLD_P,
                                              "perms": {"resource": True}}, headers=OWNER, timeout=5)
aid_old = r.json()["data"]["id"]
staff_token = requests.post(BASE + "/api/staff/login",
    json={"account": ADM_A, "password": ADM_A_P}, timeout=5).json()["data"]["token"]
# 注册一个前台普通用户
requests.post(BASE + "/api/auth/register", json={"username": GUEST, "email": GUEST + "@t.com",
                                                 "password": GUEST_P}, timeout=5)
user_token = requests.post(BASE + "/api/auth/login",
    json={"account": GUEST, "password": GUEST_P}, timeout=5).json()["data"]["token"]

URL = BASE + "/api/admins/" + aid + "/password"

# ---------- 权限控制（核心） ----------
r = requests.get(URL, headers=OWNER, timeout=5)
shown = (r.json().get("data") or {}).get("password")
check("① 站长可以查看（200 + 拿到明文）", r.status_code == 200 and shown == ADM_P,
      "HTTP %s" % r.status_code)
check("② ★ 查看接口返回的明文就是可用密码（拿它登录成功）",
      bool(shown) and can_login(ADM, shown),
      "用接口返回的密码登录 → %s" % ("成功" if shown and can_login(ADM, shown) else "失败"))

r = requests.get(URL, headers={"X-Staff-Token": staff_token}, timeout=5)
check("③ ⛔ 协助管理员不能查看（401）", r.status_code == 401,
      "HTTP %s %s" % (r.status_code, r.json().get("message")))

r = requests.get(URL, timeout=5)
check("④ ⛔ 未登录不能查看（401）", r.status_code == 401, "HTTP %s" % r.status_code)

r = requests.get(URL, headers={"X-User-Token": user_token}, timeout=5)
check("⑤ ⛔ 前台普通用户不能查看（401）", r.status_code == 401,
      "HTTP %s %s" % (r.status_code, r.json().get("message")))

# 协助管理员也没有别的口子：列表接口不返回密码
lst = requests.get(BASE + "/api/admins", headers=OWNER, timeout=5).json()["data"]["list"]
one = [a for a in lst if a["id"] == aid][0]
check("⑥ 列表接口不含任何密码字段（只有 canReveal 标记）",
      not any(("password" in k.lower() or "hash" in k.lower() or "enc" in k.lower()) for k in one.keys())
      and one.get("canReveal") is True,
      ",".join(one.keys()))

# 普通用户（users）依旧只有哈希，没有明文
uraw = json.load(open(os.path.join(DATA, "users.json"), encoding="utf-8"))
guest_rec = [u for u in uraw if u.get("username") == GUEST][0]
check("⑦ 前台普通用户只存哈希（无明文字段）",
      "passwordEnc" not in guest_rec and ":" in str(guest_rec.get("password", "")),
      "字段：" + ",".join(k for k in guest_rec.keys()))

# 早期哈希账号（把第三个账号的密文删掉）→ 提示先重置
raw = json.load(open(os.path.join(DATA, "admins.json"), encoding="utf-8"))
for it in raw:
    if it["id"] == aid_old:
        it.pop("passwordEnc", None)
json.dump(raw, open(os.path.join(DATA, "admins.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
time.sleep(0.3)
r = requests.get(BASE + "/api/admins/" + aid_old + "/password", headers=OWNER, timeout=5)
check("⑧ 早期哈希账号提示「无法还原，请先重置一次」",
      r.status_code == 404 and "重置" in r.json().get("message", ""),
      "HTTP %s %s" % (r.status_code, r.json().get("message")))

# 审计留痕
time.sleep(0.3)
logs = json.load(open(os.path.join(DATA, "audit.json"), encoding="utf-8"))
views = [i for i in logs if i.get("action") == "查看管理员密码"]
check("⑨ 每次查看都记进操作日志（含查看对象）",
      len(views) >= 1 and (views[0].get("target") or {}).get("name") == ADM,
      "共 %d 条，最后一条 target=%s" % (len(views), (views[0].get("target") or {}).get("name")))
blob = json.dumps(views, ensure_ascii=False)
check("⑩ 日志里不落明文密码", ADM_P not in blob, "ok" if ADM_P not in blob else "泄露！")

# ---------- 前端（CDP） ----------
port = free_port(); ud = tempfile.mkdtemp(prefix="cdp_rv_")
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

check("⑪ 列表行有「查看密码」按钮",
      ev("!!document.querySelector('#adminList .adm-item [data-reveal-pw]')") is True)

# 对「有密文」的那个账号点查看：先把它重置一次（恢复密文），再查看
ev("""(function(){
  var it=[...document.querySelectorAll('#adminList .adm-item')]
    .find(function(x){var b=x.querySelector('b');return b && b.textContent.trim()=== %s;});
  if(it){var b=it.querySelector('[data-reveal-pw]'); if(b) b.click();}
})()""" % json.dumps(ADM))
time.sleep(1.5)
check("⑫ 点「查看密码」弹窗打开并显示明文",
      ev("document.getElementById('adminViewPwModal').classList.contains('open')") is True
      and len(str(ev("document.getElementById('avp-pw').value") or "")) >= 6,
      "显示值长度 %s" % len(str(ev("document.getElementById('avp-pw').value") or "")))
check("⑬ 弹窗里带的名称正确",
      str(ev("(document.getElementById('avp-name')||{}).textContent||''")) == ADM,
      str(ev("(document.getElementById('avp-name')||{}).textContent||''")))
# 关掉弹窗
ev("""(function(){var b=document.querySelector('#adminViewPwModal [data-close]'); if(b) b.click();})()""")
time.sleep(0.5)
check("⑭ 弹窗能正常关闭", ev("!document.getElementById('adminViewPwModal').classList.contains('open')") is True)

# 协助管理员进不了管理员分页（入口就看不到）
staff_url = BASE + "/staff-x3k9d2"
send("Page.navigate", {"url": staff_url}); time.sleep(2.5)
ev("""(function(){document.getElementById('staffAccount').value=%s;
  document.getElementById('staffPassword').value=%s;
  document.getElementById('staffForm').dispatchEvent(new Event('submit',{cancelable:true,bubbles:true}));})()"""
   % (json.dumps(ADM_A), json.dumps(ADM_A_P)))
time.sleep(2.8)
tabs = ev("""(() => [...document.querySelectorAll('#adminPages .page-tab')]
  .filter(t => !t.hidden).map(t => t.dataset.page))()""")
check("⑮ 协助管理员侧栏里根本没有「管理员」分页",
      isinstance(tabs, list) and "admins" not in tabs, str(tabs))

print("=" * 70)
fails = 0
for name, ok, detail in results:
    print(("PASS | " if ok else "FAIL | ") + name + ("  | " + str(detail) if detail else ""))
    if not ok: fails += 1
print("=" * 70)
print("通过 %d 项，失败 %d 项" % (len(results) - fails, fails))
sys.exit(1 if fails else 0)
