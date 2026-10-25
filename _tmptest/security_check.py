# -*- coding: utf-8 -*-
"""安全与交互修复验收（隔离数据）

覆盖：链接协议、同源写请求、页脚 HTML 清洗、标题 XSS、弹窗焦点。
跑：python _tmptest/security_check.py
"""
import json
import os
import shutil
import socket
import subprocess
import tempfile
import time

import requests
import websocket

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE = r"C:\Users\32161\.workbuddy\binaries\node\versions\22.22.2-6\node.exe"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
cfg = open(os.path.join(ROOT, "server", "config.js"), encoding="utf-8").read()
PWD = cfg.split("adminPassword: '")[1].split("'")[0]


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


tmp = tempfile.mkdtemp(prefix="sec-check-")
data = os.path.join(tmp, "data")
shutil.copytree(os.path.join(ROOT, "data"), data)
port = free_port()
env = dict(os.environ)
env.update({"PORT": str(port), "DATA_DIR": data,
            "UPLOAD_DIR": os.path.join(tmp, "uploads"), "UPLOAD_URL_PREFIX": "/uploads"})
srv = subprocess.Popen([NODE, os.path.join(ROOT, "server", "server.js")],
                       cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
BASE = "http://127.0.0.1:%d" % port
for _ in range(80):
    try:
        if requests.get(BASE + "/api/site", timeout=1).status_code == 200:
            break
    except Exception:
        pass
    time.sleep(0.25)

passed = failed = 0


def log(ok, name, extra=""):
    global passed, failed
    print(("PASS | " if ok else "FAIL | ") + name + (" | " + extra if extra else ""))
    passed += 1 if ok else 0
    failed += 0 if ok else 1


H = {"X-Admin-Token": PWD}
XSS_TITLE = '<img src=x onerror="window.__titleXss=1">恶意标题'
FOOTER = ('<b>保留这段</b><img src=x onerror="window.__footerXss=1">'
          '<a href="javascript:window.__linkXss=1">坏链接</a><script>window.__scriptXss=1</script>')

try:
    # ---------- 接口安全 ----------
    r = requests.post(BASE + "/api/resources",
                      json={"title": "坏链接", "category": "software",
                            "links": [{"netdisk": "百度网盘", "link": "javascript:alert(1)"}]},
                      headers=H, timeout=5)
    log(r.status_code == 400, "拒绝 javascript: 网盘链接", "HTTP %s · %s" % (r.status_code, r.json().get("message")))

    r = requests.post(BASE + "/api/resources",
                      json={"title": XSS_TITLE, "category": "software",
                            "links": [{"netdisk": "百度网盘", "link": "https://example.com/x"}]},
                      headers=H, timeout=5)
    log(r.status_code == 200, "标题里的 HTML 会按文本保存", "HTTP %s" % r.status_code)
    rid = (r.json().get("data") or {}).get("id") or ""

    r = requests.post(BASE + "/api/resources", json={"title": "x", "category": "software", "links": []},
                      headers={**H, "Origin": "http://evil.example"}, timeout=5)
    log(r.status_code == 403, "跨源写请求被拒绝", "HTTP %s" % r.status_code)

    r = requests.post(BASE + "/api/resources", json={"title": "x", "category": "software", "links": []},
                      headers={**H, "Origin": BASE}, timeout=5)
    log(r.status_code != 403, "同源写请求正常放行", "HTTP %s" % r.status_code)

    r = requests.put(BASE + "/api/settings", json={"footerContent": FOOTER}, headers=H, timeout=5)
    log(r.status_code == 200, "页脚内容已写入（用于清洗测试）", "HTTP %s" % r.status_code)

    # ---------- 浏览器：XSS / 页脚 / 焦点 ----------
    uname = "sec" + str(int(time.time()))[-5:]
    reg = requests.post(BASE + "/api/auth/register",
                        json={"username": uname, "email": uname + "@e.com", "password": "sec12345"},
                        timeout=5).json()
    token = reg["data"]["token"]

    cdp = free_port()
    profile = tempfile.mkdtemp(prefix="cdp-sec-")
    chrome = subprocess.Popen([
        CHROME, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
        "--remote-allow-origins=*", "--hide-scrollbars",
        "--user-data-dir=" + profile, "--remote-debugging-port=%d" % cdp,
        "--window-size=1440,1000", BASE
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    ws_url = None
    for _ in range(80):
        try:
            for t in requests.get("http://127.0.0.1:%d/json/list" % cdp, timeout=1).json():
                if t.get("type") == "page" and t.get("url", "").startswith(BASE):
                    ws_url = t["webSocketDebuggerUrl"]; break
            if ws_url:
                break
        except Exception:
            pass
        time.sleep(0.25)

    ws = websocket.create_connection(ws_url, suppress_origin=True, timeout=12)
    _id = [0]

    def send(method, params=None, timeout=10):
        _id[0] += 1
        mid = _id[0]
        ws.settimeout(timeout)
        ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
        while True:
            msg = json.loads(ws.recv())
            if msg.get("id") == mid:
                return msg

    def ev(expr):
        return send("Runtime.evaluate", {"expression": expr, "returnByValue": True, "userGesture": True}) \
            .get("result", {}).get("result", {}).get("value")

    send("Page.enable")
    send("Page.navigate", {"url": BASE + "/"})
    time.sleep(1.0)
    ev("localStorage.setItem('userToken', %s)" % json.dumps(token))
    send("Page.navigate", {"url": BASE + "/list"})
    time.sleep(2.2)
    ev("(() => { const m=document.getElementById('noticeModal'); if(m) m.remove(); return true; })()")

    log(ev("window.__footerXss === undefined && window.__scriptXss === undefined && window.__linkXss === undefined"),
        "页脚脚本 / onerror / javascript: 均未执行")

    footer_html = ev("(document.querySelector('.footer-custom')||{}).innerHTML || ''")
    log('保留这段' in footer_html and '<b>' in footer_html, "页脚安全标签保留", footer_html[:60])
    log('onerror' not in footer_html and 'javascript:' not in footer_html and '<script' not in footer_html
        and '<img' not in footer_html, "页脚危险标签被清洗", footer_html[:100])

    direct = ev("""(() => {
      const out = UI.sanitizeFooter('<img src=x onerror="window.__x=1"><b>ok</b><a href="javascript:alert(1)">x</a><script>window.__y=1</script>');
      return {out, x: window.__x, y: window.__y};
    })()""")
    log(bool(direct) and '<b>ok</b>' in direct["out"] and 'onerror' not in direct["out"]
        and 'javascript:' not in direct["out"] and direct.get("x") is None and direct.get("y") is None,
        "页脚清洗函数白名单生效", str(direct)[:120])

    # 卡片标题按文本渲染
    log(ev("window.__titleXss === undefined"), "恶意标题未执行")
    card_text = ev("(document.querySelector('#resourceGrid .card .card-title')||{}).textContent || ''")
    log('onerror' in card_text and '<img' in card_text, "标题按文本显示（不是 HTML）", card_text[:40])

    # 打开详情：焦点应在容器，不是 X
    ev("document.querySelector('#resourceGrid .card').click()")
    time.sleep(1.0)
    log(ev("document.getElementById('modal').classList.contains('open')"), "详情弹窗已打开")
    log(ev("document.activeElement && document.activeElement.id === 'modalPanel'"),
        "焦点落在弹窗容器（不是「X」）", ev("(document.activeElement||{}).id || (document.activeElement||{}).className"))
    log(ev("window.__titleXss === undefined"), "弹窗里的恶意标题仍未执行")

    # Tab 应该进入关闭按钮
    send("Input.dispatchKeyEvent", {"type": "keyDown", "key": "Tab", "code": "Tab", "windowsVirtualKeyCode": 9})
    send("Input.dispatchKeyEvent", {"type": "keyUp", "key": "Tab", "code": "Tab", "windowsVirtualKeyCode": 9})
    time.sleep(0.2)
    log("modal-close" in (ev("(document.activeElement||{}).className || ''") or ""),
        "按 Tab 后焦点进入关闭按钮", ev("(document.activeElement||{}).className || ''"))

    close_style = ev("""(() => {
      const b = document.querySelector('#modalPanel > .modal-close');
      if (!b) return null;
      const s = getComputedStyle(b);
      const r = b.getBoundingClientRect();
      return { bg: s.backgroundColor, border: s.borderTopWidth,
               w: Math.round(r.width), h: Math.round(r.height) };
    })()""")
    border_px = float((close_style or {}).get('border', '1px').replace('px', ''))
    log(bool(close_style) and close_style['bg'] in ('rgba(0, 0, 0, 0)', 'transparent')
        and border_px == 0 and close_style['w'] >= 36 and close_style['h'] >= 36,
        "详情关闭按钮无方框，点击区域 ≥36px", str(close_style))

    ev("document.querySelector('#modalPanel > .modal-close').click()")
    time.sleep(0.3)
    log(not ev("document.getElementById('modal').classList.contains('open')"),
        "点击 × 仍能正常关闭详情")

    try: chrome.kill()
    except Exception: pass

    # 还原页脚
    requests.put(BASE + "/api/settings", json={"footerContent": ""}, headers=H, timeout=5)
finally:
    try: srv.kill()
    except Exception: pass
    shutil.rmtree(tmp, ignore_errors=True)

print("\n结果：%d 通过 / %d 失败" % (passed, failed))
raise SystemExit(1 if failed else 0)
