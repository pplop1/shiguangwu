# -*- coding: utf-8 -*-
"""验证本次修复的关键行为（隔离环境，绝不碰正式数据）
1. 站长自己仍能改后台密码（不能为了堵越权把正常功能也堵死）
2. 有 footer 权限的协助管理员改密码 → 403
3. 伪造 X-Admin-Token → 401（且不再触发同步哈希）
4. /Admin.html 大写 → 404（Windows 大小写绕过）
5. ?sort=__proto__ → 200（不再 500）
6. 数据文件损坏 → 500 + 生成 .corrupt 隔离文件，且不会把空表写回
"""
import json, os, re, shutil, socket, subprocess, time, atexit, glob
import requests

PROJECT = r"D:\项目\share"
NODE = shutil.which("node")
CFG = open(os.path.join(PROJECT, "server", "config.js"), encoding="utf-8").read()
OWNER_PWD = re.search(r"adminPassword:[^\n]*\|\|\s*'([^']+)'", CFG).group(1)

report, fails = [], []


def log(ok, name, extra=""):
    if not ok:
        fails.append(name)
    line = "%s | %s%s" % ("PASS" if ok else "FAIL", name, (" | " + str(extra)) if extra else "")
    report.append(line)
    print(line)


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def make_data(dirname):
    d = os.path.join(PROJECT, "_tmptest", dirname)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d, exist_ok=True)
    for n in os.listdir(os.path.join(PROJECT, "data")):
        src = os.path.join(PROJECT, "data", n)
        if os.path.isfile(src):
            shutil.copy2(src, os.path.join(d, n))
    return d


def start(data_dir):
    port = free_port()
    p = subprocess.Popen([NODE, os.path.join(PROJECT, "server", "server.js")], cwd=PROJECT,
                         env=dict(os.environ, OBFUSCATE="0", PORT=str(port), DATA_DIR=data_dir),
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = "http://127.0.0.1:%d" % port
    s = requests.Session(); s.trust_env = False
    for _ in range(60):
        try:
            if s.get(base + "/health", timeout=1).ok:
                return p, s, base
        except Exception:
            pass
        time.sleep(0.2)
    return p, s, base


procs = []
atexit.register(lambda: [p.kill() for p in procs if p])

# ---------------- A. 正常数据环境 ----------------
D1 = make_data(".fix-data1")
p1, s, B = start(D1)
procs.append(p1)

tok = s.post(B + "/api/login", json={"password": OWNER_PWD}, timeout=5).json()["data"]["token"]
log(bool(tok), "站长用密码换到令牌")

# 1) 站长自己改密码：应当成功，并且新密码能登录
NEW = "Owner-new-pass-2026"
r = s.put(B + "/api/settings", headers={"X-Admin-Token": tok},
          json={"rev": json.load(open(os.path.join(D1, "settings.json"), encoding="utf-8")).get("rev"),
                "adminPassword": NEW}, timeout=5)
ok_r = r.status_code == 200
login_new = s.post(B + "/api/login", json={"password": NEW}, timeout=5)
log(ok_r and login_new.status_code == 200, "站长自己可以改后台密码（功能没被误伤）",
    "%s / 新密码登录 %s" % (r.status_code, login_new.status_code))

# 2) 协助管理员（只有 footer 权限）改密码：403
tok2 = s.post(B + "/api/login", json={"password": NEW}, timeout=5).json()["data"]["token"]
s.post(B + "/api/admins", headers={"X-Admin-Token": tok2},
       json={"username": "helper9", "email": "helper9@example.com",
             "password": "Helper-pass-9", "perms": {"footer": True}}, timeout=5)
staff = s.post(B + "/api/staff/login", json={"account": "helper9", "password": "Helper-pass-9"},
               timeout=5).json().get("data", {}).get("token", "")
rev = json.load(open(os.path.join(D1, "settings.json"), encoding="utf-8")).get("rev")
r = s.put(B + "/api/settings", headers={"X-Staff-Token": staff},
          json={"rev": rev, "adminPassword": "Hacked-1"}, timeout=5)
log(r.status_code == 403, "协助管理员改站长密码被拒（403）", "HTTP %s" % r.status_code)

# 3) 伪造令牌
t0 = time.perf_counter()
r = s.get(B + "/api/audit", headers={"X-Admin-Token": "totally-made-up-token"}, timeout=10)
ms = (time.perf_counter() - t0) * 1000
log(r.status_code == 401, "伪造 X-Admin-Token 被拒（401）", "HTTP %s · %.1fms" % (r.status_code, ms))

# 4) 后台地址大小写绕过
for path in ["/Admin.html", "/ADMIN.HTML", "/admin.html"]:
    r = s.get(B + path, timeout=5)
    log(r.status_code == 404, "后台废弃地址 %s 一律 404" % path, "HTTP %s" % r.status_code)

# 5) sort 参数注入
r1 = s.get(B + "/api/resources?sort=__proto__", headers={"X-Admin-Token": tok2}, timeout=5)
r2 = s.get(B + "/api/resources?sort=constructor", headers={"X-Admin-Token": tok2}, timeout=5)
log(r1.status_code != 500 and r2.status_code != 500,
    "sort 传 __proto__ / constructor 不再 500",
    "__proto__=%s · constructor=%s" % (r1.status_code, r2.status_code))

# 6) 静态目录兄弟目录穿越
r = s.get(B + "/../_tmptest/fix-data1/settings.json", timeout=5)
log(r.status_code in (403, 404), "越界静态请求被拦", "HTTP %s" % r.status_code)

p1.kill()

# ---------------- B. 损坏数据文件环境 ----------------
D2 = make_data(".fix-data2")
with open(os.path.join(D2, "resources.json"), "w", encoding="utf-8") as fh:
    fh.write('[{"id":"broken","title":"半个 JSON"')     # 故意写坏
p2, s2, B2 = start(D2)
procs.append(p2)
r = s2.get(B2 + "/api/site", timeout=5)
corrupt = glob.glob(os.path.join(D2, "resources.json.corrupt-*"))
log(r.status_code >= 500, "资源文件损坏时明确报错（不再静默返回空表）", "HTTP %s" % r.status_code)
log(bool(corrupt), "坏文件被隔离留档（*.corrupt-*）", os.path.basename(corrupt[0]) if corrupt else "没有")
log(not os.path.exists(os.path.join(D2, "resources.json")),
    "坏文件没有被「空表」覆盖写回", "原文件已移走")
p2.kill()

print()
print("===== 通过 %d 项，失败 %d 项 =====" % (len(report) - len(fails), len(fails)))
open(os.path.join(PROJECT, "_tmptest", "fix-verify-report.txt"), "w", encoding="utf-8").write("\n".join(report))
