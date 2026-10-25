# -*- coding: utf-8 -*-
"""只读诊断：登录后列出后台所有 .stat-card b 的顺序与内容，确认统计 esp 断言取错没"""
import os, json, time, socket, subprocess, tempfile, threading
import websocket, requests

CHROME = None
for p in [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
          r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"]:
    if os.path.isfile(p): CHROME = p; break

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close(); return port

port = free_port(); ud = tempfile.mkdtemp(prefix="cdp_diag_")
proc = subprocess.Popen([CHROME, "--headless=new", "--disable-gpu", "--no-first-run",
    "--no-default-browser-check", "--remote-allow-origins=*", "--window-size=1366,900",
    "--user-data-dir=" + ud, "--remote-debugging-port=" + str(port), "about:blank"],
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

ws_url = None
for _ in range(50):
    try:
        tg = requests.get("http://127.0.0.1:%d/json/list" % port, timeout=1).json()
        for t in tg:
            if t.get("type") == "page": ws_url = t["webSocketDebuggerUrl"]; break
        if ws_url: break
    except Exception: time.sleep(0.2)

ws = websocket.create_connection(ws_url, suppress_origin=True); ws.settimeout(25)
events = []
threading.Thread(target=lambda: [events.append(json.loads(ws.recv())) for _ in iter(lambda: True, None)] if False else None, daemon=True).start()
def reader():
    while True:
        try: events.append(json.loads(ws.recv()))
        except Exception: break
threading.Thread(target=reader, daemon=True).start()

c = [0]
def send(m, p=None):
    c[0] += 1; ws.send(json.dumps({"id": c[0], "method": m, "params": p or {}})); return c[0]
def wait(i, t=20):
    end = time.time() + t
    while time.time() < end:
        for m in list(events):
            if m.get("id") == i: return m
        time.sleep(0.05)
    return None
def ev(expr):
    i = send("Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": True, "userGesture": True})
    m = wait(i)
    if not m: return {"error": "no resp"}
    r = m.get("result", {}).get("result", {})
    if r.get("subtype") == "error": return {"error": r.get("description", str(r))}
    return r.get("value")

send("Runtime.enable"); send("Page.enable")
send("Page.navigate", {"url": "http://localhost:3000/mgr-9f2c7e"}); time.sleep(2.5)
ev("(function(){var e=document.getElementById('passwordInput');e.value='admin123';"
   "document.getElementById('loginForm').dispatchEvent(new Event('submit',{cancelable:true,bubbles:true}));})()")
time.sleep(2.5)

print("=== 所有 .stat-card 的顺序（含所在页/容器 id）===")
print(ev("""JSON.stringify([...document.querySelectorAll('.stat-card')].map(function(el,i){
  var host = el.closest('[id]'); var pageSec = el.closest('section[id],div[id]');
  return { i: i, b: (el.querySelector('b')||{}).textContent, parent: host ? host.id : '?',
           page: (function(){ var s=el.closest('.admin-page'); return s? s.id : '?'; })() };
}), null, 1)"""))
print("=== #statRow 里有几个 .stat-card ===")
print(ev("document.querySelectorAll('#statRow .stat-card').length"))
print("=== #dashStats 里有几个 ===")
print(ev("document.querySelectorAll('#dashStats .stat-card').length"))
try: proc.kill()
except Exception: pass
