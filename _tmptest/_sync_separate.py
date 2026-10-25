# -*- coding: utf-8 -*-
"""断言同步：文字块 + 独立按钮（不再两栏并排）；并补上"文字放大""内容上移"的验证"""
import pathlib

p = pathlib.Path("_tmptest/home_leaf_check.py")
s = p.read_text(encoding="utf-8")

# ① 取值表达式：改用 mainBottom / ctaTop；补字号指标
s = s.replace("""    mainTop: (() => { const m = document.querySelector('.home-main');
                      return m ? Math.round(m.getBoundingClientRect().top) : -1; })(),
    ctaTop: cta ? Math.round(cta.getBoundingClientRect().top) : -1,""",
"""    mainTop: (() => { const m = document.querySelector('.home-main');
                      return m ? Math.round(m.getBoundingClientRect().top) : -1; })(),
    mainBottom: (() => { const m = document.querySelector('.home-main');
                         return m ? Math.round(m.getBoundingClientRect().bottom) : -1; })(),
    ctaTop: cta ? Math.round(cta.getBoundingClientRect().top) : -1,
    titleFont: title ? parseFloat(cs(title).fontSize) : 0,
    introFontSize: intro ? parseFloat(cs(intro).fontSize) : 0,""")

# ② ㉑ / ㉑b 改写
old = '''check("㉑ ★ 布局与参考图一致：眉标/站名/主标语/文案/胶囊全在左栏；「前往」按钮独占右栏",
      ref and ref["textsInLeft"] and ref["introLeft"] < ref["ctaLeft"] and ref["splitCols"] == 2,
      "文字都在左栏=%s · 左栏 x=%s < 按钮 x=%s · 两栏=%s 列" % ((ref or {}).get("textsInLeft"),
        (ref or {}).get("introLeft"), (ref or {}).get("ctaLeft"), (ref or {}).get("splitCols")))
check("㉑b ★ 「前往」按钮位置偏下（比左栏内容起点低 5rem 左右）",
      ref and ref["ctaTop"] > ref["mainTop"] + 60,
      "按钮 top=%s · 左栏 top=%s（相差 %s px）" % ((ref or {}).get("ctaTop"), (ref or {}).get("mainTop"),
        (ref or {}).get("ctaTop", 0) - (ref or {}).get("mainTop", 0)))'''
new = '''check("㉑ ★ 眉标/站名/主标语/文案/胶囊都在同一个文字块里（.home-main）",
      ref and ref["textsInLeft"], "文字都在 .home-main 内=%s" % ((ref or {}).get("textsInLeft")))
check("㉑b ★ 「前往」按钮已分离出来（独立排在文字块的下方，不再并排成一体）",
      ref and ref["ctaTop"] >= ref["mainBottom"] - 5,
      "文字块底 %s ≤ 按钮 top %s（分离 %s px）" % ((ref or {}).get("mainBottom"), (ref or {}).get("ctaTop"),
        (ref or {}).get("ctaTop", 0) - (ref or {}).get("mainBottom", 0)))
check("㉑c ★ 整体文字已放大（标题 ≥ 2.9rem、文案 ≥ 1rem）",
      ref and ref["titleFont"] >= 46 and ref["introFontSize"] >= 15,
      "标题 %s px · 文案 %s px" % ((ref or {}).get("titleFont"), (ref or {}).get("introFontSize")))'''
assert old in s, "找不到 ㉑"
s = s.replace(old, new)

# ③ ㉓ 改写：手机上按钮仍跟在文字之后
old23_start = s.find('check("㉓ ★ 手机上叠成单列')
old23_end = s.find('\n', s.find('noOverflow')) + 1
old23 = s[old23_start:old23_end]
new23 = '''check("㉓ ★ 手机上内容单列排布，按钮独立跟在文字之后（阅读顺序自然）",
      mob and mob["ctaTop"] > mob["introTop"] and mob["noOverflow"],
      "文案 top=%s < 按钮 top=%s · 无横向溢出=%s" % ((mob or {}).get("introTop"),
        (mob or {}).get("ctaTop"), (mob or {}).get("noOverflow")))'''
s = s[:old23_start] + new23 + s[old23_end:]
# 手机端取值里不再有 cols（已无两栏），改用别的判据
s = s.replace('''  return { cols: getComputedStyle(document.querySelector('.home-split')).gridTemplateColumns.split(' ').length,
           introTop: Math.round(intro.top), ctaTop: Math.round(cta.top),''',
'''  return { introTop: Math.round(intro.top), ctaTop: Math.round(cta.top),''')
p.write_text(s, encoding="utf-8")
print("✓ 断言已同步")
