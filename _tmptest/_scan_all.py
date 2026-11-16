# -*- coding: utf-8 -*-
"""全站巡检：逐页抓 console 错误 / 未捕获异常 / 失败的请求"""
import json, os, shutil, socket, subprocess, sys, time, atexit
import requests, websocket

P = r"D:\项目\share"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
NODE = shutil.which("node")
TMP = os.path.join(P, "_tmptest", ".sc-data")
OUT = os.path.join(P, "_tmptest")

def fp():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

srv = proc = None
def clean():
    for x in (srv, proc):
        try:
            if x: x.kill()
        except Exception: pass
    shutil.rmtree(TMP, ignore_errors=True)
    shutil.rmtree(os.path.join(OUT, ".sc-chrome"), ignore_errors=True)
atexit.register(clean)
clean(); os.makedirs(TMP, exist_ok=True)
for n in os.listdir(os.path.join(P, "data")):
    f = os.path.join(P, "data", n)
    if os.path.isfile(f): shutil.copy2(f, os.path.join(TMP, n))
sp = os.path.join(TMP, "settings.json")
st = json.load(open(sp, encoding="utf-8"))
st.pop("adminPasswordHash", None); st.pop("adminPasswordEnc", None)
json.dump(st, open(sp, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

APP, CDP = fp(), fp(); B = "http://127.0.0.1:%d" % APP
env = dict(os.environ, PORT=str(APP), DATA_DIR=TMP); env.pop("OBFUSCATE", None)
srv = subprocess.Popen([NODE, os.path.join(P, "server", "server.js")], cwd=P, env=env,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
s = requests.Session(); s.trust_env = False
for _ in range(60):
    try:
        if s.get(B + "/health", timeout=1).ok: break
    except Exception: pass
    time.sleep(0.2)

utok = (s.post(B + "/api/auth/register", json={
    "username": "scuser", "email": "sc@e.com", "password": "Test-pass-123"},
    timeout=5).json().get("data") or {}).get("token", "")
atok = (s.post(B + "/api/login", json={"password": "admin123"}, timeout=5)
        .json().get("data") or {}).get("token", "")

prof = os.path.join(OUT, ".sc-chrome")
proc = subprocess.Popen([CHROME, "--headless=new", "--hide-scrollbars", "--no-first-run",
                         "--user-data-dir=" + prof, "--remote-debugging-port=%d" % CDP,
                         "--window-size=1440,900", B + "/"],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
ws_url = None
for _ in range(80):
    try:
        for t in s.get("http://127.0.0.1:%d/json/list" % CDP, timeout=1).json():
            if t.get("type") == "page": ws_url = t["webSocketDebuggerUrl"]; break
        if ws_url: break
    except Exception: pass
    time.sleep(0.25)

ws = websocket.create_connection(ws_url, suppress_origin=True, timeout=40)
_id = [0]
events = []

def send(m, p=None):
    _id[0] += 1; mid = _id[0]
    ws.send(json.dumps({"id": mid, "method": m, "params": p or {}}))
    while True:
        r = json.loads(ws.recv())
        meth = r.get("method")
        if meth == "Runtime.exceptionThrown":
            d = r["params"]["exceptionDetails"]
            events.append(("exception", (d.get("text") or "")[:120]))
        elif meth == "Runtime.consoleAPICalled" and r["params"].get("type") == "error":
            args = [a.get("value") or a.get("description") or "" for a in r["params"]["args"]]
            events.append(("console.error", str(args)[:160]))
        elif meth == "Network.responseReceived":
            resp = r["params"]["response"]
            if resp.get("status", 0) >= 400:
                events.append(("http", "%d %s" % (resp["status"], resp["url"].split("://")[-1][:90])))
        elif meth == "Network.loadingFailed":
            p2 = r["params"]
            events.append(("net-fail", str(p2.get("errorText"))[:80]))
        if r.get("id") == mid: return r

def ev(e):
    return send("Runtime.evaluate", {"expression": e, "awaitPromise": True,
                                     "returnByValue": True, "userGesture": True}
                ).get("result", {}).get("result", {}).get("value")

send("Page.enable"); send("Runtime.enable"); send("Network.enable"); time.sleep(1)

# 1) 未登录状态巡前台
pages = [("/", "首页"), ("/list", "全部资源"), ("/featured", "精选"), ("/group/general", "分组页"),
         ("/login", "登录页"), ("/mgr-9f2c7e", "后台入口")]
print("=== 未登录巡前台 ===")
for url, name in pages:
    events.clear()
    send("Page.navigate", {"url": B + url}); time.sleep(2.6)
    errs = [e for e in events if e[0] in ("exception", "console.error", "net-fail")]
    http = [e for e in events if e[0] == "http"]
    # 401/403 在未登录访问受保护页时是预期的
    http_bad = [h for h in http if not (h[1].startswith("401") or h[1].startswith("403"))]
    print("%-8s %-16s 异常:%d 失败请求:%d | %s" % (
        name, url, len(errs), len(http_bad),
        (errs[:1] + http_bad[:1]) or "无"))

# 2) 登录后巡前台
ev("localStorage.setItem('userToken', %s)" % json.dumps(utok))
print("\n=== 登录后巡前台 ===")
for url, name in [("/list", "全部资源"), ("/featured", "精选"), ("/group/general", "分组页"), ("/my", "我的中心")]:
    events.clear()
    send("Page.navigate", {"url": B + url}); time.sleep(2.8)
    errs = [e for e in events if e[0] in ("exception", "console.error", "net-fail")]
    http = [e for e in events if e[0] == "http"]
    print("%-8s %-16s 异常:%d 失败请求:%d | %s" % (
        name, url, len(errs), len(http), (errs[:1] + http[:1]) or "无"))

# 3) 后台：登录后巡主要分页
ev("localStorage.clear(); localStorage.setItem('adminToken', %s)" % json.dumps(atok))
send("Page.navigate", {"url": B + "/mgr-9f2c7e"}); time.sleep(3.2)
print("\n=== 后台 ===")
tabs = ["dashboard", "resources", "notice", "users", "footer", "audit", "backup", "categories", "netdisks"]
for tb in tabs:
    events.clear()
    ev("""(() => { const b=[...document.querySelectorAll('[data-page]')].find(x=>x.dataset.page==='%s'); if(b) b.click(); })()""" % tb)
    time.sleep(1.5)
    errs = [e for e in events if e[0] in ("exception", "console.error", "net-fail")]
    http = [e for e in events if e[0] == "http"]
    print("%-12s 异常:%d 失败请求:%d | %s" % (tb, len(errs), len(http), (errs[:1] + http[:1]) or "无"))
