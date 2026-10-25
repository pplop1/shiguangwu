import os, sys, json, time, socket, subprocess, tempfile, threading
import websocket, requests

CHROME = None
for p in [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
          r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"]:
    if os.path.isfile(p): CHROME = p; break
PW = "admin123"

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

_id = 0

def run(url, label, do_login, seed=None):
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
    events = []; lock = threading.Lock()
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
    send("Runtime.enable"); send("Page.enable"); send("Input.enable")
    send("Page.setViewport", {"width": 1366, "height": 900, "deviceScaleFactor": 1})
    if seed:
        send("Page.addScriptToEvaluateOnNewDocument", {"source": "localStorage.setItem(%r,%r);" % (seed + "Token", PW if seed == "owner" else "")})
    send("Page.addScriptToEvaluateOnNewDocument", {"source": """
      window.__errs=[];
      addEventListener('error',e=>window.__errs.push('ERR: '+(e.message||'')+' @ '+(e.filename||'')+':'+(e.lineno||'')));
      addEventListener('unhandledrejection',e=>{var r=e.reason;window.__errs.push('REJ: '+(r&&(r.stack||r.message)||r));});
    """})
    send("Page.navigate", {"url": url}); time.sleep(2.5)

    # overlay diagnostics
    diag = ev("""(function(){
      function topAt(x,y){var el=document.elementFromPoint(x,y);return el?(el.id||el.className||el.tagName):'null';}
      var r = {errs: window.__errs||[], boot: document.documentElement.getAttribute('data-boot'),
               loginHidden: document.getElementById('loginView').hidden, panelHidden: document.getElementById('panelView').hidden,
               innerW: innerWidth, innerH: innerHeight};
      var cx=innerWidth/2, cy=innerHeight/2;
      r.centerTop = topAt(cx,cy);
      r.bigOverlays = [];
      document.querySelectorAll('*').forEach(function(el){
        var cs=getComputedStyle(el); var b=el.getBoundingClientRect();
        if((cs.position==='fixed'||cs.position==='absolute') && b.width>innerWidth*0.8 && b.height>innerHeight*0.8 && cs.zIndex!=='auto' && cs.display!=='none' && cs.visibility!=='hidden'){
          r.bigOverlays.push((el.id||el.className)+' z='+cs.zIndex);
        }
      });
      return r;
    })()""")
    print("["+label+"] LOAD DIAG:", json.dumps(diag.get("value", diag), ensure_ascii=False))

    if seed:
        # 已登录：页面应直接进面板，测导航标签能否点动
        time.sleep(1.5)
        pan = ev("""(function(){return {panelHidden: document.getElementById('panelView').hidden, loginHidden: document.getElementById('loginView').hidden, boot: document.documentElement.getAttribute('data-boot'), errs: window.__errs||[]};})()""")
        print("["+label+"] LOGGED-IN state:", json.dumps(pan.get("value", pan), ensure_ascii=False))
        rect = ev("""(function(){var b=document.querySelector('#adminPages .page-tab[data-page="resources"]');if(!b)return {none:true};var r=b.getBoundingClientRect();return {x:r.left+r.width/2,y:r.top+r.height/2};})()""")
        rv = rect.get("value", {})
        if rv.get("none"):
            print("["+label+"] resources tab NOT FOUND")
        else:
            x, y = rv["x"], rv["y"]
            top = ev("""(function(){var el=document.elementFromPoint(%f,%f);return el?(el.id||el.className||el.tagName):'null';})()""" % (x, y))
            print("["+label+"] resources tab at (%.0f,%.0f) topElement=%s" % (x, y, top.get("value")))
            send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y, "button": "none"})
            send("Input.dispatchMouseEvent", {"type": "mousePressed", "x": x, "y": y, "button": "left"})
            send("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": x, "y": y, "button": "left"})
            time.sleep(1.5)
            after = ev("""(function(){return {resHidden: document.getElementById('pageResources').hidden, dashHidden: document.getElementById('pageDashboard').hidden, errs: window.__errs||[]};})()""")
            print("["+label+"] AFTER nav click:", json.dumps(after.get("value", after), ensure_ascii=False))
    else:
        # 全新登录流程：用真实坐标点击登录按钮
        if do_login == "owner":
            ev("""(function(){var e=document.getElementById('passwordInput');e.value=%r;e.dispatchEvent(new Event('input',{bubbles:true}));})()""" % PW)
            btn = "loginBtn"
        else:
            ev("""(function(){var t=document.querySelector('.auth-tab[data-login=\"staff\"]');if(t)t.click();})()""")
            ev("""(function(){var a=document.getElementById('staffAccount');if(a){a.value='__nonexistent__';a.dispatchEvent(new Event('input',{bubbles:true}));}var p=document.getElementById('staffPassword');if(p){p.value='x';p.dispatchEvent(new Event('input',{bubbles:true}));}})()""")
            btn = "staffLoginBtn"
        rect = ev("""(function(){var b=document.getElementById(%r);if(!b)return {none:true};var r=b.getBoundingClientRect();return {x:r.left+r.width/2,y:r.top+r.height/2,w:r.width,h:r.height};})()""" % btn)
        rv = rect.get("value", {})
        if rv.get("none"):
            print("["+label+"] submit button %s NOT FOUND" % btn)
        else:
            x, y = rv["x"], rv["y"]
            top = ev("""(function(){var el=document.elementFromPoint(%f,%f);return el?(el.id||el.className||el.tagName):'null';})()""" % (x, y))
            print("["+label+"] btn %s at (%.0f,%.0f) topElement=%s" % (btn, x, y, top.get("value")))
            send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y, "button": "none"})
            send("Input.dispatchMouseEvent", {"type": "mousePressed", "x": x, "y": y, "button": "left"})
            send("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": x, "y": y, "button": "left"})
            time.sleep(2.5)
            after = ev("""(function(){return {panelHidden: document.getElementById('panelView').hidden, loginHidden: document.getElementById('loginView').hidden, toast:(document.getElementById('toast')||{}).textContent, errs: window.__errs||[]};})()""")
            print("["+label+"] AFTER REAL CLICK:", json.dumps(after.get("value", after), ensure_ascii=False))
    ws.close(); proc.terminate()

run("http://127.0.0.1:3000/mgr-9f2c7e", "OWNER", "owner")
run("http://127.0.0.1:3000/staff-x3k9d2", "STAFF", "staff")
run("http://127.0.0.1:3000/mgr-9f2c7e", "OWNER-LOGGEDIN", "owner", seed="owner")
print("DONE")
