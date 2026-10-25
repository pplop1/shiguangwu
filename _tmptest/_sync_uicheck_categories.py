# -*- coding: utf-8 -*-
"""ui-check 同步：分类页已下线 → 删相关断言；侧栏只剩一项；新增「按分类筛选」下拉的断言"""
import pathlib

p = pathlib.Path("tools/ui-check.py")
s = p.read_text(encoding="utf-8")
orig = s

# ---------- ① 删掉整块「资源分类页」断言（含"点分类卡片跳转"那段）----------
i = s.find("# 资源分类页（一张张分类卡片）")
j = s.find('    "筛选后的资源列表正常加载", (landed or {}).get("count"))')
assert i != -1 and j != -1, "找不到分类页断言块"
j = s.find("\n", j) + 1
s = s[:i] + s[j:]
print("✓ 已删除「资源分类页」整块断言")

# ---------- ② 侧栏导航测试：改为「只剩全部资源一项 + 点击后仍停在列表页」----------
i = s.find("# 站内导航（左侧竖排菜单）：资源中心两个页面互相能跳")
j = s.find('log(bool(nav1) and nav1["path"] == "/categories" and nav1["active"] == "资源分类",')
assert i != -1 and j != -1, "找不到侧栏导航测试"
j = s.find("\n", s.find('((nav1 or {}).get("active")))', j)) + 1
new_nav = '''# 站内导航（左侧竖排菜单）：分类页已下线，侧栏只剩「全部资源」一项
print("\\n--- 站内导航 ---")
goto("/list")
nav0 = ev("""(() => ({
  items: [...document.querySelectorAll('.side-nav .nav-link')].map(a => a.textContent.trim()),
  hrefs: [...document.querySelectorAll('.side-nav .nav-link')].map(a => a.getAttribute('href')),
  active: (document.querySelector('.nav-link.active .nav-label') || {}).textContent || ''
}))()""")
log(bool(nav0) and nav0["items"] == ["全部资源"] and not any("/categories" in h for h in (nav0 or {}).get("hrefs", [])),
    "侧栏只剩「全部资源」一项（「资源分类」已移除）",
    "共 %s 项：%s" % (len((nav0 or {}).get("items", [])), "、".join((nav0 or {}).get("items", []))))
log(bool(nav0) and nav0["active"] == "全部资源",
    "侧栏当前页高亮正确", "高亮「%s」" % ((nav0 or {}).get("active")))

'''
s = s[:i] + new_nav + s[j:]
print("✓ 侧栏导航测试已改造")

# ---------- ③ 删掉 /categories.html 老网址跳转断言 ----------
i = s.find('goto("/categories.html")')
if i != -1:
    j = s.find('log(legacy2 == "/categories"', i)
    j = s.find("\n", j) + 1
    s = s[:i] + s[j:]
    print("✓ 已删除 /categories.html 老网址断言")

# ---------- ④ 新增「按分类筛选」下拉的断言（挂在列表页工具条那段之后）----------
marker = 'log(bool(cats) and not cats["toolbar"]'      # 可能已随①删除，做兜底
anchor = 'log(bool(foot) and foot["navLinks"] == 0,'
assert anchor in s, "找不到插入锚点"
ins = '''# 工具条上的「按分类筛选」下拉（替代了原来的独立分类页）
drop = ev("""(() => {
  const sel = document.getElementById('categorySelect');
  if (!sel) return null;
  return { opts: sel.options.length, first: sel.options[0].text, value: sel.value,
           netdisk: !!document.getElementById('netdiskSelect') };
})()""")
log(bool(drop) and drop["opts"] >= 2 and drop["first"] == "全部分类" and drop["netdisk"],
    "★ 全部资源页有「按分类筛选」下拉（与网盘筛选并列）",
    "%s 个选项 · 首项「%s」 · 当前值 %s" % ((drop or {}).get("opts"), (drop or {}).get("first"), (drop or {}).get("value")))

'''
s = s.replace(anchor, ins + anchor, 1)
print("✓ 已新增「按分类筛选」下拉断言")

# ---------- ⑤ 文案更新 ----------
s = s.replace('"""界面验证：三个独立页面（首页 / 全部资源 / 资源分类）+ 顶栏搜索框',
              '"""界面验证：两个前台页面（首页 / 全部资源）+ 顶栏搜索框（资源分类页已于 2026-09-30 下线）')
s = s.replace("（首页/全部资源/资源分类）", "（首页/全部资源）")
s = s.replace("# ⚠️ /list、/categories 需要登录", "# ⚠️ /list 需要登录")
s = s.replace("# ⚠️ /list、/categories 需要登录态", "# ⚠️ /list 需要登录态")
s = s.replace("# 首页 = 网站介绍页（不放资源）；全部资源 = 完整资源库；资源分类 = 分类导航",
              "# 首页 = 网站介绍页（不放资源）；全部资源 = 完整资源库（分类筛选走工具栏下拉）")
p.write_text(s, encoding="utf-8")
print("✓ 文案已更新；文件有改动：", s != orig)
