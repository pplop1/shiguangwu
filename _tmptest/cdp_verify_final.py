# -*- coding: utf-8 -*-
"""
最终验证（只读，不改任何数据）：
1. 站长登录后台，无报错
2. 操作日志页：列表为空（owner 记录被过滤）、计数 共 0 条、下拉里没有「站长」
3. 冲突提示完全不渲染：直接调 UI.toast(冲突文案) → toast 不出现
4. 普通提示不受影响：UI.toast(普通文案) → toast 出现
"""
import os, json, time, socket, subprocess, tempfile, threading
import websocket, requests

CHROME = None
for p in [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
          r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"]:
    if os.path.isfile(p): CHROME = p; break
assert CHROME, "找不到 Chrome/Edge"

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close(); return port

port = free_port()
ud = tempfile.mkdtemp(prefix="cdp_verify_")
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
    except Exception:
        time.sleep(0.2)
assert ws_url, "CDP 连不上"

ws = websocket.create_connection(ws_url, suppress_origin=True); ws.settimeout(30)
events = []
def reader():
    while True:
        try: raw = ws.recv()
        except Exception: break
        try: events.append(json.loads(raw))
        except Exception: continue
threading.Thread(target=reader, daemon=True).start()

counter = [0]
def send(method, params=None):
    counter[0] += 1
    ws.send(json.dumps({"id": counter[0], "method": method, "params": params or {}}))
    return counter[0]

def wait(i, t=20):
    end = time.time() + t
    while time.time() < end:
        for m in list(events):
            if m.get("id") == i: return m
        time.sleep(0.05)
    return None

def ev(expr):
    i = send("Runtime.evaluate", {"expression": expr, "returnByValue": True,
                                   "awaitPromise": True, "userGesture": True})
    m = wait(i)
    if not m: return {"error": "no resp"}
    r = m.get("result", {}).get("result", {})
    if r.get("subtype") == "error": return {"error": r.get("description", str(r))}
    return r.get("value")

send("Runtime.enable"); send("Page.enable")
send("Page.addScriptToEvaluateOnNewDocument", {"source": """
  window.__errs=[];
  addEventListener('error',e=>window.__errs.push('ERR: '+(e.message||'')));
  addEventListener('unhandledrejection',e=>{var r=e.reason;window.__errs.push('REJ: '+(r&&(r.stack||r.message)||r));});
"""})

results = []
def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))

# ---- 1. 打开站长后台并登录 ----
send("Page.navigate", {"url": "http://localhost:3000/mgr-9f2c7e"})
time.sleep(2.5)
ev("(function(){var e=document.getElementById('passwordInput');e.value='admin123';"
   "document.getElementById('loginForm').dispatchEvent(new Event('submit',{cancelable:true,bubbles:true}));})()")
time.sleep(2)
panel = ev("(function(){return document.documentElement.getAttribute('data-boot');})()")
check("站长登录成功进入面板", panel == "panel", "data-boot=" + str(panel))

# ---- 2. 切到操作日志页 ----
ev("(function(){var t=document.querySelector('#adminPages .page-tab[data-page=audit]');"
   "if(t){t.click();return true;}return false;})()")
time.sleep(1.5)
count_txt = ev("(document.getElementById('auditCount')||{}).textContent || '(缺元素)'")
check("操作日志计数显示 0 条", "共 0 条" in str(count_txt), str(count_txt))
empty = ev("(function(){var b=document.getElementById('auditBody');if(!b)return '(缺元素)';"
           "var t=b.textContent||'';return t.indexOf('还没有操作记录')>=0 || t.trim()==='';})()")
check("列表为空态（站长记录已过滤）", empty is True, "empty=" + str(empty))
actor_opts = ev("(function(){var s=document.getElementById('auditActor');if(!s)return '(缺元素)';"
                "return Array.prototype.map.call(s.options,function(o){return o.textContent;}).join(',');})()")
check("操作人下拉不含「站长」", "站长" not in str(actor_opts), "options=" + str(actor_opts))

# ---- 3. 冲突提示完全不渲染 ----
r1 = ev("(function(){UI.toast('这条数据刚被别人改过了（你手上的是第 0 版，现在是第 1 版），"
        "已帮你载入最新内容，请重新修改');"
        "var el=document.getElementById('toast');"
        "return JSON.stringify({show:el.classList.contains('show'),text:el.textContent});})()")
d1 = json.loads(r1) if isinstance(r1, str) else {"raw": r1}
# toast 隐藏靠移除 show 类、不清空旧文字（既有设计），
# 所以正确断言是：无 show 类 且 元素里没有冲突文案（旧文字还在=新文案没写进去）
check("冲突提示不渲染（无 show 类且冲突文案未写入）",
      d1.get("show") is False and "被别人改过" not in str(d1.get("text", "")),
      json.dumps(d1, ensure_ascii=False))

# ---- 4. 普通提示不受影响 ----
r2 = ev("(function(){UI.toast('普通提示测试');var el=document.getElementById('toast');"
        "return JSON.stringify({show:el.classList.contains('show'),text:el.textContent});})()")
d2 = json.loads(r2) if isinstance(r2, str) else {"raw": r2}
check("普通提示正常显示", d2.get("show") is True and d2.get("text") == "普通提示测试",
      json.dumps(d2, ensure_ascii=False))

# ---- 5. 冲突事件监听不报错 ----
r3 = ev("(function(){try{window.dispatchEvent(new CustomEvent('admin:conflict'));return 'ok';}"
        "catch(e){return 'ERR:'+e.message;}})()")
check("admin:conflict 事件派发无报错", r3 == "ok", str(r3))

# ---- 6. 页面报错汇总 ----
errs = ev("JSON.stringify(window.__errs||[])")
check("全程无 JS 报错", errs in ("[]", '""'), "errs=" + str(errs))

# ---- 汇总 ----
print("=" * 60)
fails = 0
for name, ok, detail in results:
    print(("PASS | " if ok else "FAIL | ") + name + ("  | " + detail if detail else ""))
    if not ok: fails += 1
print("=" * 60)
print("通过 %d 项，失败 %d 项" % (len(results) - fails, fails))

# 截一张审计页留档
import base64
try:
    i = send("Page.captureScreenshot", {"format": "png"})
    m = wait(i, 30)
    if m and "result" in m and m["result"].get("data"):
        out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools", "shot-final-audit.png")
        with open(os.path.abspath(out), "wb") as f:
            f.write(base64.b64decode(m["result"]["data"]))
        print("截图: tools/shot-final-audit.png")
except Exception as e:
    print("截图失败(不影响结果):", e)

try: proc.kill()
except Exception: pass
exit(1 if fails else 0)
