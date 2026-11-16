import base64, json, os, shutil, socket, subprocess, time, atexit
import requests, websocket
PROJECT = r"D:\项目\share"; CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
NODE = shutil.which("node"); TMP = os.path.join(PROJECT, "_tmptest", ".q-data")
def fp():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p
AP, CP = fp(), fp(); BASE = "http://127.0.0.1:%d" % AP
srv = proc = None
def clean():
    for p in (srv, proc):
        try:
            if p: p.kill()
        except Exception: pass
    shutil.rmtree(TMP, ignore_errors=True); shutil.rmtree(os.path.join(PROJECT, "_tmptest", ".q-chrome"), ignore_errors=True)
atexit.register(clean)
clean(); os.makedirs(TMP, exist_ok=True)
for n in os.listdir(os.path.join(PROJECT, "data")):
    f = os.path.join(PROJECT, "data", n)
    if os.path.isfile(f): shutil.copy2(f, os.path.join(TMP, n))
srv = subprocess.Popen([NODE, os.path.join(PROJECT, "server", "server.js")], cwd=PROJECT,
    env=dict(os.environ, OBFUSCATE="0", PORT=str(AP), DATA_DIR=TMP), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
s = requests.Session(); s.trust_env = False
for _ in range(80):
    try:
        if s.get(BASE + "/health", timeout=1).ok: break
    except Exception: pass
    time.sleep(0.2)
tok = (s.post(BASE + "/api/auth/register", json={"username":"q1","email":"q1@e.com","password":"Test-pass-123"}, timeout=5).json().get("data") or {}).get("token","")
prof = os.path.join(PROJECT, "_tmptest", ".q-chrome")
proc = subprocess.Popen([CHROME, "--headless=new", "--no-first-run", "--user-data-dir="+prof,
    "--remote-debugging-port=%d" % CP, "--window-size=400,900", BASE], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
u = None
for _ in range(80):
    try:
        for t in s.get("http://127.0.0.1:%d/json/list" % CP, timeout=1).json():
            if t.get("type") == "page" and t.get("url","").startswith(BASE): u = t["webSocketDebuggerUrl"]; break
        if u: break
    except Exception: pass
    time.sleep(0.25)
ws = websocket.create_connection(u, suppress_origin=True, timeout=30); i = [0]
def send(m, p=None):
    i[0] += 1; mid = i[0]; ws.send(json.dumps({"id": mid, "method": m, "params": p or {}}))
    while True:
        r = json.loads(ws.recv())
        if r.get("id") == mid: return r
def ev(e):
    return send("Runtime.evaluate", {"expression": e, "awaitPromise": True, "returnByValue": True, "userGesture": True}).get("result",{}).get("result",{}).get("value")
send("Page.enable"); send("Runtime.enable"); time.sleep(1)
ev("localStorage.setItem('userToken', %s)" % json.dumps(tok))
send("Page.navigate", {"url": BASE + "/list"}); time.sleep(3)
ev("""(() => { const b=[...document.querySelectorAll('#noticeModal button')].find(x=>x.textContent.trim()==='我知道了'); if(b) b.click(); })()""")
time.sleep(0.5)
ev("""(() => { const b=[...document.querySelectorAll('#noticeModal button')].find(x=>x.textContent.trim()==='我知道了'); if(b) b.click(); })()""")
time.sleep(0.5)
send("Emulation.setDeviceMetricsOverride", {"width": 390, "height": 844, "deviceScaleFactor": 2, "mobile": True})
time.sleep(0.8)
_d = send("Page.captureScreenshot", {"format": "png"}).get("result", {}).get("data")
if _d: open(os.path.join(PROJECT, "_tmptest", "rsp-filters-390.png"), "wb").write(base64.b64decode(_d))
_d = send("Page.captureScreenshot", {"format": "png"}).get("result", {}).get("data")
if _d: open(os.path.join(PROJECT, "_tmptest", "rsp-filters-390.png"), "wb").write(base64.b64decode(_d))
print(json.dumps(ev("""(() => {
  const tr = document.querySelector('.toolbar-right');
  const vt = document.querySelector('.view-toggle');
  const sel = [...document.querySelectorAll('.toolbar-right .select-wrap select')];
  const r = vt ? vt.getBoundingClientRect() : null;
  return {
    display: tr ? getComputedStyle(tr).display : null,
    cols: tr ? getComputedStyle(tr).gridTemplateColumns : null,
    selects: sel.length,
    selectTops: sel.map(s => Math.round(s.getBoundingClientRect().top)),
    vtVisible: r ? (r.width > 0 && r.right <= window.innerWidth + 1 && r.bottom <= window.innerHeight) : false,
    vtRect: r ? {x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height)} : null,
    vw: window.innerWidth
  };
})()"""), ensure_ascii=False, indent=1))
