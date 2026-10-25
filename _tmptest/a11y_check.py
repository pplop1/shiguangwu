import json, socket, subprocess, tempfile, time
import requests, websocket
CHROME=r"C:/Program Files/Google/Chrome/Application/chrome.exe"; BASE="http://127.0.0.1:3000"
def fp():
    s=socket.socket(); s.bind(("127.0.0.1",0)); p=s.getsockname()[1]; s.close(); return p
cdp=fp(); prof=tempfile.mkdtemp(prefix="a11y-")
ch=subprocess.Popen([CHROME,"--headless=new","--disable-gpu","--no-first-run","--remote-allow-origins=*",
 "--hide-scrollbars","--user-data-dir="+prof,"--remote-debugging-port=%d"%cdp,"--window-size=1440,1000",BASE],
 stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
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
def tab():
    send("Input.dispatchKeyEvent",{"type":"keyDown","key":"Tab","code":"Tab","windowsVirtualKeyCode":9})
    send("Input.dispatchKeyEvent",{"type":"keyUp","key":"Tab","code":"Tab","windowsVirtualKeyCode":9})

send("Page.enable"); time.sleep(1.0)
# 深色：先存主题再刷新，看首屏是否直接 dark
ev("localStorage.setItem('theme','dark')")
send("Page.reload"); time.sleep(1.5)
print("theme:", ev("document.documentElement.getAttribute('data-theme')"),
      "bg:", ev("getComputedStyle(document.body).backgroundColor"))
print("skip-link exists:", ev("!!document.querySelector('a.skip-link')"))
ev("document.body.focus(); document.activeElement.blur()")
tab()
print("first tab:", ev("(document.activeElement.className||document.activeElement.tagName)"))
ev("localStorage.setItem('theme','light')")
# 公告焦点
send("Page.reload"); time.sleep(2.6)
print("notice open:", ev("document.getElementById('noticeModal').classList.contains('open')"))
print("notice focus:", ev("(document.activeElement.className||document.activeElement.tagName)"))
print("toast aria:", ev("(() => { const t=document.getElementById('toast'); return t ? [t.getAttribute('role'), t.getAttribute('aria-live')] : null; })()"))
try: ch.kill()
except: pass
