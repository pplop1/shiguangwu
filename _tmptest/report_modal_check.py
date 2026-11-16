# -*- coding: utf-8 -*-
"""「反馈链接失效」弹窗验证（隔离服务 + headless Chrome）
1. 多网盘资源：弹窗选项数 = 网盘数，一一对应
2. 默认选中第一个；点第二个能切换高亮
3. 提交成功 → toast 提示 + 后台 reports.json 里 netdisk 正确
4. 单网盘资源：只有 1 个选项 + 对应提示文案
5. 后端拒绝伪造的网盘名（防前端乱传）
6. 弹窗层级高于详情弹窗（z-index）
"""
import base64, json, os, re, shutil, socket, subprocess, sys, time, atexit
import requests, websocket

PROJECT = r"D:\项目\share"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
TMP_DATA = os.path.join(PROJECT, "_tmptest", ".report-data")
NODE = shutil.which("node")
CFG = open(os.path.join(PROJECT, "server", "config.js"), encoding="utf-8").read()
OWNER_PWD = re.search(r"adminPassword:[^\n]*\|\|\s*'([^']+)'", CFG).group(1)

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
    shutil.rmtree(os.path.join(PROJECT, "_tmptest", ".report-chrome"), ignore_errors=True)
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

# 准备数据：直接写隔离副本的 resources.json（不依赖后台密码，避免因改密而失效）
THREE_ID, SINGLE_ID = "rptest-three", "rptest-single"
RES_FILE = os.path.join(TMP_DATA, "resources.json")
_now = "2026-10-29T12:00:00.000Z"


def mk_resource(rid, title, links):
    return {
        "id": rid, "title": title, "description": "用于验证「反馈链接失效」弹窗",
        "category": "software", "tags": [], "cover": "", "links": links,
        "version": "", "views": 0, "likes": 0, "featured": False,
        "createdAt": _now, "updatedAt": _now, "rev": 1
    }


_items = json.load(open(RES_FILE, encoding="utf-8"))
_items = [x for x in _items if str(x.get("id", "")) not in (THREE_ID, SINGLE_ID)]
_items.insert(0, mk_resource(THREE_ID, "【验证】三网盘资源", [
    {"netdisk": "夸克网盘", "link": "https://pan.quark.cn/s/aaa111", "code": "q1", "size": ""},
    {"netdisk": "百度网盘", "link": "https://pan.baidu.com/s/bbb222", "code": "b2", "size": ""},
    {"netdisk": "阿里云盘", "link": "https://www.alipan.com/s/ccc333", "code": "", "size": ""}
]))
_items.insert(0, mk_resource(SINGLE_ID, "【验证】单网盘资源", [
    {"netdisk": "夸克网盘", "link": "https://pan.quark.cn/s/only999", "code": "", "size": ""}
]))
json.dump(_items, open(RES_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

utok = (s.post(BASE + "/api/auth/register", json={
    "username": "reportuser", "email": "report@example.com", "password": "Test-pass-123"
}, timeout=5).json().get("data") or {}).get("token", "")

profile = os.path.join(PROJECT, "_tmptest", ".report-chrome")
proc = subprocess.Popen([CHROME, "--headless=new", "--hide-scrollbars", "--no-first-run",
                         "--user-data-dir=" + profile, "--remote-debugging-port=%d" % CDP_PORT,
                         "--window-size=1440,900", BASE],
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

# ---------- A. 三个网盘 ----------
send("Page.navigate", {"url": BASE + "/list?open=" + THREE_ID}); time.sleep(3.2)
ev("""(() => { const b=[...document.querySelectorAll('#noticeModal button')]
  .find(x=>x.textContent.trim()==='我知道了'); if(b) b.click(); })()""")
time.sleep(0.4)

opened = ev("""(() => { const d=document.getElementById('modal');
  return d && d.classList.contains('open'); })()""")
log(bool(opened), "详情弹窗已打开")

ev("""(() => { const b=document.querySelector('[data-report]'); if(b) b.click(); })()""")
time.sleep(0.8)

info = ev("""(() => {
  const m = document.getElementById('reportModal');
  if (!m || !m.classList.contains('open')) return null;
  const opts = [...m.querySelectorAll('.report-opt')];
  return {
    count: opts.length,
    names: opts.map(o => o.querySelector('.report-opt-name').textContent.trim()),
    tails: opts.map(o => ((o.querySelector('.report-opt-link') || {}).textContent || '').trim()),
    tops: opts.map(o => Math.round(o.getBoundingClientRect().top)),
    lefts: opts.map(o => Math.round(o.getBoundingClientRect().left)),
    sameRow: new Set(opts.map(o => Math.round(o.getBoundingClientRect().top))).size === 1,
    checkedIdx: opts.findIndex(o => o.querySelector('input').checked),
    onIdx: opts.findIndex(o => o.classList.contains('is-on')),
    tip: (m.querySelector('.report-tip') || {}).textContent,
    zReport: +getComputedStyle(m).zIndex,
    zDetail: +getComputedStyle(document.getElementById('modal')).zIndex
  };
})()""")
log(bool(info) and info["count"] == 3, "3 个网盘 → 生成 3 个选项", info and info["count"])
log(bool(info) and info["names"] == ["夸克", "百度", "阿里"],
    "选项与网盘一一对应，且名称已精简（去掉「网盘/云盘」后缀）", info and info["names"])
log(bool(info) and info["checkedIdx"] == 0 and info["onIdx"] == 0,
    "默认选中第一个且高亮同步", info and {"checked": info["checkedIdx"], "on": info["onIdx"]})
log(bool(info) and not any(info["tails"]), "选项里不再显示链接",
    info and info["tails"])
log(bool(info) and info["sameRow"], "选项横向排列（同一行内从左到右）",
    info and {"tops": info["tops"], "lefts": info["lefts"]})
log(bool(info) and info["zReport"] > info["zDetail"],
    "反馈弹窗层级高于详情弹窗（不会被盖住）",
    info and {"report": info["zReport"], "detail": info["zDetail"]})
log(bool(info) and "3 个网盘" in (info["tip"] or ""), "提示文案说明有几个网盘", info and info["tip"])

# 切到第 2 个
ev("""(() => { const o=[...document.querySelectorAll('#reportModal .report-opt')][1];
  o.querySelector('input').click(); })()""")
time.sleep(0.4)
sw = ev("""(() => { const opts=[...document.querySelectorAll('#reportModal .report-opt')];
  return { checkedIdx: opts.findIndex(o=>o.querySelector('input').checked),
           onIdx: opts.findIndex(o=>o.classList.contains('is-on')) }; })()""")
log(sw["checkedIdx"] == 1 and sw["onIdx"] == 1, "点第二个选项后选中态跟过去", sw)

# 提交
ev("document.getElementById('reportSubmit').click()")
time.sleep(2.0)
after = ev("""(() => ({
  closed: !document.getElementById('reportModal').classList.contains('open'),
  toast: (document.getElementById('toast') || {}).textContent || '',
  detailStill: document.getElementById('modal').classList.contains('open')
}))()""")
log(after["closed"], "提交成功后弹窗自动关闭")
log("百度网盘" in after["toast"], "提示里说明了已反馈哪个网盘", after["toast"])
log(after["detailStill"], "关闭反馈后仍停留在详情弹窗", after["detailStill"])

# 后台数据核对：直接读隔离副本里落盘的 reports.json
time.sleep(0.4)
_rep = json.load(open(os.path.join(TMP_DATA, "reports.json"), encoding="utf-8"))
mine = [r for r in _rep if r.get("resourceId") == THREE_ID]
got = mine[0] if mine else {}
log(bool(mine) and got.get("netdisk") == "百度网盘", "后台记录里 netdisk = 百度网盘", got.get("netdisk"))
log(bool(got.get("linkTail")) and "baidu" in got.get("linkTail", ""),
    "后台记录里带链接特征（可定位到具体那条）", got.get("linkTail"))

# ---------- B. 单个网盘 ----------
send("Page.navigate", {"url": BASE + "/list?open=" + SINGLE_ID}); time.sleep(3.0)
ev("""(() => { const b=document.querySelector('[data-report]'); if(b) b.click(); })()""")
time.sleep(0.7)
one = ev("""(() => {
  const m = document.getElementById('reportModal');
  if (!m || !m.classList.contains('open')) return null;
  return { count: m.querySelectorAll('.report-opt').length,
           tip: (m.querySelector('.report-tip') || {}).textContent,
           btn: (document.getElementById('reportSubmit') || {}).textContent };
})()""")
log(bool(one) and one["count"] == 1, "单网盘资源只有 1 个选项", one and one["count"])
log(bool(one) and "只有 1 个网盘" in (one["tip"] or ""), "单网盘提示文案正确", one and one["tip"])
log(bool(one) and "确认反馈" in (one["btn"] or ""), "单网盘时按钮变为「确认反馈」", one and one["btn"])

# Esc 关闭（不应连带关掉详情）
send("Input.dispatchKeyEvent", {"type": "keyDown", "key": "Escape", "code": "Escape", "windowsVirtualKeyCode": 27})
send("Input.dispatchKeyEvent", {"type": "keyUp", "key": "Escape", "code": "Escape", "windowsVirtualKeyCode": 27})
time.sleep(0.6)
esc = ev("""(() => ({
  reportOpen: document.getElementById('reportModal').classList.contains('open'),
  detailOpen: document.getElementById('modal').classList.contains('open')
}))()""")
log(not esc["reportOpen"] and esc["detailOpen"], "Esc 只关反馈弹窗，详情仍开着", esc)

# ---------- C. 后端拒绝伪造网盘名 ----------
fake = s.post(BASE + "/api/reports", headers={"X-User-Token": utok}, json={
    "resourceId": THREE_ID, "netdisk": "根本不存在的网盘"
}, timeout=5)
log(fake.status_code == 400, "伪造的网盘名被服务端拒绝（400）",
    "%s %s" % (fake.status_code, (fake.json() or {}).get("message")))

print()
print("===== 通过 %d 项，失败 %d 项 =====" % (len(report) - len(fails), len(fails)))
open(os.path.join(PROJECT, "_tmptest", "report-modal-report.txt"), "w", encoding="utf-8").write("\n".join(report))
sys.exit(1 if fails else 0)
