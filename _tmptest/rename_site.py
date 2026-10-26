# -*- coding: utf-8 -*-
"""把站点名称改成「乐盘」（走正规的 PUT /api/settings，原子写 + rev 锁）

用法：python _tmptest/rename_site.py "乐盘" "乐盘 · 网盘资源分享"
"""
import json, os, re, sys
import requests

PROJECT = r"D:\项目\share"
BASE = "http://localhost:3000"
CFG = open(os.path.join(PROJECT, "server", "config.js"), encoding="utf-8").read()
_m = re.search(r"adminPassword:[^\n]*\|\|\s*'([^']+)'", CFG)
PWD = _m.group(1) if _m else ""

NAME = sys.argv[1] if len(sys.argv) > 1 else "乐盘"
TITLE = sys.argv[2] if len(sys.argv) > 2 else "乐盘 · 网盘资源分享"

s = requests.Session()
s.trust_env = False

tok = s.post(BASE + "/api/login", json={"password": PWD}, timeout=5).json()["data"]["token"]
print("登录成功")

cur = json.load(open(os.path.join(PROJECT, "data", "settings.json"), encoding="utf-8"))
print("改前：siteName=%r  siteTitle=%r  rev=%s" % (cur.get("siteName"), cur.get("siteTitle"), cur.get("rev")))

r = s.put(BASE + "/api/settings",
          headers={"X-Admin-Token": tok, "Content-Type": "application/json"},
          json={"rev": cur.get("rev"), "siteName": NAME, "siteTitle": TITLE},
          timeout=8).json()
print("保存结果：", r.get("ok"), r.get("message"))

after = json.load(open(os.path.join(PROJECT, "data", "settings.json"), encoding="utf-8"))
print("改后：siteName=%r  siteTitle=%r  rev=%s" % (after.get("siteName"), after.get("siteTitle"), after.get("rev")))

site = s.get(BASE + "/api/site", timeout=5).json()["data"]
print("接口 /api/site：siteName=%r  siteTitle=%r" % (site.get("siteName"), site.get("siteTitle")))

html = s.get(BASE + "/list", timeout=5).text
import re as _re
print("页面 <title>：", (_re.search(r"<title>(.*?)</title>", html, _re.S) or [None, "?"])[1])
print("og:site_name：", (_re.search(r'og:site_name" content="(.*?)"', html) or [None, "?"])[1])
