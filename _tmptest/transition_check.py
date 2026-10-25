import json, socket, subprocess, tempfile, time
import requests, websocket
CHROME=r"C:/Program Files/Google/Chrome/Application/chrome.exe"; BASE="http://127.0.0.1:3000"
cfg=open("server/config.js",encoding="utf-8").read(); PWD=cfg.split("adminPassword: '")[1].split("'")[0]
def fp():
    s=socket.socket(); s.bind(("127.0.0.1",0)); p=s.getsockname()[1]; s.close(); return p
cdp=fp(); prof=tempfile.mkdtemp(prefix="trans-")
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
ws=websocket.create_connection(u,suppress_origin=True,timeout=12); i=[0]
def send(m,p=None,t=12):
    i[0]+=1; mid=i[0]; ws.settimeout(t); ws.send(json.dumps({"id":mid,"method":m,"params":p or {}}))
    while True:
        msg=json.loads(ws.recv())
        if msg.get("id")==mid: return msg
def ev(e): return send("Runtime.evaluate",{"expression":e,"returnByValue":True,"userGesture":True}).get("result",{}).get("result",{}).get("value")
send("Page.enable"); time.sleep(1.0)
print("view transition support:", ev("CSS.supports('view-transition-name: root')"))
print("html bg:", ev("getComputedStyle(document.documentElement).backgroundColor"))
print("body animation:", ev("getComputedStyle(document.body).animationName"), "opacity:", ev("getComputedStyle(document.body).opacity"))
# 后台分页动画
ev("localStorage.setItem('adminToken', %s)"%json.dumps(PWD))
send("Page.navigate",{"url":BASE+"/mgr-9f2c7e"}); time.sleep(2.6)
print("admin page animation:", ev("getComputedStyle(document.getElementById('pageDashboard')).animationName"))
ev("document.querySelector('#adminPages [data-page=\"notice\"]').click()"); time.sleep(0.3)
print("notice page animation:", ev("getComputedStyle(document.getElementById('pageNotice')).animationName"))
try: ch.kill()
except: pass
