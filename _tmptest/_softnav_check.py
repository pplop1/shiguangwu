import json, os, shutil, socket, subprocess, tempfile, time
import requests, websocket
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE=r"C:/Users/32161/.workbuddy/binaries/node/versions/22.22.2-6/node.exe"; CHROME=r"C:/Program Files/Google/Chrome/Application/chrome.exe"
def fp():
    s=socket.socket(); s.bind(("127.0.0.1",0)); p=s.getsockname()[1]; s.close(); return p
tmp=tempfile.mkdtemp(prefix="softnav-"); data=os.path.join(tmp,"data"); shutil.copytree(os.path.join(ROOT,"data"),data)
port=fp(); env=dict(os.environ); env.update({"PORT":str(port),"DATA_DIR":data,"UPLOAD_DIR":os.path.join(tmp,"u"),"UPLOAD_URL_PREFIX":"/uploads"})
srv=subprocess.Popen([NODE,os.path.join(ROOT,"server","server.js")],cwd=ROOT,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
BASE="http://127.0.0.1:%d"%port
for _ in range(80):
    try:
        if requests.get(BASE+"/api/site",timeout=1).status_code==200: break
    except Exception: pass
    time.sleep(0.25)
tok=requests.post(BASE+"/api/auth/register",json={"username":"软导航用户","email":"soft@e.com","password":"preview123"},timeout=5).json()["data"]["token"]
cdp=fp(); prof=tempfile.mkdtemp(prefix="cdp-soft-")
ch=subprocess.Popen([CHROME,"--headless=new","--disable-gpu","--no-first-run","--remote-allow-origins=*","--hide-scrollbars",
 "--user-data-dir="+prof,"--remote-debugging-port=%d"%cdp,"--window-size=1440,1000",BASE],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
u=None
for _ in range(80):
    try:
        for t in requests.get("http://127.0.0.1:%d/json/list"%cdp,timeout=1).json():
            if t.get("type")=="page": u=t["webSocketDebuggerUrl"]; break
        if u: break
    except Exception: pass
    time.sleep(0.25)
ws=websocket.create_connection(u,suppress_origin=True,timeout=12); i=[0]; errs=[]
def pump(sec):
    end=time.time()+sec
    while time.time()<end:
        try:
            ws.settimeout(max(.05,end-time.time())); m=json.loads(ws.recv())
            if m.get("method")=="Runtime.exceptionThrown":
                errs.append(m.get("params",{}).get("exceptionDetails",{}).get("exception",{}).get("description") or m.get("params",{}).get("exceptionDetails",{}).get("text"))
            if m.get("method")=="Runtime.consoleAPICalled" and m.get("params",{}).get("type")=="error":
                errs.append(str(m.get("params",{}).get("args",[{}])[0].get("value")))
        except Exception: break
def send(m,pr=None,t=12):
    i[0]+=1; mid=i[0]; ws.settimeout(t); ws.send(json.dumps({"id":mid,"method":m,"params":pr or {}}))
    while True:
        msg=json.loads(ws.recv())
        if msg.get("id")==mid: return msg
        if msg.get("method")=="Runtime.exceptionThrown": errs.append(str(msg.get("params",{}).get("exceptionDetails",{}).get("text")))
def ev(e): return send("Runtime.evaluate",{"expression":e,"returnByValue":True,"userGesture":True}).get("result",{}).get("result",{}).get("value")
send("Page.enable"); send("Runtime.enable")
send("Page.navigate",{"url":BASE+"/"}); time.sleep(1.0)
ev("localStorage.setItem('userToken', %s)"%json.dumps(tok))
send("Page.reload"); time.sleep(2.0)
ev("window.__mark=1; window.__top=document.querySelector('.topbar');")
print("home:", ev("({url:location.pathname, title:document.title, side:document.querySelectorAll('.side-nav .nav-link').length})"))
ev("document.getElementById('navCenter').click()"); time.sleep(1.5)
print("list:", ev("""({url:location.pathname, mark:window.__mark, sameTop:window.__top===document.querySelector('.topbar'),
 side:document.querySelectorAll('.side-nav .nav-link').length,
 active:(document.querySelector('.nav-link.active .nav-label')||{}).textContent||'',
 toolbar:!!document.getElementById('categorySelect'), title:document.title,
 navEntries:performance.getEntriesByType('navigation').length})"""))
ev("document.querySelector('.side-nav .nav-link[href=\"/my\"]').click()"); time.sleep(1.5)
print("my:", ev("""({url:location.pathname, mark:window.__mark, sameTop:window.__top===document.querySelector('.topbar'),
 side:document.querySelectorAll('.side-nav .nav-link').length,
 active:(document.querySelector('.nav-link.active .nav-label')||{}).textContent||'',
 name:!!document.getElementById('myName'), title:document.title})"""))
ev("document.querySelector('.brand').click()"); time.sleep(1.2)
print("home2:", ev("""({url:location.pathname, mark:window.__mark, sameTop:window.__top===document.querySelector('.topbar'),
 side:document.querySelectorAll('.side-nav .nav-link').length, homeTitle:!!document.getElementById('homeTitle')})"""))
ev("document.querySelector('.home-cta').click()"); time.sleep(1.5)
print("list2:", ev("({url:location.pathname, mark:window.__mark, toolbar:!!document.getElementById('categorySelect')})"))
# 搜索
ev("window.SoftRouter.go('/list?keyword=4K')"); time.sleep(1.2)
print("search:", ev("({url:location.pathname+location.search, mark:window.__mark, keyword:document.getElementById('searchInput').value})"))
time.sleep(0.5)
print("errors:", errs[:5])
try: ch.kill()
except: pass
try: srv.kill()
except: pass
shutil.rmtree(tmp,ignore_errors=True)
