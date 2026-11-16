# -*- coding: utf-8 -*-
"""
管理员密码功能验证（隔离副本 + 随机端口，正式数据零改动）
后端：重置生效/旧密码失效/长度校验/并发 rev/审计不留明文/接口不返回密码/权限隔离
前端：站长管理员页有掩码与重置按钮、弹窗校验提示、提交成功
"""
import os, sys, json, time, shutil, tempfile, socket, subprocess, threading, base64, atexit
import requests, websocket

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
NODE = r"C:/Users/32161/.workbuddy/binaries/node/versions/22.22.2-3/node.exe"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close(); return port

PORT = free_port(); TMP = tempfile.mkdtemp(prefix="adm_pw_")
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

# ---------- 后端 ----------
r = requests.post(BASE + "/api/admins", json={
    "username": "密码测试员", "email": "pw@t.com", "password": "old123456", "perms": {"resource": True}},
    headers=OWNER, timeout=5)
aid = r.json()["data"]["id"]
rev0 = r.json()["data"]["rev"]
check("① 建管理员成功（初始密码 old123456）", r.status_code == 201, "HTTP %s" % r.status_code)

r = requests.put(BASE + "/api/admins/" + aid, json={"password": "new123456", "rev": rev0},
                 headers=OWNER, timeout=5)
check("② 站长按 rev 重置密码成功", r.status_code == 200, "HTTP %s %s" % (r.status_code, r.text[:80]))

r = requests.post(BASE + "/api/staff/login", json={"account": "密码测试员", "password": "new123456"}, timeout=5)
check("③ 新密码能登录", r.status_code == 200 and r.json().get("ok"), "HTTP %s" % r.status_code)

r = requests.post(BASE + "/api/staff/login", json={"account": "密码测试员", "password": "old123456"}, timeout=5)
check("④ 旧密码已失效", not (r.json().get("ok") is True), r.text[:80])

r = requests.put(BASE + "/api/admins/" + aid, json={"password": "12345"}, headers=OWNER, timeout=5)
check("⑤ 太短的密码被拒（6～64 位）",
      r.status_code == 400 and "6" in r.json().get("message", ""), r.text[:90])

r = requests.put(BASE + "/api/admins/" + aid, json={"password": "x" * 65}, headers=OWNER, timeout=5)
check("⑥ 过长的密码被拒", r.status_code == 400, r.text[:70])

r = requests.put(BASE + "/api/admins/" + aid, json={"password": "again123456"}, headers=OWNER, timeout=5)
check("⑦ 不带 rev 也能重置（不校验版本）", r.status_code == 200, "HTTP %s" % r.status_code)

r = requests.put(BASE + "/api/admins/" + aid, json={"password": "zzz123456", "rev": rev0}, headers=OWNER, timeout=5)
check("⑧ 过期 rev 触发 409 冲突保护", r.status_code == 409, "HTTP %s" % r.status_code)

# 审计：有「重置管理员密码」，且不落明文
audit_file = os.path.join(TMP, "data", "audit.json")
time.sleep(0.4)
logs = json.load(open(audit_file, encoding="utf-8"))
reset_logs = [i for i in logs if i.get("action") == "重置管理员密码"]
blob = json.dumps(reset_logs, ensure_ascii=False)
check("⑨ 日志记了「重置管理员密码」", len(reset_logs) >= 1, "共 %d 条" % len(reset_logs))
check("⑩ 日志里没有明文密码",
      "new123456" not in blob and "again123456" not in blob and "已修改" in blob,
      reset_logs[0].get("after") if reset_logs else "无")

# 接口不返回密码字段
lst = requests.get(BASE + "/api/admins", headers=OWNER, timeout=5).json()["data"]["list"]
one = [a for a in lst if a["id"] == aid]
check("⑪ 管理员列表不返回任何密码字段",
      bool(one) and not any("password" in k.lower() or "hash" in k.lower() for k in one[0].keys()),
      "字段：" + ",".join(one[0].keys()) if one else "没找到")

# 权限隔离
tok = requests.post(BASE + "/api/staff/login",
    json={"account": "密码测试员", "password": "again123456"}, timeout=5).json()["data"]["token"]
r = requests.put(BASE + "/api/admins/" + aid, json={"password": "hack123456"},
                 headers={"X-Staff-Token": tok}, timeout=5)
check("⑫ 协助管理员不能重置别人密码（401）", r.status_code == 401, "HTTP %s %s" % (r.status_code, r.json().get("message")))
r = requests.put(BASE + "/api/admins/" + aid, json={"password": "hack123456"}, timeout=5)
check("⑬ 未登录不能重置密码（401）", r.status_code == 401, "HTTP %s" % r.status_code)

# ---------- 前端（CDP） ----------
port = free_port(); ud = tempfile.mkdtemp(prefix="cdp_ap2_")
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
    m = wait(i); r = (m or {}).get("result", {}).get("result", {})
    if r.get("subtype") == "error": return {"error": r.get("description", str(r))}
    return r.get("value")

send("Runtime.enable"); send("Page.enable")
send("Page.navigate", {"url": BASE + "/mgr-9f2c7e"}); time.sleep(2.5)
ev("""(function(){document.getElementById('passwordInput').value='admin123';
  document.getElementById('loginForm').dispatchEvent(new Event('submit',{cancelable:true,bubbles:true}));})()""")
time.sleep(2.8)
ev("""(function(){var t=[...document.querySelectorAll('#adminPages .page-tab')]
  .find(x=>x.dataset.page==='admins'); if(t) t.click();})()""")
time.sleep(1.5)

ui = ev("""(() => {
  const item = document.querySelector('#adminList .adm-item');
  if (!item) return { none: true };
  return {
    mask: (item.querySelector('.adm-item-pwd code') || {}).textContent || '',
    hasBtn: !!item.querySelector('[data-reset-pw]'),
    title: (item.querySelector('.adm-item-pwd') || {}).getAttribute
             ? item.querySelector('.adm-item-pwd').getAttribute('title') : ''
  };
})()""")
check("⑭ 列表行有密码掩码与「重置密码」按钮",
      ui and ui.get("hasBtn") and "••••••" in (ui.get("mask") or ""), json.dumps(ui, ensure_ascii=False))

def click_reset():
    ev("""(function(){var it=document.querySelector('#adminList .adm-item');
      var b=it && it.querySelector('[data-reset-pw]'); if(b) b.click();})()""")
    time.sleep(0.9)

click_reset()
opened = ev("""(() => {
  const m = document.getElementById('adminResetPwModal');
  return { open: !!m && m.classList.contains('open'),
           name: (document.getElementById('arp-name') || {}).textContent || '' };
})()""")
check("⑮ 点「重置密码」打开弹窗并带管理员名",
      opened and opened.get("open") and opened.get("name"), json.dumps(opened, ensure_ascii=False))

def toast_text():
    return ev("(document.getElementById('toast')||{}).textContent || ''")

# 两次不一致
ev("""(function(){document.getElementById('arp-new').value='abcd123456';
  document.getElementById('arp-confirm').value='abcd999999';
  document.getElementById('adminResetPwForm').dispatchEvent(new Event('submit',{cancelable:true,bubbles:true}));})()""")
time.sleep(0.7)
t1 = toast_text()
still = ev("document.getElementById('adminResetPwModal').classList.contains('open')")
check("⑯ 两次不一致会提示且不关闭弹窗",
      "不一样" in str(t1) and still is True, "toast=%s open=%s" % (t1, still))

# 太短
ev("""(function(){document.getElementById('arp-new').value='123';
  document.getElementById('arp-confirm').value='123';
  document.getElementById('adminResetPwForm').dispatchEvent(new Event('submit',{cancelable:true,bubbles:true}));})()""")
time.sleep(0.7)
t2 = toast_text()
check("⑰ 太短会提示至少 6 位", "6 位" in str(t2), "toast=%s" % t2)

# 小眼睛能看明文
ev("""(function(){var e=document.querySelector('#adminResetPwModal [data-eye="arp-new"]'); if(e) e.click();})()""")
time.sleep(0.4)
eye = ev("document.getElementById('arp-new').type")
check("⑱ 小眼睛可切换明文查看", eye == "text", "type=" + str(eye))

# 正确提交
ev("""(function(){document.getElementById('arp-new').value='final123456';
  document.getElementById('arp-confirm').value='final123456';
  document.getElementById('adminResetPwForm').dispatchEvent(new Event('submit',{cancelable:true,bubbles:true}));})()""")
time.sleep(2.0)
closed = ev("!document.getElementById('adminResetPwModal').classList.contains('open')")
check("⑲ 校验通过后提交成功并关闭弹窗", closed is True, "closed=%s" % closed)

r = requests.post(BASE + "/api/staff/login", json={"account": "密码测试员", "password": "final123456"}, timeout=5)
check("⑳ 前端重置后的新密码真的能登录", r.status_code == 200 and r.json().get("ok"), "HTTP %s" % r.status_code)

print("=" * 66)
fails = 0
for name, ok, detail in results:
    print(("PASS | " if ok else "FAIL | ") + name + ("  | " + str(detail) if detail else ""))
    if not ok: fails += 1
print("=" * 66)
print("通过 %d 项，失败 %d 项" % (len(results) - fails, fails))
sys.exit(1 if fails else 0)
