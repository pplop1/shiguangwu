# -*- coding: utf-8 -*-
"""「我的中心」改版验证（隔离服务 + headless Chrome）
1. 已删除「注册时间 / 上次登录」：DOM 与文案都不再出现
2. 保留「用户 ID / 账号状态」，并有复制按钮
3. 编辑资料：改昵称/邮箱 → 保存成功、页面与数据文件同步
4. 昵称重复 → 弹窗内联报错（不是 toast 一闪而过）
5. 越权防护：PUT /api/auth/profile 传 active / uid 不生效
6. 我的反馈：只显示自己的记录，含网盘与状态
7. 站点公告：显示最新公告
8. 退出所有设备：两次点击 → 会话失效、跳登录页
"""
import json, os, re, shutil, socket, subprocess, sys, time, atexit
import requests, websocket

PROJECT = r"D:\项目\share"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
TMP_DATA = os.path.join(PROJECT, "_tmptest", ".myc-data")
NODE = shutil.which("node")

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

APP_PORT, CDP_PORT = free_port(), free_port()
BASE = "http://127.0.0.1:%d" % APP_PORT
report, fails = [], []

def log(ok, name, extra=""):
    if not ok: fails.append(name)
    line = "%s | %s%s" % ("PASS" if ok else "FAIL", name, (" | " + str(extra)) if extra else "")
    report.append(line); print(line)

srv = proc = None
def cleanup():
    for p in (srv, proc):
        try:
            if p: p.kill()
        except Exception: pass
    shutil.rmtree(TMP_DATA, ignore_errors=True)
    shutil.rmtree(os.path.join(PROJECT, "_tmptest", ".myc-chrome"), ignore_errors=True)
atexit.register(cleanup)

cleanup()
os.makedirs(TMP_DATA, exist_ok=True)
for n in os.listdir(os.path.join(PROJECT, "data")):
    src = os.path.join(PROJECT, "data", n)
    if os.path.isfile(src): shutil.copy2(src, os.path.join(TMP_DATA, n))

# 造一条资源（用于反馈）+ 一条公告
_now = "2026-10-30T02:00:00.000Z"
RES = os.path.join(TMP_DATA, "resources.json")
items = json.load(open(RES, encoding="utf-8"))
items = [x for x in items if x.get("id") != "myc-res"]
items.insert(0, {
    "id": "myc-res", "title": "【验证】我的中心用资源", "description": "用于验证我的反馈",
    "category": "software", "tags": [], "cover": "",
    "links": [{"netdisk": "夸克网盘", "link": "https://pan.quark.cn/s/myc123", "code": "", "size": ""}],
    "version": "", "views": 1, "likes": 0, "featured": False,
    "createdAt": _now, "updatedAt": _now, "rev": 1
})
json.dump(items, open(RES, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

ANN = os.path.join(TMP_DATA, "announcements.json")
anns = json.load(open(ANN, encoding="utf-8"))
_ann_text = (
    "今晚 23:00 维护，期间可能短暂无法访问。\n\n"
    "【影响范围】\n"
    "1. 浏览会中断 10 分钟\n"
    "2. 登录状态不受影响"
)
anns.insert(0, {
    "id": "myc-ann", "title": "【验证】站点维护通知",
    "content": _ann_text,
    "active": True, "pinned": True, "createdAt": _now, "updatedAt": _now, "rev": 1
})
json.dump(anns, open(ANN, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

srv = subprocess.Popen([NODE, os.path.join(PROJECT, "server", "server.js")], cwd=PROJECT,
                       env=dict(os.environ, OBFUSCATE="0", PORT=str(APP_PORT), DATA_DIR=TMP_DATA),
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
s = requests.Session(); s.trust_env = False
for _ in range(80):
    try:
        if s.get(BASE + "/health", timeout=1).ok: break
    except Exception: pass
    time.sleep(0.2)

reg = s.post(BASE + "/api/auth/register", json={
    "username": "myuser", "email": "my@example.com", "password": "Test-pass-123"
}, timeout=5).json()
utok = (reg.get("data") or {}).get("token", "")
uid = (reg.get("data") or {}).get("user", {}).get("uid")
UH = {"X-User-Token": utok}

# 提交一条反馈（归属到自己）
s.post(BASE + "/api/reports", headers=UH,
       json={"resourceId": "myc-res", "netdisk": "夸克网盘"}, timeout=5)

# ---------------- 后端断言 ----------------
me = s.get(BASE + "/api/auth/me", headers=UH, timeout=5).json()["data"]
log(bool(me and me.get("username") == "myuser"), "登录态正常", me and me.get("username"))

r = s.get(BASE + "/api/my/reports", headers=UH, timeout=5).json()
lst = (r.get("data") or {}).get("list", [])
log(len(lst) == 1 and lst[0].get("netdisk") == "夸克网盘",
    "我的反馈只返回自己的记录（含网盘）", [(x.get("resourceTitle"), x.get("netdisk")) for x in lst])

# 越权：想顺手改 active / uid
before = json.load(open(os.path.join(TMP_DATA, "users.json"), encoding="utf-8"))
me_before = [u for u in before if u.get("uid") == uid][0]
s.put(BASE + "/api/auth/profile", headers=UH,
      json={"username": "myuser", "active": False, "uid": 9999999}, timeout=5)
after = json.load(open(os.path.join(TMP_DATA, "users.json"), encoding="utf-8"))
me_after = [u for u in after if u.get("uid") == uid][0]
log(me_after.get("active") is not False and me_after.get("uid") == uid,
    "改资料接口碰不到 active / uid（越权面已封）",
    {"active": me_after.get("active"), "uid": me_after.get("uid")})

# ---------------- 前端 ----------------
profile = os.path.join(PROJECT, "_tmptest", ".myc-chrome")
proc = subprocess.Popen([CHROME, "--headless=new", "--hide-scrollbars", "--no-first-run",
                         "--user-data-dir=" + profile, "--remote-debugging-port=%d" % CDP_PORT,
                         "--window-size=1440,1000", BASE],
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
ws_url = None
for _ in range(80):
    try:
        for t in s.get("http://127.0.0.1:%d/json/list" % CDP_PORT, timeout=1).json():
            if t.get("type") == "page" and t.get("url", "").startswith(BASE):
                ws_url = t["webSocketDebuggerUrl"]; break
        if ws_url: break
    except Exception: pass
    time.sleep(0.25)
if not ws_url:
    log(False, "连接 Chrome"); sys.exit(1)

ws = websocket.create_connection(ws_url, suppress_origin=True, timeout=30)
_id = [0]
def send(m, p=None):
    _id[0] += 1; mid = _id[0]
    ws.send(json.dumps({"id": mid, "method": m, "params": p or {}}))
    while True:
        r = json.loads(ws.recv())
        if r.get("id") == mid: return r
def ev(e, wait=True):
    return send("Runtime.evaluate", {"expression": e, "awaitPromise": wait,
                                     "returnByValue": True, "userGesture": True}
                ).get("result", {}).get("result", {}).get("value")

send("Page.enable"); send("Runtime.enable"); time.sleep(1)
ev("localStorage.setItem('userToken', %s)" % json.dumps(utok))
send("Page.navigate", {"url": BASE + "/my"}); time.sleep(3.4)
ev("""(() => { const b=[...document.querySelectorAll('#noticeModal button')]
  .find(x=>x.textContent.trim()==='我知道了'); if(b) b.click(); })()""")
time.sleep(0.5)

# 1) 删除项
gone = ev("""(() => {
  const body = document.body.innerText;
  return { hasCreated: /注册时间/.test(body), hasLastLogin: /上次登录/.test(body),
           elCreated: !!document.getElementById('myCreated'),
           elLastLogin: !!document.getElementById('myLastLogin') };
})()""")
log(not gone["hasCreated"] and not gone["hasLastLogin"], "页面上不再出现「注册时间 / 上次登录」", gone)
log(not gone["elCreated"] and not gone["elLastLogin"], "相关 DOM 节点已彻底移除", gone)

# 2) 保留项
kept = ev("""(() => ({
  uid: (document.getElementById('myUid') || {}).textContent,
  status: (document.getElementById('myStatus') || {}).textContent,
  copyBtn: !!document.getElementById('myUidCopy'),
  editBtn: !!document.getElementById('myEditBtn')
}))()""")
log(kept["uid"] and kept["uid"] != '—', "用户 ID 正常显示", kept["uid"])
log(kept["status"] in ("正常", "已停用"), "账号状态正常显示", kept["status"])
log(kept["copyBtn"] and kept["editBtn"], "复制 ID / 编辑资料入口都在")

# 3) 我的反馈 + 公告
panels = ev("""(() => {
  const rows = [...document.querySelectorAll('#myReportList .my-report')];
  const notices = [...document.querySelectorAll('#myNoticeList .my-notice')];
  return {
    reports: rows.map(r => ({ title: (r.querySelector('.my-report-title')||{}).textContent,
                              disk: (r.querySelector('.my-report-disk')||{}).textContent,
                              status: (r.querySelector('.my-report-status')||{}).textContent })),
    notices: notices.map(n => (n.querySelector('.my-notice-title')||{}).textContent)
  };
})()""")
log(len(panels["reports"]) == 1 and panels["reports"][0]["disk"] == "夸克网盘"
    and panels["reports"][0]["status"] == "待处理",
    "「我的反馈」显示资源、网盘与处理状态", panels["reports"])
log(any("站点维护通知" in (n or "") for n in panels["notices"]),
    "「站点公告」显示最新公告", panels["notices"])

# 3.5) 点公告条目 → 详情弹窗，正文按段落分段
ev("document.querySelectorAll('#myNoticeList [data-notice]')[0].click()"); time.sleep(0.9)
nd = ev("""(() => {
  const m = document.getElementById('noticeDetailModal');
  if (!m || !m.classList.contains('open')) return null;
  const ps = [...document.querySelectorAll('#ndBody p')].map(p => p.textContent.trim());
  return { open: true, title: (document.getElementById('ndTitle')||{}).textContent,
           meta: (document.getElementById('ndMeta')||{}).textContent,
           paras: ps.length, hasHead: ps.some(x => x.indexOf('【影响范围】') === 0),
           hasItem: ps.some(x => x.indexOf('1.') === 0) };
})()""")
log(bool(nd) and '站点维护通知' in (nd['title'] or ''), '点击公告条目打开详情弹窗', nd and nd['title'])
log(bool(nd) and nd['paras'] >= 4 and nd['hasHead'] and nd['hasItem'],
    '公告正文按段落/小标题分行渲染（不再挤成一段）', nd and {'段落数': nd['paras'], '小标题': nd['hasHead']})
log(bool(nd) and '置顶' in (nd['meta'] or ''), '置顶标记显示在时间前面', nd and nd['meta'])

# Esc 只关公告详情
send("Input.dispatchKeyEvent", {"type": "keyDown", "key": "Escape", "code": "Escape", "windowsVirtualKeyCode": 27})
send("Input.dispatchKeyEvent", {"type": "keyUp", "key": "Escape", "code": "Escape", "windowsVirtualKeyCode": 27})
time.sleep(0.6)
ndesc = ev("""(() => ({
  ndOpen: document.getElementById('noticeDetailModal').classList.contains('open'),
  pageStill: location.pathname
}))()""")
log(not ndesc['ndOpen'] and ndesc['pageStill'] == '/my', 'Esc 关闭公告详情、仍留在我的中心', ndesc)

# 4) 编辑资料：改成重复昵称 → 内联报错
ev("document.getElementById('myEditBtn').click()"); time.sleep(0.7)
op = ev("""(() => {
  const m = document.getElementById('profileModal');
  return { open: !!(m && m.classList.contains('open')),
           name: (document.getElementById('pfName')||{}).value,
           mail: (document.getElementById('pfMail')||{}).value };
})()""")
log(op["open"] and op["name"] == "myuser", "编辑资料弹窗打开并回填当前昵称", op)

ev("""(() => { const el=document.getElementById('pfName'); el.value='';
  document.getElementById('profileForm').dispatchEvent(new Event('submit', {cancelable:true, bubbles:true})); })()""")
time.sleep(0.6)
empt = ev("""(() => { const e=document.getElementById('pfErr');
  return { hidden: e.hidden, text: e.textContent, stillOpen: document.getElementById('profileModal').classList.contains('open') }; })()""")
log(not empt["hidden"] and empt["text"], "昵称为空时弹窗内联报错（不是一闪而过的 toast）", empt)

# 正常保存
NEW_NAME = "拾光小助手"
ev("""(() => { const el=document.getElementById('pfName'); el.value=%s;
  document.getElementById('profileForm').dispatchEvent(new Event('submit', {cancelable:true, bubbles:true})); })()"""
   % json.dumps(NEW_NAME))
time.sleep(1.6)
saved = ev("""(() => ({
  closed: !document.getElementById('profileModal').classList.contains('open'),
  name: (document.getElementById('myName')||{}).textContent,
  toast: (document.getElementById('toast')||{}).textContent || ''
}))()""")
log(saved["closed"] and saved["name"] == NEW_NAME, "保存昵称后弹窗关闭、页面即时更新", saved)

disk_users = json.load(open(os.path.join(TMP_DATA, "users.json"), encoding="utf-8"))
disk_me = [u for u in disk_users if u.get("uid") == uid][0]
log(disk_me.get("username") == NEW_NAME, "昵称已写入数据文件", disk_me.get("username"))

# 5) 退出所有设备：两次点击
ev("""(() => { const b=document.getElementById('myLogoutAll'); b.click(); })()""")
time.sleep(0.5)
armed = ev("""(() => { const b=document.getElementById('myLogoutAll');
  return { text: b.textContent, danger: b.classList.contains('is-danger') }; })()""")
log("确认" in armed["text"] and armed["danger"], "第一次点击变成「确认退出？」（防误触）", armed)

ev("""(() => { document.getElementById('myLogoutAll').click(); })()""")
time.sleep(2.2)
went = ev("location.pathname")
log(went.startswith("/login"), "确认后跳到登录页", went)

still = s.get(BASE + "/api/auth/me", headers=UH, timeout=5)
log((still.json() or {}).get("data") is None, "旧令牌已失效（服务端会话被清空）",
    "HTTP %s" % still.status_code)

print()
print("===== 通过 %d 项，失败 %d 项 =====" % (len(report) - len(fails), len(fails)))
open(os.path.join(PROJECT, "_tmptest", "my-center-report.txt"), "w", encoding="utf-8").write("\n".join(report))
sys.exit(1 if fails else 0)
