# -*- coding: utf-8 -*-
"""站点体检：请求量 / 体积 / 首屏 / 无障碍 / 响应式（隔离数据）

跑：python _tmptest/site_audit.py
"""
import json
import os
import re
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
REAL_DATA = os.path.join(ROOT, "data")


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


tmp = tempfile.mkdtemp(prefix="site-audit-")
data_dir = os.path.join(tmp, "data")
shutil.copytree(REAL_DATA, data_dir)
port = free_port()
env = dict(os.environ)
env.update({"PORT": str(port), "DATA_DIR": data_dir,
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

uname = "audit" + str(int(time.time()))[-5:]
reg = requests.post(BASE + "/api/auth/register",
                    json={"username": uname, "email": uname + "@example.com", "password": "audit1234"},
                    timeout=5).json()
TOKEN = reg["data"]["token"]

cdp = free_port()
profile = tempfile.mkdtemp(prefix="cdp-audit-")
chrome = subprocess.Popen([
    CHROME, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
    "--remote-allow-origins=*", "--hide-scrollbars", "--force-device-scale-factor=1",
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
events = []


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        try:
            ws.settimeout(max(0.05, end - time.time()))
            msg = json.loads(ws.recv())
            if msg.get("id"):
                continue
            events.append(msg)
        except Exception:
            break


def send(method, params=None, timeout=12):
    _id[0] += 1
    mid = _id[0]
    ws.settimeout(timeout)
    ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
    while True:
        msg = json.loads(ws.recv())
        if msg.get("id") == mid:
            return msg
        events.append(msg)


def ev(expr):
    r = send("Runtime.evaluate", {"expression": expr, "returnByValue": True, "userGesture": True})
    res = r.get("result", {}).get("result", {})
    if res.get("subtype") == "error":
        return "JS_ERROR: " + str(res.get("description"))[:200]
    return res.get("value")


def network_summary():
    types = {}
    for e in events:
        if e.get("method") == "Network.responseReceived":
            types[e["params"]["requestId"]] = e["params"]["type"]
    total = 0
    count = 0
    by_type = {}
    for e in events:
        if e.get("method") == "Network.loadingFinished":
            rid = e["params"]["requestId"]
            n = e["params"].get("encodedDataLength") or 0
            t = types.get(rid, "Other")
            total += n
            count += 1
            by_type[t] = by_type.get(t, 0) + n
    return {"requests": count, "totalKB": round(total / 1024, 1),
            "byTypeKB": {k: round(v / 1024, 1) for k, v in sorted(by_type.items(), key=lambda x: -x[1])}}


def page_metrics():
    return ev("""(() => {
      const n = performance.getEntriesByType('navigation')[0] || {};
      const paints = {};
      performance.getEntriesByType('paint').forEach(p => paints[p.name] = Math.round(p.startTime));
      return {
        dcl: Math.round(n.domContentLoadedEventEnd || 0),
        load: Math.round(n.loadEventEnd || 0),
        transferKB: Math.round((n.transferSize || 0) / 1024),
        fcp: paints['first-contentful-paint'] || null
      };
    })()""")


A11Y = """(() => {
  const acc = el => (el.getAttribute('aria-label') || el.getAttribute('aria-labelledby') ||
    el.getAttribute('title') || el.textContent || '').trim();
  const visible = el => el.getClientRects().length > 0;
  const btns = [...document.querySelectorAll('button')].filter(b => visible(b) && !acc(b));
  const imgs = [...document.images].filter(i => visible(i) && !i.hasAttribute('alt') && !i.getAttribute('aria-hidden'));
  const inputs = [...document.querySelectorAll('input,select,textarea')].filter(i => {
    if (i.type === 'hidden' || !visible(i)) return false;
    const lab = (i.id && document.querySelector('label[for="' + i.id + '"]')) || i.closest('label');
    return !lab && !i.getAttribute('aria-label') && !i.getAttribute('aria-labelledby') && !i.getAttribute('title');
  }).map(i => i.id || i.name || i.type);
  const hs = [...document.querySelectorAll('h1,h2,h3,h4,h5,h6')].filter(visible).map(h => h.tagName);
  const h1 = [...document.querySelectorAll('h1')].filter(visible).map(h => h.textContent.trim());
  const small = [...document.querySelectorAll('button,a')].filter(e => {
    const r = e.getBoundingClientRect();
    return r.width > 0 && (r.width < 32 || r.height < 32);
  }).length;
  return {
    lang: document.documentElement.lang,
    title: document.title,
    desc: (document.querySelector('meta[name="description"]') || {}).content || '',
    canonical: !!document.querySelector('link[rel="canonical"]'),
    og: document.querySelectorAll('meta[property^="og:"]').length,
    h1, headings: hs.join(','),
    buttonsNoName: btns.map(b => b.className || b.id).slice(0, 8),
    imgsNoAlt: imgs.length,
    inputsNoLabel: inputs,
    linksNoName: [...document.querySelectorAll('a')].filter(a => visible(a) && !acc(a)).length,
    smallTargets: small,
    skipLink: !!document.querySelector('a[href^="#main"],a[href="#content"],a[href="#app"]'),
    ariaLive: document.querySelectorAll('[aria-live]').length,
    landmarks: {
      header: !!document.querySelector('header'),
      main: !!document.querySelector('main'),
      nav: document.querySelectorAll('nav').length,
      footer: !!document.querySelector('footer')
    },
    scrollW: document.documentElement.scrollWidth,
    innerW: window.innerWidth
  };
})()"""

CONTRAST = """(() => {
  const rgb = s => (s.match(/\\d+/g) || [0,0,0]).slice(0,3).map(Number);
  const lum = c => { const [r,g,b] = rgb(c).map(v => { v/=255; return v<=0.03928 ? v/12.92 : Math.pow((v+0.055)/1.055,2.4); }); return 0.2126*r+0.7152*g+0.0722*b; };
  const bg = el => { let n=el; while(n){ const c=getComputedStyle(n).backgroundColor; if(c && c!=='rgba(0, 0, 0, 0)' && c!=='transparent') return c; n=n.parentElement; } return 'rgb(255,255,255)'; };
  const ratio = el => { if(!el) return null; const a=lum(getComputedStyle(el).color), b=lum(bg(el)); const hi=Math.max(a,b), lo=Math.min(a,b); return Math.round(((hi+0.05)/(lo+0.05))*100)/100; };
  return {
    body: ratio(document.querySelector('p')),
    lead: ratio(document.querySelector('.home-lead, .hero-sub, .sub')),
    muted: ratio(document.querySelector('.muted')),
    footer: ratio(document.querySelector('footer p, .footer-desc, .footer'))
  };
})()"""

send("Page.enable")
send("Network.enable")
send("Runtime.enable")

# 先设登录态（会先加载一次首页）
send("Page.navigate", {"url": BASE + "/"})
pump(1.2)
ev("localStorage.setItem('userToken', %s)" % json.dumps(TOKEN))

results = {}
for name, path, needs_login in [("home", "/", False), ("list", "/list", True), ("login", "/login", False)]:
    events.clear()
    send("Page.navigate", {"url": BASE + path})
    pump(3.2)
    # 关掉自动弹出的公告，避免遮挡测量
    ev("(() => { const m=document.getElementById('noticeModal'); if(m) m.remove(); return true; })()")
    pump(0.3)
    results[name] = {
        "net": network_summary(),
        "perf": page_metrics(),
        "a11y": ev(A11Y),
        "contrast": ev(CONTRAST) if name == "home" else None
    }

# 响应式：在 /list 上切宽度
send("Page.navigate", {"url": BASE + "/list"})
pump(2.2)
ev("(() => { const m=document.getElementById('noticeModal'); if(m) m.remove(); return true; })()")

layout = {}
for w, h in [(1440, 1000), (1024, 800), (780, 900), (640, 900), (390, 844), (360, 780)]:
    send("Emulation.setDeviceMetricsOverride",
         {"width": w, "height": h, "deviceScaleFactor": 1, "mobile": w < 700})
    pump(0.5)
    layout[w] = ev("""(() => {
      const g = document.querySelector('#resourceGrid');
      const s = document.querySelector('.site-side');
      const t = document.querySelector('.topbar');
      const card = document.querySelector('#resourceGrid .card');
      const cols = g ? getComputedStyle(g).gridTemplateColumns.split(' ').filter(Boolean).length : 0;
      return {
        cols,
        cardW: card ? Math.round(card.getBoundingClientRect().width) : 0,
        scrollW: document.documentElement.scrollWidth,
        innerW: window.innerWidth,
        sidePos: s ? getComputedStyle(s).position : '',
        topbarH: t ? Math.round(t.getBoundingClientRect().height) : 0
      };
    })()""")

# 登录表单标签
send("Emulation.setDeviceMetricsOverride", {"width": 1440, "height": 1000, "deviceScaleFactor": 1, "mobile": False})
send("Page.navigate", {"url": BASE + "/login"})
pump(2.0)
login_form = ev("""(() => [...document.querySelectorAll('#authForm input')].map(i => {
  const lab = (i.id && document.querySelector('label[for="' + i.id + '"]')) || i.closest('label');
  return {id: i.id, type: i.type, hasLabel: !!lab, aria: i.getAttribute('aria-label'), autocomplete: i.getAttribute('autocomplete')};
}))()""")

print(json.dumps({"pages": results, "layout": layout, "loginForm": login_form},
                 ensure_ascii=False, indent=2))

try: chrome.kill()
except Exception: pass
try: srv.kill()
except Exception: pass
shutil.rmtree(tmp, ignore_errors=True)
