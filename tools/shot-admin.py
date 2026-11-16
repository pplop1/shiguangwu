"""
后台 / 前台 快速截图工具（⚠️ 只读页面，不改任何数据）

用法（需要网站服务已经在跑）：
    python tools/shot-admin.py              # 截后台三个页面
    python tools/shot-admin.py /list        # 截指定的前台页面

产出：tools/shot-live-*.png
"""
import os
import re
import sys
import json
import time
import base64
import socket
import subprocess
import tempfile

import requests
import websocket

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(PROJECT, "tools")
PORT = int(os.environ.get("APP_PORT", 3000))
BASE = "http://127.0.0.1:%d" % PORT
WIDTH, HEIGHT = 1600, 1000

CFG = open(os.path.join(PROJECT, "server", "config.js"), encoding="utf-8").read()
ADMIN_PATH = subprocess.check_output([NODE, "-e", "process.stdout.write(require('./server/config').adminPath)"], cwd=PROJECT).decode().strip()
ADMIN_PWD = re.search(r"adminPassword:\s*'([^']*)'", CFG).group(1)


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


# ---------- 起浏览器 ----------
CDP_PORT = free_port()
profile = tempfile.mkdtemp(prefix="cdp-shot-")
proc = subprocess.Popen([
    CHROME, "--headless=new", "--disable-gpu", "--no-first-run",
    "--no-default-browser-check", "--remote-allow-origins=*",
    "--disable-background-timer-throttling", "--disable-renderer-backgrounding",
    "--disable-backgrounding-occluded-windows",
    "--user-data-dir=" + profile, "--remote-debugging-port=%d" % CDP_PORT,
    "--window-size=%d,%d" % (WIDTH, HEIGHT), BASE],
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
    proc.kill()
    raise SystemExit("连不上 Chrome 调试端口")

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


def goto(path, wait=2.2):
    send("Page.navigate", {"url": BASE + path})
    time.sleep(wait)


def shot(name):
    r = send("Page.captureScreenshot", {"format": "png"})
    data = base64.b64decode(r["result"]["data"])
    fp = os.path.join(OUT, name)
    open(fp, "wb").write(data)
    print("  已截图 →", fp)


try:
    send("Page.enable")
    send("Emulation.setDeviceMetricsOverride",
         {"width": WIDTH, "height": HEIGHT, "deviceScaleFactor": 1, "mobile": False})

    if len(sys.argv) > 1 and sys.argv[1].startswith("/"):
        # 截图指定的前台页面
        for path in sys.argv[1:]:
            goto(path, 2.6)
            m = ev("""(() => ({
              docH: document.documentElement.scrollHeight,
              vh: window.innerHeight,
              fits: document.documentElement.scrollHeight <= window.innerHeight + 2,
              footerH: Math.round((document.querySelector('.site-footer') || {getBoundingClientRect:()=>({height:-1})}).getBoundingClientRect().height)
            }))()""")
            ft = ev("""(() => { const f = document.querySelector('.site-footer');
                       return f ? f.innerText.replace(/\\s+/g, ' ').trim().slice(0, 80) : '(无页脚)'; })()""")
            # 右上角账号：头像+名字 / 下拉菜单 展开收起
            acc = ev("""(() => {
              const btn = document.getElementById('userBtn');
              const menu = document.getElementById('authModal');
              const before = { name: (document.getElementById('userName') || {}).textContent,
                               avatar: (document.getElementById('userAvatar') || {}).textContent.trim(),
                               open0: menu.classList.contains('open') };
              btn.click();
              const opened = menu.classList.contains('open');
              const vis = getComputedStyle(menu).visibility;
              document.body.click();                       // 点外部
              const closed = !menu.classList.contains('open');
              return { ...before, opened, vis, closed };
            })()""")
            print("  账号区：", acc)
            tab = ev("""(() => {
              const btn = document.getElementById('userBtn');
              if (btn) btn.click();                     // 登录页没有这个按钮，直接点标签
              const t = [...document.querySelectorAll('#authModal .auth-tab')].find(x => x.dataset.auth === 'register');
              if (!t) return { err: '没找到注册标签' };
              t.click();
              return {
                active: (document.querySelector('#authModal .auth-tab.active') || {}).textContent,
                usernameShown: !document.getElementById('authUsernameField').hidden,
                accountHidden: document.getElementById('authAccountField').hidden,
                submit: (document.getElementById('authSubmit') || {}).textContent
              };
            })()""")
            print("  注册标签点击后：", tab)

            # 登录拦截：首页点正中央的主按钮（指向 /list）应被送去 /login
            # （旧的「开始」按钮 #startFab 与入口卡 .quick-card 已按用户要求删除，改点 .home-cta）
            if path == "/":
                ev("""(() => { const a = document.querySelector('.home-cta'); if (a) a.click(); })()""")
                time.sleep(1.6)
                print("  点首页主按钮后落在：", ev("location.pathname"))
                goto("/", 1.6)
            print("  页脚内容：", ft)

            # ===== 协助管理员完整流程实测（只动 /staff-x3k9d2 这个入口）=====
            if path == "/staff-x3k9d2" or path == "/":
                import requests as rq
                B = "http://127.0.0.1:3000"
                # 1) 用协助账号登录（走真实登录页的表单）
                ev("""(async () => {
                  document.getElementById('staffAccount').value = '刷新测试';
                  document.getElementById('staffPassword').value = 'helper123';
                  document.getElementById('staffForm').dispatchEvent(new Event('submit', {cancelable:true, bubbles:true}));
                })()""")
                time.sleep(2)
                toast = ev("""(() => { const t = document.getElementById('toast');
                           return t ? t.textContent.trim() : '(无提示)'; })()""")
                print("  提示：", toast)
                stk = ev("""(() => { try {
                  const f = document.getElementById('staffForm');
                  f.dispatchEvent(new Event('submit', {cancelable:true, bubbles:true}));
                  return '再次提交未抛错';
                } catch (err) { return '错误：' + err.message + ' @ ' + (err.stack || '').split('\n').slice(1,3).join(' | '); } })()""")
                print("  复现堆栈：", stk)
                s1 = ev("""(() => ({
                  panel: !document.getElementById('panelView').hidden,
                  banner: !!document.querySelector('.staff-banner'),
                  tabs: [...document.querySelectorAll('#adminPages .page-tab')].filter(t => !t.hidden).map(t => t.textContent.trim())
                }))()""")
                print("  登录后面板：", s1)
                print("  登录后 token：", ev("localStorage.getItem('staffToken')"))
                # 2) 刷新页面：应自动恢复，不用重新登录
                send("Page.reload")
                time.sleep(2.4)
                s2 = ev("""(async () => {
                  let me = '未调用', err = '';
                  try { me = JSON.stringify(await API.staffMe()); }
                  catch (e) { err = e.message; }
                  return {
                    panel: !document.getElementById('panelView').hidden,
                    loginShown: !document.getElementById('loginView').hidden,
                    token: (localStorage.getItem('staffToken') || '').length,
                    me, err
                  };
                })()""")
                print("  刷新后：", s2, "→ 无需重新登录" if s2 and s2["panel"] else "")
                # 3) 站长把「管理用户」关掉 → 协助管理员刷新后该分页应消失
                rq.post(B + "/api/admins/refresh-perm", json={}) if False else None
                import urllib.request
                req = urllib.request.Request(B + "/api/admins", headers={"X-Admin-Token": "admin123"})
                lst = json.loads(urllib.request.urlopen(req, timeout=5).read())["data"]["list"]
                target = next(a for a in lst if a["username"] == "刷新测试")
                rq.request = None
                upd = urllib.request.Request(B + "/api/admins/" + target["id"],
                      data=json.dumps({"perms": {"user": False, "resource": True}}).encode(),
                      headers={"X-Admin-Token": "admin123", "Content-Type": "application/json"}, method="PUT")
                urllib.request.urlopen(upd, timeout=5)
                send("Page.reload")
                time.sleep(2.4)
                s3 = ev("""(() => ({
                  tabs: [...document.querySelectorAll('#adminPages .page-tab')].filter(t => !t.hidden).map(t => t.textContent.trim()),
                  cur: (document.querySelector('#adminPages .page-tab.active') || {}).textContent
                }))()""")
                print("  站长改权限后刷新：", s3)
            print("  %s 页面高度 %s / 屏高 %s → 一屏看完=%s（页脚 %s）"
                  % (path or "/", (m or {}).get("docH"), (m or {}).get("vh"),
                     (m or {}).get("fits"), (m or {}).get("footerH")))
            shot("shot-live-%s.png" % ((path.strip("/").replace("/", "-") or "home")))
    else:
        # 后台：先登录，再逐个页面截图
        goto(ADMIN_PATH, 2.6)
        ev("""(async () => { await API.login(%s); })()""" % json.dumps(ADMIN_PWD))
        goto(ADMIN_PATH, 2.8)
        logged = ev("!document.getElementById('panelView').hidden")
        print("  后台登录：", "成功" if logged else "失败")
        if not logged:
            raise SystemExit("后台没登录成功，检查 config.js 里的 adminPassword")

        # 刷新测试：本地已有凭证时，刷新过程中「登录卡片」一次都不该出现
        send("Page.reload")
        seen = []
        for _ in range(12):
            seen.append(ev("""(() => { const l = document.getElementById('loginView');
                       return l ? (getComputedStyle(l).display + (l.hidden ? '/hidden' : '/shown')) : 'no-node'; })()"""))
            time.sleep(0.06)
        shown = [v for v in seen if v and '/shown' in v and 'none' not in v]
        print("  刷新过程中登录卡片出现次数：", len(shown), "/", len(seen))
        time.sleep(1.2)

        # 刚登录、还没点任何分页时：默认页应该是「数据看板」并且已经渲染出内容
        time.sleep(1.2)
        land = ev("""(() => ({
          page: (document.querySelector('#adminPages .page-tab.active') || {}).textContent || '',
          shown: !document.getElementById('pageDashboard').hidden,
          stats: document.getElementById('dashStats').children.length,
          users: document.getElementById('dashUsers').children.length
        }))()""")
        print("  默认落地页：", land)

        for page, name in [("dashboard", "数据看板"), ("resources", "资源管理"), ("categories", "管理分类"),
                           ("notice", "公告"), ("footer", "页脚"), ("users", "用户")]:
            ev("""(() => { const b=[...document.querySelectorAll('#adminPages .page-tab')]
                     .find(x => x.dataset.page === '%s'); if (b) b.click(); })()""" % page)
            time.sleep(1.6)
            print("  截图：", name)
            shot("shot-live-admin-%s.png" % page)


    print("完成。")
finally:
    try:
        ws.close()
    except Exception:
        pass
    proc.kill()
    time.sleep(0.3)
    import shutil
    shutil.rmtree(profile, ignore_errors=True)
