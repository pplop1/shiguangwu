# -*- coding: utf-8 -*-
"""访问密码闸门验证
开启后：未验证只能看到密码页 / 内容接口 403；口令错误有明确提示与限流；
验证通过拿 30 天通行证；后台入口不受影响；关闭后前台恢复。
"""
import json, os, shutil, socket, subprocess, sys, time, atexit
import requests

PROJECT = r"D:\项目\share"
NODE = shutil.which("node")
TMP = os.path.join(PROJECT, "_tmptest", ".gate-data")
report, fails = [], []

def log(ok, name, extra=""):
    if not ok: fails.append(name)
    line = "%s | %s%s" % ("PASS" if ok else "FAIL", name, (" | " + str(extra)) if extra else "")
    report.append(line); print(line)

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

srv = None
def cleanup():
    try:
        if srv: srv.kill()
    except Exception: pass
    shutil.rmtree(TMP, ignore_errors=True)
atexit.register(cleanup)
cleanup(); os.makedirs(TMP, exist_ok=True)
for n in os.listdir(os.path.join(PROJECT, "data")):
    f = os.path.join(PROJECT, "data", n)
    if os.path.isfile(f): shutil.copy2(f, os.path.join(TMP, n))
# 清后台密码哈希，测试用固定密码登录后台
sp = os.path.join(TMP, "settings.json")
st = json.load(open(sp, encoding="utf-8"))
st.pop("adminPasswordHash", None); st.pop("adminPasswordEnc", None)
st["gateEnabled"] = False; st["gatePasswordHash"] = ""
json.dump(st, open(sp, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

APP = free_port(); BASE = "http://127.0.0.1:%d" % APP
srv = subprocess.Popen([NODE, os.path.join(PROJECT, "server", "server.js")], cwd=PROJECT,
                       env=dict(os.environ, OBFUSCATE="0", PORT=str(APP), DATA_DIR=TMP),
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
for _ in range(80):
    try:
        if requests.get(BASE + "/health", timeout=1, proxies={"http": None}).ok: break
    except Exception: pass
    time.sleep(0.2)

s = requests.Session(); s.trust_env = False
PWD = "gate1234"

# ---------- 1. 默认未启用 ----------
r = s.get(BASE + "/list", timeout=5)
log(r.status_code == 200 and "本站为私密站点" not in r.text, "默认（未启用）时前台正常访问")

tok = (s.post(BASE + "/api/login", json={"password": "admin123"}, timeout=5).json().get("data") or {}).get("token", "")
AH = {"X-Admin-Token": tok}
log(bool(tok), "站长登录")

# ---------- 2. 开启闸门 ----------
setr = s.put(BASE + "/api/settings", headers=AH, json={
    "gateEnabled": True, "gatePassword": PWD}, timeout=5)
log(setr.status_code == 200, "后台开启访问密码", setr.status_code)

# ---------- 3. 未验证：页面 → 密码页 ----------
anon = requests.Session(); anon.trust_env = False
r = anon.get(BASE + "/list", timeout=5)
log(r.status_code == 200 and "本站为私密站点" in r.text and "请输入访问密码" in r.text,
    "未验证访问页面 → 返回密码页（含提示文案）")
log("拾光坞" in r.text, "密码页标题用的是站点名（不是写死的）")
log("<input" in r.text and 'type="password"' in r.text, "密码页有密码输入框")
log("__SITE__" not in r.text and "__NEXT__" not in r.text, "占位符已被替换（没有漏模板变量）")

# ---------- 4. 未验证：接口 → 403 ----------
r = anon.get(BASE + "/api/resources?pageSize=5", timeout=5)
j = r.json() if r.headers.get("Content-Type", "").startswith("application/json") else {}
log(r.status_code == 403 and j.get("gate") is True, "未验证访问内容接口 → 403 且标记 gate",
    "%s %s" % (r.status_code, j.get("message")))

# 静态资源要放行，否则密码页自己加载不出来
r = anon.get(BASE + "/css/base.css", timeout=5)
log(r.status_code == 200, "静态资源不受闸门影响（密码页能正常加载样式）")

# 后台入口不受影响
for p in ["/mgr-9f2c7e", "/staff-x3k9d2"]:
    r = anon.get(BASE + p, timeout=5)
    ok = r.status_code == 200 and "本站为私密站点" not in r.text
    log(ok, "后台入口不受闸门影响：" + p, r.status_code)

# ---------- 5. 验证接口 ----------
r = anon.post(BASE + "/api/gate/verify", json={"password": ""}, timeout=5)
log(r.status_code == 403, "空密码被拒绝", r.status_code)
log((r.json().get("message") or "") == "访问密码不正确，请重新输入",
    "空密码的错误文案与设定一致", r.json().get("message"))

r = anon.post(BASE + "/api/gate/verify", json={"password": "wrong-pass"}, timeout=5)
log(r.status_code == 403, "错误密码被拒绝", r.status_code)

r = anon.post(BASE + "/api/gate/verify", json={"password": PWD}, timeout=5)
sc = r.headers.get("Set-Cookie", "")
log(r.status_code == 200 and "sg_pass=" in sc, "正确密码 → 下发通行证 Cookie", sc[:60])
log("HttpOnly" in sc and "SameSite=Strict" in sc, "通行证为 HttpOnly + SameSite=Strict")
log("Max-Age=2592000" in sc, "通行证有效期 30 天", sc[-40:])

# ---------- 6. 带通行证访问 ----------
r = anon.get(BASE + "/list", timeout=5)
log(r.status_code == 200 and "本站为私密站点" not in r.text, "带通行证后可以正常访问页面")
r = anon.get(BASE + "/api/resources?pageSize=5", timeout=5)
# 通过闸门 ≠ 已登录：资源接口本身还要求用户登录（401 是正确行为）
j2 = r.json() if r.headers.get("Content-Type", "").startswith("application/json") else {}
log(not (r.status_code == 403 and j2.get("gate") is True),
    "通过闸门后不再被闸门拦截（401=仍需用户登录，属正常）",
    "%s %s" % (r.status_code, j2.get("message", "")))

# ---------- 7. 错误口令限流 ----------
anon2 = requests.Session(); anon2.trust_env = False
codes = []
for i in range(6):
    rr = anon2.post(BASE + "/api/gate/verify", json={"password": "bad" + str(i)}, timeout=5)
    codes.append(rr.status_code)
log(429 in codes, "连续输错会被限流（429）", codes)

# ---------- 8. 关闭闸门后恢复 ----------
s.put(BASE + "/api/settings", headers=AH, json={"gateEnabled": False}, timeout=5)
fresh = requests.Session(); fresh.trust_env = False
r = fresh.get(BASE + "/list", timeout=5)
log(r.status_code == 200 and "本站为私密站点" not in r.text, "关闭闸门后访客恢复直接访问")

# ---------- 9. 口令校验规则 ----------
r = s.put(BASE + "/api/settings", headers=AH, json={"gatePassword": "abc"}, timeout=5)
log(r.status_code == 400 and "至少 4 位" in (r.json().get("message") or ""),
    "口令太短被拒绝", r.json().get("message"))

print()
print("===== 通过 %d 项，失败 %d 项 =====" % (len(report) - len(fails), len(fails)))
open(os.path.join(PROJECT, "_tmptest", "gate-report.txt"), "w", encoding="utf-8").write("\n".join(report))
sys.exit(1 if fails else 0)
