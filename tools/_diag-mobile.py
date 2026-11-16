# -*- coding: utf-8 -*-
"""诊断：手机端顶栏横向溢出（临时排查脚本）"""
import subprocess, tempfile, time, json, os, base64, shutil, socket, atexit, sys
import requests, websocket

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PROJECT = r"D:\项目\share"
REAL_DATA = os.path.join(PROJECT, "data")
TMP_DATA = os.path.join(PROJECT, "tools", ".diag-data")
NODE = r"C:\Users\32161\.workbuddy\binaries\node\versions\22.22.2-3\node.exe"


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


APP_PORT, CDP_PORT = free_port(), free_port()
BASE = "http://127.0.0.1:%d" % APP_PORT
srv = proc = None


def cleanup():
    for p in (srv, proc):
        if p:
            try:
                p.kill()
            except Exception:
                pass
    shutil.rmtree(TMP_DATA, ignore_errors=True)


atexit.register(cleanup)
shutil.rmtree(TMP_DATA, ignore_errors=True)
shutil.copytree(REAL_DATA, TMP_DATA)

srv = subprocess.Popen([NODE, os.path.join(PROJECT, "server", "server.js")], cwd=PROJECT,
                       env=dict(os.environ, OBFUSCATE="0", PORT=str(APP_PORT), DATA_DIR=TMP_DATA),
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
for _ in range(40):
    try:
        if requests.get(BASE + "/api/site", timeout=1).status_code == 200:
            break
    except Exception:
        time.sleep(0.25)

profile = tempfile.mkdtemp(prefix="cdp-diag-")
proc = subprocess.Popen([CHROME, "--headless=new", "--disable-gpu", "--no-first-run",
                         "--no-default-browser-check", "--remote-allow-origins=*",
                         "--disable-background-timer-throttling", "--disable-renderer-backgrounding",
                         "--user-data-dir=" + profile, "--remote-debugging-port=%d" % CDP_PORT,
                         "--window-size=390,844", "--hide-scrollbars", BASE],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

ws_url = None
for _ in range(80):
    try:
        for t in requests.get("http://127.0.0.1:%d/json/list" % CDP_PORT, timeout=1).json():
            if t.get("type") == "page" and t.get("url", "").startswith(BASE):
                ws_url = t["webSocketDebuggerUrl"]; break
        if ws_url:
            break
    except Exception:
        pass
    time.sleep(0.25)

ws = websocket.create_connection(ws_url, suppress_origin=True, timeout=30)
_id = [0]


def send(m, p=None):
    _id[0] += 1
    ws.send(json.dumps({"id": _id[0], "method": m, "params": p or {}}))
    while True:
        r = json.loads(ws.recv())
        if r.get("id") == _id[0]:
            return r


def ev(e):
    r = send("Runtime.evaluate", {"expression": e, "awaitPromise": True,
                                  "returnByValue": True, "userGesture": True})
    return r.get("result", {}).get("result", {}).get("value")


send("Runtime.enable"); send("Page.enable")
send("Emulation.setDeviceMetricsOverride", {"width": 390, "height": 844, "deviceScaleFactor": 2, "mobile": True})
time.sleep(1.5)
send("Page.navigate", {"url": BASE + "/"})
time.sleep(2.5)

print("origin =", ev("location.origin"), "| 期望", BASE)
print("window.innerWidth =", ev("window.innerWidth"))
print("scrollWidth =", ev("document.documentElement.scrollWidth"))
print()

# 找出所有超出视口右边界的元素
out = ev("""(() => {
  const vw = document.documentElement.clientWidth;
  const bad = [];
  document.querySelectorAll('*').forEach(el => {
    const r = el.getBoundingClientRect();
    if (r.width === 0) return;
    if (r.right > vw + 0.5 || r.left < -0.5) {
      bad.push({
        tag: el.tagName.toLowerCase(),
        cls: (el.className && typeof el.className === 'string') ? el.className : '',
        id: el.id || '',
        left: Math.round(r.left), right: Math.round(r.right), w: Math.round(r.width),
        over: Math.round(r.right - vw)
      });
    }
  });
  return bad.slice(0, 25);
})()""")
print("=== 超出视口的元素 ===")
for b in (out or []):
    print("  %-8s %-28s %-16s left=%-5s right=%-5s w=%-5s 超出=%s" %
          (b["tag"], b["cls"][:28], b["id"], b["left"], b["right"], b["w"], b["over"]))

print()
print("=== 顶栏内部布局 ===")
bar = ev("""(() => {
  const parts = ['.topbar-inner', '.brand', '.search-wrap', '.search-box', '.search-submit', '.topbar-actions', '#themeBtn'];
  const vw = document.documentElement.clientWidth;
  return parts.map(s => {
    const el = document.querySelector(s);
    if (!el) return { sel: s, missing: true };
    const r = el.getBoundingClientRect();
    return { sel: s, left: Math.round(r.left), right: Math.round(r.right), w: Math.round(r.width), over: Math.round(r.right - vw) };
  });
})()""")
for p in (bar or []):
    if p.get("missing"):
        print("  %-18s （不存在）" % p["sel"])
    else:
        print("  %-18s left=%-5s right=%-5s w=%-5s 超出=%s" % (p["sel"], p["left"], p["right"], p["w"], p["over"]))

ws.close()
cleanup()
