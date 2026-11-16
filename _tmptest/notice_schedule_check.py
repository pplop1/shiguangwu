# -*- coding: utf-8 -*-
"""公告「定时发布 + 每隔 N 天弹出」验证
后端：未到发布时间不返回、到点返回、间隔参数校验
前端：循环间隔到期后重新弹出、读过后不再弹
管理端：表单能写入两个新字段并在列表显示状态
"""
import base64, datetime, json, os, shutil, socket, subprocess, sys, time, atexit
import requests, websocket

PROJECT = r"D:\项目\share"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
NODE = shutil.which("node")
TMP = os.path.join(PROJECT, "_tmptest", ".nsc-data")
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
    shutil.rmtree(os.path.join(OUT, ".nsc-chrome"), ignore_errors=True)
atexit.register(cleanup)
cleanup(); os.makedirs(TMP, exist_ok=True)
for n in os.listdir(os.path.join(PROJECT, "data")):
    f = os.path.join(PROJECT, "data", n)
    if os.path.isfile(f): shutil.copy2(f, os.path.join(TMP, n))
# 隔离副本清掉后台密码哈希，便于用 admin123 登录
sp = os.path.join(TMP, "settings.json")
st = json.load(open(sp, encoding="utf-8"))
st.pop("adminPasswordHash", None); st.pop("adminPasswordEnc", None)
json.dump(st, open(sp, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
# 清空现有公告，测试从干净状态开始
json.dump([], open(os.path.join(TMP, "announcements.json"), "w", encoding="utf-8"))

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

tok = (s.post(BASE + "/api/login", json={"password": "admin123"}, timeout=5).json().get("data") or {}).get("token", "")
AH = {"X-Admin-Token": tok}
log(bool(tok), "管理员登录（隔离环境）")

now = datetime.datetime.now()
future = (now + datetime.timedelta(days=2)).isoformat()
past = (now - datetime.timedelta(hours=2)).isoformat()

# ---------- 后端：定时发布 ----------
def mk(title, **kw):
    body = {"title": title, "content": "正文 " + title, "active": True}
    body.update(kw)
    return s.post(BASE + "/api/announcements", headers=AH, json=body, timeout=5)

r1 = mk("未来公告", publishAt=future).json()["data"]
r2 = mk("已到点公告", publishAt=past).json()["data"]
r3 = mk("无时间公告").json()["data"]
r4 = mk("循环公告", repeatDays=7).json()["data"]
log(r1.get("publishAt") and r1["publishAt"].endswith("Z"), "定时发布保存为 ISO 时间", r1.get("publishAt"))
log(r4.get("repeatDays") == 7, "循环间隔保存成功", r4.get("repeatDays"))
log(r3.get("repeatDays") == 0 and r3.get("publishAt") == "", "不填时默认 0 天 / 立即可见",
    {"repeatDays": r3.get("repeatDays"), "publishAt": r3.get("publishAt")})

pub = s.get(BASE + "/api/announcements", timeout=5).json()["data"]
titles = [n["title"] for n in pub]
log("未来公告" not in titles, "未到发布时间的公告前台看不到", titles)
log("已到点公告" in titles and "无时间公告" in titles, "已到点 / 无时间的公告正常展示", titles)

# 更新成过去时间 → 立即出现
s.put(BASE + "/api/announcements/" + r1["id"], headers=AH, json={"publishAt": past}, timeout=5)
pub2 = [n["title"] for n in s.get(BASE + "/api/announcements", timeout=5).json()["data"]]
log("未来公告" in pub2, "把发布时间改成过去后立即生效", pub2)

# ---------- 后端：参数校验 ----------
bad1 = mk("间隔非法-1", repeatDays=-1)
bad2 = mk("间隔非法366", repeatDays=366)
bad3 = s.post(BASE + "/api/announcements", headers=AH,
              json={"title": "时间非法", "content": "x", "publishAt": "not-a-date"}, timeout=5)
log(bad1.status_code == 400 and "0～365" in bad1.json().get("message", ""), "间隔 -1 被拒绝", bad1.json().get("message"))
log(bad2.status_code == 400, "间隔 366 被拒绝", bad2.json().get("message"))
log(bad3.status_code == 400, "非法发布时间被拒绝", bad3.json().get("message"))

# ---------- 前端 ----------
reg = s.post(BASE + "/api/auth/register", json={
    "username": "nscuser", "email": "nsc@example.com", "password": "Test-pass-123"}, timeout=5).json()
utok = (reg.get("data") or {}).get("token", "")

profile = os.path.join(OUT, ".nsc-chrome")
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

send("Page.enable"); send("Runtime.enable"); time.sleep(1)
ev("localStorage.clear(); localStorage.setItem('userToken', %s)" % json.dumps(utok))
send("Page.navigate", {"url": BASE + "/list"}); time.sleep(3.2)

first = ev("""(() => {
  const m = document.getElementById('noticeModal');
  return { open: !!(m && m.classList.contains('open')),
           tabs: document.querySelectorAll('#noticeTabs .notice-tab').length,
           shown: !!localStorage.getItem('noticeLastShown'),
           seen: !!localStorage.getItem('noticeSeen') };
})()""")
log(first["open"], "进站弹出公告", first)
log(first["shown"], "弹出后立即记录「本次弹出时间」（循环间隔的起点）", first)

# 关闭 → 刷新 → 不再弹
ev("""(() => { const b=[...document.querySelectorAll('#noticeModal [data-close]')][0]; if(b) b.click(); })()""")
time.sleep(0.5)
seen_after = ev("localStorage.getItem('noticeSeen')")
log(bool(seen_after), "关闭弹窗后写入「已读签名」（关闭才算读过，避免误记）")
send("Page.reload"); time.sleep(3.0)
again = ev("""(() => {
  const m = document.getElementById('noticeModal');
  return { open: !!(m && m.classList.contains('open')) };
})()""")
log(not again["open"], "读过后再刷新不再弹（默认只弹一次）", again)

# 把「上次弹出时间」改成 8 天前 → 循环公告（7 天）应该再弹
ev("""(() => {
  const map = JSON.parse(localStorage.getItem('noticeLastShown') || '{}');
  const old = Date.now() - 8 * 24 * 3600 * 1000;
  Object.keys(map).forEach(k => { map[k] = old; });
  localStorage.setItem('noticeLastShown', JSON.stringify(map));
})()""")
send("Page.reload"); time.sleep(3.0)
repeat = ev("""(() => {
  const m = document.getElementById('noticeModal');
  return { open: !!(m && m.classList.contains('open')),
           url: location.pathname,
           notices: (typeof User !== 'undefined' && User.notices)
             ? User.notices.map(n => ({ t: n.title, r: n.repeatDays })) : [],
           last: localStorage.getItem('noticeLastShown'),
           seen: !!localStorage.getItem('noticeSeen'),
           hasToken: typeof API !== 'undefined' ? !!API.userToken : null };
})()""")
log(repeat["open"], "距上次弹出超过 N 天后，循环公告会再次弹出", repeat)

# 未到期（改成 1 天前）→ 不应再弹
ev("""(() => { const b=[...document.querySelectorAll('#noticeModal [data-close]')][0]; if(b) b.click(); })()""")
time.sleep(0.4)
ev("""(() => {
  const map = JSON.parse(localStorage.getItem('noticeLastShown') || '{}');
  const recent = Date.now() - 1 * 24 * 3600 * 1000;
  Object.keys(map).forEach(k => { map[k] = recent; });
  localStorage.setItem('noticeLastShown', JSON.stringify(map));
})()""")
send("Page.reload"); time.sleep(3.0)
notdue = ev("""(() => ({ open: document.getElementById('noticeModal').classList.contains('open') }))()""")
log(notdue["open"] is False, "未到间隔时间不会重复打扰", notdue)

# ---------- 管理端表单 ----------
ev("localStorage.setItem('adminToken', %s)" % json.dumps(tok))
send("Page.navigate", {"url": BASE + "/mgr-9f2c7e"}); time.sleep(3.4)
ev("""(() => { const b=[...document.querySelectorAll('.page-tab')].find(x=>x.dataset.page==='notice'); if(b) b.click(); })()""")
time.sleep(1.6)
form = ev("""(() => ({
  hasPublish: !!document.getElementById('n-publishAt'),
  hasRepeat: !!document.getElementById('n-repeatDays'),
  type: (document.getElementById('n-publishAt')||{}).type,
  pillCount: document.querySelectorAll('#noticeList .pill-more').length
}))()""")
log(form["hasPublish"] and form["type"] == "datetime-local", "后台表单有「定时发布」时间选择器", form)
log(form["hasRepeat"], "后台表单有「循环弹出间隔」输入框", form)
log(form["pillCount"] >= 1, "公告列表显示定时 / 循环状态标记", "%s 个标记" % form["pillCount"])

# 通过表单新建一条定时公告
ev("""(() => { const b=[...document.querySelectorAll('button')].find(x=>x.textContent.trim()==='发布公告'); if(b) b.click(); })()""")
time.sleep(0.9)
ev("""(() => {
  document.getElementById('n-title').value = '表单定时公告';
  document.getElementById('n-content').value = '这条是通过后台表单创建的定时公告';
  const d = new Date(Date.now() + 3 * 24 * 3600 * 1000);
  const p = n => String(n).padStart(2, '0');
  document.getElementById('n-publishAt').value =
    d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate()) + 'T' + p(d.getHours()) + ':' + p(d.getMinutes());
  document.getElementById('n-repeatDays').value = '3';
  document.getElementById('saveNoticeBtn').click();
})()""")
time.sleep(2.2)
saved = json.load(open(os.path.join(TMP, "announcements.json"), encoding="utf-8"))
item = next((x for x in saved if x.get("title") == "表单定时公告"), None)
log(bool(item) and item.get("repeatDays") == 3 and bool(item.get("publishAt")),
    "表单保存后两个字段都写入数据文件",
    item and {"publishAt": item.get("publishAt"), "repeatDays": item.get("repeatDays")})
pubNow = [n["title"] for n in s.get(BASE + "/api/announcements", timeout=5).json()["data"]]
log("表单定时公告" not in pubNow, "表单创建的定时公告在到点前不对外展示", pubNow)

print()
print("===== 通过 %d 项，失败 %d 项 =====" % (len(report) - len(fails), len(fails)))
open(os.path.join(OUT, "notice-schedule-report.txt"), "w", encoding="utf-8").write("\n".join(report))
sys.exit(1 if fails else 0)
