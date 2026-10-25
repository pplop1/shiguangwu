# -*- coding: utf-8 -*-
"""leaf_nav_check.py 同步：去掉垂叶相关断言，补上「顶栏与内容区统一」的验证"""
import pathlib

p = pathlib.Path("_tmptest/leaf_nav_check.py")
s = p.read_text(encoding="utf-8")

# ② 那条只看导航类名的断言保留；把「观赏模式」里的 canopy 去掉
s = s.replace('''  return { items: items, canopy: document.querySelectorAll('.cl').length,
           leaves: document.querySelectorAll('.leaf').length };''',
'''  return { items: items, leaves: document.querySelectorAll('.leaf').length };''')
s = s.replace('''load()                                    # 回到普通模式取样
plain = ev("""({ canopy: document.querySelectorAll('.cl').length, leaves: document.querySelectorAll('.leaf').length })""")
load(BASE + "/?leaf=1")
boost = ev("""({ canopy: document.querySelectorAll('.cl').length, leaves: document.querySelectorAll('.leaf').length })""")
check("⑦ ★ 观赏模式真的更茂盛（垂叶与落叶数量都明显变多）",
      plain and boost and boost["canopy"] > plain["canopy"] and boost["leaves"] > plain["leaves"],
      "垂叶 %s→%s 片 · 落叶 %s→%s 片" % ((plain or {}).get("canopy"), (boost or {}).get("canopy"),
        (plain or {}).get("leaves"), (boost or {}).get("leaves")))''',
'''load()                                    # 回到普通模式取样
plain = ev("""({ leaves: document.querySelectorAll('.leaf').length })""")
load(BASE + "/?leaf=1")
boost = ev("""({ leaves: document.querySelectorAll('.leaf').length })""")
check("⑦ ★ 观赏模式真的更茂盛（飘落的叶子数量明显变多）",
      plain and boost and boost["leaves"] > plain["leaves"],
      "落叶 %s→%s 片" % ((plain or {}).get("leaves"), (boost or {}).get("leaves")))''')

# 新增「顶栏与内容区统一」一组断言（插在响应式之前）
anchor = "# ---------- ④ 响应式 ----------"
uni = '''# ---------- ③b 顶栏与内容区「同一套语言」 ----------
uni = ev("""(() => {
  const cs = getComputedStyle;
  const bar = document.querySelector('.topbar-inner');
  const home = document.querySelector('.home');
  const link = [...document.querySelectorAll('.top-link')].find(a => a.textContent.trim() === '垂叶');
  const lead = document.querySelector('.home-lead');
  const bars = cs(document.querySelector('.topbar'));
  const bR = bar.getBoundingClientRect(), hR = home.getBoundingClientRect();
  return {
    sameLeft: Math.abs(bR.left - hR.left) <= 1, sameRight: Math.abs(bR.right - hR.right) <= 1,
    barLeft: Math.round(bR.left), homeLeft: Math.round(hR.left),
    navFont: cs(link).fontSize, leadFont: lead ? cs(lead).fontSize : '',
    navColor: cs(link).color, leadColor: lead ? cs(lead).color : '',
    topbarBg: bars.backgroundColor, topbarLine: bars.borderBottomColor,
    padVar: cs(document.documentElement).getPropertyValue('--pad-x').trim()
  };
})()""")
check("⑩ ★ 顶栏与内容区共用同一条左右轴线（间距统一）",
      uni and uni["sameLeft"] and uni["sameRight"],
      "顶栏左 %s / 内容左 %s · --pad-x=%s" % ((uni or {}).get("barLeft"), (uni or {}).get("homeLeft"), (uni or {}).get("padVar")))
check("⑪ ★ 导航项字号与内容区说明文字同一档（字体统一）",
      uni and uni["navFont"] == uni["leadFont"],
      "导航 %s · 说明文字 %s" % ((uni or {}).get("navFont"), (uni or {}).get("leadFont")))
check("⑫ ★ 导航项颜色与内容区次级文字同一色（颜色统一）",
      uni and uni["navColor"] == uni["leadColor"],
      "导航 %s · 说明文字 %s" % ((uni or {}).get("navColor"), (uni or {}).get("leadColor")))
check("⑬ ★ 顶栏底色与内容区的天空色同色系（不再是生硬的一条纯白）",
      uni and uni["topbarBg"] not in ("rgb(255, 255, 255)", "rgba(0, 0, 0, 0)"),
      "顶栏底色 %s · 分隔线 %s" % ((uni or {}).get("topbarBg"), (uni or {}).get("topbarLine")))

'''
assert anchor in s
s = s.replace(anchor, uni + anchor)
p.write_text(s, encoding="utf-8")
print("✓ leaf_nav_check.py 已同步")
