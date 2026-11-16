# -*- coding: utf-8 -*-
"""会话令牌改 httpOnly Cookie 的验证
后端：登录下发 HttpOnly+SameSite Cookie；仅凭 Cookie 可鉴权；请求头通道仍兼容；退出清 Cookie
前端：localStorage 不再有真实令牌；刷新后靠 Cookie 保持登录
"""
import base64, json, os, shutil, socket, subprocess, sys, time, atexit
import requests, websocket

PROJECT = r"D:\项目\share"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
NODE = shutil.which("node")
TMP = os.path.join(PROJECT, "_tmptest", ".ck-data")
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
    shutil.rmtree(os.path.join(OUT, ".ck-chrome"), ignore_errors=True)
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
                       env=dict(os.environ, OBFUSCATE="0", PORT=str(APP), DATA_DIR=TMP),
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
for _ in range(80):
    try:
        if requests.get(BASE + "/health", timeout=1, proxies={"http": None, "https": None}).ok: break
    except Exception: pass
    time.sleep(0.2)

# ---------- 后端：站长 ----------
s = requests.Session(); s.trust_env = False
r = s.post(BASE + "/api/login", json={"password": "admin123"}, timeout=5)
sc = r.headers.get("Set-Cookie", "")
log(r.status_code == 200 and "sg_admin=" in sc, "站长登录下发 sg_admin Cookie", sc[:80])
log("HttpOnly" in sc, "Cookie 带 HttpOnly（JS 读不到）")
log("SameSite=Strict" in sc, "Cookie 带 SameSite=Strict（防 CSRF）")
token = (r.json().get("data") or {}).get("token", "")
log(bool(token), "响应体仍返回 token（兼容脚本 / 移动端）")

# 只用 Cookie（新建 session，不带头）
c = requests.Session(); c.trust_env = False
c.cookies.update(s.cookies)
r2 = c.get(BASE + "/api/audit", timeout=5)
log(r2.status_code == 200, "仅凭 Cookie 可访问站长接口（无需请求头）", "HTTP %d" % r2.status_code)

# 只用请求头（老客户端兼容）
r3 = requests.get(BASE + "/api/audit", headers={"X-Admin-Token": token}, timeout=5)
log(r3.status_code == 200, "仅凭请求头仍可访问（向后兼容）", "HTTP %d" % r3.status_code)

# 两者都不带
r4 = requests.get(BASE + "/api/audit", timeout=5)
log(r4.status_code == 401, "不带任何凭据 → 401", "HTTP %d" % r4.status_code)

# ---------- 用户 ----------
u = requests.Session(); u.trust_env = False
reg = u.post(BASE + "/api/auth/register", json={
    "username": "ckuser", "email": "ck@example.com", "password": "Test-pass-123"}, timeout=5)
scu = reg.headers.get("Set-Cookie", "")
log("sg_user=" in scu and "HttpOnly" in scu, "注册/登录下发 sg_user Cookie", scu[:70])
utok = (reg.json().get("data") or {}).get("token", "")

cu = requests.Session(); cu.trust_env = False
cu.cookies.update(u.cookies)
r5 = cu.get(BASE + "/api/auth/me", timeout=5)
log(r5.status_code == 200 and (r5.json().get("data") or {}).get("username") == "ckuser",
    "仅凭 Cookie 能取到当前用户", (r5.json().get("data") or {}).get("username"))

# 退出 → Cookie 被清
r6 = cu.post(BASE + "/api/auth/logout", timeout=5)
scd = r6.headers.get("Set-Cookie", "")
log("Max-Age=0" in scd, "退出登录清掉 Cookie（Max-Age=0）", scd[:70])
r7 = cu.get(BASE + "/api/auth/me", timeout=5)
log(r7.status_code == 401 or (r7.json().get("data") in (None, {})),
    "退出后再用旧 Cookie 取不到用户", "HTTP %d" % r7.status_code)

# ---------- 前端 ----------
profile = os.path.join(OUT, ".ck-chrome")
proc = subprocess.Popen([CHROME, "--headless=new", "--hide-scrollbars", "--no-first-run",
                         "--user-data-dir=" + profile, "--remote-debugging-port=%d" % CDP,
                         "--window-size=1440,900", BASE],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
ws_url = None
for _ in range(80):
    try:
        for t in requests.get("http://127.0.0.1:%d/json/list" % CDP, timeout=1,
                              proxies={"http": None, "https": None}).json():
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
        rr = json.loads(ws.recv())
        if rr.get("id") == mid: return rr
def ev(e):
    return send("Runtime.evaluate", {"expression": e, "awaitPromise": True,
                                     "returnByValue": True, "userGesture": True}
                ).get("result", {}).get("result", {}).get("value")

send("Page.enable"); send("Runtime.enable"); time.sleep(1)
send("Page.navigate", {"url": BASE + "/mgr-9f2c7e"}); time.sleep(3.2)

# 在页面里登录（走真实前端逻辑）
login = ev("""(async () => {
  const r = await fetch('/api/login', { method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ password: 'admin123' }) });
  const j = await r.json();
  if (j && j.data && j.data.token) API.setToken(j.data.token);
  return { ok: r.ok, status: r.status, hasTok: !!(j.data && j.data.token),
           setCookieSeen: r.headers.get('set-cookie') ? true : false };
})()""")
log(login["ok"] and login["hasTok"], "前端登录成功", login)

# 关键断言：localStorage 里不能有真实令牌
ls = ev("""(() => {
  const dump = {};
  for (let i = 0; i < localStorage.length; i++) {
    const k = localStorage.key(i);
    dump[k] = String(localStorage.getItem(k)).slice(0, 24);
  }
  return { keys: Object.keys(dump), dump,
           hasRealToken: ['adminToken','staffToken','userToken'].some(k => localStorage.getItem(k)) };
})()""")
log(ls["hasRealToken"] is False, "localStorage 里没有任何真实令牌",
    ls["keys"])
log(any(k.startswith("sg_") for k in (ls["keys"] or [])), "只留下不含令牌的会话标记", ls["keys"])

# 刷新后靠 Cookie 恢复（内存令牌会随刷新清空）
send("Page.reload"); time.sleep(3.2)
after = ev("""(async () => {
  const r = await fetch('/api/audit?pageSize=1', { credentials: 'same-origin' });
  return { status: r.status,
           memTok: !!API._tok.admin,
           flag: API.token || '' };
})()""")
log(after["status"] == 200, "刷新后仅凭 Cookie 仍可访问后台接口", "HTTP %d" % after["status"])
log(after["memTok"] is False, "刷新后内存令牌确实为空（说明是 Cookie 生效，不是残留）", after)

# 退出登录后标记被清
ev("API.setToken('')")
time.sleep(0.3)
cleared = ev("""(() => ({ flag: localStorage.getItem('sg_admin_on'),
  tok: localStorage.getItem('adminToken') }))()""")
log(cleared["flag"] is None and cleared["tok"] is None, "退出后本地标记与令牌都已清除", cleared)

print()
print("===== 通过 %d 项，失败 %d 项 =====" % (len(report) - len(fails), len(fails)))
open(os.path.join(OUT, "cookie-auth-report.txt"), "w", encoding="utf-8").write("\n".join(report))
sys.exit(1 if fails else 0)
