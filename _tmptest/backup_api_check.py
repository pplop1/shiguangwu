# -*- coding: utf-8 -*-
"""备份 / 恢复 的接口级检查（隔离数据副本 + 随机端口，不碰正式数据）

跑： python _tmptest/backup_api_check.py
"""
import hashlib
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

passed = failed = 0


def log(ok, name, extra=""):
    global passed, failed
    print(("PASS | " if ok else "FAIL | ") + name + (" | " + extra if extra else ""))
    passed += 1 if ok else 0
    failed += 0 if ok else 1


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def hash_dir(d):
    h = hashlib.sha1()
    for f in sorted(os.listdir(d)):
        fp = os.path.join(d, f)
        if os.path.isfile(fp) and f.endswith(".json"):
            h.update(f.encode())
            h.update(open(fp, "rb").read())
    return h.hexdigest()


tmp = tempfile.mkdtemp(prefix="rs-backup-api-")
data_dir = os.path.join(tmp, "data")
shutil.copytree(REAL_DATA, data_dir)
real_before = hash_dir(REAL_DATA)

port = free_port()
env = dict(os.environ)
env.update({"PORT": str(port), "DATA_DIR": data_dir,
            "UPLOAD_DIR": os.path.join(tmp, "uploads"),
            "UPLOAD_URL_PREFIX": "/uploads"})
proc = subprocess.Popen([NODE, os.path.join(ROOT, "server", "server.js")],
                        cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

BASE = "http://127.0.0.1:%d" % port
for _ in range(60):
    try:
        if requests.get(BASE + "/api/site", timeout=1).status_code == 200:
            break
    except Exception:
        pass
    time.sleep(0.25)

try:
    print("\n【1】导出")
    r = requests.get(BASE + "/api/backup", headers={"X-Admin-Token": PWD}, timeout=10)
    log(r.status_code == 200, "GET /api/backup 返回 200", "HTTP %d" % r.status_code)
    log("attachment" in r.headers.get("Content-Disposition", ""), "带下载附件头",
        r.headers.get("Content-Disposition", ""))
    bundle = r.json()
    log(bundle.get("app") == "resource-share-site", "备份带 app 标记")
    log(not any("token" in a for a in bundle["data"]["admins"]), "管理员不含登录令牌")

    print("\n【2】权限")
    log(requests.get(BASE + "/api/backup", timeout=5).status_code == 401, "无令牌下载被拒绝")
    log(requests.get(BASE + "/api/reports", timeout=5).status_code == 401, "无令牌看反馈被拒绝")
    log(requests.post(BASE + "/api/backup/restore", json={}, timeout=5).status_code == 401,
        "无令牌恢复被拒绝")

    print("\n【3】恢复")
    new_title = "接口恢复测试-" + str(int(time.time()))
    bundle["data"]["resources"][0]["title"] = new_title
    r = requests.post(BASE + "/api/backup/restore", json=bundle,
                      headers={"X-Admin-Token": PWD}, timeout=30)
    log(r.status_code == 200, "POST /api/backup/restore 返回 200", "HTTP %d %s" % (r.status_code, r.text[:80]))
    got = requests.get(BASE + "/api/resources", params={"pageSize": 5},
                        headers={"X-Admin-Token": PWD}, timeout=5).json()["data"]["list"]
    log(any(x["title"] == new_title for x in got), "恢复后前台读到的是备份里的数据", new_title)
    logs = [d for d in os.listdir(data_dir) if d.startswith("_restore-backup-")]
    log(len(logs) == 1, "恢复前自动留档目录已创建", logs[0] if logs else "无")

    print("\n【4】非法包")
    r = requests.post(BASE + "/api/backup/restore", json={"app": "resource-share-site", "data": {"resources": "x"}},
                      headers={"X-Admin-Token": PWD}, timeout=5)
    log(r.status_code == 400, "结构不对的备份被拒绝（400）", r.json().get("message", ""))

    print("\n【5】正式数据未被改动")
    log(hash_dir(REAL_DATA) == real_before, "真实 data/ 哈希未变")

finally:
    try:
        proc.kill()
    except Exception:
        pass
    shutil.rmtree(tmp, ignore_errors=True)

print("\n结果：%d 通过 / %d 失败" % (passed, failed))
raise SystemExit(1 if failed else 0)
