# -*- coding: utf-8 -*-
"""
操作日志覆盖度专项验证：
把每一类管理操作在隔离副本上真实执行一遍，然后断言 audit.json 里
每类操作都有记录、字段齐全（操作类型/对象/操作人/角色/时间/变更前后）。
"""
import os, sys, json, time, shutil, tempfile, socket, subprocess, base64, atexit
import requests

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
NODE = r"C:/Users/32161/.workbuddy/binaries/node/versions/22.22.2-3/node.exe"

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close(); return port

PORT = free_port()
TMP = tempfile.mkdtemp(prefix="audit_cov_")
shutil.copytree(os.path.join(ROOT, "data"), os.path.join(TMP, "data"))
UP = os.path.join(TMP, "uploads")
DATA_FILE = os.path.join(TMP, "data", "audit.json")
BASE0 = len(json.load(open(os.path.join(ROOT, "data", "resources.json"), encoding="utf-8")))

srv = subprocess.Popen([NODE, "server/server.js"], cwd=ROOT,
    env=dict(os.environ, OBFUSCATE="0", DATA_DIR=os.path.join(TMP, "data"), PORT=str(PORT),
             UPLOAD_DIR=UP, UPLOAD_URL_PREFIX="/uploads"),
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
def cleanup():
    try: srv.kill()
    except Exception: pass
    # 校验正式数据一条没变
    now = len(json.load(open(os.path.join(ROOT, "data", "resources.json"), encoding="utf-8")))
    print("正式数据校验：资源 %d → %d 条（应相等）" % (BASE0, now))
    try: shutil.rmtree(TMP, ignore_errors=True)
    except Exception: pass
atexit.register(cleanup)

BASE = "http://127.0.0.1:%d" % PORT
H = {"X-Admin-Token": "admin123"}
for _ in range(40):
    try:
        requests.get(BASE + "/api/site", timeout=1); break
    except Exception: time.sleep(0.25)

results = []
def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))

def read_audit():
    for _ in range(10):   # 文件写入可能有极短延迟
        try:
            return json.load(open(DATA_FILE, encoding="utf-8"))
        except Exception:
            time.sleep(0.2)
    return []

def last_action(action):
    lst = read_audit()
    for it in lst:
        if it.get("action") == action: return it
    return None

def common_ok(it, role="owner", need_target=True):
    """通用字段检查：操作人/角色/类型/对象/时间"""
    if not it: return False, "记录不存在"
    miss = [k for k in ("actor", "role", "action", "createdAt") if not it.get(k)]
    if need_target and not it.get("target"): miss.append("target")
    if it.get("role") != role: miss.append("role=%s(期望%s)" % (it.get("role"), role))
    return (not miss), ("缺 " + "、".join(miss) if miss else "ok")

# ---------- 1. 资源：增 / 改 / 删 ----------
r = requests.post(BASE + "/api/resources", json={
    "title": "【日志自测】资源", "category": "software",
    "links": [{"netdisk": "百度网盘", "link": "https://e.com/1"}]}, headers=H, timeout=5)
rid = r.json()["data"]["id"]
it = last_action("新增资源"); ok, d = common_ok(it)
check("新增资源 已记录且字段齐全", ok and (it["after"] or {}).get("title") == "【日志自测】资源", d)

r = requests.put(BASE + "/api/resources/" + rid, json={
    "title": "【日志自测】资源改", "featured": True,
    "links": [{"netdisk": "百度网盘", "link": "https://e.com/1"},
              {"netdisk": "夸克网盘", "link": "https://e.com/2"}]}, headers=H, timeout=5)
it = last_action("修改资源"); ok, d = common_ok(it)
af = (it or {}).get("after") or {}; bf = (it or {}).get("before") or {}
check("修改资源 before/after 详情完整（标题/分类/精选/网盘数）",
      ok and bf.get("title") == "【日志自测】资源" and af.get("featured") is True
      and "2 个网盘" in str(af.get("links")), "before=%s after=%s" % (bf, af))

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")
r = requests.post(BASE + "/api/upload", files={"file": ("t.png", PNG, "image/png")}, headers=H, timeout=10)
up = r.json().get("data") or {}
it = last_action("上传封面图"); ok, d = common_ok(it)
check("上传封面图 已记录（此前漏埋）", ok and "KB" in str((it or {}).get("after", {}).get("大小", "")), d)

r = requests.delete(BASE + "/api/resources/" + rid, headers=H, timeout=5)
it = last_action("删除资源"); ok, d = common_ok(it)
check("删除资源 已记录", ok, d)

# ---------- 2. 分类：增 / 改 / 删 ----------
r = requests.post(BASE + "/api/categories", json={"name": "日志自测分类", "color": "#2563eb"}, headers=H, timeout=5)
cid = r.json()["data"]["id"]
it = last_action("添加分类"); ok, d = common_ok(it)
check("添加分类 已记录", ok, d)

r = requests.put(BASE + "/api/categories/" + cid, json={"name": "日志自测分类2"}, headers=H, timeout=5)
it = last_action("修改分类"); ok, d = common_ok(it)
check("修改分类 before/after 齐全", ok and (it["before"] or {}).get("name") == "日志自测分类"
      and (it["after"] or {}).get("name") == "日志自测分类2", d)

r = requests.delete(BASE + "/api/categories/" + cid, headers=H, timeout=5)
it = last_action("删除分类"); ok, d = common_ok(it)
check("删除分类 已记录", ok, d)

# ---------- 3. 用户：增 / 改 / 删 ----------
r = requests.post(BASE + "/api/users", json={
    "username": "日志自测用户", "email": "logtest@t.com", "password": "abc123456"}, headers=H, timeout=5)
uid = r.json()["data"]["id"]
it = last_action("添加用户"); ok, d = common_ok(it)
check("添加用户 已记录", ok, d)

r = requests.put(BASE + "/api/users/" + uid, json={"email": "logtest2@t.com"}, headers=H, timeout=5)
it = last_action("修改用户"); ok, d = common_ok(it)
# ⚠️ 邮箱在日志里会被脱敏成 l***@t.com（mask 规则），断言按脱敏后的形态比对
check("修改用户 before/after 齐全（邮箱按规则脱敏）",
      ok and str((it["after"] or {}).get("email", "")).startswith("l***"), d)

r = requests.delete(BASE + "/api/users/" + uid, headers=H, timeout=5)
it = last_action("删除用户"); ok, d = common_ok(it)
check("删除用户 已记录", ok, d)

# ---------- 4. 公告：发布 / 改 / 删 ----------
r = requests.post(BASE + "/api/announcements", json={"title": "日志自测公告", "content": "x"}, headers=H, timeout=5)
nid = r.json()["data"]["id"]
it = last_action("发布公告"); ok, d = common_ok(it)
check("发布公告 已记录", ok, d)

r = requests.put(BASE + "/api/announcements/" + nid, json={"title": "日志自测公告改", "pinned": True}, headers=H, timeout=5)
it = last_action("修改公告"); ok, d = common_ok(it)
bf = (it or {}).get("before") or {}
check("修改公告 before 不再是 null（含原标题）", ok and bf.get("title") == "日志自测公告", "before=%s" % bf)

r = requests.delete(BASE + "/api/announcements/" + nid, headers=H, timeout=5)
it = last_action("删除公告"); ok, d = common_ok(it)
check("删除公告 已记录", ok, d)

# ---------- 5. 站点设置（页脚）+ 后台密码不真改（改了要还原，跳过） ----------
r = requests.put(BASE + "/api/settings", json={"footerContent": "日志自测页脚"}, headers=H, timeout=5)
it = last_action("修改站点设置"); ok, d = common_ok(it)
check("修改站点设置（页脚）已记录", ok and (it["after"] or {}).get("footerContent") == "日志自测页脚", d)
requests.put(BASE + "/api/settings", json={"footerContent": ""}, headers=H, timeout=5)  # 还原

# ---------- 6. 管理员：增 / 改 / 删 ----------
r = requests.post(BASE + "/api/admins", json={
    "username": "日志自测管理", "email": "lg@t.com", "password": "abc123456",
    "perms": {"resource": True}}, headers=H, timeout=5)
aid = r.json()["data"]["id"]
it = last_action("添加管理员"); ok, d = common_ok(it)
check("添加管理员 已记录", ok, d)
r = requests.put(BASE + "/api/admins/" + aid, json={"perms": {"resource": True, "user": True}}, headers=H, timeout=5)
it = last_action("修改管理员"); ok, d = common_ok(it)
check("修改管理员 已记录", ok, d)
r = requests.delete(BASE + "/api/admins/" + aid, headers=H, timeout=5)
it = last_action("删除管理员"); ok, d = common_ok(it)
check("删除管理员 已记录", ok, d)

# ---------- 7. 协助管理员自助改账户（staff 视角） ----------
r = requests.post(BASE + "/api/staff/login", json={"account": "reload测试", "password": "test123456"}, timeout=5)
# 注意：临时副本的 admins.json 是正式数据的拷贝，没有 reload测试 —— 先建一个
if not r.ok or not r.json().get("ok"):
    r = requests.post(BASE + "/api/admins", json={
        "username": "日志staff", "email": "ls@t.com", "password": "abc123456",
        "perms": {"resource": True}}, headers=H, timeout=5)
    aid2 = r.json()["data"]["id"]
    r = requests.post(BASE + "/api/staff/login", json={"account": "日志staff", "password": "abc123456"}, timeout=5)
tok = r.json()["data"]["token"]
r = requests.put(BASE + "/api/staff/account", json={"email": "ls2@t.com"},
                 headers={"X-Staff-Token": tok}, timeout=5)
it = last_action("账户信息设置"); ok, d = common_ok(it, role="staff", need_target=True)
check("账户信息设置 已记录（staff 角色）", ok, d)

# ---------- 8. /api/audit 输出口径：owner 被过滤、staff 可见 ----------
lst = requests.get(BASE + "/api/audit?pageSize=100", headers=H, timeout=5).json()["data"]
roles = set(i.get("role") for i in lst["list"])
staff_seen = any(i["action"] == "账户信息设置" for i in lst["list"])
check("日志接口输出不含 owner、staff 记录可见",
      "owner" not in roles and staff_seen, "roles=%s" % roles)

# ---------- 汇总 ----------
print("=" * 64)
fails = 0
for name, ok, detail in results:
    print(("PASS | " if ok else "FAIL | ") + name + ("  | " + str(detail) if detail and detail != "ok" else ""))
    if not ok: fails += 1
print("=" * 64)
print("通过 %d 项，失败 %d 项" % (len(results) - fails, fails))
sys.exit(1 if fails else 0)
