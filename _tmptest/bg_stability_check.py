import base64, io as pyio, json, socket, subprocess, tempfile, time
from PIL import Image
import requests, websocket
CHROME=r"C:/Program Files/Google/Chrome/Application/chrome.exe"; BASE="http://127.0.0.1:3000"
def fp():
    s=socket.socket(); s.bind(("127.0.0.1",0)); p=s.getsockname()[1]; s.close(); return p
cdp=fp(); prof=tempfile.mkdtemp(prefix="bg-")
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
send("Page.enable")
send("Page.addScriptToEvaluateOnNewDocument",{"source":"""
window.__bgSamples=[];
(function(){
  const t0=performance.now();
  const iv=setInterval(()=>{
    if(!document.body) return;
    const before=getComputedStyle(document.body,'::before');
    window.__bgSamples.push({
      t:Math.round(performance.now()-t0),
      body:getComputedStyle(document.body).opacity,
      main:document.querySelector('body > main')?getComputedStyle(document.querySelector('body > main')).opacity:null,
      bg:before.backgroundImage.indexOf('gradient')!==-1
    });
    if(performance.now()-t0>500) clearInterval(iv);
  },8);
})();
"""})
send("Page.navigate",{"url":BASE+"/"}); time.sleep(1.6)
ev("(() => { const m=document.getElementById('noticeModal'); if(m) m.remove(); return true; })()")
samples=ev("window.__bgSamples") or []
print("samples:",samples[:4],"...",samples[-2:])
print("body always 1:", all(abs(float(s["body"])-1)<0.001 for s in samples if s["body"] is not None))
print("bg present all:", all(s["bg"] for s in samples if s["bg"] is not None))
print("main ever transparent:", any(s["main"] is not None and float(s["main"])<1 for s in samples))
print("isolation:", ev("getComputedStyle(document.body).isolation"))
r=send("Page.captureScreenshot",{"format":"png"},t=8)
img=Image.open(pyio.BytesIO(base64.b64decode(r["result"]["data"]))).convert("RGB")
px=img.getpixel((8,300))
print("sky pixel:", px, "blue-red:", px[2]-px[0])
print("sky visible:", px[2]-px[0] > 6)
# 列表页
send("Page.navigate",{"url":BASE+"/list"}); time.sleep(1.6)
s2=ev("window.__bgSamples") or []
print("list body always 1:", all(abs(float(s["body"])-1)<0.001 for s in s2 if s["body"] is not None),
      "| bg present:", all(s["bg"] for s in s2 if s["bg"] is not None))
try: ch.kill()
except: pass
