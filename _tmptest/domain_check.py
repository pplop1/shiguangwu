# -*- coding: utf-8 -*-
"""域名可用性批量查询（走各注册局的 RDAP 接口，比搜索引擎准）
- 404 = 未注册（可以买）；200 = 已注册；429 = 被限流
- 先用一段随机域名做自检，确认 404 确实是「未注册」
"""
import json, os, random, string, time, urllib.request

IANA = "https://data.iana.org/rdap/dns.json"
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".rdap-boot.json")

def boot():
    if os.path.isfile(CACHE):
        return json.load(open(CACHE, encoding="utf-8"))
    req = urllib.request.Request(IANA, headers={"User-Agent": "curl/8"})
    d = json.load(urllib.request.urlopen(req, timeout=25))
    json.dump(d, open(CACHE, "w", encoding="utf-8"), ensure_ascii=False)
    return d

BOOT = boot()

def endpoint(tld):
    for names, urls in BOOT.get("services", []):
        if tld in names:
            return urls[0]
    return None

def status(domain, tld):
    ep = endpoint(tld)
    if not ep:
        return "NO-RDAP"
    url = ep.rstrip("/") + "/domain/" + domain
    req = urllib.request.Request(url, headers={"User-Agent": "curl/8", "Accept": "application/rdap+json"})
    try:
        r = urllib.request.urlopen(req, timeout=15)
        return str(r.status)            # 200 = 已注册
    except urllib.error.HTTPError as e:
        return str(e.code)              # 404 = 未注册；429 = 限流
    except Exception:
        return "ERR"

NAMES = ["panku", "lepan", "wopan", "yuncang", "shiguangwu", "shiguangcang",
         "diskku", "51pan", "ziyuancang", "panjia"]
TLDS = ["com", "net", "cn", "cc", "top", "xyz", "link", "site",
        "online", "cloud", "fun", "shop", "space", "icu", "cyou", "vip", "me"]

if __name__ == "__main__":
    # 1) 自检：随机域名理论上是 404（未注册）
    rnd = "".join(random.choice(string.ascii_lowercase) for _ in range(14))
    print("自检（随机域名应为 404=未注册）：")
    for t in ["com", "site", "top", "cn"]:
        print("   %s.%s -> %s" % (rnd, t, status(rnd + "." + t, t)))
    print()

    # 2) 正式查询
    print("%-14s %s" % ("名字", " ".join("%-7s" % t for t in TLDS)))
    for n in NAMES:
        row = []
        for t in TLDS:
            s = status("%s.%s" % (n, t), t)
            row.append("%-7s" % s)
            time.sleep(0.15)
        print("%-14s %s" % (n, " ".join(row)))
    print()
    print("说明：404 = 可以注册；200 = 已被注册；429 = 查询太频繁被限流；NO-RDAP = 该后缀查不了")
