# -*- coding: utf-8 -*-
"""把「顶栏与内容区统一」和本轮两栏布局的断言补进主验证脚本"""
import pathlib

p = pathlib.Path("_tmptest/home_leaf_check.py")
s = p.read_text(encoding="utf-8")
assert "check(\"⑰ ★ 落叶是连续飘落" in s, "定位 ⑰ 失败"

extra = '''
# ---------- 本轮：参考图布局（上通栏 + 下两栏）----------
ref = ev("""(() => {
  const cs = getComputedStyle;
  const badge = document.querySelector('.home-badge');
  const title = document.querySelector('.home-title');
  const sub = document.querySelector('.home-sub');
  const intro = document.querySelector('.home-intro');
  const cta = document.querySelector('.home-cta');
  const chips = document.querySelector('.home-chips');
  const split = document.querySelector('.home-split');
  const main = document.querySelector('main.page');
  const ic = intro ? cs(intro) : null;
  const mid = main.getBoundingClientRect();
  const cnt = el => { const r = el.getBoundingClientRect(); return Math.round(r.left + r.width / 2); };
  return {
    // 上方通栏是否居中
    badgeMid: badge ? cnt(badge) : -1, titleMid: title ? cnt(title) : -1,
    subMid: sub ? cnt(sub) : -1, pageMid: Math.round(mid.left + mid.width / 2),
    // 左栏（文案）与右栏（按钮）的横向关系
    introLeft: intro ? Math.round(intro.getBoundingClientRect().left) : -1,
    ctaLeft: cta ? Math.round(cta.getBoundingClientRect().left) : -1,
    sameBand: (intro && cta) ? (intro.getBoundingClientRect().top < cta.getBoundingClientRect().bottom
                                && cta.getBoundingClientRect().top < intro.getBoundingClientRect().bottom) : false,
    // 左栏"不是介绍框"：没有卡片底、边框、内边距
    introBg: ic ? ic.backgroundColor : '', introBorder: ic ? ic.borderTopWidth : '',
    introPad: ic ? ic.padding : '',
    introText: intro ? (intro.textContent || '').trim().slice(0, 18) : '',
    hasChips: !!chips, chipsCount: chips ? chips.querySelectorAll('li').length : 0,
    splitCols: split ? cs(split).gridTemplateColumns.split(' ').length : 0,
    // 顶栏与内容区是否同一套字号/颜色
    navFont: (() => { const l = [...document.querySelectorAll('.top-link')].find(a => a.textContent.trim() === '资源中心');
                      return l ? cs(l).fontSize : ''; })(),
    navColor: (() => { const l = [...document.querySelectorAll('.top-link')].find(a => a.textContent.trim() === '资源中心');
                       return l ? cs(l).color : ''; })(),
    introFont: ic ? ic.fontSize : '', introColor: ic ? ic.color : ''
  };
})()""")
check("⑱ ★ 黑框区域放的是那段说明文案（原文搬过来，不是另写的介绍）",
      ref and ref["introText"].startswith("我们持续从公开渠道"),
      "左栏开头：「%s…」" % ((ref or {}).get("introText")))
check("⑲ ★ 左栏不是「介绍框」（无白底、无边框、无内边距，就是一段文字）",
      ref and ref["introBg"] in ("rgba(0, 0, 0, 0)", "transparent")
      and ref["introBorder"] in ("0px", "0") and ref["introPad"] in ("0px", "0"),
      "背景=%s · 边框=%s · 内边距=%s" % ((ref or {}).get("introBg"), (ref or {}).get("introBorder"), (ref or {}).get("introPad")))
check("⑳ ★ 右栏只剩「前往」按钮 + 信任胶囊（文案已搬走）",
      ref and ref["hasChips"] and ref["chipsCount"] == 3,
      "胶囊 %s 个" % ((ref or {}).get("chipsCount")))
check("㉑ ★ 布局与参考图一致：上方通栏居中 + 下方左文右按钮并排",
      ref and abs(ref["titleMid"] - ref["pageMid"]) <= 2 and abs(ref["subMid"] - ref["pageMid"]) <= 2
      and ref["introLeft"] < ref["ctaLeft"] and ref["sameBand"] and ref["splitCols"] == 2,
      "标题/标语偏离页面中线 %s/%s px · 左栏 x=%s < 按钮 x=%s · 同一水平带=%s" % (
        abs((ref or {}).get("titleMid", 0) - (ref or {}).get("pageMid", 0)),
        abs((ref or {}).get("subMid", 0) - (ref or {}).get("pageMid", 0)),
        (ref or {}).get("introLeft"), (ref or {}).get("ctaLeft"), (ref or {}).get("sameBand")))
check("㉒ ★ 顶栏与内容区仍是同一套字号/颜色（没被这轮改动破坏）",
      ref and ref["navFont"] == ref["introFont"] and ref["navColor"] == ref["introColor"],
      "字号 导航 %s / 文案 %s · 颜色 %s / %s" % ((ref or {}).get("navFont"), (ref or {}).get("introFont"),
        (ref or {}).get("navColor"), (ref or {}).get("introColor")))

# 手机端：叠成单列，且按钮排在文案之前
send("Emulation.setDeviceMetricsOverride", {"width": 390, "height": 844, "deviceScaleFactor": 2, "mobile": True})
time.sleep(0.8)
mob = ev("""(() => {
  const intro = document.querySelector('.home-intro').getBoundingClientRect();
  const cta = document.querySelector('.home-cta').getBoundingClientRect();
  return { cols: getComputedStyle(document.querySelector('.home-split')).gridTemplateColumns.split(' ').length,
           introTop: Math.round(intro.top), ctaTop: Math.round(cta.top),
           noOverflow: document.documentElement.scrollWidth <= window.innerWidth + 1 };
})()""")
send("Emulation.clearDeviceMetricsOverride"); time.sleep(0.5)
check("㉓ ★ 手机上叠成单列，且「前往」按钮排在文案之前（先看到入口）",
      mob and mob["cols"] == 1 and mob["ctaTop"] < mob["introTop"] and mob["noOverflow"],
      "单列=%s · 按钮 top=%s < 文案 top=%s · 无横向溢出=%s" % ((mob or {}).get("cols"),
        (mob or {}).get("ctaTop"), (mob or {}).get("introTop"), (mob or {}).get("noOverflow")))

'''
anchor = "i = send(\"Page.captureScreenshot\""
assert anchor in s
s = s.replace(anchor, extra + anchor)
p.write_text(s, encoding="utf-8")
print("✓ 已补入 6 条布局/统一断言")
