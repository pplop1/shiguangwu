import os
T = r"D:\项目\share\tools"
for f in ("_ok.py", "_ok.txt", "_del.py"):
    p = os.path.join(T, f)
    if os.path.isfile(p):
        os.remove(p)
print(sorted(os.listdir(T)))
