# -*- coding: utf-8 -*-
"""隔离环境验证：有「站点设置」权限的协助管理员能否重置站长密码（越权接管）
- 随机端口 + data 副本，绝不碰正式数据
- 不打印任何真实密码
"""
import json, os, re, shutil, socket, subprocess, time, atexit, sys
import requests

PROJECT = r"D:\项目\share"
TMP = os.path.join(PROJECT, "_tmptest", ".priv-data")
NODE = shutil.which("node")
CFG = open(os.path.join(PROJECT, "server", "config.js"), encoding="utf-8").read()
OWNER_PWD = re.search(r"adminPassword:[^\n]*\|\|\s*'([^']+)'", CFG).group(1)

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

PORT = free_port()
BASE = "http://127.0.0.1:%d" % PORT
srv = None

def cleanup():
    global srv
    try:
        if srv: srv.kill()
    except Exception: pass
    shutil.rmtree(TMP, ignore_errors=True)
atexit.register(cleanup)

cleanup()
os.makedirs(TMP, exist_ok=True)
for n in os.listdir(os.path.join(PROJECT, "data")):
    p = os.path.join(PROJECT, "data", n)
    if os.path.isfile(p): shutil.copy2(p, os.path.join(TMP, n))

# 隔离副本里清掉后台密码哈希：否则登录只认真实密码，测试用固定密码进不去
_sp = os.path.join(TMP, "settings.json")
if os.path.exists(_sp):
    _st = json.load(open(_sp, encoding="utf-8"))
    _st.pop("adminPasswordHash", None)
    _st.pop("adminPasswordEnc", None)
    json.dump(_st, open(_sp, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

srv = subprocess.Popen([NODE, os.path.join(PROJECT, "server", "server.js")], cwd=PROJECT,
                       env=dict(os.environ, OBFUSCATE="0", PORT=str(PORT), DATA_DIR=TMP),
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
s = requests.Session(); s.trust_env = False
for _ in range(80):
    try:
        if s.get(BASE + "/health", timeout=1).ok: break
    except Exception: pass
    time.sleep(0.2)

print("隔离服务已起：", BASE)

# 1) owner 登录
tok = s.post(BASE + "/api/login", json={"password": OWNER_PWD}, timeout=5).json()["data"]["token"]
print("① 站长登录成功")

# 2) 创建一个只有「站点设置(footer)」权限的协助管理员
r = s.post(BASE + "/api/admins", headers={"X-Admin-Token": tok}, json={
    "username": "helper01", "email": "helper01@example.com",
    "password": "Helper-pass-123", "perms": {"footer": True},
}, timeout=5).json()
print("② 创建协助管理员(仅 footer 权限)：", r.get("ok"), r.get("message", ""))

# 3) 该协助管理员登录，拿自己的 staff 令牌
st = s.post(BASE + "/api/staff/login", json={
    "account": "helper01", "password": "Helper-pass-123"
}, timeout=5).json()
staff_tok = (st.get("data") or {}).get("token", "")
print("③ 协助管理员登录：", st.get("ok"), "令牌长度", len(staff_tok))

# 4) 用它调 PUT /api/settings，把站长密码改掉
NEW = "Pwned-by-helper-987"
r = s.put(BASE + "/api/settings", headers={"X-Staff-Token": staff_tok},
          json={"adminPassword": NEW}, timeout=5)
print("④ 协助管理员改站长密码：", r.status_code, r.json().get("message", ""))

# 5) 用新密码登录站长入口
r2 = s.post(BASE + "/api/login", json={"password": NEW}, timeout=5)
owned = r2.status_code == 200 and (r2.json().get("data") or {}).get("token")
print("⑤ 用新密码登录站长入口：", r2.status_code, "拿到 owner 令牌" if owned else "失败")

# 6) 若有 owner 令牌，验证能否读全站用户列表（最高权限标志）
if owned:
    r3 = s.get(BASE + "/api/users", headers={"X-Admin-Token": owned}, timeout=5)
    print("⑥ 以 owner 身份读用户列表：", r3.status_code, "条数",
          len((r3.json().get("data") or {}).get("list", [])))

print()
print("结论：", "❌ 可越权接管站长账号（严重）" if owned else "✅ 无法越权（已修复或不可利用）")
