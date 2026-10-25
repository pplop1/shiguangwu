# -*- coding: utf-8 -*-
"""协助管理员令牌：随机性 / 有效期 / 过期失效（隔离数据）

跑：python _tmptest/staff_token_check.py
"""
import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
import time

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NODE = r"C:\Users\32161\.workbuddy\binaries\node\versions\22.22.2-6\node.exe"
REAL_DATA = os.path.join(ROOT, "data")
cfg = open(os.path.join(ROOT, "server", "config.js"), encoding="utf-8").read()
PWD = re.search(r"adminPassword:\s*'([^']*)'", cfg).group(1)


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


tmp = tempfile.mkdtemp(prefix="staff-token-")
data_dir = os.path.join(tmp, "data")
shutil.copytree(REAL_DATA, data_dir)
# 清掉可能存在的旧管理员，测试自己建一个
json.dump([], open(os.path.join(data_dir, "admins.json"), "w", encoding="utf-8"))

port = free_port()
env = dict(os.environ)
env.update({"PORT": str(port), "DATA_DIR": data_dir,
            "UPLOAD_DIR": os.path.join(tmp, "uploads"), "UPLOAD_URL_PREFIX": "/uploads"})
srv = subprocess.Popen([NODE, os.path.join(ROOT, "server", "server.js")],
                       cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
BASE = "http://127.0.0.1:%d" % port
for _ in range(80):
    try:
        if requests.get(BASE + "/api/site", timeout=1).status_code == 200:
            break
    except Exception:
        pass
    time.sleep(0.25)

passed = failed = 0


def log(ok, name, extra=""):
    global passed, failed
    print(("PASS | " if ok else "FAIL | ") + name + (" | " + extra if extra else ""))
    passed += 1 if ok else 0
    failed += 0 if ok else 1


try:
    uname = "令牌测试" + str(int(time.time()))[-5:]
    r = requests.post(BASE + "/api/admins",
                      json={"username": uname, "password": "staff123456", "perms": {"resource": True}},
                      headers={"X-Admin-Token": PWD}, timeout=5)
    log(r.status_code in (200, 201), "站长创建协助管理员", "HTTP %s" % r.status_code)

    r = requests.post(BASE + "/api/staff/login",
                      json={"account": uname, "password": "staff123456"}, timeout=5)
    tok = (r.json().get("data") or {}).get("token") or ""
    log(r.status_code == 200 and tok.startswith("st") and len(tok) >= 50,
        "登录返回加密随机令牌", "%s…（%d 位）" % (tok[:10], len(tok)))

    me = requests.get(BASE + "/api/staff/me", headers={"X-Staff-Token": tok}, timeout=5)
    log(me.status_code == 200, "令牌可以正常访问后台接口", "HTTP %s" % me.status_code)

    admins = json.load(open(os.path.join(data_dir, "admins.json"), encoding="utf-8"))
    a = admins[0]
    exp = a.get("tokenExpireAt") or ""
    exp_ts = 0
    try:
        exp_ts = time.mktime(time.strptime(exp[:19], "%Y-%m-%dT%H:%M:%S"))
    except Exception:
        pass
    log(abs(exp_ts - time.time()) > 20 * 24 * 3600, "令牌写入了 30 天有效期", exp)
    log(not re.search(r"\d{10,}", a.get("token", "")[2:]), "令牌里不再拼时间戳（旧格式会带 13 位毫秒）", a.get("token", "")[:12] + "…")

    # 手动把有效期改成昨天，模拟过期
    a["tokenExpireAt"] = "2000-01-01T00:00:00.000Z"
    json.dump(admins, open(os.path.join(data_dir, "admins.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    me2 = requests.get(BASE + "/api/staff/me", headers={"X-Staff-Token": tok}, timeout=5)
    log(me2.status_code == 200 and me2.json().get("data") is None,
        "过期令牌查不到身份（/staff/me 返回 null）", "HTTP %s" % me2.status_code)
    guard = requests.get(BASE + "/api/admins", headers={"X-Staff-Token": tok}, timeout=5)
    log(guard.status_code == 401, "过期令牌访问后台接口被拒绝", "HTTP %s" % guard.status_code)

    # 再登录一次会发新令牌
    r = requests.post(BASE + "/api/staff/login",
                      json={"account": uname, "password": "staff123456"}, timeout=5)
    tok2 = (r.json().get("data") or {}).get("token") or ""
    log(r.status_code == 200 and tok2 and tok2 != tok, "重新登录会换发新令牌")
finally:
    try: srv.kill()
    except Exception: pass
    shutil.rmtree(tmp, ignore_errors=True)

print("\n结果：%d 通过 / %d 失败" % (passed, failed))
raise SystemExit(1 if failed else 0)
