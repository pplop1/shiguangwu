# -*- coding: utf-8 -*-
"""前端改版预览截图：三个页面（首页 / 全部资源 / 资源分类）+ 手机端 / 深色模式

跑法：python tools/shot-preview.py

⚠️ 和 ui-check.py 一样，脚本只读取页面，但为了让服务跑得干净，
   它用的是「副本数据 + 随机端口」，绝不碰正式数据。
   截图输出到 tools/preview-*.png
"""
import subprocess, tempfile, time, json, os, base64, shutil, socket, atexit, sys
import requests, websocket

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
OUT = r"D:\项目\share\tools"
PROJECT = r"D:\项目\share"
REAL_DATA = os.path.join(PROJECT, "data")
TMP_DATA = os.path.join(OUT, ".preview-data")

NODE = shutil.which("node") or r"C:\Users\32161\.workbuddy\binaries\node\versions\22.22.2-3\node.exe"


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


APP_PORT = free_port()
CDP_PORT = free_port()
BASE = "http://127.0.0.1:%d" % APP_PORT

srv = None
proc = None


def cleanup():
    global srv, proc
    for p in (srv, proc):
        if p is not None:
            try:
                p.kill()
            except Exception:
                pass
    shutil.rmtree(TMP_DATA, ignore_errors=True)


atexit.register(cleanup)

# ---------- 1) 用正式数据的副本起一个隔离服务 ----------
shutil.rmtree(TMP_DATA, ignore_errors=True)
shutil.copytree(REAL_DATA, TMP_DATA)


def real_total():
    try:
        return len(json.load(open(os.path.join(REAL_DATA, "resources.json"), encoding="utf-8")))
    except Exception:
        return -1


before = real_total()
env = dict(os.environ, PORT=str(APP_PORT), DATA_DIR=TMP_DATA)
srv = subprocess.Popen([NODE, os.path.join(PROJECT, "server", "server.js")],
                       cwd=PROJECT, env=env,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

ready = False
seen = -1
for _ in range(40):
    try:
        r = requests.get(BASE + "/api/site", timeout=1)
        if r.status_code == 200:
            seen = r.json()["data"]["stats"]["total"]
            ready = True
            break
    except Exception:
        time.sleep(0.25)

if not ready:
    print("隔离服务没起来，退出")
    sys.exit(1)
print("隔离服务已启动：%s（资源 %d 条）" % (BASE, seen))

# ---------- 2) 启动无头 Chrome ----------
profile = tempfile.mkdtemp(prefix="cdp-shot-")
proc = subprocess.Popen([
    CHROME, "--headless=new", "--disable-gpu", "--no-first-run",
    "--no-default-browser-check", "--remote-allow-origins=*",
    "--disable-background-timer-throttling", "--disable-renderer-backgrounding",
    "--disable-backgrounding-occluded-windows",
    "--user-data-dir=" + profile, "--remote-debugging-port=%d" % CDP_PORT,
    "--window-size=1440,1000", "--hide-scrollbars", BASE],
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

ws_url = None
for _ in range(80):
    try:
        for t in requests.get("http://127.0.0.1:%d/json/list" % CDP_PORT, timeout=1).json():
            if t.get("type") == "page" and t.get("url", "").startswith(BASE):
                ws_url = t["webSocketDebuggerUrl"]
                break
        if ws_url:
            break
    except Exception:
        pass
    time.sleep(0.25)

if not ws_url:
    print("连不上 Chrome 调试端口，退出")
    sys.exit(1)

ws = websocket.create_connection(ws_url, suppress_origin=True, timeout=30)
_id = [0]


def send(method, params=None):
    _id[0] += 1
    mid = _id[0]
    ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
    while True:
        msg = json.loads(ws.recv())
        if msg.get("id") == mid:
            return msg


def ev(expr):
    r = send("Runtime.evaluate", {"expression": expr, "awaitPromise": True,
                                  "returnByValue": True, "userGesture": True})
    return r.get("result", {}).get("result", {}).get("value", None)


def assert_origin(where):
    o = ev("location.origin")
    if o != BASE:
        print("⚠️ 浏览器不在隔离服务上（%s，实际 %s），中止" % (where, o))
        cleanup()
        sys.exit(1)


def pump(n=10):
    for _ in range(n):
        send("Page.captureScreenshot", {"format": "png"})
        time.sleep(0.07)


def shot(name, full=False):
    pump(10)
    params = {"format": "png"}
    if full:
        params["captureBeyondViewport"] = True
    d = send("Page.captureScreenshot", params).get("result", {}).get("data")
    if d:
        path = os.path.join(OUT, name)
        open(path, "wb").write(base64.b64decode(d))
        print("  已截图 →", path)


def goto(path="/", wait=2.6):
    send("Page.navigate", {"url": BASE + path})
    time.sleep(wait)
    assert_origin(path)


# ---------- 3) 检查关键元素有没有渲染出来 ----------
# 三个页面各查一遍：首页 / 全部资源 / 资源分类
PAGES = [
    ("/", "首页（介绍页）", {
        "顶栏搜索框（.search-box）": "!!document.querySelector('.search-box')",
        "搜索按钮（.search-submit）": "!!document.querySelector('.search-submit')",
        "搜索按钮文字": "document.querySelector('.search-submit-text') ? document.querySelector('.search-submit-text').textContent : ''",
        "旧的快捷键气泡已移除": "!document.querySelector('.search-kbd')",
        "首页标题": "document.querySelector('.intro-title').textContent",
        "特色亮点数": "document.querySelectorAll('.feature-grid .feature').length",
        "使用说明步数": "document.querySelectorAll('.steps li').length",
        "资源卡片数（应为 0）": "document.querySelectorAll('.card').length",
        "入口按钮": "[...document.querySelectorAll('.intro-actions a')].map(a=>a.getAttribute('href')).join(' ')",
        "左侧导航项数": "document.querySelectorAll('.side-nav .nav-link').length",
        "页脚导航链接数（应为 0）": "document.querySelectorAll('.site-footer .footer-nav a').length",
        "左侧导航高亮": "(document.querySelector('.nav-link.active .nav-label') || {}).textContent || ''",
        "搜索框尺寸": "(() => {const r=document.querySelector('.search-box').getBoundingClientRect(); return Math.round(r.width)+'x'+Math.round(r.height);})()",
    }),
    ("/list", "全部资源", {
        "页面标题": "document.querySelector('.page-title').textContent",
        "分类胶囊数": "document.querySelectorAll('.chip').length",
        "工具条存在": "!!document.querySelector('.toolbar')",
        "网盘下拉选项数": "document.querySelectorAll('#netdiskSelect option').length",
        "排序下拉选项数": "document.querySelectorAll('#sortSelect option').length",
        "视图切换按钮数": "document.querySelectorAll('.view-btn').length",
        "结果统计文案": "document.getElementById('resultCount').textContent",
        "卡片数": "document.querySelectorAll('#resourceGrid .card').length",
        "分页存在": "!!document.getElementById('pagination')",
        "左侧导航高亮": "(document.querySelector('.nav-link.active .nav-label') || {}).textContent || ''",
        "地址栏（应无 .html）": "location.pathname",
    }),
    ("/categories", "资源分类", {
        "页面标题": "document.querySelector('.page-title').textContent",
        "分类卡片数": "document.querySelectorAll('.cat-tile').length",
        "每张都有色点": "document.querySelectorAll('.cat-tile .cat-tile-mark').length",
        "每张都有查看全部": "document.querySelectorAll('.cat-tile .cat-tile-go').length",
        "封面预览格数": "document.querySelectorAll('.cat-tile .cat-shot').length",
        "空分类提示数": "document.querySelectorAll('.cat-shot-empty').length",
        "左侧导航高亮": "(document.querySelector('.nav-link.active .nav-label') || {}).textContent || ''",
        "地址栏（应无 .html）": "location.pathname",
    }),
]

for path, name, checks in PAGES:
    print("\n--- 页面自检：%s（%s）---" % (name, path))
    goto(path)
    if path == "/list":
        time.sleep(1.0)
    for label, expr in checks.items():
        print("  %-26s %s" % (label, ev(expr)))

# 站内导航跳转（点顶栏「全部资源」→ 应该真的换页）
print("\n--- 站内导航 ---")
goto("/")
ev("document.querySelector('.nav-link[href=\"/list\"]').click()")
time.sleep(2.0)
print("  点「全部资源」后落在：", ev("location.pathname + location.search"))
print("  页面标题变成：", ev("document.querySelector('.page-title').textContent"))
assert_origin("导航跳转后")

# ---------- 4) 逐页截图 ----------
print("\n--- 截图 ---")
goto("/")
shot("preview-1-home.png")

goto("/list")
time.sleep(1.0)
shot("preview-2-list.png")

goto("/categories")
time.sleep(1.6)
shot("preview-3-categories.png")

# 深色模式（拿列表页看效果，元素最多）
goto("/list")
time.sleep(1.0)

# ⚠️ 主题切换不能靠"盲点一次按钮"，因为按钮是「切到反面」：
#    页面如果本来就是深色（系统偏好或上次残留的 localStorage），再点一次反而变回浅色。
#    所以要按当前状态判断——已经是深色就直接截，不是才点一下。
def ensure_theme(target):
    """把页面切到指定主题：先读当前状态，不一样才点按钮；点完再复核一次"""
    if ev("document.documentElement.getAttribute('data-theme')") != target:
        ev("document.getElementById('themeBtn').click()")
        time.sleep(0.6)
    # 复核：万一按钮没生效（比如按钮被换掉了），直接兜底写属性 + localStorage
    if ev("document.documentElement.getAttribute('data-theme')") != target:
        ev("document.documentElement.setAttribute('data-theme', %s); localStorage.setItem('theme', %s);"
           % (json.dumps(target), json.dumps(target)))
        time.sleep(0.4)
    return ev("document.documentElement.getAttribute('data-theme')")


# pump 几帧让深色样式真正应用上，再截图（否则可能截到切换前的画面）
ensure_theme("dark")
pump(14)
print("  深色模式：", ev("document.documentElement.getAttribute('data-theme')"),
      "| 页面底色", ev("getComputedStyle(document.body).backgroundColor"),
      "| 卡片底色", ev("getComputedStyle(document.querySelector('.card')).backgroundColor"))
shot("preview-4-dark.png")

# 切回浅色（后面几张截图都按浅色出）
ensure_theme("light")
pump(10)
print("  已切回浅色：", ev("document.documentElement.getAttribute('data-theme')"))

# 手机尺寸（首页）
goto("/")
send("Emulation.setDeviceMetricsOverride",
     {"width": 390, "height": 844, "deviceScaleFactor": 2, "mobile": True})
time.sleep(0.8)
shot("preview-5-mobile.png")

# 手机端搜索框尺寸
print("  手机端搜索框：", ev("(() => {const el=document.querySelector('.search-box'); if(!el) return '无'; const r=el.getBoundingClientRect(); return Math.round(r.width)+'x'+Math.round(r.height);})()"))
print("  手机端搜索按钮显示图标：", ev("getComputedStyle(document.querySelector('.search-submit svg')).display"))
print("  手机端搜索按钮文字隐藏：", ev("getComputedStyle(document.querySelector('.search-submit-text')).display"))
print("  手机端横向溢出：", ev("document.documentElement.scrollWidth > window.innerWidth + 1"))

# 手机端分类页
goto("/categories")
time.sleep(1.6)
shot("preview-6-mobile-categories.png")
send("Emulation.clearDeviceMetricsOverride")
time.sleep(0.5)

# 搜索框：点击 / 聚焦 / 输入都不再弹出联想面板（用户要求隐藏）
goto("/")
ev("""(() => {const el=document.getElementById('searchInput'); el.value=%s; el.dispatchEvent(new Event('input',{bubbles:true})); el.focus();})()"""
   % json.dumps(ev("""(async () => {
       const j = await (await fetch('/api/resources?pageSize=1')).json();
       const t = ((j.data.list[0] || {}).title || 'x');
       return t.length >= 2 ? t.slice(0, 2) : t;
     })()""")))
time.sleep(1.4)
print("  联想面板已隐藏（应为 True）：", ev("document.getElementById('suggestBox').hidden"))
shot("preview-7-suggest.png")

# ---------- 5) 数据完整性 ----------
after = real_total()
print("\n正式数据：%d 条 → %d 条 %s" % (before, after, "（未被改动 ✓）" if before == after else "（⚠️ 有变化）"))

ws.close()
cleanup()
print("\n完成。")
