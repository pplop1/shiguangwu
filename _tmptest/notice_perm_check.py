# -*- coding: utf-8 -*-
"""
公告权限 bug 修复验证（隔离副本 + 随机端口，正式数据零改动）：
1. 有"管理公告"权限的协助管理员：发布/修改/删除/启停公告 + 拿全量列表 + 上传封面 → 全部 200
2. 没有"管理公告"权限的协助管理员：发公告 → 401 且文案是"没有权限"（不再是误导的"请先登录"）
3. 未登录：发公告 → 401 "请先登录后台"
4. 站长：全通
5. 前台公告列表只显示启用的
"""
import os, sys, json, time, shutil, tempfile, socket, subprocess, base64, atexit
import requests

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
NODE = r"C:/Users/32161/.workbuddy/binaries/node/versions/22.22.2-3/node.exe"

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close(); return port

PORT = free_port()
TMP = tempfile.mkdtemp(prefix="notice_perm_")
shutil.copytree(os.path.join(ROOT, "data"), os.path.join(TMP, "data"))
BASE0 = len(json.load(open(os.path.join(ROOT, "data", "resources.json"), encoding="utf-8")))

srv = subprocess.Popen([NODE, "server/server.js"], cwd=ROOT,
    env=dict(os.environ, OBFUSCATE="0", DATA_DIR=os.path.join(TMP, "data"), PORT=str(PORT),
             UPLOAD_DIR=os.path.join(TMP, "uploads"), UPLOAD_URL_PREFIX="/uploads"),
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
def cleanup():
    try: srv.kill()
    except Exception: pass
    now = len(json.load(open(os.path.join(ROOT, "data", "resources.json"), encoding="utf-8")))
    print("正式数据校验：资源 %d → %d 条（应相等）" % (BASE0, now))
    try: shutil.rmtree(TMP, ignore_errors=True)
    except Exception: pass
atexit.register(cleanup)

BASE = "http://127.0.0.1:%d" % PORT
OWNER = {"X-Admin-Token": "admin123"}
for _ in range(40):
    try:
        requests.get(BASE + "/api/site", timeout=1); break
    except Exception: time.sleep(0.25)

results = []
def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))

def mkstaff(name, perms):
    r = requests.post(BASE + "/api/admins", json={
        "username": name, "email": name + "@t.com", "password": "abc123456", "perms": perms},
        headers=OWNER, timeout=5)
    return requests.post(BASE + "/api/staff/login",
        json={"account": name, "password": "abc123456"}, timeout=5).json()["data"]["token"]

# 1) 有公告+资源权限的 staff
tok1 = mkstaff("公告员", {"notice": True, "resource": True})
S1 = {"X-Staff-Token": tok1}
# 2) 只有资源权限、没有公告权限的 staff
tok2 = mkstaff("资源员", {"resource": True})
S2 = {"X-Staff-Token": tok2}

# ---- 核心 bug：有公告权限的 staff 发布公告 ----
r = requests.post(BASE + "/api/announcements",
    json={"title": "staff 发的公告", "content": "内容"}, headers=S1, timeout=5)
nid = (r.json().get("data") or {}).get("id")
check("① 有公告权限的 staff 能发布公告（原 bug）",
      r.status_code == 200 and r.json().get("ok") is True, "HTTP %s %s" % (r.status_code, r.text[:80]))

r = requests.put(BASE + "/api/announcements/" + str(nid),
    json={"title": "staff 改的公告", "pinned": True}, headers=S1, timeout=5)
check("② staff 能修改公告", r.status_code == 200, "HTTP %s" % r.status_code)

r = requests.put(BASE + "/api/announcements/" + str(nid), json={"active": False}, headers=S1, timeout=5)
check("③ staff 能停用/启用公告", r.status_code == 200, "HTTP %s" % r.status_code)

r = requests.get(BASE + "/api/announcements?scope=all", headers=S1, timeout=5)
all_titles = [n["title"] for n in r.json()["data"]]
check("④ staff 能拿到全量列表（含停用的）",
      r.status_code == 200 and "staff 改的公告" in all_titles, str(all_titles))

pub = requests.get(BASE + "/api/announcements", timeout=5).json()["data"]
check("⑤ 前台列表不显示已停用的公告", "staff 改的公告" not in [n["title"] for n in pub],
      str([n["title"] for n in pub]))

r = requests.delete(BASE + "/api/announcements/" + str(nid), headers=S1, timeout=5)
check("⑥ staff 能删除公告", r.status_code == 200, "HTTP %s" % r.status_code)

# ---- 上传封面（resource 权限）----
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")
r = requests.post(BASE + "/api/upload", files={"file": ("t.png", PNG, "image/png")}, headers=S1, timeout=10)
check("⑦ 有资源权限的 staff 能上传封面（原 isOwner 限制）", r.status_code == 200, "HTTP %s %s" % (r.status_code, r.text[:60]))

# ---- 没有公告权限的 staff：401 + 准确文案 ----
r = requests.post(BASE + "/api/announcements", json={"title": "x", "content": "y"}, headers=S2, timeout=5)
check("⑧ 无公告权限的 staff 被拒且文案准确",
      r.status_code == 401 and "没有这项操作权限" in r.json().get("message", ""),
      "HTTP %s %s" % (r.status_code, r.json().get("message")))

# ---- 未登录：401 + 登录提示 ----
r = requests.post(BASE + "/api/announcements", json={"title": "x", "content": "y"}, timeout=5)
check("⑨ 未登录发公告提示「请先登录后台」",
      r.status_code == 401 and r.json().get("message") == "请先登录后台", r.json().get("message"))

# ---- 站长全通 ----
r = requests.post(BASE + "/api/announcements", json={"title": "站长的公告", "content": "c"}, headers=OWNER, timeout=5)
check("⑩ 站长发布正常", r.status_code == 200, "HTTP %s" % r.status_code)
r = requests.post(BASE + "/api/upload", files={"file": ("t2.png", PNG, "image/png")}, headers=OWNER, timeout=10)
check("⑪ 站长上传正常", r.status_code == 200, "HTTP %s" % r.status_code)

# ---- 操作日志：staff 发公告要记成 staff（过滤 owner 后仍可见）----
au = requests.get(BASE + "/api/audit?pageSize=50", headers=OWNER, timeout=5).json()["data"]
staff_acts = [(i["action"], i["actor"]) for i in au["list"]]
check("⑫ staff 的公告/上传操作都进了日志且角色正确",
      any(a == "发布公告" and n == "公告员" for a, n in staff_acts)
      and any(a == "上传封面图" and n == "公告员" for a, n in staff_acts)
      and all(i["role"] == "staff" for i in au["list"]),
      str(staff_acts[:5]))

print("=" * 64)
fails = 0
for name, ok, detail in results:
    print(("PASS | " if ok else "FAIL | ") + name + ("  | " + str(detail) if detail else ""))
    if not ok: fails += 1
print("=" * 64)
print("通过 %d 项，失败 %d 项" % (len(results) - fails, fails))
sys.exit(1 if fails else 0)
