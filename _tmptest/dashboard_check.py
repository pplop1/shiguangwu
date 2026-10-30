# -*- coding: utf-8 -*-
"""看板 + 网盘弹窗验证（隔离服务 + headless Chrome）
看板：6 张指标卡 / 折线点数=天数 / 明细表 / 7·30 天切换
网盘：弹窗打开 / 空名报错 / 重名报错 / 添加成功并进列表
"""
import base64, datetime, json, os, re, shutil, socket, subprocess, sys, time, atexit
import requests, websocket

PROJECT = r"D:\项目\share"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
TMP_DATA = os.path.join(PROJECT, "_tmptest", ".dash-data")
NODE = shutil.which("node")
OUT = os.path.join(PROJECT, "_tmptest")
TEMP_PWD = "Dash-temp-2026"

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
    shutil.rmtree(os.path.join(OUT, ".dash-chrome"), ignore_errors=True)
atexit.register(cleanup)

cleanup()
os.makedirs(TMP_DATA, exist_ok=True)
for n in os.listdir(os.path.join(PROJECT, "data")):
    src = os.path.join(PROJECT, "data", n)
    if os.path.isfile(src): shutil.copy2(src, os.path.join(TMP_DATA, n))

# 造 30 天指标（保证趋势/明细/环比都有内容）
days = {}
today = datetime.date.today()
for i in range(30):
    d = (today - datetime.timedelta(days=i)).isoformat()
    days[d] = {
        "views": (30 - i) * 6 + (i % 5) * 9,
        "likes": i % 3,
        "users": 1 if i % 4 == 0 else 0,
        "resources": 1 if i % 9 == 0 else 0,
        "reports": 1 if i % 7 == 0 else 0
    }
json.dump({"days": days}, open(os.path.join(TMP_DATA, "metrics.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)

# 副本里设已知后台密码
subprocess.run([NODE, "-e", "require('%s/server/settings.js').setAdminPassword(%s);"
                % (PROJECT.replace("\\", "/"), json.dumps(TEMP_PWD))],
               cwd=PROJECT, env=dict(os.environ, DATA_DIR=TMP_DATA), check=True,
               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

srv = subprocess.Popen([NODE, os.path.join(PROJECT, "server", "server.js")], cwd=PROJECT,
                       env=dict(os.environ, PORT=str(APP_PORT), DATA_DIR=TMP_DATA),
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
s = requests.Session(); s.trust_env = False
for _ in range(80):
    try:
        if s.get(BASE + "/health", timeout=1).ok: break
    except Exception: pass
    time.sleep(0.2)

# ---------- 后端接口断言 ----------
otok = s.post(BASE + "/api/login", json={"password": TEMP_PWD}, timeout=5).json()["data"]["token"]
m = s.get(BASE + "/api/metrics?days=14", headers={"X-Admin-Token": otok}, timeout=5).json()["data"]
log(len(m.get("series", [])) == 14, "接口返回 14 天逐日数据", len(m.get("series", [])))
log(m["total"]["views"] > 0 and m["total"]["resources"] > 0,
    "累计指标有值（访问 / 资源）", m["total"])
log(m["today"]["views"] == days[today.isoformat()]["views"], "今日访问取当天数据",
    "%s vs %s" % (m["today"]["views"], days[today.isoformat()]["views"]))
unauth = s.get(BASE + "/api/metrics", timeout=5)
log(unauth.status_code == 401, "未登录不能看指标", "HTTP %s" % unauth.status_code)

# ---------- 前端 ----------
profile = os.path.join(OUT, ".dash-chrome")
proc = subprocess.Popen([CHROME, "--headless=new", "--hide-scrollbars", "--no-first-run",
                         "--user-data-dir=" + profile, "--remote-debugging-port=%d" % CDP_PORT,
                         "--window-size=1440,1100", BASE],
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
    log(False, "连接 Chrome"); sys.exit(1)

ws = websocket.create_connection(ws_url, suppress_origin=True, timeout=30)
_id = [0]
def send(mth, p=None):
    _id[0] += 1; mid = _id[0]
    ws.send(json.dumps({"id": mid, "method": mth, "params": p or {}}))
    while True:
        r = json.loads(ws.recv())
        if r.get("id") == mid: return r
def ev(e, wait=True):
    return send("Runtime.evaluate", {"expression": e, "awaitPromise": wait,
                                     "returnByValue": True, "userGesture": True}
                ).get("result", {}).get("result", {}).get("value")
def shot(name, clip=None):
    p = {"format": "png"}
    if clip: p["clip"] = clip
    d = send("Page.captureScreenshot", p).get("result", {}).get("data")
    if d:
        open(os.path.join(OUT, name), "wb").write(base64.b64decode(d))
        print("已保存", name)

send("Page.enable"); send("Runtime.enable"); time.sleep(1)
ev("localStorage.setItem('adminToken', %s); localStorage.setItem('theme','light')" % json.dumps(otok))
send("Page.navigate", {"url": BASE + "/mgr-9f2c7e"}); time.sleep(3.6)

dash = ev("""(() => {
  const cards = [...document.querySelectorAll('#dashStats .kpi-card')];
  const svg = document.querySelector('#dashChart svg');
  const rows = [...document.querySelectorAll('#dashTable tbody tr')];
  return {
    page: document.getElementById('pageDashboard') && !document.getElementById('pageDashboard').hidden,
    cards: cards.length,
    labels: cards.map(c => (c.querySelector('.kpi-label')||{}).textContent),
    hasSpark: !!document.querySelector('#dashStats .kpi-spark'),
    dots: svg ? svg.querySelectorAll('circle').length : 0,
    rows: rows.length,
    firstRow: rows.length ? rows[0].textContent.replace(/\\s+/g, ' ').trim() : '',
    sub: (document.getElementById('dashChartSub')||{}).textContent,
    bar: !!document.querySelector('#dashRange button.active')
  };
})()""")
log(dash["page"], "默认落在数据看板")
log(dash["cards"] == 6, "6 张核心指标卡", dash["labels"])
log(dash["hasSpark"], "指标卡带近 7 天迷你走势")
log(dash["dots"] == 14 and dash["rows"] == 14, "折线点数 / 明细行数 = 14 天",
    {"points": dash["dots"], "rows": dash["rows"]})
log("合计" in (dash["sub"] or "") and "日均" in (dash["sub"] or ""), "趋势卡头部显示合计与日均", dash["sub"])
shot("dash-pc.png", {"x": 0, "y": 0, "width": 1440, "height": 1000, "scale": 1})

# 切 7 天
ev("""(() => { const b=[...document.querySelectorAll('#dashRange button')]
  .find(x=>x.dataset.days==='7'); b.click(); })()""")
time.sleep(1.8)
sev = ev("""(() => ({
  dots: document.querySelectorAll('#dashChart circle').length,
  rows: document.querySelectorAll('#dashTable tbody tr').length,
  active: document.querySelector('#dashRange button.active').dataset.days
}))()""")
log(sev["dots"] == 7 and sev["rows"] == 7 and sev["active"] == "7",
    "切到 7 天后图表与明细同步变 7 天", sev)

# 切 30 天
ev("""(() => { const b=[...document.querySelectorAll('#dashRange button')]
  .find(x=>x.dataset.days==='30'); b.click(); })()""")
time.sleep(1.8)
thi = ev("document.querySelectorAll('#dashChart circle').length")
log(thi == 30, "切到 30 天后 30 个数据点", thi)

# 深色截图
ev("UI.applyTheme('dark')"); time.sleep(0.8)
shot("dash-dark.png", {"x": 0, "y": 0, "width": 1440, "height": 1000, "scale": 1})
ev("UI.applyTheme('light')")

# ---------- 网盘弹窗 ----------
ev("""(() => { const b=document.querySelector('[data-page="netdisks"]'); b.click(); })()""")
time.sleep(1.6)
ev("document.getElementById('addNetdiskBtn').click()"); time.sleep(0.8)
op = ev("""(() => {
  const m = document.getElementById('netdiskModal');
  return { open: !!(m && m.classList.contains('open')),
           role: m && m.getAttribute('role'),
           label: m && m.getAttribute('aria-label'),
           cnt: (document.getElementById('ndNameCount')||{}).textContent };
})()""")
log(op["open"] and op["role"] == "dialog", "点「添加网盘」打开弹窗（dialog 语义）", op)
shot("dash-netdisk.png", {"x": 380, "y": 180, "width": 680, "height": 560, "scale": 1})

# 空名提交
ev("document.getElementById('ndModalOk').click()"); time.sleep(0.6)
empty = ev("""(() => { const e=document.getElementById('ndNameErr');
  return { hidden: e.hidden, text: e.textContent,
           stillOpen: document.getElementById('netdiskModal').classList.contains('open') }; })()""")
log(not empty["hidden"] and "请填写" in empty["text"], "名称为空时内联报错", empty)

# 重名
ev("""(() => { const el=document.getElementById('ndName'); el.value='夸克网盘';
  el.dispatchEvent(new Event('input',{bubbles:true})); })()""")
time.sleep(0.3)
ev("document.getElementById('ndModalOk').click()"); time.sleep(0.7)
dup = ev("""(() => { const e=document.getElementById('ndNameErr');
  return { hidden: e.hidden, text: e.textContent }; })()""")
log(not dup["hidden"] and "已经存在" in dup["text"], "重名时内联报错", dup)

# 正常添加
ev("""(() => { const el=document.getElementById('ndName'); el.value='验证网盘';
  el.dispatchEvent(new Event('input',{bubbles:true})); })()""")
time.sleep(0.3)
ev("document.getElementById('ndModalOk').click()"); time.sleep(2.0)
done = ev("""(() => ({
  closed: !document.getElementById('netdiskModal').classList.contains('open'),
  toast: (document.getElementById('toast')||{}).textContent || '',
  inList: [...document.querySelectorAll('#ndList .nd-item')].some(x =>
    x.dataset.name === '验证网盘' ||
    ((x.querySelector('input[data-name-input]') || {}).value === '验证网盘'))
}))()""")
log(done["closed"], "添加成功后弹窗自动关闭", done)
log("验证网盘" in done["toast"], "toast 说明添加了哪个网盘", done["toast"])
log(done["inList"], "新网盘出现在列表里")

# 取消逻辑
ev("document.getElementById('addNetdiskBtn').click()"); time.sleep(0.7)
ev("""(() => { const m=document.getElementById('netdiskModal');
  m.querySelector('.form-foot [data-close]').click(); })()""")
time.sleep(0.5)
cancel = ev("""(() => ({
  closed: !document.getElementById('netdiskModal').classList.contains('open'),
  value: (document.getElementById('ndName')||{}).value
}))()""")
log(cancel["closed"], "「取消」能关掉弹窗", cancel)

# 移动端截图
send("Emulation.setDeviceMetricsOverride", {"width": 390, "height": 844, "deviceScaleFactor": 2, "mobile": True})
time.sleep(0.8)
ev("""(() => { const b=document.querySelector('[data-page="dashboard"]'); if(b) b.click(); })()""")
time.sleep(2.2)
shot("dash-mobile.png")
send("Emulation.clearDeviceMetricsOverride")

print()
print("===== 通过 %d 项，失败 %d 项 =====" % (len(report) - len(fails), len(fails)))
open(os.path.join(OUT, "dashboard-report.txt"), "w", encoding="utf-8").write("\n".join(report))
sys.exit(1 if fails else 0)
