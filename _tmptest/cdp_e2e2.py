import os, sys, json, time, socket, subprocess, tempfile, threading
import websocket, requests

CHROME = None
for p in [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
          r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"]:
    if os.path.isfile(p): CHROME = p; break

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

_id = 0

def run(url, label, kind):
    port = free_port(); ud = tempfile.mkdtemp(prefix="cdp_")
    proc = subprocess.Popen([CHROME, "--headless=new", "--disable-gpu", "--no-first-run",
        "--no-default-browser-check", "--remote-allow-origins=*", "--window-size=1366,900",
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
    def ev(expr):
        r = send("Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": True, "userGesture": True})
        m = wait(r, 15); return m.get("result", {}).get("result", {}) if m else {"error": "no resp"}
    send("Runtime.enable"); send("Page.enable")
    send("Page.addScriptToEvaluateOnNewDocument", {"source": """
      window.__errs=[];
      addEventListener('error',e=>window.__errs.push('ERR: '+(e.message||'')));
      addEventListener('unhandledrejection',e=>{var r=e.reason;window.__errs.push('REJ: '+(r&&(r.stack||r.message)||r));});
    """})
    send("Page.navigate", {"url": url}); time.sleep(2.5)

    # login via DOM
    if kind == "owner":
        ev("""(function(){var e=document.getElementById('passwordInput');e.value='admin123';document.getElementById('loginForm').dispatchEvent(new Event('submit',{cancelable:true,bubbles:true}));})()""")
    else:
        ev("""(function(){var t=document.querySelector('.auth-tab[data-login=\"staff\"]');if(t)t.click();var a=document.getElementById('staffAccount');a.value='e2etest';a.dispatchEvent(new Event('input',{bubbles:true}));var p=document.getElementById('staffPassword');p.value='e2epass123';p.dispatchEvent(new Event('input',{bubbles:true}));document.getElementById('staffForm').dispatchEvent(new Event('submit',{cancelable:true,bubbles:true}));})()""")
    time.sleep(2.5)
    loggedin = ev("""(function(){return {panelHidden: document.getElementById('panelView').hidden, loginHidden: document.getElementById('loginView').hidden, errs: window.__errs||[]};})()""")
    print("["+label+"] LOGIN:", json.dumps(loggedin.get("value", loggedin), ensure_ascii=False))

    # click every visible nav tab, record page shown + errors
    tabs = ev("""(function(){return Array.from(document.querySelectorAll('#adminPages .page-tab')).filter(function(t){return !t.hidden && getComputedStyle(t).display!=='none';}).map(function(t){return t.getAttribute('data-page');});})()""")
    tablist = tabs.get("value", []) if isinstance(tabs.get("value"), list) else []
    report = {}
    for page in tablist:
        ev("""(function(){var t=document.querySelector('#adminPages .page-tab[data-page="%s"]');if(t&&!t.hidden)t.click();})()""" % page)
        time.sleep(1.0)
        info = ev("""(function(){
          var sec=document.getElementById('page%s');
          var hidden = sec? sec.hidden : 'NO-EL';
          var errs = (window.__errs||[]).slice();
          var len=0;
          if('%s'==='resources') len=(document.getElementById('tableBody')||{}).children?document.getElementById('tableBody').children.length:0;
          if('%s'==='audit') len=(document.getElementById('auditBody')||{}).children?document.getElementById('auditBody').children.length:0;
          return {page:'%s', hidden:hidden, errs:errs, len:len};
        })()""" % (page, page, page, page))
        iv = info.get("value", {})
        report[page] = {"hidden": iv.get("hidden"), "errs": iv.get("errs"), "len": iv.get("len")}
    print("["+label+"] PAGES:", json.dumps(report, ensure_ascii=False))
    ws.close(); proc.terminate()

run("http://127.0.0.1:3000/mgr-9f2c7e", "OWNER", "owner")
run("http://127.0.0.1:3000/staff-x3k9d2", "STAFF", "staff")
print("DONE")
