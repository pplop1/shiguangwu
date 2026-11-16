# -*- coding: utf-8 -*-
"""详情弹窗「固定骨架」验证：不同内容的资源，弹窗尺寸/结构必须完全一致

跑法：python _tmptest/modal_uniform_check.py
- 自己起一个隔离服务（随机端口 + data 副本），绝不碰正式数据
- 用真 Chrome 打开 3 条内容差异很大的资源（简介最短 / 最长 / 网盘最多）
- 对比弹窗外框、顶栏高度、标题位置、底栏位置，并各截一张图
"""
import json, os, re, shutil, socket, subprocess, sys, time, atexit
import requests, websocket

PROJECT = r"D:\项目\share"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
TMP_DATA = os.path.join(PROJECT, "_tmptest", ".modal-data")
SHOTS = os.path.join(PROJECT, "tools")
NODE = shutil.which("node")

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

APP_PORT, CDP_PORT = free_port(), free_port()
BASE = "http://127.0.0.1:%d" % APP_PORT

report, fails = [], 0
def log(ok, name, extra=""):
    global fails
    if not ok: fails += 1
    line = "%s | %s%s" % ("PASS" if ok else "FAIL", name, (" | " + str(extra)) if extra else "")
    report.append(line); print(line)

srv = proc = None
def cleanup():
    for p in (srv, proc):
        try:
            if p: p.kill()
        except Exception: pass
    for name in os.listdir(TMP_DATA) if os.path.isdir(TMP_DATA) else []:
        try: os.unlink(os.path.join(TMP_DATA, name))
        except Exception: pass
    try: os.rmdir(TMP_DATA)
    except Exception: pass
    # Chrome 的临时用户目录也要清掉（几百个文件，别留在仓库里）
    shutil.rmtree(os.path.join(PROJECT, "_tmptest", ".modal-chrome"), ignore_errors=True)
atexit.register(cleanup)

# 1) 隔离数据副本（逐文件复制）
cleanup()
os.makedirs(TMP_DATA, exist_ok=True)
for name in os.listdir(os.path.join(PROJECT, "data")):
    src = os.path.join(PROJECT, "data", name)
    if os.path.isfile(src):
        shutil.copy2(src, os.path.join(TMP_DATA, name))

# 1b) 往副本里塞一条「简介极长」的资源，用来验证内部滚动（只改副本，正式数据不动）
import datetime
rp = os.path.join(TMP_DATA, "resources.json")
if os.path.isfile(rp):
    with open(rp, encoding="utf-8") as fh:
        rows = json.load(fh)
    base = rows[0] if rows else {}
    now = datetime.datetime.now().isoformat(timespec="milliseconds")
    rows.append({
        "id": "rmodallong001",
        "title": "超长简介测试资源：用来确认内容超出时只在弹窗内部滚动，不会把弹窗撑高",
        "category": base.get("category", "software"),
        "links": [{"netdisk": (base.get("links") or [{}])[0].get("netdisk", "百度网盘"),
                   "link": "https://pan.baidu.com/s/1test", "code": "ab12", "size": "2.4 GB"}],
        "description": "这是一段用于测试的超长简介。" * 120,
        "tags": ["长文本", "测试", "滚动"],
        "featured": False, "views": 0, "likes": 0,
        "createdAt": now, "updatedAt": now
    })
    with open(rp, "w", encoding="utf-8") as fh:
        json.dump(rows, fh, ensure_ascii=False, indent=2)

srv = subprocess.Popen([NODE, os.path.join(PROJECT, "server", "server.js")], cwd=PROJECT,
                       env=dict(os.environ, OBFUSCATE="0", PORT=str(APP_PORT), DATA_DIR=TMP_DATA),
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
s = requests.Session(); s.trust_env = False
for _ in range(60):
    try:
        if s.get(BASE + "/health", timeout=1).ok: break
    except Exception: pass
    time.sleep(0.2)
log(s.get(BASE + "/health", timeout=3).ok, "隔离测试服务已启动", BASE)

# 2) 注册一个测试用户并拿表单里的三条资源
reg = s.post(BASE + "/api/auth/register", json={
    "username": "modaltest", "email": "modaltest@example.com", "password": "Test-pass-123"
}, timeout=5).json()
tok = (reg.get("data") or {}).get("token", "")
lst = s.get(BASE + "/api/resources?pageSize=100", headers={"X-User-Token": tok}, timeout=5).json()
items = lst["data"]["list"]
items.sort(key=lambda x: (len(x.get("description") or "")))
picks = [("简介最短", items[0]),
         ("简介最长", items[-1]),
         ("网盘最多", max(items, key=lambda x: len(x.get("links") or [])))]
log(len(picks) == 3, "取到 3 条对照资源",
    " · ".join("%s:%d字/%d网盘" % (n, len(i.get("description") or ""), len(i.get("links") or []))
               for n, i in picks))

# 3) 起 Chrome + CDP
profile = os.path.join(PROJECT, "_tmptest", ".modal-chrome")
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
def send(method, params=None):
    _id[0] += 1
    mid = _id[0]
    ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
    while True:
        m = json.loads(ws.recv())
        if m.get("id") == mid: return m
def ev(expr, wait=True):
    r = send("Runtime.evaluate", {"expression": expr, "awaitPromise": wait,
                                  "returnByValue": True, "userGesture": True})
    return r.get("result", {}).get("result", {}).get("value")

def dismiss_notice():
    """关掉「站点公告」弹窗，免得截图时挡住详情弹窗"""
    ev("""(() => {
      const b = [...document.querySelectorAll('#noticeModal button')]
        .find(x => x.textContent.trim() === '我知道了');
      if (b) { b.click(); return true; }
      return false;
    })()""")
    time.sleep(0.3)


send("Page.enable")
send("Runtime.enable")
time.sleep(1.5)
ev("localStorage.setItem('userToken', %s)" % json.dumps(tok))
send("Page.navigate", {"url": BASE + "/list"}); time.sleep(2.6)
log(ev("location.origin") == BASE, "浏览器停在隔离测试服务上")
dismiss_notice()

MEASURE = """(() => {
  const p = document.querySelector('#modalPanel');
  const rdm = document.querySelector('.rdm');
  if (!p || !rdm) return null;
  const r = p.getBoundingClientRect();
  const top = document.querySelector('.rdm-top').getBoundingClientRect();
  const ttl = document.querySelector('.rdm-title').getBoundingClientRect();
  const body = document.querySelector('.rdm-body');
  const br = body.getBoundingClientRect();
  const foot = document.querySelector('.rdm-foot').getBoundingClientRect();
  const cs = getComputedStyle(p);
  return {
    w: Math.round(r.width), h: Math.round(r.height),
    topH: Math.round(top.height), topY: Math.round(r.top),
    titleY: Math.round(ttl.top), titleH: Math.round(ttl.height),
    bodyTop: Math.round(br.top), bodyH: Math.round(br.height),
    bodyScroll: body.scrollHeight, bodyClient: body.clientHeight,
    footY: Math.round(foot.top), footH: Math.round(foot.height),
    panelScroll: p.scrollHeight, panelClient: p.clientHeight,
    overflow: cs.overflow
  };
})()"""

def open_and_measure(idx, item, tag="desktop"):
    ev("ListApp.closeModal()")
    time.sleep(0.25)
    ev("ListApp.openDetail(%s)" % json.dumps(item["id"]))
    time.sleep(1.0)
    m = ev(MEASURE)
    shot = send("Page.captureScreenshot", {"format": "png"})
    data = shot.get("result", {}).get("data")
    if data:
        import base64
        path = os.path.join(SHOTS, "modal-fixed-%s-%d.png" % (tag, idx + 1))
        open(path, "wb").write(base64.b64decode(data))
    return m

# 4) 桌面端 1440x1000：三条资源逐个量
desktop = []
for i, (label, item) in enumerate(picks):
    m = open_and_measure(i, item)
    desktop.append(m)
    log(bool(m), "%s 弹窗能打开并量到尺寸" % label,
        "" if not m else "%dx%d · 顶栏%d · 标题y=%d · 底栏y=%d · 内容%d/%d" % (
            m["w"], m["h"], m["topH"], m["titleY"], m["footY"], m["bodyClient"], m["bodyScroll"]))

if all(desktop):
    hs = {m["h"] for m in desktop}; ws_ = {m["w"] for m in desktop}
    tops = {m["topH"] for m in desktop}; tys = {m["titleY"] for m in desktop}
    fys = {m["footY"] for m in desktop}
    log(len(hs) == 1 and len(ws_) == 1, "三条资源的弹窗外框尺寸完全一致",
        "宽=%s 高=%s" % (sorted(ws_), sorted(hs)))
    log(len(tops) == 1, "顶栏（封面+标题区）高度一致", sorted(tops))
    log(len(tys) == 1, "标题在同一 y 位置", sorted(tys))
    log(len(fys) == 1, "底部互动栏在同一 y 位置", sorted(fys))
    long_body = max(desktop, key=lambda m: m["bodyScroll"])
    log(long_body["bodyScroll"] > long_body["bodyClient"], "内容超长时在弹窗内部滚动（不是撑高弹窗）",
        "scroll=%d client=%d" % (long_body["bodyScroll"], long_body["bodyClient"]))
    log(all(m["panelScroll"] <= m["panelClient"] + 1 for m in desktop), "弹窗外框自身不滚动",
        [m["panelScroll"] - m["panelClient"] for m in desktop])
    log(all(m["titleH"] <= 2 * 1.45 * 1.35 * 16.5 + 2 for m in desktop), "长标题最多两行（超出省略）",
        [m["titleH"] for m in desktop])

# 5) 手机端 390x844
send("Emulation.setDeviceMetricsOverride", {"width": 390, "height": 844, "deviceScaleFactor": 2, "mobile": True})
time.sleep(0.6)
send("Page.navigate", {"url": BASE + "/list"}); time.sleep(2.4)
ev("localStorage.setItem('userToken', %s)" % json.dumps(tok))
send("Page.navigate", {"url": BASE + "/list"}); time.sleep(2.2)
dismiss_notice()
mobile = []
for i, (label, item) in enumerate(picks):
    m = open_and_measure(i, item, "mobile")
    mobile.append(m)
    if i == 0:
        shot = send("Page.captureScreenshot", {"format": "png"})
        d = shot.get("result", {}).get("data")
        if d:
            import base64
            open(os.path.join(SHOTS, "modal-fixed-mobile.png"), "wb").write(base64.b64decode(d))
if all(mobile):
    log(len({m["h"] for m in mobile}) == 1 and len({m["w"] for m in mobile}) == 1,
        "手机上三条资源的弹窗尺寸也一致", "%sx%s" % (mobile[0]["w"], mobile[0]["h"]))
    log(len({m["topH"] for m in mobile}) == 1, "手机上顶栏高度一致", [m["topH"] for m in mobile])
    log(all(m["h"] <= 844 for m in mobile), "弹窗不超过手机视口高度", [m["h"] for m in mobile])
else:
    log(False, "手机端测量失败")

print("\n===== 通过 %d 项，失败 %d 项 =====" % (len(report) - fails, fails))
open(os.path.join(PROJECT, "_tmptest", "modal-check-report.txt"), "w", encoding="utf-8").write("\n".join(report))
sys.exit(1 if fails else 0)
