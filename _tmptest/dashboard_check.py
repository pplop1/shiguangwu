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
               cwd=PROJECT, env=dict(os.environ, OBFUSCATE="0", DATA_DIR=TMP_DATA), check=True,
               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

srv = subprocess.Popen([NODE, os.path.join(PROJECT, "server", "server.js")], cwd=PROJECT,
                       env=dict(os.environ, OBFUSCATE="0", PORT=str(APP_PORT), DATA_DIR=TMP_DATA),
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
# 「未登录」必须用一个全新的、不带任何 Cookie 的会话
_anon = requests.Session(); _anon.trust_env = False
unauth = _anon.get(BASE + "/api/metrics", timeout=5)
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
    dots: (typeof Admin !== 'undefined' && Admin._trend) ? Admin._trend.n : 0,
    svgH: svg ? Math.round(svg.getBoundingClientRect().height) : 0,
    rows: rows.length,
    firstRow: rows.length ? rows[0].textContent.replace(/\\s+/g, ' ').trim() : '',
    sub: (document.getElementById('dashChartSub')||{}).textContent,
    bar: !!document.querySelector('#dashRange button.active')
  };
})()""")
log(dash["page"], "默认落在数据看板")
sel = ev("""(() => { const s=document.getElementById('dashRangeSel');
  return s ? { value: s.value, opts: [...s.options].map(o => o.value), tag: s.tagName } : null; })()""")
log(bool(sel) and sel["tag"] == "SELECT" and len(sel["opts"]) >= 4,
    "天数选择是下拉菜单且选项 >= 4 个", sel)
log(dash["cards"] == 6, "6 张核心指标卡", dash["labels"])
log(dash["hasSpark"], "指标卡带近 7 天迷你走势")
log(dash["dots"] == 14 and dash["rows"] == 14, "折线天数 / 明细行数 = 14 天",
    {"points": dash["dots"], "rows": dash["rows"]})
log(0 < dash["svgH"] < 230, "图表高度紧凑（桌面 < 230px）", "%spx" % dash["svgH"])
log("合计" in (dash["sub"] or "") and "日均" in (dash["sub"] or ""), "趋势卡头部显示合计与日均", dash["sub"])
shot("dash-pc.png", {"x": 0, "y": 0, "width": 1440, "height": 1000, "scale": 1})

# 切 7 天
ev("""(() => { const s=document.getElementById('dashRangeSel');
  s.value='7'; s.dispatchEvent(new Event('change',{bubbles:true})); })()""")
time.sleep(1.8)
sev = ev("""(() => ({
  dots: (typeof Admin !== 'undefined' && Admin._trend) ? Admin._trend.n : 0,
  rows: document.querySelectorAll('#dashTable tbody tr').length,
  active: (document.getElementById('dashRangeSel')||{}).value
}))()""")
log(sev["dots"] == 7 and sev["rows"] == 7 and sev["active"] == "7",
    "切到 7 天后图表与明细同步变 7 天", sev)

# 切 30 天
ev("""(() => { const s=document.getElementById('dashRangeSel');
  s.value='30'; s.dispatchEvent(new Event('change',{bubbles:true})); })()""")
time.sleep(1.8)
thi = ev("(typeof Admin !== 'undefined' && Admin._trend) ? Admin._trend.n : 0")
log(thi == 30, "切到 30 天后 30 个数据点", thi)

# 60 天（新增的更长区间）
ev("""(() => { const s=document.getElementById('dashRangeSel');
  s.value='60'; s.dispatchEvent(new Event('change',{bubbles:true})); })()""")
time.sleep(1.8)
six = ev("(typeof Admin !== 'undefined' && Admin._trend) ? Admin._trend.n : 0")
log(six == 60, "下拉里可切到 60 天（后端上限同步放开）", six)



# ---------- 交互：hover 浮层 / 游标 / 键盘 ----------
geo = ev("""(() => { const s=document.querySelector('#dashChart svg');
  if (!s) return null; const r=s.getBoundingClientRect();
  return { x: r.left, y: r.top, w: r.width, h: r.height, vb: s.getAttribute('viewBox') }; })()""")
log(bool(geo) and geo["vb"].startswith("0 0 900"), "桌面用 900×140 的紧凑 viewBox", geo and geo["vb"])

send("Input.dispatchMouseEvent", {"type": "mouseMoved",
     "x": geo["x"] + geo["w"] * 0.5, "y": geo["y"] + geo["h"] * 0.6})
time.sleep(0.5)
tip = ev("""(() => { const t=document.getElementById('dashTip');
  const c=document.querySelector('.trend-cursor'); const d=document.querySelector('.trend-dot');
  return { show: !!(t && t.classList.contains('show')), text: (t ? t.textContent : '').trim(),
           cursor: c ? c.getAttribute('opacity') : null, dot: d ? d.getAttribute('opacity') : null }; })()""")
log(tip["show"] and "次访问" in tip["text"], "鼠标悬停显示当天数值浮层", tip["text"])
log(tip["cursor"] == "1" and tip["dot"] == "1", "同时出现游标线与高亮点", tip)

shot("dash-hover.png", {"x": 180, "y": 260, "width": 900, "height": 220, "scale": 1})

shot("dash-hover.png", {"x": 180, "y": 260, "width": 900, "height": 220, "scale": 1})

# 移到最左侧 → 浮层改为左对齐，不被裁掉
send("Input.dispatchMouseEvent", {"type": "mouseMoved",
     "x": geo["x"] + 3, "y": geo["y"] + geo["h"] * 0.6})
time.sleep(0.4)
left = ev("""(() => { const t=document.getElementById('dashTip');
  return { cls: t.className, left: Math.round(t.getBoundingClientRect().left),
           boxLeft: Math.round(document.getElementById('dashChart').getBoundingClientRect().left) }; })()""")
log("is-left" in left["cls"] and left["left"] >= left["boxLeft"] - 1,
    "贴近左边缘时浮层自动左对齐、不溢出", left)

# 移出图表 → 收起
send("Input.dispatchMouseEvent", {"type": "mouseMoved",
     "x": geo["x"] - 40, "y": geo["y"] - 40})
time.sleep(0.4)
hidden = ev("""(() => ({ show: document.getElementById('dashTip').classList.contains('show'),
  cursor: document.querySelector('.trend-cursor').getAttribute('opacity') }))()""")
log(not hidden["show"] and hidden["cursor"] == "0", "鼠标移出后浮层与游标收起", hidden)

# 键盘：聚焦后按 →
ev("document.getElementById('dashChart').focus()")
send("Input.dispatchKeyEvent", {"type": "keyDown", "key": "ArrowRight", "code": "ArrowRight", "windowsVirtualKeyCode": 39})
send("Input.dispatchKeyEvent", {"type": "keyUp", "key": "ArrowRight", "code": "ArrowRight", "windowsVirtualKeyCode": 39})
time.sleep(0.5)
kb = ev("""(() => { const t=document.getElementById('dashTip');
  return { show: t.classList.contains('show'), text: t.textContent.trim(),
           idx: (typeof Admin !== 'undefined' && Admin._trend) ? Admin._trend.active : -1 }; })()""")
log(kb["show"] and kb["idx"] >= 0, "键盘 → 可逐天查看（不用鼠标）", kb["text"])
ev("Admin.hideTrendTip()")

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
time.sleep(2.4)
mob = ev("""(() => { const s=document.querySelector('#dashChart svg');
  if (!s) return null; const r=s.getBoundingClientRect();
  const t=document.getElementById('dashTip');
  return { vb: s.getAttribute('viewBox'), h: Math.round(r.height),
           tipW: t ? Math.round(t.offsetWidth) : 0 }; })()""")
log(bool(mob) and mob["vb"].startswith("0 0 420"), "窄屏换成 420×190 的更方比例（字号不缩水）", mob)
shot("dash-mobile.png")
send("Emulation.clearDeviceMetricsOverride")

print()
print("===== 通过 %d 项，失败 %d 项 =====" % (len(report) - len(fails), len(fails)))
open(os.path.join(OUT, "dashboard-report.txt"), "w", encoding="utf-8").write("\n".join(report))
sys.exit(1 if fails else 0)
