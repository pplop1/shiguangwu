# -*- coding: utf-8 -*-
"""界面验证：两个前台页面（首页 / 全部资源）+ 顶栏搜索框（资源分类页已于 2026-09-30 下线）
                 + 后台分类管理 / 图片上传 / 多网盘 / 批量删除 / 确认窗口

跑法：直接执行 python tools/ui-check.py（不需要先启动网站）

⚠️ 脚本会自己起一个「隔离的测试服务」（随机端口 + data 目录的临时副本），
   所有增删改都发生在副本上，正式数据一点都不会被动到；跑完会校验并清理。
"""
import subprocess, tempfile, time, json, os, base64, shutil, socket, atexit, re
import requests, websocket

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
OUT = r"D:\项目\share\tools"
PROJECT = r"D:\项目\share"
REAL_DATA = os.path.join(PROJECT, "data")
TMP_DATA = os.path.join(OUT, ".ui-data")
TMP_UPLOAD = os.path.join(PROJECT, "public", "uploads", "_uicheck")
UPLOAD_DIR = os.path.join(PROJECT, "public", "uploads")
TEST_IMG = os.path.join(OUT, "_test-cover.png")

# 找一个可用的 node
NODE = shutil.which("node") or r"C:\Users\32161\.workbuddy\binaries\node\versions\22.22.2-3\node.exe"


def free_port():
    """每次跑都随机要一个空闲端口：避免和上次崩掉时残留的服务撞车"""
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


APP_PORT = free_port()
CDP_PORT = free_port()          # 调试端口也随机，避免连到上次崩溃残留的浏览器
BASE = "http://127.0.0.1:%d" % APP_PORT

# 后台地址不写死：从 server/config.js 里读 adminPath
# （这样以后在 config.js 里换后台网址，测试脚本不用跟着改）
_CFG = open(os.path.join(PROJECT, "server", "config.js"), encoding="utf-8").read()
ADMIN_PATH = subprocess.check_output([NODE, "-e", "process.stdout.write(require('./server/config').adminPath)"], cwd=PROJECT).decode().strip()

report = []
uploaded_files = []
srv = None


def log(ok, name, extra=""):
    report.append("%s | %s%s" % ("PASS" if ok else "FAIL", name, (" | " + str(extra)) if extra else ""))
    try:
        open(os.path.join(OUT, "ui-report.txt"), "w", encoding="utf-8").write("\n".join(report))
    except Exception:
        pass


def stop_server():
    """无论正常结束还是中途报错，都要关掉测试服务、清掉临时数据"""
    global srv
    if srv is not None:
        try:
            srv.kill()
        except Exception:
            pass
        srv = None
    shutil.rmtree(TMP_DATA, ignore_errors=True)
    shutil.rmtree(TMP_UPLOAD, ignore_errors=True)


atexit.register(stop_server)


def real_counts():
    """读正式数据的条数，用来验证自测没动过它"""
    def count(name):
        try:
            with open(os.path.join(REAL_DATA, name), encoding="utf-8") as fh:
                data = json.load(fh)
            return len(data) if isinstance(data, list) else 0
        except Exception:
            return -1
    return count("resources.json"), count("categories.json")


# 准备一张真实的小图片（1x1 PNG），用来测上传
PNG_BYTES = base64.b64decode(
    'iVBORw0KGgoAAAANSUhEUgAAACAAAAAgCAYAAABzenr0AAAAP0lEQVR42u3PQREAAAQAMJKL/nQ2'
    '4QcLqJl2AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAADwYwGvAAGx2o3wAAAAAElFTkSuQmCC')
open(TEST_IMG, "wb").write(PNG_BYTES)

# ---------- 起一个隔离的测试服务（随机端口 + 数据副本，绝不碰正式数据） ----------
stop_server()          # 先清掉可能残留的临时目录
os.makedirs(TMP_DATA, exist_ok=True)
for name in ("resources.json", "categories.json"):
    src = os.path.join(REAL_DATA, name)
    if os.path.isfile(src):
        shutil.copy2(src, os.path.join(TMP_DATA, name))
os.makedirs(TMP_UPLOAD, exist_ok=True)
before_counts = real_counts()

srv = subprocess.Popen(
    [NODE, os.path.join(PROJECT, "server", "server.js")],
    # UPLOAD_DIR 指到临时目录（测试上传的图片不会污染 public/uploads），
    # UPLOAD_URL_PREFIX 告诉服务端「这个临时目录对应的网址」是什么 ——
    # 两者必须写成一致的前缀，否则上传后返回的网址取不到图片（会出现破图）
    env=dict(os.environ, OBFUSCATE="0", PORT=str(APP_PORT), DATA_DIR=TMP_DATA, UPLOAD_DIR=TMP_UPLOAD,
             UPLOAD_URL_PREFIX="/uploads/_uicheck"),
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

ready = False
total_seen = -1
for _ in range(40):
    if srv.poll() is not None:
        break                       # 服务自己退出了（比如端口被占）
    try:
        res = requests.get(BASE + "/api/site", timeout=1)
        if res.status_code == 200:
            total_seen = res.json()["data"]["stats"]["total"]
            ready = True
            break
    except Exception:
        time.sleep(0.25)

log(ready and srv.poll() is None, "启动隔离的测试服务（随机端口 %d + 数据副本）" % APP_PORT)
log(ready and total_seen == before_counts[0],
    "测试服务读到的就是正式数据的副本", "资源 %s 条 / 正式 %s 条" % (total_seen, before_counts[0]))
if not ready or total_seen != before_counts[0]:
    log(False, "隔离服务没起来或数据不对，后面的测试没有意义，直接结束")
    stop_server()
    proc = None
    open(os.path.join(OUT, "ui-report.txt"), "w", encoding="utf-8").write("\n".join(report))
    raise SystemExit(1)

profile = tempfile.mkdtemp(prefix="cdp-")
proc = subprocess.Popen([
    CHROME, "--headless=new", "--disable-gpu", "--no-first-run",
    "--no-default-browser-check", "--remote-allow-origins=*",
    "--disable-background-timer-throttling", "--disable-renderer-backgrounding",
    "--disable-backgrounding-occluded-windows",
    "--user-data-dir=" + profile, "--remote-debugging-port=%d" % CDP_PORT,
    "--window-size=1440,1000", BASE],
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
    log(False, "连接 Chrome 调试端口")
    proc.kill()
    raise SystemExit(1)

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


def ev(expr, wait=True):
    r = send("Runtime.evaluate", {"expression": expr, "awaitPromise": wait,
                                  "returnByValue": True, "userGesture": True})
    return r.get("result", {}).get("result", {}).get("value", None)


def assert_origin(where=""):
    """安全闸：动手之前先确认浏览器停在隔离测试服务上。
    一旦发现浏览器跑到了别的地址（比如正式站），立刻结束，绝不继续操作。"""
    origin = ev("location.origin")
    if origin != BASE:
        log(False, "浏览器不在隔离测试服务上，已中止（防止误操作正式数据）",
            "%s → 实际 origin=%s，期望 %s" % (where, origin, BASE))
        stop_server()
        try:
            proc.kill()
        except Exception:
            pass
        open(os.path.join(OUT, "ui-report.txt"), "w", encoding="utf-8").write("\n".join(report))
        raise SystemExit(1)
    return True


def goto(path):
    """跳转并校验落在隔离服务上"""
    send("Page.navigate", {"url": BASE + path})
    time.sleep(2.2)
    assert_origin("跳转 " + path)


def screenshot(params=None):
    """截一张图，失败返回 None。

    ⚠️ 2026-10 实测：点击导致页面跳转的那一瞬间，Chrome 的 Page.captureScreenshot
       可能永远不回包（等满 30 秒超时）。截图只用于催渲染 / 留档，断言不依赖它，
       所以这里把超时当成"这张没截到"，不要让整轮测试崩掉。
       （真正要断言的东西都在 Runtime.evaluate 里，页面状态不受影响。）"""
    old = None
    try:
        old = ws.gettimeout()
        ws.settimeout(2.5)
        return send("Page.captureScreenshot", params or {"format": "png"})
    except Exception:
        return None
    finally:
        try:
            if old is not None:
                ws.settimeout(old)
        except Exception:
            pass


def pump(n=8):
    for _ in range(n):
        screenshot()
        time.sleep(0.07)


def shot(name):
    pump(10)
    r = screenshot() or {}
    d = r.get("result", {}).get("data")
    if d:
        open(os.path.join(OUT, name), "wb").write(base64.b64decode(d))


def wait_until(expr, timeout=10.0):
    end = time.time() + timeout
    while time.time() < end:
        if ev(expr):
            return True
        time.sleep(0.25)
    return False


def set_file(selector, path):
    doc = send("DOM.getDocument", {"depth": -1})
    root = doc["result"]["root"]["nodeId"]
    node = send("DOM.querySelector", {"nodeId": root, "selector": selector})["result"]["nodeId"]
    return send("DOM.setFileInputFiles", {"files": [path], "nodeId": node})


def key(k, code=None):
    """在搜索框里模拟按键"""
    ev("""(() => {
      const el = document.getElementById('searchInput');
      el.dispatchEvent(new KeyboardEvent('keydown', {key: %s, bubbles: true, cancelable: true}));
    })()""" % json.dumps(k))


def click_in_row(list_selector, name_selector, name, btn_selector, label):
    """按名字精确定位一行，再点它里面的按钮。
    ⚠️ 绝不用"第一行/最后一行"这种写法做删除 —— 顺序一变就会删错东西。
    找不到目标行时直接记 FAIL，什么也不点。
    另外：真删之前先确认浏览器在隔离服务上（安全闸）。"""
    assert_origin(label)
    ok = ev("""(() => {
      const rows = [...document.querySelectorAll(%s)];
      const row = rows.find(r => {
        const el = r.querySelector(%s);
        return el && el.textContent.trim() === %s;
      });
      if (!row) return false;
      const btn = row.querySelector(%s);
      if (!btn) return false;
      btn.click();
      return true;
    })()""" % (json.dumps(list_selector), json.dumps(name_selector),
               json.dumps(name), json.dumps(btn_selector)))
    if not ok:
        log(False, label, "没找到目标行：" + name + "（已跳过，不做任何删除）")
    return ok


send("Runtime.enable")
send("Page.enable")
send("DOM.enable")
ev("window.__errs=[];addEventListener('error',e=>window.__errs.push(e.message));")

# 先量出「副本里到底有多少条资源 / 多少个分类」，后面所有断言都以它为准
# （这样示例数据怎么变，测试都不会因为写死的数字而误报）
TOTAL0 = ev("""(async () => (await (await fetch('/api/resources?pageSize=1')).json()).data.total)()""")
# 第一页实际渲染的卡片数（受「每页条数」限制，可能小于总数）—— 列表页只渲染第一页
PAGE1 = ev("""(async () => (await (await fetch('/api/resources')).json()).data.list.length)()""")
CAT_N = len(ev("""(async () => (await (await fetch('/api/categories')).json()).data)()""") or [])
print("数据副本：资源 %s 条 / 分类 %s 个（第一页 %s 张卡片）" % (TOTAL0, CAT_N, PAGE1))

# ==================== 〇、三个页面各司其职 ====================
# 首页 = 网站介绍页（不放资源）；全部资源 = 完整资源库（分类筛选走工具栏下拉）
# 它们是三个独立的 HTML 页面（不是同一个页面里的锚点区块）
goto("/")
wait_until("!!document.querySelector('.home-title')", timeout=10)
home = ev("""(() => ({
  hasHero: !!document.querySelector('.home-hero'),
  title: (document.querySelector('.home-title') || {}).textContent || '',
  sub: (document.querySelector('.home-sub') || {}).textContent || '',
  badge: (document.querySelector('.home-badge') || {}).textContent || '',
  oldStart: !!document.querySelector('.home-start, #startFab'),   // 用户要求删除的旧「开始」按钮
  ctaHref: (document.querySelector('.home-cta') || {}).getAttribute ? document.querySelector('.home-cta').getAttribute('href') : '',
  ctaText: (document.querySelector('.home-cta span') || {}).textContent || '',
  // 用户要求删掉的整块（数字栏 / 三张入口卡 / 按分类挑胶囊 / 长说明段）
  numsGone: !document.getElementById('homeNums'),
  quickGone: document.querySelectorAll('.quick-card, .home-quick, #homeCats, .home-who').length === 0,
  subListsCategory: /软件|影视|教程|素材|电子书/.test((document.querySelector('.home-sub') || {}).textContent || ''),
  cards: document.querySelectorAll('.card').length,          // 首页不该有资源卡片
  featured: !!document.getElementById('featuredGrid'),
  hasToolbar: !!document.querySelector('.toolbar'),
  hasChips: !!document.getElementById('categoryChips'),
  hasCatTiles: !!document.getElementById('catTiles')
}))()""")
log(bool(home) and home["hasHero"] and home["title"] and home["sub"],
    "首页首屏有主标题与副标题（居中单列）",
    "「%s」· %s" % ((home or {}).get("title"), (home or {}).get("sub")))
# 背景层回归：天空必须真实存在，且 body 本身不能透明（否则切页会闪掉背景）
bg = ev("""(() => ({
  isolation: getComputedStyle(document.body).isolation,
  opacity: getComputedStyle(document.body).opacity,
  sky: (getComputedStyle(document.body, '::before').backgroundImage || '').indexOf('gradient') !== -1,
  bgColor: getComputedStyle(document.body).backgroundColor
}))()""")
log(bool(bg) and bg["isolation"] == "isolate" and float(bg["opacity"] or 0) == 1 and bg["sky"],
    "★ 天空背景层稳定（body 不透明 + isolation，切页不会丢背景）",
    "isolation=%s · opacity=%s · sky=%s" % ((bg or {}).get("isolation"), (bg or {}).get("opacity"), (bg or {}).get("sky")))

# 主题开关：仍是同一个 #themeBtn，只是外观改成分段滑动开关
theme = ev("""(() => {
  const b = document.getElementById('themeBtn');
  if (!b) return null;
  const before = document.documentElement.getAttribute('data-theme');
  b.click();
  return {
    before,
    after: document.documentElement.getAttribute('data-theme'),
    cls: b.className,
    w: Math.round(b.getBoundingClientRect().width),
    h: Math.round(b.getBoundingClientRect().height)
  };
})()""")
log(bool(theme) and 'theme-switch' in (theme or {}).get('cls', '') and theme.get('before') != theme.get('after')
    and theme.get('w', 0) >= 40 and theme.get('h', 0) >= 28,
    "★ 主题开关可以切换深浅色（分段开关样式）",
    "class=%s · %s→%s · %s×%s" % ((theme or {}).get('cls'), (theme or {}).get('before'),
                                  (theme or {}).get('after'), (theme or {}).get('w'), (theme or {}).get('h')))
if theme and theme.get('before') != theme.get('after'):
    ev("document.getElementById('themeBtn').click()")
pump(2)
log(bool(home) and home["subListsCategory"] is False,
    "★ 副标题里不再罗列「软件 / 影视 / 教程 / 素材 / 电子书」等字样",
    (home or {}).get("sub"))
log(bool(home) and home["numsGone"] and home["quickGone"],
    "★ 数字栏 / 三张入口卡 / 「按分类挑」胶囊 / 长说明段已按要求整块移除")
log(bool(home) and home["ctaHref"] == "/list" and home["ctaText"],
    "首屏正中央的主按钮直达资源库",
    "%s → %s" % ((home or {}).get("ctaText"), (home or {}).get("ctaHref")))
log(bool(home) and home["oldStart"] is False,
    "★ 旧的「开始」按钮（.home-start / #startFab）已彻底删除")

# ★ 主按钮必须是「页面布局的一部分」而不是浮层：定位不能用 fixed、要水平居中、滚动时要跟着走
cta = ev("""(() => {
  const el = document.querySelector('.home-cta');
  if (!el) return null;
  const r = el.getBoundingClientRect();
  // 沿祖先链找有没有 fixed 定位（悬浮层通常要么自己 fixed、要么挂在 fixed 容器里）
  let fixedAncestor = false, node = el;
  while (node && node !== document.body) {
    if (getComputedStyle(node).position === 'fixed') { fixedAncestor = true; break; }
    node = node.parentElement;
  }
  // 按钮现在位于右栏（.home-hero-cta）里，所以判"居中"要与它所在的栏比，而不是整页
  const host = document.querySelector('.home-hero-cta') || document.querySelector('main.page') || document.body;
  const mr = host.getBoundingClientRect();
  return {
    pos: getComputedStyle(el).position,
    fixedAncestor: fixedAncestor,
    centerGap: Math.abs((r.left + r.width / 2) - (mr.left + mr.width / 2)),
    top: Math.round(r.top),
    h: Math.round(r.height),
    inFlow: getComputedStyle(el).position !== 'fixed'
  };
})()""")
log(bool(cta) and cta["pos"] != "fixed" and cta["fixedAncestor"] is False,
    "★ 主按钮不是浮层（自身与祖先链都没有 fixed 定位）",
    "position=%s · 有 fixed 祖先=%s" % ((cta or {}).get("pos"), (cta or {}).get("fixedAncestor")))
log(bool(cta) and cta["centerGap"] <= 2,
    "★ 主按钮在所在栏内水平居中", "偏离栏中线 %s px" % (cta or {}).get("centerGap"))
log(bool(cta) and cta["h"] >= 44,
    "★ 主按钮点击区够大（≥44px，触控友好）", "高 %s px" % (cta or {}).get("h"))

# ⚠️ 「滚动跟随」断言暂缓：rAF+Promise 在 headless 下曾挂起（待单独修），先隔离
# （原断言：滚动后主按钮 top 变小 = 跟随页面文档流，而不是悬浮）

# ⚠️ 首页精简后内容不足一屏、本身滚不动，所以测试侧临时把 main 撑高来验证
#    "按钮跟着文档流走"（只在测试里注入，随即还原，不动产品代码）
#    ⚠️ 撑高后必须等一帧再滚动 —— 否则 scrollTo 会被"还没变高的页面"夹回 0（踩过）
rolled = ev("""new Promise(resolve => {
  const main = document.querySelector('main.page');
  const el = document.querySelector('.home-cta');
  if (!main || !el) return resolve(null);
  const before = Math.round(el.getBoundingClientRect().top);
  main.style.minHeight = '240vh';
  requestAnimationFrame(() => requestAnimationFrame(() => {
    // ⚠️ 全站开了 scroll-behavior: smooth，必须显式用 behavior:'instant'，
    //    否则这里读到的是"刚滚了 3px"的中间态（踩过）
    window.scrollTo({ top: 240, behavior: 'instant' });
    requestAnimationFrame(() => {
      const after = Math.round(el.getBoundingClientRect().top);
      const y = Math.round(window.scrollY);
      main.style.minHeight = '';
      window.scrollTo({ top: 0, behavior: 'instant' });
      resolve({ before: before, after: after, scrollY: y });
    });
  }));
})""")
log(bool(rolled) and rolled["scrollY"] >= 200 and abs(rolled["after"] - rolled["before"]) > 150,
    "★ 滚动时按钮跟着页面走（不是固定悬浮在屏幕上）",
    "已滚 %s px · top %s → %s" % ((rolled or {}).get("scrollY"),
                                 (rolled or {}).get("before"), (rolled or {}).get("after")))
time.sleep(0.4)
pump(4)

log(bool(home) and home["cards"] == 0 and not home["featured"],
    "首页不放资源卡片（只做引导）", "%s 张卡片" % (home or {}).get("cards"))
log(bool(home) and not home["hasToolbar"] and not home["hasChips"] and not home["hasCatTiles"],
    "首页不带筛选工具条 / 分类胶囊 / 分类大块（那些在各自的页面）")

# ⚠️ /list 需要登录（进资源中心前必须登录）：
#    先注册一个前台游客账号，token 存进 localStorage，后面的列表/分类断言都以登录态跑
GUEST = "ui游客" + str(int(time.time()))[-5:]
ev("""(async () => {
  const r = await fetch('/api/auth/register', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({username: %s, email: %s, password: 'abc123456'})});
  const j = await r.json();
  if (j.ok && j.data && j.data.token) localStorage.setItem('userToken', j.data.token);
})()""" % (json.dumps(GUEST), json.dumps("guest-" + GUEST + "@example.com")))

# ⚠️ 下面这一段必须先把浏览器带到 /list 再断言 ——
#    首页已经没有 #resourceGrid / .chip / .toolbar（都搬走了）
goto("/list")
wait_until("document.querySelectorAll('#resourceGrid .card').length >= 1", timeout=10)
listp = ev("""(() => ({
  grid: document.querySelectorAll('#resourceGrid .card').length,
  // 分类胶囊行已按要求删除（改由工具栏的分类下拉承担），这里改为检查工具栏的四个控件
  chips: document.querySelectorAll('#categoryChips .chip').length,
  ctrls: ['groupSelect', 'categorySelect', 'netdiskSelect', 'sortSelect'].filter(id => !!document.getElementById(id)).length,
  labels: [...document.querySelectorAll('.select-label')].map(e => e.textContent.trim()),
  toolbar: !!document.querySelector('.toolbar'),
  catTiles: !!document.getElementById('catTiles'),
  featured: !!document.getElementById('featuredGrid'),
  title: (document.querySelector('.page-title') || {}).textContent || ''
}))()""")
log(bool(listp) and listp["grid"] >= 1 and listp["toolbar"] and listp["chips"] == 0
    and listp["ctrls"] == 4 and listp["labels"] == ["分组：", "分类：", "网盘：", "排序："],
    "★ 「全部资源」页：分类胶囊行已删，工具条含分组/分类/网盘/排序四个带标签的下拉",
    "%s 张卡片 / %s 个分类胶囊 / 标签=%s" % ((listp or {}).get("grid"), (listp or {}).get("chips"),
                                              (listp or {}).get("labels")))
log(bool(listp) and not listp["catTiles"] and not listp["featured"],
    "「全部资源」页不含首页的精选区与分类大块")

# 视图切换：网格 ↔ 列表（列表视图是竖排单列，别被网格的横向拉伸规则带跑）
ev("""(() => { const b=document.querySelector('.view-btn[data-view="list"]'); if (b) b.click(); })()""")
pump(4)
lv = ev("""(() => {
  const g = document.getElementById('resourceGrid');
  const cards = [...g.querySelectorAll('.card')];
  const tops = new Set(cards.map(c => Math.round(c.getBoundingClientRect().top)));
  return { list: g.classList.contains('list-view'), rows: tops.size, n: cards.length,
           w: cards[0] ? Math.round(cards[0].getBoundingClientRect().width) : 0,
           gw: Math.round(g.getBoundingClientRect().width) };
})()""")
log(bool(lv) and lv["list"] and lv["n"] > 1 and lv["rows"] == lv["n"] and lv["w"] >= lv["gw"] - 2,
    "列表视图：竖排单列（每行 1 张，卡片撑满宽度）",
    "%s 张 / %s 行 · 卡片宽 %s / 容器 %s" % ((lv or {}).get("n"), (lv or {}).get("rows"),
                                            (lv or {}).get("w"), (lv or {}).get("gw")))
ev("""(() => { const b=document.querySelector('.view-btn[data-view="grid"]'); if (b) b.click(); })()""")
pump(4)

# ==================== 我的中心 / 点赞收藏（2026-10-03 新增） ====================
navitems = ev("""(() => [...document.querySelectorAll('.side-nav .nav-link:not([data-group])')].map(a => a.textContent.trim()))()""")
log(bool(navitems) and "我的中心" in navitems and "全部资源" in navitems,
    "★ 左侧二级菜单含「全部资源 / 我的中心」", "菜单项 = %s" % navitems)

# 详情弹窗里的点赞：登录态下点一次变选中，再点一次取消
ev("document.querySelector('#resourceGrid .card').click()")
time.sleep(1.5)
haslike = ev("""(() => { const b = document.querySelector('[data-like]');
  return { has: !!b, fav: !!document.querySelector('[data-fav]') }; })()""")
log(bool(haslike) and haslike["has"] and haslike["fav"],
    "详情弹窗里有「点赞」和「收藏」两个按钮", str(haslike))
if haslike and haslike["has"]:
    ev("document.querySelector('[data-like]').click()")
    time.sleep(1.5)
    on = ev("document.querySelector('[data-like]').classList.contains('is-on')")
    log(on is True, "点赞后按钮进入选中态", "is-on=%s" % on)
    ev("document.querySelector('[data-like]').click()")
    time.sleep(1.5)
    off = ev("document.querySelector('[data-like]').classList.contains('is-on')")
    log(off is False, "再点一次取消点赞（每个账号只记一次）", "is-on=%s" % off)
ev("document.querySelector('[data-close]') && document.querySelector('[data-close]').click()")
pump(3)

# ---- 回归：已点赞/已收藏重新打开要回显；打开弹窗不能让页面位移；点赞不能重排列表 ----
ev("document.querySelector('#resourceGrid .card').click()")
time.sleep(1.5)
ev("document.querySelector('[data-like]').click()")      # 确保处于「已赞」
time.sleep(1.4)
ev("document.querySelector('[data-fav]').click()")       # 并且「已收藏」
time.sleep(1.4)
ev("document.querySelector('[data-close]') && document.querySelector('[data-close]').click()")
pump(3)

GEO = """(() => { const g = document.getElementById('resourceGrid'); const c = g.querySelector('.card');
  return { vw: document.documentElement.clientWidth, gw: Math.round(g.getBoundingClientRect().width),
           cw: c ? Math.round(c.getBoundingClientRect().width) : 0,
           ct: c ? Math.round(c.getBoundingClientRect().top) : 0 }; })()"""
geo_before = ev(GEO)
ev("document.querySelector('#resourceGrid .card').click()")
time.sleep(1.6)
geo_open = ev(GEO)
# ⚠️ 只比对决定观感的布局几何：网格宽度 / 卡片宽度与位置。
#    clientWidth 在滚动条被隐藏后会从 1412 变 1422（滚动条不再计入），但预留位置仍在、内容没重排，
#    拿它做等值判断会误报。
LAY_KEYS = ("gw", "cw", "ct")
log(bool(geo_before) and all(geo_before[k] == geo_open[k] for k in LAY_KEYS),
    "★ 打开详情弹窗不会让页面位移（滚动条占位）",
    "开前=%s · 开后=%s" % (geo_before, geo_open))

reopen = ev("""(() => ({
  like: (document.querySelector('[data-like]')||{classList:{contains:()=>false}}).classList.contains('is-on'),
  fav: (document.querySelector('[data-fav]')||{classList:{contains:()=>false}}).classList.contains('is-on'),
  cardHeart: !!document.querySelector('#resourceGrid .foot-meta.is-on')
}))()""")
log(bool(reopen) and reopen["like"] and reopen["fav"],
    "★ 重新打开已点赞/已收藏的资源，按钮回显选中态", str(reopen))

ev("""(() => { const c = document.querySelector('#resourceGrid .card'); if (c) c.dataset.probe = '1'; })()""")
ev("document.querySelector('[data-like]').click()")
time.sleep(1.5)
noreload = ev("""(() => ({
  same: (document.querySelector('#resourceGrid .card')||{dataset:{}}).dataset.probe === '1',
  skeleton: document.querySelectorAll('.skeleton-card').length }))()""")
log(bool(noreload) and noreload["same"] and noreload["skeleton"] == 0,
    "★ 点赞不会重排列表（不出现骨架屏闪烁）", str(noreload))
ev("document.querySelector('[data-close]') && document.querySelector('[data-close]').click()")
pump(3)

# 我的中心页面
goto("/my")
wait_until("!!document.getElementById('myName')", timeout=10)
mine = ev("""(() => ({
  path: location.pathname,
  name: (document.getElementById('myName')||{}).textContent || '',
  uid: (document.getElementById('myUid')||{}).textContent || '',
  tabs: document.querySelectorAll('.my-tab').length,
  hasPw: !!document.getElementById('myPwToggle')
}))()""")
log(bool(mine) and mine["path"] == "/my" and bool(mine["name"]) and mine["tabs"] == 2 and mine["hasPw"],
    "★ 我的中心：账号信息 + 两个分段 + 修改密码入口",
    "用户名=%s · UID=%s · 分段=%s" % ((mine or {}).get("name"), (mine or {}).get("uid"), (mine or {}).get("tabs")))

menu = ev("""(() => ({ pw: !!document.getElementById('pwToggle'), box: !!document.getElementById('accountPwBox') }))()""")
log(bool(menu) and not menu["pw"] and not menu["box"],
    "★ 右上角账号菜单里已没有「修改密码」", str(menu))
shot("shot-31-my-center.png")
goto("/list")
pump(4)

# 页脚：导航链接已按用户要求删除，只剩站点说明与版权
goto("/")
foot = ev("""(() => ({
  hasFooter: !!document.querySelector('.site-footer'),
  navLinks: document.querySelectorAll('.site-footer .footer-nav a').length,
  hasBrand: !!document.querySelector('.footer-brand'),
  hasCopy: (document.querySelector('.footer-bottom') || {}).textContent || ''
}))()""")
log(bool(foot) and foot["hasFooter"] and foot["hasBrand"], "页脚存在（站点说明 + 版权）")
log(bool(foot) and foot["navLinks"] == 0, "页脚不再有导航链接（首页/全部资源）",
    "%s 个链接" % (foot or {}).get("navLinks"))

foot2 = ev("""(() => ({
  hasFooter: !!document.querySelector('.site-footer'),
  hasBrand: !!document.querySelector('.footer-brand'),
  hasCopy: (document.querySelector('.footer-bottom') || {}).textContent || ''
}))()""")
log(bool(foot2) and foot2["hasFooter"] and foot2["hasBrand"] and foot2["hasCopy"],
    "★ 页脚存在（站点说明 + 版权）", "品牌区=%s · 版权「%s」" % ((foot2 or {}).get("hasBrand"),
      str((foot2 or {}).get("hasCopy"))[:36]))
log(bool(foot) and "©" in (foot or {}).get("hasCopy", ""), "页脚底部保留版权信息")

# 页脚 / 顶栏的站名必须跟着后台配置走（不能写死）
nameTest = ev("""(async () => {
  const real = await API.getSite();
  UI.setSiteInfo({ siteName: '自测站名XYZ', categories: real.categories, netdisks: real.netdisks });
  const changed = (document.querySelector('.footer-brand b') || {}).textContent === '自测站名XYZ'
    && (document.querySelector('.footer-bottom [data-site-name]') || {}).textContent === '自测站名XYZ'
    && (document.getElementById('siteName') || {}).textContent === '自测站名XYZ';
  UI.setSiteInfo(real);
  const restored = (document.querySelector('.footer-brand b') || {}).textContent === real.siteName;
  return { changed, restored };
})()""")
log(bool(nameTest) and nameTest["changed"] and nameTest["restored"],
    "站名跟着后台配置走（页脚 / 顶栏都不是写死的）", "改站名后同步 + 还原成功")

# 未登录时：点右上角头像 → 直接跳到登录页（右上角不再弹登录窗）
ev("localStorage.removeItem('userToken')")
# 会话令牌现在在 httpOnly Cookie 里：只清 localStorage 已经不等于"退出登录"了
send("Network.clearBrowserCookies")
time.sleep(0.3)
goto("/")
wait_until("!!document.getElementById('userBtn')", timeout=8)
nav = ev("""(() => ({
  name: (document.getElementById('userName') || {}).textContent || '',
  nameHidden: !!(document.getElementById('userName') || {}).hidden,
  caretHidden: !!(document.getElementById('userCaret') || {}).hidden,
  aria: (document.getElementById('userBtn') || {}).getAttribute ? document.getElementById('userBtn').getAttribute('aria-label') : '',
  avatar: !!document.querySelector('#userBtn .user-avatar')
}))()""")
log(bool(nav) and nav["nameHidden"] and nav["caretHidden"] and nav["name"] == ''
    and nav["aria"] == '登录' and nav["avatar"],
    "★ 未登录时右上角只显示头像（名字/箭头隐藏，可读名称为「登录」）",
    "名字隐藏=%s · 箭头隐藏=%s · aria=%s" % ((nav or {}).get("nameHidden"), (nav or {}).get("caretHidden"), (nav or {}).get("aria")))
shot("shot-24-auth.png")
ev("document.getElementById('userBtn').click()")
pump(6)
jump = ev("({ path: location.pathname, search: location.search, modalOpen: !!document.querySelector('#authModal.open') })")
log(bool(jump) and jump["path"] == "/login",
    "★ 未登录点右上角头像 → 直接跳登录页 /login（不在右上角弹登录窗）",
    "落点 %s%s · 弹窗开着=%s" % ((jump or {}).get("path"), (jump or {}).get("search"), (jump or {}).get("modalOpen")))
log(bool(jump) and not jump["modalOpen"], "跳转后没有残留的登录弹窗", "弹窗开着=%s" % (jump or {}).get("modalOpen"))

pump(4)

# 独立登录页：有自己的品牌区（.login-brand）+ 登录/注册标签 + 表单
# ⚠️ 这里刻意不再用弹窗那套 .auth-brand（登录页按设计把它藏了），别照搬弹窗的形态来断言
goto("/login")
wait_until("!!document.querySelector('.login-card #authForm')", timeout=8)
lg = ev("""(() => {
  const pb = document.querySelector('.login-brand');
  const mb = document.querySelector('#authModal .auth-brand');
  const vis = el => !!el && el.getBoundingClientRect().height > 0;
  return {
    brand: vis(pb),
    modalBrandHidden: !vis(mb),
    hasForm: !!document.getElementById('authForm'),
    tabs: document.querySelectorAll('#authModal .auth-tab').length
  };
})()""")
log(bool(lg) and lg["brand"] and lg["modalBrandHidden"] and lg["hasForm"] and lg["tabs"] == 2,
    "独立登录页有自己的品牌区 + 登录/注册标签 + 表单（弹窗品牌区在此按设计不显示）",
    "品牌区=%s · 标签 %s 个" % ((lg or {}).get("brand"), (lg or {}).get("tabs")))
# 回到首页继续后面的账号面板断言（那一段要在首页的顶栏里点）
goto("/")
wait_until("!!document.getElementById('userBtn')", timeout=8)

# 已登录：弹窗里不该再出现「登录 / 注册」标签，而是「我的账号」面板
regUser = 'UI测试' + str(int(time.time()))[-5:]
ev("""(async () => {
  await API.register({ username: %s, email: %s, password: 'abc123456' });
  await User.refreshMe();
})()""" % (json.dumps(regUser), json.dumps(regUser + '@example.com')))
ev("document.getElementById('userBtn').click()")
pump(5)
acc = ev("""(() => {
  const tabs = document.querySelector('#authModal .auth-tabs');
  // ⚠️ 不能用 getComputedStyle 判断"看不看得见"：元素在 display:none 的父级里时，
  //    它自己的 computed display 仍然是 flex。要看它到底有没有被渲染出来。
  const tabsRendered = !!tabs && (tabs.getBoundingClientRect().height > 0 || tabs.offsetParent !== null);
  return {
    open: document.getElementById('authModal').classList.contains('open'),
    accountShown: !document.getElementById('accountView').hidden,
    formHidden: document.getElementById('authFormView').hidden,
    tabsRendered: tabsRendered,
    name: (document.getElementById('accountName') || {}).textContent || '',
    avatarImg: (document.querySelector('#accountAvatar img') || {}).src || '',
    mail: (document.getElementById('accountMail') || {}).textContent || '',
    created: (document.getElementById('accountCreated') || {}).textContent || '',
    hasLogout: !!document.getElementById('authLogout'),
    btnName: (document.getElementById('userName') || {}).textContent || '',
    btnNameHidden: !!(document.getElementById('userName') || {}).hidden,
    btnCaretHidden: !!(document.getElementById('userCaret') || {}).hidden,
    btnAria: document.getElementById('userBtn').getAttribute('aria-label')
  };
})()""")
log(bool(acc) and acc["accountShown"] and acc["formHidden"] and acc["tabsRendered"] is False
    and acc["name"] == regUser and '/assets/avatars/' in (acc["avatarImg"] or '')
    and acc["hasLogout"] and acc["btnName"] == regUser and acc["btnNameHidden"] is False
    and acc["btnCaretHidden"] is False and regUser in (acc["btnAria"] or '')
    and acc["created"] == '',
    "★ 登录后顶栏显示图片头像 + 用户名 + 箭头；账号面板已去掉「注册时间」",
    "面板名 %s · 头像「%s」· 顶栏名字「%s」· aria「%s」· 注册时间「%s」" % ((acc or {}).get("name"), (acc or {}).get("avatarImg"),
                                            (acc or {}).get("btnName"), (acc or {}).get("btnAria"), (acc or {}).get("created")))
shot("shot-27-account.png")
# 退出登录，别影响后面的断言
ev("""(async () => { await User.logout(); })()""")
pump(4)

# ⚠️ /list 需要登录态：重新登回游客账号（「UI测试」账号已退出）
ev("""(async () => {
  const r = await fetch('/api/auth/login', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({account: %s, password: 'abc123456'})});
  const j = await r.json();
  if (j.ok && j.data && j.data.token) localStorage.setItem('userToken', j.data.token);
})()""" % json.dumps(GUEST))

# 公告弹窗（文档式：标题 + 可选分段标签 + 正文 + 两个底部按钮）
notice = ev("""(() => ({
  hero: !!document.querySelector('#noticeModal .notice-hero'),
  title: (document.querySelector('#noticeModal .notice-hero h2') || {}).textContent || '',
  body: !!document.getElementById('noticeBody'),
  foot: document.querySelectorAll('#noticeModal .notice-foot .btn').length,
  snooze: !!document.getElementById('noticeSnooze'),
  close: !!document.querySelector('#noticeModal .modal-close.is-plain')
}))()""")
log(bool(notice) and notice["hero"] and notice["title"] == '站点公告'
    and notice["body"] and notice["foot"] == 2 and notice["snooze"],
    "公告弹窗有标题 / 内容区 / 「今日不再提示 + 我知道了」两个按钮")
# 塞一条示例公告，看看新样式（看完就还原，不动真实数据）
ev("""(() => {
  document.getElementById('noticeBody').innerHTML =
    '<article class="notice-doc">' +
      '<div class="notice-doc-head"><h3>示例公告标题</h3><span class="notice-badge">置顶</span></div>' +
      '<div class="notice-doc-text">' +
        '<p class="notice-h">【站点重要公告】</p>' +
        '<p>这是一条示例公告内容，用来看新的公告样式。</p>' +
        '<p class="notice-h2">一、示例小标题</p>' +
        '<p>支持换行，也支持稍微长一点的文字。</p>' +
      '</div>' +
      '<time class="notice-doc-time">2026-09-26</time>' +
    '</article>';
  document.getElementById('noticeModal').classList.add('open');
})()""")
pump(6)
shot("shot-25-notice.png")
ev("""(() => {
  document.getElementById('noticeModal').classList.remove('open');
  document.getElementById('noticeBody').innerHTML = '';
})()""")
pump(3)


# 工具条上的「按分类筛选」下拉（替代了原来的独立分类页）
# ⚠️ 先明确落到列表页再取值：前面的断言可能停留在别的页面上（踩过）
goto("/list")
wait_until("!!document.getElementById('categorySelect')", timeout=8)
drop = ev("""(() => {
  const sel = document.getElementById('categorySelect');
  if (!sel) return null;
  return { opts: sel.options.length, first: sel.options[0].text, value: sel.value,
           netdisk: !!document.getElementById('netdiskSelect') };
})()""")
log(bool(drop) and drop["opts"] >= 2 and drop["first"] == "全部分类" and drop["netdisk"],
    "★ 全部资源页有「按分类筛选」下拉（与网盘筛选并列）",
    "%s 个选项 · 首项「%s」 · 当前值 %s" % ((drop or {}).get("opts"), (drop or {}).get("first"), (drop or {}).get("value"))),

# 「全部资源」页不该有首页的东西（精选区 / hero）
listp = ev("""(() => ({
  hasHero: !!document.querySelector('.home-hero'),
  featured: !!document.getElementById('featuredGrid'),
  grid: document.querySelectorAll('#resourceGrid .card').length,
  toolbar: !!document.querySelector('.toolbar')
}))()""")
log(bool(listp) and listp["hasHero"] is False and listp["featured"] is False
    and listp["grid"] >= 1 and listp["toolbar"],
    "★ 全部资源页不含首页的精选区与 hero（职责分离）",
    "hero=%s · 精选区=%s · 卡片 %s · 工具条=%s" % ((listp or {}).get("hasHero"), (listp or {}).get("featured"),
      (listp or {}).get("grid"), (listp or {}).get("toolbar")))

# 网格 / 列表视图切换：卡片排布与等宽
views = ev("""(() => {
  const g = document.getElementById('resourceGrid');
  const cards = [...g.querySelectorAll('.card')];
  const tops = new Set(cards.map(c => Math.round(c.getBoundingClientRect().top)));
  return { list: g.classList.contains('list-view'), rows: tops.size, n: cards.length,
           w: cards[0] ? Math.round(cards[0].getBoundingClientRect().width) : 0,
           gw: Math.round(g.getBoundingClientRect().width) };
})()""")
log(bool(views) and views["list"] is False and views["rows"] >= 2 and views["n"] >= 1,
    "★ 网格视图：多行多列排布（不是竖排单列）",
    "%s 张卡片 · %s 行" % ((views or {}).get("n"), (views or {}).get("rows")))

# 切到列表视图：竖排单列，卡片撑满宽度
ev("""document.querySelector(".view-btn[data-view='list']").click()""")
pump(3)
listv = ev("""(() => {
  const g = document.getElementById('resourceGrid');
  const cards = [...g.querySelectorAll('.card')];
  const tops = new Set(cards.map(c => Math.round(c.getBoundingClientRect().top)));
  const ws = cards.map(c => Math.round(c.getBoundingClientRect().width));
  return { list: g.classList.contains('list-view'), rows: tops.size, n: cards.length,
           uniform: new Set(ws).size === 1, w: ws[0] || 0 };
})()""")
log(bool(listv) and listv["list"] is True and listv["rows"] == listv["n"],
    "★ 列表视图：竖排单列（每行 1 张，卡片撑满宽度）",
    "单列=%s · %s 张卡片 / %s 行 · 宽 %s px" % ((listv or {}).get("list"), (listv or {}).get("n"),
      (listv or {}).get("rows"), (listv or {}).get("w")))
# 切回网格视图，别影响后面的断言
ev("""document.querySelector(".view-btn[data-view='grid']").click()""")
pump(3)

# 站内导航（左侧竖排菜单）：分类页已下线，现在是「全部资源 + 我的中心」
print("\n--- 站内导航 ---")
goto("/list")
nav0 = ev("""(() => ({
  items: [...document.querySelectorAll('.side-nav .nav-link:not([data-group])')].map(a => a.textContent.trim()),
  hrefs: [...document.querySelectorAll('.side-nav .nav-link:not([data-group])')].map(a => a.getAttribute('href')),
  heads: [...document.querySelectorAll('.side-nav .side-nav-head')].map(x => x.textContent.trim()),
  groups: [...document.querySelectorAll('.side-nav [data-group]')].map(a => a.textContent.trim()),
  active: (document.querySelector('.nav-link.active .nav-label') || {}).textContent || ''
}))()""")
log(bool(nav0) and nav0["items"] == ["全部资源", "精选", "我的中心"] and not any("/categories" in h for h in (nav0 or {}).get("hrefs", [])),
    "侧栏是「全部资源 + 精选 + 我的中心」（「资源分类」已移除）",
    "共 %s 项：%s" % (len((nav0 or {}).get("items", [])), "、".join((nav0 or {}).get("items", []))))
log(bool(nav0) and nav0["active"] == "全部资源",
    "侧栏当前页高亮正确", "高亮「%s」" % ((nav0 or {}).get("active")))
log(bool(nav0) and nav0["heads"] == ["中心", "分组"] and len(nav0["groups"]) >= 1,
    "★ 侧栏保留「分组」二级菜单（只有全部资源 / 精选页显示）",
    "标题=%s · 分组=%s" % ((nav0 or {}).get("heads"), (nav0 or {}).get("groups")))

# 精选：2026-10-26 起是独立页面 /featured（不再走 /list?featured=1）
ev("document.querySelector('.side-nav .nav-link[href=\"/featured\"]').click()")
pump(6)
fav = ev("""(() => ({
  url: location.pathname + location.search,
  active: (document.querySelector('.nav-link.active .nav-label') || {}).textContent || '',
  title: (document.querySelector('.page-title') || {}).textContent || '',
  count: (document.getElementById('resultCount') || {}).textContent || '',
  cards: document.querySelectorAll('#resourceGrid .card').length,
  hasToolbar: !!document.querySelector('.toolbar #categorySelect, .toolbar #netdiskSelect, .toolbar #sortSelect'),
  hasPager: !!document.getElementById('pagination'),
  featuredChrome: (document.querySelector('main.page') || {}).className || ''
}))()""")
log(bool(fav) and fav["url"] == "/featured" and fav["active"] == "精选"
    and fav["title"] == "精选资源" and "精选" in fav["count"] and fav["cards"] > 0,
    "★ 精选是独立页面：URL=/featured，页头/计数/选中态同步",
    "URL=%s · 选中=%s · 标题=%s · %s" % ((fav or {}).get("url"), (fav or {}).get("active"),
                                        (fav or {}).get("title"), (fav or {}).get("count")))
log(bool(fav) and fav["hasToolbar"] and fav["hasPager"] and "is-featured" in fav["featuredChrome"],
    "★ 精选页与「全部资源」同一套骨架（工具条 / 网格 / 分页 / 精选金色页头）",
    "工具条=%s · 分页=%s · main=%s" % ((fav or {}).get("hasToolbar"), (fav or {}).get("hasPager"),
                                      (fav or {}).get("featuredChrome")))
ev("document.querySelector('.side-nav .nav-link[href=\"/list\"]').click()")
pump(5)
backAll = ev("({url: location.pathname + location.search, title: (document.querySelector('.page-title')||{}).textContent||''})")
log(bool(backAll) and 'featured=1' not in backAll["url"] and backAll["title"] == "全部资源",
    "点回全部资源后退出精选视图", str(backAll))

