import json, os, shutil, socket, subprocess, tempfile, time
import requests, websocket

ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE=r"C:/Users/32161/.workbuddy/binaries/node/versions/22.22.2-6/node.exe"
CHROME=r"C:/Program Files/Google/Chrome/Application/chrome.exe"
def fp():
    s=socket.socket(); s.bind(("127.0.0.1",0)); p=s.getsockname()[1]; s.close(); return p
tmp=tempfile.mkdtemp(prefix="perf-cls-"); data=os.path.join(tmp,"data"); shutil.copytree(os.path.join(ROOT,"data"),data)
port=fp(); env=dict(os.environ); env.update({"PORT":str(port),"DATA_DIR":data,"UPLOAD_DIR":os.path.join(tmp,"uploads"),"UPLOAD_URL_PREFIX":"/uploads"})
srv=subprocess.Popen([NODE,os.path.join(ROOT,"server","server.js")],cwd=ROOT,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
BASE="http://127.0.0.1:%d"%port
for _ in range(80):
    try:
        if requests.get(BASE+"/api/site",timeout=1).status_code==200: break
    except Exception: pass
    time.sleep(0.25)
u="cls"+str(int(time.time()))[-5:]
tok=requests.post(BASE+"/api/auth/register",json={"username":u,"email":u+"@e.com","password":"audit1234"},timeout=5).json()["data"]["token"]
cdp=fp(); prof=tempfile.mkdtemp(prefix="cdp-cls-")
ch=subprocess.Popen([CHROME,"--headless=new","--disable-gpu","--no-first-run","--remote-allow-origins=*","--hide-scrollbars",
 "--user-data-dir="+prof,"--remote-debugging-port=%d"%cdp,"--window-size=1440,1000",BASE],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
uurl=None
for _ in range(80):
    try:
        for t in requests.get("http://127.0.0.1:%d/json/list"%cdp,timeout=1).json():
            if t.get("type")=="page": uurl=t["webSocketDebuggerUrl"]; break
        if uurl: break
    except Exception: pass
    time.sleep(0.25)
ws=websocket.create_connection(uurl,suppress_origin=True,timeout=12); i=[0]; events=[]
def pump(sec):
    end=time.time()+sec
    while time.time()<end:
        try:
            ws.settimeout(max(.05,end-time.time())); m=json.loads(ws.recv())
            if not m.get("id"): events.append(m)
        except Exception: break
def send(m,p=None,t=12):
    i[0]+=1; mid=i[0]; ws.settimeout(t); ws.send(json.dumps({"id":mid,"method":m,"params":p or {}}))
    while True:
        msg=json.loads(ws.recv())
        if msg.get("id")==mid: return msg
        events.append(msg)
def ev(e): return send("Runtime.evaluate",{"expression":e,"returnByValue":True,"userGesture":True}).get("result",{}).get("result",{}).get("value")
def bytes_total():
    types={}
    for e in events:
        if e.get("method")=="Network.responseReceived": types[e["params"]["requestId"]]=e["params"]["type"]
    total=0; n=0
    for e in events:
        if e.get("method")=="Network.loadingFinished":
            total+=e["params"].get("encodedDataLength") or 0; n+=1
    return round(total/1024,1), n
send("Page.enable"); send("Network.enable")
send("Page.addScriptToEvaluateOnNewDocument",{"source":"window.__cls=0;window.__shifts=[];new PerformanceObserver(l=>{for(const e of l.getEntries()){if(!e.hadRecentInput){window.__cls+=e.value;window.__shifts.push({v:Math.round(e.value*1000)/1000,s:(e.sources||[]).map(x=>x.node&&x.node.tagName||'')})}}}).observe({type:'layout-shift',buffered:true});"})
send("Page.navigate",{"url":BASE+"/"}); pump(1.2)
ev("localStorage.setItem('userToken', %s)"%json.dumps(tok))
out={}
for name,path in [("home","/"),("list","/list")]:
    events.clear(); send("Page.navigate",{"url":BASE+path}); pump(3.0)
    out[name]={"first":{"kb":bytes_total()[0],"req":bytes_total()[1],"cls":ev("Math.round(window.__cls*1000)/1000"),"shifts":ev("window.__shifts.slice(0,5)")}}
    events.clear(); send("Page.reload"); pump(3.0)
    out[name]["second"]={"kb":bytes_total()[0],"req":bytes_total()[1],"cls":ev("Math.round(window.__cls*1000)/1000")}
print(json.dumps(out,ensure_ascii=False,indent=2))
try: ch.kill()
except: pass
try: srv.kill()
except: pass
shutil.rmtree(tmp,ignore_errors=True)
