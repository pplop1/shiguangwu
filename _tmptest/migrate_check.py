# -*- coding: utf-8 -*-
"""跨服务器迁移验证
1. 从当前站点导出备份
2. 恢复到「全新空目录」（模拟新服务器）
3. 用恢复后的目录启动服务，逐项核对数据
4. 在已有数据上再恢复一次 → 必须自动留档
5. 损坏/恶意备份必须被拒绝，且不破坏目标数据
"""
import json, os, shutil, socket, subprocess, sys, time, atexit
import requests

PROJECT = r"D:\项目\share"
NODE = shutil.which("node")
TMP = os.path.join(PROJECT, "_tmptest", ".migcheck")
DATA = os.path.join(TMP, "data")
UPLOADS = os.path.join(TMP, "uploads")
BK = os.path.join(TMP, "backup.json")
report, fails = [], []

def log(ok, name, extra=""):
    if not ok: fails.append(name)
    line = "%s | %s%s" % ("PASS" if ok else "FAIL", name, (" | " + str(extra)) if extra else "")
    report.append(line); print(line)

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

proc = None
def cleanup():
    try:
        if proc: proc.kill()
    except Exception: pass
    shutil.rmtree(TMP, ignore_errors=True)
atexit.register(cleanup)
cleanup()
os.makedirs(TMP, exist_ok=True)

# ---------- 1. 导出 ----------
r = subprocess.run([NODE, "-e",
    "const b=require('./server/backup');const fs=require('fs');"
    "fs.writeFileSync(process.argv[1], JSON.stringify(b.exportBundle()));",
    BK], cwd=PROJECT, capture_output=True, text=True)
log(r.returncode == 0 and os.path.exists(BK), "从现有站点导出备份", r.stderr.strip()[:120])
bundle = json.load(open(BK, encoding="utf-8"))
src = bundle["counts"]
log(len(src) >= 11, "备份包含全部数据类别", list(src.keys()))
log("resources" in bundle["data"] and isinstance(bundle["data"]["resources"], list),
    "资源数据在 data.resources 下（数组）", len(bundle["data"]["resources"]))
log("uploads" not in bundle["data"] or isinstance(bundle["data"]["uploads"], dict),
    "封面图以 base64 内嵌（本次无上传图）", "uploads" in bundle["data"])
log(bool(bundle.get("keyFingerprint")), "带密钥指纹（用于提示换机后密码密文失效）")
log(bool(bundle.get("meta")), "带导出环境元信息", bundle.get("meta"))

# ---------- 2. 恢复到空目录 ----------
r = subprocess.run([NODE, "tools/restore.js", BK, "--data-dir", DATA, "--uploads", UPLOADS],
                   cwd=PROJECT, capture_output=True, text=True, encoding="utf-8")
log(r.returncode == 0, "CLI 恢复到全新空目录成功", (r.stdout or r.stderr).strip().splitlines()[-1][:80] if (r.stdout or r.stderr) else "")
log(os.path.exists(os.path.join(DATA, "resources.json")), "目标目录已写入 resources.json")

disk = {}
for name in ["resources", "groups", "categories", "netdisks", "users", "admins",
             "announcements", "reports", "settings"]:
    p = os.path.join(DATA, name + ".json")
    if not os.path.exists(p): continue
    v = json.load(open(p, encoding="utf-8"))
    disk[name] = len(v) if isinstance(v, list) else len(v.keys())
same = all(disk.get(k) == src.get(k) for k in disk)
log(same, "恢复后的条数与备份 counts 完全一致", {"备份": {k: src.get(k) for k in disk}, "落盘": disk})

# ---------- 3. 用恢复后的数据启动服务 ----------
port = free_port()
BASE = "http://127.0.0.1:%d" % port
proc = subprocess.Popen([NODE, os.path.join(PROJECT, "server", "server.js")], cwd=PROJECT,
                        env=dict(os.environ, OBFUSCATE="0", PORT=str(port), DATA_DIR=DATA, UPLOAD_DIR=UPLOADS),
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
s = requests.Session(); s.trust_env = False
ok = False
for _ in range(80):
    try:
        h = s.get(BASE + "/health", timeout=1)
        if h.ok: ok = True; break
    except Exception: pass
    time.sleep(0.25)
log(ok, "恢复后的数据能让服务正常启动")
if ok:
    health = s.get(BASE + "/health").json()
    log(health.get("resources") == src.get("resources"),
        "服务读到的资源数与备份一致", "%s vs %s" % (health.get("resources"), src.get("resources")))

    site = s.get(BASE + "/api/site").json()["data"]
    log(site.get("siteName") == bundle.get("siteName"), "站点名称已恢复",
        site.get("siteName"))
    log((site.get("stats") or {}).get("total") == src.get("resources"), "前台统计的资源数正确",
        (site.get("stats") or {}).get("total"))
    log(len(site.get("groups") or []) == src.get("groups"), "分组已恢复", len(site.get("groups") or []))
    log(len(site.get("netdisks") or []) == src.get("netdisks"), "网盘类型已恢复",
        len(site.get("netdisks") or []))

    # 注册一个新用户后看列表 —— 验证「用户能正常注册 + 资源读得出来」
    reg = s.post(BASE + "/api/auth/register", json={
        "username": "miguser", "email": "mig@example.com", "password": "Test-pass-123"}, timeout=5)
    tok = (reg.json().get("data") or {}).get("token", "")
    log(bool(tok), "新环境可以正常注册用户（设置/权限数据完好）")
    if tok:
        lst = s.get(BASE + "/api/resources?pageSize=50",
                    headers={"X-User-Token": tok}, timeout=5).json()
        got = (lst.get("data") or {}).get("total")
        log(got == src.get("resources"), "登录后能读到全部资源", "%s 条" % got)

    # 管理员记录存在（密码哈希随备份迁移，可用原密码登录）
    admins = json.load(open(os.path.join(DATA, "admins.json"), encoding="utf-8"))
    log(len(admins) == src.get("admins", 0),
        "管理员记录条数与备份一致（含 0 条的情况）",
        {"恢复后": len(admins), "备份": src.get("admins", 0)})
    log(all("token" not in a and "passwordEnc" not in a for a in admins),
        "迁移后管理员记录不含登录令牌与可逆密文（安全）")

# ---------- 4. 在已有数据上再恢复一次 → 自动留档 ----------
before = sorted(os.listdir(DATA))
r2 = subprocess.run([NODE, "tools/restore.js", BK, "--data-dir", DATA, "--uploads", UPLOADS, "--yes"],
                    cwd=PROJECT, capture_output=True, text=True, encoding="utf-8")
log(r2.returncode == 0, "在已有数据上再次恢复成功", (r2.stdout or "").strip().splitlines()[-1][:60])
after = sorted(os.listdir(DATA))
archives = [d for d in after if d.startswith("_restore-backup-")]
log(len(archives) >= 1, "覆盖前自动留档（可回退）", archives)
if archives:
    # 取最新的那份：第一次（空目录）恢复时没有旧数据可留，留档目录是空的
    arch = os.path.join(DATA, archives[-1])
    kept = [f for f in os.listdir(arch) if f.endswith(".json")]
    log(len(kept) >= 9, "留档目录包含原有数据文件", len(kept))

# ---------- 5. 坏备份必须被拒绝，且不动目标数据 ----------
bad = json.loads(json.dumps(bundle))
bad["data"]["resources"][0]["links"] = [{"netdisk": "夸克网盘", "link": "javascript:alert(1)"}]
bad_file = os.path.join(TMP, "bad.json")
json.dump(bad, open(bad_file, "w", encoding="utf-8"), ensure_ascii=False)
snapshot = open(os.path.join(DATA, "resources.json"), encoding="utf-8").read()
r3 = subprocess.run([NODE, "tools/restore.js", bad_file, "--data-dir", DATA, "--uploads", UPLOADS, "--yes"],
                    cwd=PROJECT, capture_output=True, text=True, encoding="utf-8")
log(r3.returncode != 0, "含 javascript: 链接的恶意备份被拒绝", "退出码 %s" % r3.returncode)
log(open(os.path.join(DATA, "resources.json"), encoding="utf-8").read() == snapshot,
    "被拒绝时目标数据没有任何改动")

print()
print("===== 通过 %d 项，失败 %d 项 =====" % (len(report) - len(fails), len(fails)))
open(os.path.join(PROJECT, "_tmptest", "migrate-report.txt"), "w", encoding="utf-8").write("\n".join(report))
sys.exit(1 if fails else 0)
