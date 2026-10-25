import os, sys, json, time, socket, subprocess, tempfile, threading
import websocket, requests

CHROME = None
for p in [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
          r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"]:
    if os.path.isfile(p):
        CHROME = p; break
URL = "http://127.0.0.1:3000/mgr-9f2c7e"
PW = "admin123"

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

port = free_port(); ud = tempfile.mkdtemp(prefix="cdp_")
proc = subprocess.Popen([CHROME, "--headless=new", "--disable-gpu", "--no-first-run",
    "--no-default-browser-check", "--remote-allow-origins=*",
    "--user-data-dir=" + ud, "--remote-debugging-port=" + str(port), "about:blank"],
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

ws_url = None
for _ in range(50):
    try:
        targets = requests.get("http://127.0.0.1:%d/json/list" % port, timeout=1).json()
        for t in targets:
            if t.get("type") == "page": ws_url = t["webSocketDebuggerUrl"]; break
        if ws_url: break
    except Exception: time.sleep(0.2)
ws = websocket.create_connection(ws_url, suppress_origin=True); ws.settimeout(20)
events = []; lock = threading.Lock(); _id = 0
def send(m, p=None):
    global _id; _id += 1; ws.send(json.dumps({"id": _id, "method": m, "params": p or {}})); return _id
def reader():
    while True:
        try: raw = ws.recv()
        except Exception: break
        try: events.append(json.loads(raw))
        except Exception: continue
threading.Thread(target=reader, daemon=True).start()
def wait(i, t=15):
    end = time.time()+t
    while time.time() < end:
        with lock:
            for m in events:
                if m.get("id") == i: return m
        time.sleep(0.05)
    return None
send("Runtime.enable"); send("Page.enable")
send("Page.addScriptToEvaluateOnNewDocument", {"source": """
  window.__errs=[];
  addEventListener('error',e=>window.__errs.push('ERROR: '+(e.message||'')+' @ '+(e.filename||'')+':'+(e.lineno||'')));
  addEventListener('unhandledrejection',e=>{var r=e.reason;window.__errs.push('REJECT: '+(r&&(r.stack||r.message)||r));});
"""})
send("Page.navigate", {"url": URL}); time.sleep(3)
def ev(expr):
    r = send("Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": True, "userGesture": True})
    m = wait(r, 15)
    if not m: return {"error": "no response"}
    return m.get("result", {}).get("result", {})
ev("""(function(){var e=document.getElementById('passwordInput');e.value=%r;document.getElementById('loginForm').dispatchEvent(new Event('submit',{cancelable:true,bubbles:true}));})()""" % PW)
time.sleep(2)

tabs = ["dashboard","notice","resources","users","admins","categories","footer","audit"]
report = {}
for page in tabs:
    ev("""(function(){var t=document.querySelector('#adminPages .page-tab[data-page="%s"]');if(t&&!t.hidden)t.click();})()""" % page)
    time.sleep(1.2)
    info = ev("""(function(){
      var p=document.getElementById('page%s');
      var hidden = p? p.hidden : 'NO-ELEMENT';
      var errs = (window.__errs||[]).slice();
      var extra = {};
      if('%s'==='resources') extra.rows=(document.getElementById('tableBody')||{}).children?document.getElementById('tableBody').children.length:-1;
      if('%s'==='users') extra.rows=(document.getElementById('userTableBody')||{}).children?document.getElementById('userTableBody').children.length:-1;
      if('%s'==='admins') extra.admins=(document.getElementById('adminList')||{}).innerHTML?document.getElementById('adminList').innerHTML.length:-1;
      if('%s'==='categories') extra.cats=(document.getElementById('catList')||{}).innerHTML?document.getElementById('catList').innerHTML.length:-1;
      if('%s'==='notice') extra.notices=(document.getElementById('noticeList')||{}).innerHTML?document.getElementById('noticeList').innerHTML.length:-1;
      if('%s'==='audit') extra.records=(document.getElementById('auditBody')||{}).children?document.getElementById('auditBody').children.length:-1;
      return {page:'%s', hidden:hidden, errs:errs, extra:extra};
    })()""" % (page, page, page, page, page, page, page, page))
    val = info.get("value", {})
    report[page] = {"hidden": val.get("hidden"), "errs": val.get("errs"), "extra": val.get("extra")}

print(json.dumps(report, ensure_ascii=False, indent=2))
ws.close(); proc.terminate()
print("DONE")
