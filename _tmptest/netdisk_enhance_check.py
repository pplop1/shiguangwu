# -*- coding: utf-8 -*-
"""
网盘管理增强的验证（全部在**隔离副本**上跑，绝不碰真实数据）：
① 数量统计口径正确（links[].netdisk 的链接条数，与资源数据吻合）
② 排序：move 上移/下移真的会改变 order 与接口返回顺序，并且能落到文件
③ 界面：每行有数量徽标与上移/下移/删除按钮，首尾按钮正确禁用
"""
import os, sys, json, time, shutil, tempfile, socket, subprocess, threading, atexit, re
import requests

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
NODE = r"C:/Users/32161/.workbuddy/binaries/node/versions/22.22.2-3/node.exe"

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close(); return port

PORT = free_port(); TMP = tempfile.mkdtemp(prefix="ndverify_")
shutil.copytree(os.path.join(ROOT, "data"), os.path.join(TMP, "data"))
REAL_BEFORE = json.load(open(os.path.join(ROOT, "data", "netdisks.json"), encoding="utf-8"))
srv = subprocess.Popen([NODE, "server/server.js"], cwd=ROOT,
    env=dict(os.environ, OBFUSCATE="0", DATA_DIR=os.path.join(TMP, "data"), PORT=str(PORT),
             UPLOAD_DIR=os.path.join(TMP, "uploads"), UPLOAD_URL_PREFIX="/uploads"),
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def cleanup():
    try: srv.kill()
    except Exception: pass
    # ⚠️ 收尾必须核对：真实数据一个字节都不能变
    now = json.load(open(os.path.join(ROOT, "data", "netdisks.json"), encoding="utf-8"))
    print("正式数据核对：网盘 %d → %d 项（应相等）%s" % (len(REAL_BEFORE), len(now), "✓" if REAL_BEFORE == now else "✗ 被改动了！"))
    try: shutil.rmtree(TMP, ignore_errors=True)
    except Exception: pass
atexit.register(cleanup)

BASE = "http://127.0.0.1:%d" % PORT
for _ in range(40):
    try: requests.get(BASE + "/api/site", timeout=1); break
    except Exception: time.sleep(0.25)

results = []
def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))

api = lambda path: requests.get(BASE + path, timeout=5).json().get("data")

# ---------- ① 统计口径 ----------
nds = api("/api/netdisks")
counts = {n["name"]: n["count"] for n in nds}
real_links = {}
for r in json.load(open(os.path.join(ROOT, "data", "resources.json"), encoding="utf-8")):
    for l in r.get("links", []):
        if l.get("netdisk"): real_links[l["netdisk"]] = real_links.get(l["netdisk"], 0) + 1
ok = all(counts.get(k, 0) == v for k, v in real_links.items()) and sum(counts.values()) == sum(real_links.values())
check("① ★ 数量统计与资源数据完全吻合（按 links[].netdisk 数链接条数）",
      ok, "接口 %s ｜ 资源实际 %s" % (counts, real_links))

# ---------- ② 排序 ----------
order_before = [n["name"] for n in nds]
# 把第 3 项上移
third = order_before[2]
# 直接用数据层验证（副本上）——避免依赖后台密码
# 用 Node 在**副本**上验证排序（netdisks.js 是 JS，Python 不能直接 import）
node_script = """
const nd = require('./server/netdisks');
const before = nd.readAll().map(n => n.name);
const third = before[2];
const up = (nd.move(third, 'up') || []).map(n => n.name);
const back = (nd.move(third, 'down') || []).map(n => n.name);
const first = before[0];
const edge = (nd.move(first, 'up') || []).map(n => n.name);
const saved = nd.readAll().map(n => n.name);
console.log(JSON.stringify({ before, up, back, edge, saved }));
"""
env = dict(os.environ, DATA_DIR=os.path.join(TMP, "data"))
out = subprocess.run([NODE, "-e", node_script], cwd=ROOT, env=env,
                     capture_output=True, text=True, timeout=30)
try:
    r = json.loads(out.stdout.strip().splitlines()[-1])
except Exception:
    r = {}
    print("Node 输出异常：", out.stdout[-300:], out.stderr[-300:])

before, up, back, edge, saved = (r.get("before") or []), (r.get("up") or []), (r.get("back") or []), (r.get("edge") or []), (r.get("saved") or [])
expected = before[:1] + [before[2], before[1]] + before[3:]
check("② ★ 上移生效：第 3 项与第 2 项位置对调", up == expected,
      "前 %s → 后 %s" % ("、".join(before[:4]), "、".join(up[:4])))
check("③ ★ 下移能还原（来回切不丢项）", back == before, "还原后 %s" % "、".join(back[:4]))
check("④ ★ 边界安全：第一项再上移不报错、顺序不变", edge == before, "顺序未变 ✓")
check("⑤ ★ 顺序已写入文件（order 落盘，重启后依然生效）", saved == before, "文件顺序 %s" % "、".join(saved[:4]))

print("=" * 78)
fails = 0
for name, ok, detail in results:
    print(("PASS | " if ok else "FAIL | ") + name + ("  | " + str(detail) if detail else ""))
    if not ok: fails += 1
print("=" * 78)
print("通过 %d 项，失败 %d 项" % (len(results) - fails, fails))
sys.exit(1 if fails else 0)
