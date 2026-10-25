# -*- coding: utf-8 -*-
"""清理本轮排查过程中产生的临时诊断文件（只删临时文件，保留 3 个正式脚本）"""
import os

T = r"D:\项目\share\tools"
KEEP = {"gen-covers.py", "selftest.js", "ui-check.py"}

targets = [
    "_tidy.py", "_tidy.txt", "_rebuild.py", "_rebuild.log",
    "_run.log", "_selftest.log", "_selftest2.txt", "_selftest-console.txt",
    "_t.txt", "_t1.txt", "_t2.txt", "_data.txt", "_tmp.txt", "_port.txt", "_ls.txt",
    "_catcheck.py", "_catlog.txt", "_count.py", "_count.txt", "_fix-lost.py",
    "_verify.txt", "_ok.py", "_ok.txt", "_final.txt",
    "selftest-report.txt", "selftest-console.txt", "ui-report.txt", "ui-error.txt",
    "_test-cover.png",
]
for f in os.listdir(T):
    if f.startswith("shot-") and f.endswith(".png"):
        targets.append(f)

removed, failed = [], []
for f in targets:
    p = os.path.join(T, f)
    if os.path.isfile(p):
        try:
            os.remove(p)
            removed.append(f)
        except Exception as e:
            failed.append("%s (%r)" % (f, e))

print("已删除 %d 个临时文件" % len(removed))
if failed:
    print("删除失败：", failed)
print("tools 目录：", sorted(os.listdir(T)))
