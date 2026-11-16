# -*- coding: utf-8 -*-
"""
验证后台「网盘管理」分页能正确切换（不需要登录后台，直接调 switchPage 看 DOM 结果）。
背景：switchPage 有个白名单，页面名不在名单里会被兜底成 'resources'，
      上一版就是漏了 'netdisks'，导致点「网盘管理」显示的是资源列表。
"""
import os, sys, json, time, shutil, tempfile, socket, subprocess, threading, base64, atexit, re
import websocket, requests

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT = os.path.join(ROOT, "tools")
NODE = r"C:/Users/32161/.workbuddy/binaries/node/versions/22.22.2-3/node.exe"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
_cfg = open(os.path.join(ROOT, "server", "config.js"), encoding="utf-8").read()
ADMIN_PATH = subprocess.check_output([NODE, "-e", "process.stdout.write(require('./server/config').adminPath)"], cwd=PROJECT).decode().strip()

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close(); return port

PORT = free_port(); TMP = tempfile.mkdtemp(prefix="admdiag_")
shutil.copytree(os.path.join(ROOT, "data"), os.path.join(TMP, "data"))
srv = subprocess.Popen([NODE, "server/server.js"], cwd=ROOT,
    env=dict(os.environ, OBFUSCATE="0", DATA_DIR=os.path.join(TMP, "data"), PORT=str(PORT),
             UPLOAD_DIR=os.path.join(TMP, "uploads"), UPLOAD_URL_PREFIX="/uploads"),
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
atexit.register(lambda: (srv.kill(), shutil.rmtree(TMP, ignore_errors=True)))
BASE = "http://127.0.0.1:%d" % PORT
for _ in range(40):
    try: requests.get(BASE + "/api/site", timeout=1); break
    except Exception: time.sleep(0.25)

port = free_port(); ud = tempfile.mkdtemp(prefix="cdp_ad_")
proc = subprocess.Popen([CHROME, "--headless=new", "--disable-gpu", "--no-first-run",
    "--remote-allow-origins=*", "--window-size=1440,900", "--user-data-dir=" + ud,
    "--remote-debugging-port=" + str(port), "about:blank"],
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
atexit.register(lambda: proc.kill())
ws_url = None
for _ in range(50):
    try:
        for t in requests.get("http://127.0.0.1:%d/json/list" % port, timeout=1).json():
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
def wait(i, t=30):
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
def shot(name):
    i = send("Page.captureScreenshot", {"format": "png"})
    m = wait(i, 30); d = (m or {}).get("result", {}).get("data")
    if d: open(os.path.join(OUT, name), "wb").write(base64.b64decode(d)); print("已截图 →", name)

send("Runtime.enable"); send("Page.enable")
send("Page.navigate", {"url": BASE + ADMIN_PATH}); time.sleep(2.6)

results = []
def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))

# 未登录也能拿到 Admin 对象（脚本已加载），直接验证分页切换逻辑
probe = """(() => {
  if (typeof Admin === 'undefined') return { err: 'Admin 未加载' };
  const before = Admin.page;
  Admin.switchPage('netdisks');
  const shown = [...document.querySelectorAll('.admin-page')].filter(s => !s.hidden).map(s => s.id);
  return {
    before: before,
    page: Admin.page,
    shown: shown,
    ndHidden: document.getElementById('pageNetdisks').hidden,
    tabActive: (document.querySelector('.page-tab[data-page="netdisks"]') || {}).className || '',
    catSideHidden: document.getElementById('catSideBox').hidden
  };
})()"""
r = ev(probe)
check("① ★ 切换后当前页 = netdisks（不再被兜底成 resources）",
      r and r.get("page") == "netdisks", "Admin.page = %s" % ((r or {}).get("page")))
check("② ★ 只有「网盘管理」区块显示（资源列表等其它页都隐藏）",
      r and r.get("shown") == ["pageNetdisks"], "可见区块 = %s" % ((r or {}).get("shown")))
check("③ 「网盘管理」的分页标签进入选中态",
      r and "active" in str(r.get("tabActive")), str((r or {}).get("tabActive")))
check("④ 资源页专用的分类侧栏在该页已隐藏（工作区变宽）",
      r and r.get("catSideHidden") is True, "catSideBox.hidden = %s" % ((r or {}).get("catSideHidden")))

# 反向验证：切回资源列表，确认两者互斥
r2 = ev("""(() => {
  Admin.switchPage('resources');
  return { page: Admin.page,
           shown: [...document.querySelectorAll('.admin-page')].filter(s => !s.hidden).map(s => s.id),
           catSideHidden: document.getElementById('catSideBox').hidden };
})()""")
check("⑤ ★ 切回「资源列表」时网盘页随之隐藏（两页互斥，不是叠加显示）",
      r2 and r2.get("page") == "resources" and r2.get("shown") == ["pageResources"]
      and r2.get("catSideHidden") is False,
      "page=%s · 可见=%s · 分类侧栏恢复=%s" % ((r2 or {}).get("page"), (r2 or {}).get("shown"),
        not (r2 or {}).get("catSideHidden")))

# 再看看网盘页里的元素是否齐备（表单 + 列表容器）
r3 = ev("""(() => {
  Admin.switchPage('netdisks');
  return {
    form: !!document.getElementById('ndForm'),
    list: !!document.getElementById('ndList'),
    nameInput: !!document.getElementById('ndName'),
    colorInput: !!document.getElementById('ndColor'),
    title: (document.querySelector('#pageNetdisks .admin-title') || {}).textContent || ''
  };
})()""")
check("⑥ ★ 网盘页自身元素齐备（标题 + 添加表单 + 列表容器）",
      r3 and r3.get("form") and r3.get("list") and r3.get("nameInput") and r3.get("colorInput")
      and r3.get("title") == "网盘管理",
      "标题「%s」· 表单=%s · 列表=%s" % ((r3 or {}).get("title"), (r3 or {}).get("form"), (r3 or {}).get("list")))

# 删除要先弹自定义确认窗（不是浏览器原生 confirm），点取消不执行删除
r4 = ev("""(async () => {
  Admin.switchPage('netdisks');
  Admin.netdisks = [{ name: '临时A', color: '#123456', count: 0, order: 10 }];
  Admin.renderNdList();
  const btn = document.querySelector('#ndList [data-del]');
  if (!btn) return { err: '没渲染出删除按钮' };
  btn.click();
  await new Promise(r => setTimeout(r, 250));
  const modal = document.getElementById('confirmModal');
  const out = {
    opened: modal.classList.contains('open'),
    hasCustomUi: !!document.getElementById('confirmOk') && !!document.getElementById('confirmTitle'),
    title: (document.getElementById('confirmTitle') || {}).textContent || '',
    text: (document.getElementById('confirmText') || {}).textContent || ''
  };
  // 点取消关掉，别真的删
  const cancel = [...modal.querySelectorAll('[data-ask-cancel], .modal-mask')][0];
  if (cancel) cancel.click();
  await new Promise(r => setTimeout(r, 200));
  out.closedAfterCancel = !modal.classList.contains('open');
  return out;
})()""")
check("⑦ ★ 点「删除」先弹项目自己的确认窗（不是浏览器原生 confirm）",
      r4 and r4.get("opened") and r4.get("hasCustomUi"),
      "弹窗打开=%s · 自定义 UI=%s · 标题「%s」" % ((r4 or {}).get("opened"), (r4 or {}).get("hasCustomUi"), (r4 or {}).get("title")))
check("⑧ ★ 确认窗里写清了影响（提示还有多少条链接会被拒绝）",
      r4 and ("条链接" in str(r4.get("text")) or "不再出现" in str(r4.get("text"))),
      str((r4 or {}).get("text"))[:60])
check("⑨ ★ 点「取消」不会删除（弹窗正常关闭）",
      r4 and r4.get("closedAfterCancel"), "取消后已关闭=%s" % ((r4 or {}).get("closedAfterCancel")))

shot("diag-admin-netdisks.png")

print("=" * 74)
fails = 0
for name, ok, detail in results:
    print(("PASS | " if ok else "FAIL | ") + name + ("  | " + str(detail) if detail else ""))
    if not ok: fails += 1
print("=" * 74)
print("通过 %d 项，失败 %d 项" % (len(results) - fails, fails))
sys.exit(1 if fails else 0)
