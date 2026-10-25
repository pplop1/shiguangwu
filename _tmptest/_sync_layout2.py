# -*- coding: utf-8 -*-
"""
同步断言到新结构（文字全进左栏 .home-main、右栏只剩按钮）：
· 「层级」段的取值对象 .home-hero-text → .home-main
· ㉑ 改为验证「文字全在左栏 / 按钮在右栏且偏下」
· ㉓ 改为验证「手机上单列，按钮跟在文字之后」
"""
import pathlib

p = pathlib.Path("_tmptest/home_leaf_check.py")
s = p.read_text(encoding="utf-8")
before = s

# ① 层级段：对象换成新的左栏容器
s = s.replace("const text = document.querySelector('.home-hero-text');",
              "const text = document.querySelector('.home-main');")
s = s.replace("hitText: !!(mid && mid.closest('.home-hero-text')),",
              "hitText: !!(mid && mid.closest('.home-main')),")

# ② 布局段：补上"文字是否都在左栏""按钮纵向位置"两个指标
s = s.replace("""    introLeft: intro ? Math.round(intro.getBoundingClientRect().left) : -1,""",
"""    textsInLeft: !!(badge && badge.closest('.home-main')) && !!(title && title.closest('.home-main'))
                 && !!(sub && sub.closest('.home-main')) && !!(chips && chips.closest('.home-main')),
    mainTop: (() => { const m = document.querySelector('.home-main');
                      return m ? Math.round(m.getBoundingClientRect().top) : -1; })(),
    ctaTop: cta ? Math.round(cta.getBoundingClientRect().top) : -1,
    introLeft: intro ? Math.round(intro.getBoundingClientRect().left) : -1,""")

# ③ ㉑ 断言改写
old21 = '''check("㉑ ★ 布局与参考图一致：上方通栏居中 + 下方左文右按钮并排",
      ref and abs(ref["titleMid"] - ref["pageMid"]) <= 2 and abs(ref["subMid"] - ref["pageMid"]) <= 2
      and ref["introLeft"] < ref["ctaLeft"] and ref["sameBand"] and ref["splitCols"] == 2,
      "标题/标语偏离页面中线 %s/%s px · 左栏 x=%s < 按钮 x=%s · 同一水平带=%s" % (
        abs((ref or {}).get("titleMid", 0) - (ref or {}).get("pageMid", 0)),
        abs((ref or {}).get("subMid", 0) - (ref or {}).get("pageMid", 0)),
        (ref or {}).get("introLeft"), (ref or {}).get("ctaLeft"), (ref or {}).get("sameBand")))'''
new21 = '''check("㉑ ★ 布局与参考图一致：眉标/站名/主标语/文案/胶囊全在左栏；「前往」按钮独占右栏",
      ref and ref["textsInLeft"] and ref["introLeft"] < ref["ctaLeft"] and ref["splitCols"] == 2,
      "文字都在左栏=%s · 左栏 x=%s < 按钮 x=%s · 两栏=%s 列" % ((ref or {}).get("textsInLeft"),
        (ref or {}).get("introLeft"), (ref or {}).get("ctaLeft"), (ref or {}).get("splitCols")))
check("㉑b ★ 「前往」按钮位置偏下（比左栏内容起点低 5rem 左右）",
      ref and ref["ctaTop"] > ref["mainTop"] + 60,
      "按钮 top=%s · 左栏 top=%s（相差 %s px）" % ((ref or {}).get("ctaTop"), (ref or {}).get("mainTop"),
        (ref or {}).get("ctaTop", 0) - (ref or {}).get("mainTop", 0)))'''
assert old21 in s, "找不到 ㉑"
s = s.replace(old21, new21)

# ④ ㉓ 断言改写：手机上按钮跟在文字之后
old23 = '''check("㉓ ★ 手机上叠成单列，且「前往」按钮排在文案之前（先看到入口）",
      mob and mob["cols"] == 1 and mob["ctaTop"] < mob["introTop"] and mob["noOverflow"],
      "单列=%s · 按钮 top=%s < 文案 top=%s · 无横向溢出=%s" % ((mob or {}).get("cols"),
        (mob or {}).get("ctaTop"), (mob or {}).get("introTop"), (mob or {}).get("noOverflow")))'''
new23 = '''check("㉓ ★ 手机上叠成单列，按钮跟在文字之后（阅读顺序自然）",
      mob and mob["cols"] == 1 and mob["ctaTop"] > mob["introTop"] and mob["noOverflow"],
      "单列=%s · 文案 top=%s < 按钮 top=%s · 无横向溢出=%s" % ((mob or {}).get("cols"),
        (mob or {}).get("introTop"), (mob or {}).get("ctaTop"), (mob or {}).get("noOverflow")))'''
assert old23 in s, "找不到 ㉓"
s = s.replace(old23, new23)

p.write_text(s, encoding="utf-8")
print("✓ 断言已同步（%s）" % ("有改动" if s != before else "⚠️ 未改动"))
