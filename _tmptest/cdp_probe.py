import os, sys, json, time, socket, subprocess, tempfile, threading
import websocket, requests

PY = sys.executable
CHROME = None
for p in [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
          r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"]:
    if os.path.isfile(p):
        CHROME = p
        break
print("CHROME:", CHROME)

URL = "http://127.0.0.1:3000/mgr-9f2c7e"
PW = "admin123"

def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p

port = free_port()
ud = tempfile.mkdtemp(prefix="cdp_")
proc = subprocess.Popen([CHROME, "--headless=new", "--disable-gpu", "--no-first-run",
    "--no-default-browser-check", "--remote-allow-origins=*",
    "--user-data-dir=" + ud, "--remote-debugging-port=" + str(port), "about:blank"],
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

# wait for /json/list
ws_url = None
for _ in range(50):
    try:
        r = requests.get("http://127.0.0.1:%d/json/list" % port, timeout=1)
        targets = r.json()
        for t in targets:
            if t.get("type") == "page":
                ws_url = t["webSocketDebuggerUrl"]
                break
        if ws_url:
            break
    except Exception as e:
        time.sleep(0.2)
if not ws_url:
    print("NO WS URL")
    proc.terminate()
    sys.exit(1)
print("WS:", ws_url)

ws = websocket.create_connection(ws_url, suppress_origin=True)
ws.settimeout(20)

events = []
lock = threading.Lock()
_msg_id = 0

def send(method, params=None):
    global _msg_id
    _msg_id += 1
    msg = {"id": _msg_id, "method": method, "params": params or {}}
    ws.send(json.dumps(msg))
    return _msg_id

def reader():
    while True:
        try:
            raw = ws.recv()
        except Exception:
            break
        try:
            m = json.loads(raw)
        except Exception:
            continue
        with lock:
            events.append(m)

t = threading.Thread(target=reader, daemon=True)
t.start()

def wait_for(id_, timeout=15):
    end = time.time() + timeout
    while time.time() < end:
        with lock:
            for m in events:
                if m.get("id") == id_:
                    return m
        time.sleep(0.05)
    return None

# enable + error capture
send("Runtime.enable")
send("Page.enable")
send("Network.enable")
# inject error collector before navigation
send("Page.addScriptToEvaluateOnNewDocument", {
    "source": """
      window.__errs = [];
      addEventListener('error', function(e){
        window.__errs.push('ERROR: ' + (e.message||'') + ' @ ' + (e.filename||'') + ':' + (e.lineno||''));
      });
      addEventListener('unhandledrejection', function(e){
        var r = e.reason; window.__errs.push('REJECT: ' + (r && (r.stack||r.message) || r));
      });
    """
})
send("Page.navigate", {"url": URL})

time.sleep(3)

def evaluate(expr):
    rid = send("Runtime.evaluate", {"expression": expr, "returnByValue": True,
        "awaitPromise": True, "userGesture": True})
    m = wait_for(rid, 15)
    if not m:
        return {"error": "no response"}
    if "result" in m and "result" in m["result"]:
        return m["result"]["result"]
    return m.get("result", {})

state1 = evaluate("""(function(){
  var r = {errs: window.__errs||[], ready: document.readyState};
  r.boot = document.documentElement.getAttribute('data-boot');
  r.loginHidden = document.getElementById('loginView').hidden;
  r.panelHidden = document.getElementById('panelView').hidden;
  r.loginTitle = (document.getElementById('loginTitle')||{}).textContent;
  r.auditTab = !!document.querySelector('#adminPages .page-tab[data-page=\"audit\"]');
  return r;
})()""")
print("=== STATE AFTER LOAD ===")
print(json.dumps(state1, ensure_ascii=False, indent=2))

# now attempt login
evaluate("""(function(){
  var el = document.getElementById('passwordInput');
  el.value = %r;
  document.getElementById('loginForm').dispatchEvent(new Event('submit', {cancelable:true, bubbles:true}));
})()""" % PW)
time.sleep(3)

state2 = evaluate("""(function(){
  var r = {errs: window.__errs||[]};
  r.loginHidden = document.getElementById('loginView').hidden;
  r.panelHidden = document.getElementById('panelView').hidden;
  r.dashStatsLen = (document.getElementById('dashStats')||{}).innerHTML ? document.getElementById('dashStats').innerHTML.length : -1;
  r.dashStatsText = (document.getElementById('dashStats')||{}).textContent ? document.getElementById('dashStats').textContent.slice(0,120) : '';
  r.dashUsersLen = (document.getElementById('dashUsers')||{}).innerHTML ? document.getElementById('dashUsers').innerHTML.length : -1;
  return r;
})()""")
print("=== STATE AFTER LOGIN ===")
print(json.dumps(state2, ensure_ascii=False, indent=2))

# navigate to audit page and capture errors
evaluate("""(function(){
  var tab = document.querySelector('#adminPages .page-tab[data-page=\"audit\"]');
  if (tab) tab.click();
})()""")
time.sleep(2)
state3 = evaluate("""(function(){
  var r = {errs: window.__errs||[]};
  r.auditPageHidden = document.getElementById('pageAudit').hidden;
  r.auditBodyLen = document.getElementById('auditBody').innerHTML.length;
  r.auditBodyText = document.getElementById('auditBody').textContent.slice(0,200);
  r.auditCount = (document.getElementById('auditCount')||{}).textContent;
  return r;
})()""")
print("=== STATE ON AUDIT PAGE ===")
print(json.dumps(state3, ensure_ascii=False, indent=2))

ws.close()
proc.terminate()
print("DONE")
