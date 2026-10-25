# -*- coding: utf-8 -*-
"""新增功能端到端检查（详情弹窗 / 失效反馈 / 备份页 / 安全头）

跑法：python _tmptest/new_features_check.py

⚠️ 完全隔离：复制一份 data 到临时目录、换掉资源与反馈数据、随机端口起服务。
   全程不碰正式 data/，也不需要事后清理。
"""
import base64
import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
import time

import requests
import websocket

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE = r"C:\Users\32161\.workbuddy\binaries\node\versions\22.22.2-6\node.exe"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
REAL_DATA = os.path.join(ROOT, "data")
OUT = os.path.join(ROOT, "_tmptest")

# 后台密码从 config.js 运行时读取（不在脚本里写死凭据）
cfg = open(os.path.join(ROOT, "server", "config.js"), encoding="utf-8").read()
PWD = re.search(r"adminPassword:\s*'([^']*)'", cfg).group(1)

DEMO_ITEM = {
    "id": "demo-r",
    "title": "Adobe Photoshop 2024 中文完整版（Win / macOS 双平台）",
    "description": "内置 Camera Raw 与 Neural Filters，安装包已解锁全部功能，解压即用。\n包含 Windows 与 macOS 两个版本，附赠 1200 套笔刷和 60 个常用动作预设。",
    "category": "software",
    "tags": ["设计", "修图"],
    "cover": "/assets/covers/designpack.svg",
    "links": [
        {"netdisk": "百度网盘", "link": "https://pan.baidu.com/s/1demo", "code": "ps24", "size": "3.24 GB"},
        {"netdisk": "夸克网盘", "link": "https://pan.quark.cn/s/demo", "code": "8x2k", "size": "3.24 GB"},
        {"netdisk": "阿里云盘", "link": "https://www.aliyundrive.com/s/demo", "code": "", "size": "3.24 GB"}
    ],
    "version": "2024 v25.3.1",
    "views": 1280, "likes": 86, "featured": True,
    "createdAt": "2026-09-12T03:07:01.606Z", "updatedAt": "2026-10-18T09:22:00.000Z", "rev": 3
}
RID = DEMO_ITEM["id"]
RTITLE = DEMO_ITEM["title"]


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


# ---------- 隔离数据 + 起服务 ----------
tmp = tempfile.mkdtemp(prefix="newfeat-")
data_dir = os.path.join(tmp, "data")
shutil.copytree(REAL_DATA, data_dir)
open(os.path.join(data_dir, "resources.json"), "w", encoding="utf-8").write(
    json.dumps([DEMO_ITEM], ensure_ascii=False, indent=2))
open(os.path.join(data_dir, "reports.json"), "w", encoding="utf-8").write("[]")
open(os.path.join(data_dir, "marks.json"), "w", encoding="utf-8").write('{"likes":{},"favs":{}}')

PORT = free_port()
env = dict(os.environ)
env.update({"PORT": str(PORT), "DATA_DIR": data_dir,
            "UPLOAD_DIR": os.path.join(tmp, "uploads"), "UPLOAD_URL_PREFIX": "/uploads"})
srv = subprocess.Popen([NODE, os.path.join(ROOT, "server", "server.js")],
                       cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
BASE = "http://127.0.0.1:%d" % PORT

for _ in range(80):
    try:
        if requests.get(BASE + "/api/site", timeout=1).status_code == 200:
            break
    except Exception:
        pass
    time.sleep(0.25)

report = []
passed = failed = 0


def log(ok, name, extra=""):
    global passed, failed
    if ok:
        passed += 1
        report.append("PASS | " + name + (" | " + extra if extra else ""))
        print("PASS |", name, ("| " + extra) if extra else "")
    else:
        failed += 1
        report.append("FAIL | " + name + (" | " + extra if extra else ""))
        print("FAIL |", name, ("| " + extra) if extra else "")


# ---------- 起一个干净的 headless chrome ----------
cdp = free_port()
profile = tempfile.mkdtemp(prefix="cdp-newfeat-")
chrome = subprocess.Popen([
    CHROME, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
    "--remote-allow-origins=*", "--disable-background-timer-throttling", "--hide-scrollbars",
    "--user-data-dir=" + profile, "--remote-debugging-port=%d" % cdp,
    "--window-size=1440,1000", BASE
], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

ws_url = None
for _ in range(80):
    try:
        for t in requests.get("http://127.0.0.1:%d/json/list" % cdp, timeout=1).json():
            if t.get("type") == "page" and t.get("url", "").startswith(BASE):
                ws_url = t["webSocketDebuggerUrl"]; break
        if ws_url: break
    except Exception:
        pass
    time.sleep(0.25)

ws = websocket.create_connection(ws_url, suppress_origin=True, timeout=10)
_id = [0]
console_errors = []


def send(method, params=None, timeout=10):
    _id[0] += 1
    mid = _id[0]
    old = ws.gettimeout()
    ws.settimeout(timeout)
    try:
        ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
        while True:
            msg = json.loads(ws.recv())
            if msg.get("method") == "Log.entryAdded":
                e = msg["params"]["entry"]
                if e.get("level") == "error":
                    console_errors.append(e.get("text", "") + " " + e.get("url", ""))
                continue
            if msg.get("method") == "Runtime.exceptionThrown":
                console_errors.append("JS异常: " + str(msg["params"].get("exceptionDetails", {}).get("text")))
                continue
            if msg.get("id") == mid:
                return msg
    finally:
        try: ws.settimeout(old)
        except Exception: pass


def ev(expr, wait=True):
    r = send("Runtime.evaluate", {"expression": expr, "awaitPromise": wait,
                                  "returnByValue": True, "userGesture": True})
    return r.get("result", {}).get("result", {}).get("value")


def goto(path, settle=2.0):
    send("Page.navigate", {"url": BASE + path})
    time.sleep(settle)


def wait_until(expr, timeout=8.0):
    end = time.time() + timeout
    while time.time() < end:
        try:
            if ev(expr): return True
        except Exception:
            pass
        time.sleep(0.2)
    return False


def shot(name):
    try:
        r = send("Page.captureScreenshot", {"format": "png"}, timeout=3)
        d = r.get("result", {}).get("data")
        if d:
            open(os.path.join(OUT, name), "wb").write(base64.b64decode(d))
            return True
    except Exception:
        pass
    return False


try:
    send("Page.enable"); send("Runtime.enable"); send("Log.enable")
    time.sleep(1.5)

    # ==================== 0. 资源读取鉴权 ====================
    print("\n【0】资源读取鉴权")
    anon = requests.get(BASE + "/api/resources", timeout=5)
    log(anon.status_code == 401, "未登录读取资源列表被拒绝", "HTTP %s" % anon.status_code)
    anon_one = requests.get(BASE + "/api/resources/" + RID, timeout=5)
    log(anon_one.status_code == 401, "未登录读取单条资源被拒绝", "HTTP %s" % anon_one.status_code)
    with_admin = requests.get(BASE + "/api/resources", headers={"X-Admin-Token": PWD}, timeout=5)
    log(with_admin.status_code == 200, "后台令牌可以读资源列表", "HTTP %s" % with_admin.status_code)
    anon_report = requests.post(BASE + "/api/reports", json={"resourceId": RID}, timeout=5)
    log(anon_report.status_code == 401, "未登录不能提交失效反馈", "HTTP %s" % anon_report.status_code)

    # ==================== 1. 详情弹窗 ====================
    print("\n【1】详情弹窗 / 老链接跳转")
    r = requests.get(BASE + "/r/" + RID, allow_redirects=False, timeout=5)
    log(r.status_code == 302 and r.headers.get("Location") == "/list?open=" + RID,
        "老链接 /r/:id 302 到列表页弹窗",
        "%s → %s" % (r.status_code, r.headers.get("Location")))

    bad = requests.get(BASE + "/r/not-exist-id", timeout=5)
    log(bad.status_code == 404 and "这条资源不存在" in bad.text, "不存在的资源返回 404 页面")

    # /list 需要登录：注册一个临时用户
    uname = "功能检查" + str(int(time.time()))[-6:]
    reg = requests.post(BASE + "/api/auth/register",
                        json={"username": uname, "email": uname + "@example.com", "password": "check1234"},
                        timeout=5).json()
    TOKEN = (reg.get("data") or {}).get("token") or ""
    log(bool(TOKEN), "注册临时用户（列表页需要登录态）")
    with_user = requests.get(BASE + "/api/resources", headers={"X-User-Token": TOKEN}, timeout=5)
    log(with_user.status_code == 200, "登录用户可以读资源列表", "HTTP %s" % with_user.status_code)

    ev("localStorage.setItem('userToken', %s)" % json.dumps(TOKEN))
    goto("/list?open=" + RID, 2.4)
    log(wait_until("document.getElementById('modal') && document.getElementById('modal').classList.contains('open')", 8),
        "带 ?open=id 进入会自动弹开详情")
    t = ev("(document.querySelector('.rdm-title')||{}).textContent || ''")
    log(t.strip() == RTITLE, "弹窗标题渲染正确", t)
    log((ev("document.querySelectorAll('#modalPanel .rdm-link').length") or 0) == 3, "三个网盘各渲染一行")
    log((ev("document.querySelectorAll('#modalPanel .rdm-code').length") or 0) == 2, "两个带提取码的网盘有复制按钮")
    log(ev("!!document.querySelector('#modalPanel [data-like]') && !!document.querySelector('#modalPanel [data-fav]')"),
        "点赞 / 收藏按钮存在")
    log(ev("!!document.querySelector('#modalPanel [data-copy]')"), "有「分享」按钮（复制链接）")
    log(ev("!!document.querySelector('#modalPanel [data-report]')"), "有「链接失效？」入口")
    order = ev("""(() => [...document.querySelectorAll('#modalPanel .rdm-sec h3')].map(h => h.textContent.trim()).join('|'))()""")
    log(bool(order) and order.startswith("打开 / 下载"), "下载地址排在资源介绍之前", order)
    log(ev("getComputedStyle(document.querySelector('#modalPanel .rdm-foot')).position") == "sticky",
        "底部操作栏 sticky，长简介滚动时也看得到")
    log(ev("!!document.querySelector('#modalPanel .rdm-cover img')"), "封面在弹窗顶部")
    shot("new-detail.png")

    # 上报失效
    ev("document.querySelector('#modalPanel [data-report]').click()")
    time.sleep(1.0)
    toast = ev("(document.getElementById('toast')||{}).textContent || ''")
    log("已收到反馈" in toast, "点击上报后出现成功提示", toast)

    # ==================== 2. 后台：失效反馈 ====================
    print("\n【2】后台「失效反馈」")
    ev("localStorage.setItem('adminToken', %s)" % json.dumps(PWD))
    goto("/mgr-9f2c7e", 2.5)
    log(wait_until("!document.getElementById('panelView').hidden", 10), "站长登录后进入管理面板")
    log(ev("!!document.querySelector('#adminPages [data-page=\"reports\"]')"), "导航里有「失效反馈」")
    log(ev("!!document.querySelector('#adminPages [data-page=\"backup\"]')"), "导航里有「备份与恢复」")
    badge = ev("(document.getElementById('reportBadge')||{}).textContent || ''")
    log(badge.strip() == "1", "待处理角标显示数量", badge)

    ev("document.querySelector('#adminPages [data-page=\"reports\"]').click()")
    time.sleep(1.2)
    log(ev("!document.getElementById('pageReports').hidden"), "切到失效反馈分页")
    rows = ev("document.querySelectorAll('#reportList .report-item').length") or 0
    log(rows == 1, "反馈列表里有刚提交的记录", "行数=%s" % rows)
    log(ev("!!document.querySelector('#reportList .report-item .report-title')"), "列表里显示了资源标题")
    shot("new-reports.png")

    # 直接编辑资源：从反馈里打开编辑表单
    ev("document.querySelector('#reportList [data-edit-res]').click()")
    time.sleep(1.2)
    log(ev("document.getElementById('formModal').classList.contains('open')"), "点「编辑资源」打开了编辑表单")
    form_title = ev("(document.getElementById('f-title')||{}).value || ''")
    log(form_title.strip() == RTITLE, "编辑表单里带出了这条资源的标题", form_title)
    ev("document.querySelector('#formModal [data-close]').click()")
    time.sleep(0.4)
    log(ev("!document.getElementById('formModal').classList.contains('open')"), "关闭编辑表单后回到反馈列表")
    log(ev("!document.getElementById('pageReports').hidden"), "关闭弹窗后仍停在失效反馈分页")

    # 标记已处理
    ev("document.querySelector('#reportList [data-done]').click()")
    time.sleep(1.2)
    log(ev("(document.getElementById('reportBadge')||{}).hidden") is True, "处理完后角标隐藏（待处理归零）")
    log("已标记" in (ev("(document.getElementById('toast')||{}).textContent||''") or "") or
        (ev("document.querySelectorAll('#reportList .report-item.is-done').length") or 0) >= 1,
        "处理结果有反馈（toast 或条目变灰）")

    # ==================== 3. 后台：备份与恢复 ====================
    print("\n【3】后台「备份与恢复」")
    ev("document.querySelector('#adminPages [data-page=\"backup\"]').click()")
    time.sleep(0.8)
    log(ev("!document.getElementById('pageBackup').hidden"), "切到备份与恢复分页")
    log(ev("!!document.getElementById('backupDownloadBtn') && !!document.getElementById('backupPickBtn')"),
        "下载 / 选择文件按钮都在")
    log(ev("!!document.getElementById('backupFile') && document.getElementById('backupFile').accept.includes('json')"),
        "文件选择限定 JSON")
    shot("new-backup.png")

    code_owner = requests.get(BASE + "/api/backup", timeout=10).status_code
    log(code_owner == 401, "不带令牌下载备份被拒绝", "HTTP %s" % code_owner)
    h = requests.get(BASE + "/api/backup", headers={"X-Admin-Token": PWD}, timeout=10)
    log(h.status_code == 200 and "attachment" in h.headers.get("Content-Disposition", ""),
        "站长可以下载备份附件", "HTTP %s · %s KB" % (h.status_code, round(len(h.content) / 1024)))

    # ==================== 3b. 批量导入 ====================
    print("\n【3b】批量导入")
    ev("document.querySelector('#adminPages [data-page=\"resources\"]').click()")
    time.sleep(0.9)
    log(ev("!!document.getElementById('importBtn')"), "资源页有「批量导入」入口")
    ev("document.getElementById('importBtn').click()")
    time.sleep(0.5)
    log(ev("document.getElementById('importModal').classList.contains('open')"), "点开后弹出导入框")
    ev("document.querySelector('#importModal [data-close]').click()")
    time.sleep(0.3)
    log(ev("!document.getElementById('importModal').classList.contains('open')"), "导入框可以关闭")

    text = "\n".join([
        "# 注释行会被忽略",
        "导入测试A | 软件工具 | 百度网盘 | https://pan.example.com/a | ab12 | 1 GB",
        "导入测试B | software | 夸克网盘 | https://pan.example.com/b",
        "导入测试C | 软件工具 | 百度网盘",
        "导入测试D | 不存在的分类 | 百度网盘 | https://pan.example.com/d"
    ])
    r = requests.post(BASE + "/api/resources/batch-import", json={"text": text},
                      headers={"X-Admin-Token": PWD}, timeout=10)
    d = r.json().get("data") or {}
    log(r.status_code == 200 and d.get("imported") == 2, "有效行导入 2 条", "导入 %s 条" % d.get("imported"))
    log(len(d.get("skipped") or []) == 2, "无效行被跳过并给出原因", str(d.get("skipped"))[:120])
    got = requests.get(BASE + "/api/resources", params={"keyword": "导入测试", "pageSize": 20},
                       headers={"X-Admin-Token": PWD}, timeout=5).json()["data"]["list"]
    log(len(got) == 2, "导入的资源能搜到", "命中 %d 条" % len(got))
    names = [x["title"] for x in got]
    log("导入测试A" in names and "导入测试B" in names, "标题都正确", "、".join(names))

    # ==================== 4. 分享链接的登录回跳 ====================
    print("\n【4】分享链接登录回跳")
    ev("localStorage.removeItem('userToken')")
    goto("/list?open=" + RID, 1.8)
    log((ev("location.pathname") or "") == "/login", "未登录打开分享链接会去登录页", ev("location.href"))
    log(RID in (ev("location.search") or ""), "登录页保留了 next 参数", ev("location.search"))

    ev("""(() => {
      document.getElementById('authAccount').value = %s;
      document.getElementById('authPassword').value = 'check1234';
      document.getElementById('authForm').requestSubmit();
      return true;
    })()""" % json.dumps(uname))
    back = wait_until("location.pathname === '/list'", 10)
    time.sleep(1.6)
    log(back and (ev("location.pathname") or "") == "/list", "登录后回到资源中心")
    log(ev("!!document.getElementById('modal') && document.getElementById('modal').classList.contains('open')"),
        "并且自动打开了分享的那条资源")

    # ==================== 5. 控制台错误 ====================
    print("\n【5】控制台")
    errs = [e for e in console_errors if "favicon" not in e]
    log(not errs, "新增页面没有 JS 报错 / CSP 拦截", " / ".join(errs[:3]) if errs else "0 条")

    print("\n结果：%d 通过 / %d 失败" % (passed, failed))
    open(os.path.join(OUT, "new-features-report.txt"), "w", encoding="utf-8").write("\n".join(report))
finally:
    try: chrome.kill()
    except Exception: pass
    try: srv.kill()
    except Exception: pass
    shutil.rmtree(tmp, ignore_errors=True)

raise SystemExit(1 if failed else 0)
