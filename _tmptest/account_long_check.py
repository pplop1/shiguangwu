import json, os, shutil, socket, subprocess, tempfile, time
import requests, websocket
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE=r"C:/Users/32161/.workbuddy/binaries/node/versions/22.22.2-6/node.exe"
CHROME=r"C:/Program Files/Google/Chrome/Application/chrome.exe"
def fp():
    s=socket.socket(); s.bind(("127.0.0.1",0)); p=s.getsockname()[1]; s.close(); return p
tmp=tempfile.mkdtemp(prefix="acct-long-"); data=os.path.join(tmp,"data"); shutil.copytree(os.path.join(ROOT,"data"),data)
port=fp(); env=dict(os.environ); env.update({"PORT":str(port),"DATA_DIR":data,"UPLOAD_DIR":os.path.join(tmp,"u"),"UPLOAD_URL_PREFIX":"/uploads"})
srv=subprocess.Popen([NODE,os.path.join(ROOT,"server","server.js")],cwd=ROOT,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
BASE="http://127.0.0.1:%d"%port
for _ in range(80):
    try:
        if requests.get(BASE+"/api/site",timeout=1).status_code==200: break
    except Exception: pass
    time.sleep(0.25)
uname="资源收藏家小林"
tok=requests.post(BASE+"/api/auth/register",json={"username":uname,"email":"long@e.com","password":"long12345"},timeout=5).json()["data"]["token"]
cdp=fp(); prof=tempfile.mkdtemp(prefix="cdp-acct-")
ch=subprocess.Popen([CHROME,"--headless=new","--disable-gpu","--no-first-run","--remote-allow-origins=*","--hide-scrollbars",
 "--user-data-dir="+prof,"--remote-debugging-port=%d"%cdp,"--window-size=390,844",BASE],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
u=None
for _ in range(80):
    try:
        for t in requests.get("http://127.0.0.1:%d/json/list"%cdp,timeout=1).json():
            if t.get("type")=="page": u=t["webSocketDebuggerUrl"]; break
        if u: break
    except Exception: pass
    time.sleep(0.25)
ws=websocket.create_connection(u,suppress_origin=True,timeout=12); i=[0]
def send(m,p=None,t=12):
    i[0]+=1; mid=i[0]; ws.settimeout(t); ws.send(json.dumps({"id":mid,"method":m,"params":p or {}}))
    while True:
        msg=json.loads(ws.recv())
        if msg.get("id")==mid: return msg
def ev(e): return send("Runtime.evaluate",{"expression":e,"returnByValue":True,"userGesture":True}).get("result",{}).get("result",{}).get("value")
send("Page.enable"); send("Page.navigate",{"url":BASE+"/"}); time.sleep(1.0)
ev("localStorage.setItem('userToken', %s)"%json.dumps(tok))
send("Page.reload"); time.sleep(2.2)
ev("(() => { const m=document.getElementById('noticeModal'); if(m) m.remove(); return true; })()")
for w in (390,360):
    send("Emulation.setDeviceMetricsOverride",{"width":w,"height":844,"deviceScaleFactor":1,"mobile":True}); time.sleep(0.4)
    print(w, ev("""(() => {
      const n=document.getElementById('userName');
      const b=document.getElementById('userBtn').getBoundingClientRect();
      return {overflow: document.documentElement.scrollWidth - window.innerWidth,
              name:[Math.round(n.getBoundingClientRect().width), n.scrollWidth],
              btn:Math.round(b.width), text:n.textContent};
    })()"""))
# 退出态
ev("localStorage.removeItem('userToken')"); send("Page.reload"); time.sleep(1.6)
print("logged out:", ev("""(() => {
  const b=document.getElementById('userBtn');
  return {nameHidden: document.getElementById('userName').hidden,
          caretHidden: document.getElementById('userCaret').hidden,
          aria: b.getAttribute('aria-label'), haspopup: b.hasAttribute('aria-haspopup'),
          avatarText: document.getElementById('userAvatar').textContent.trim()};
})()"""))
try: ch.kill()
except: pass
try: srv.kill()
except: pass
shutil.rmtree(tmp,ignore_errors=True)
