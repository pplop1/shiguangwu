# -*- coding: utf-8 -*-
"""
按用户澄清再改：
· 黑框区域 = 直接把**现有的那段说明文案**搬过来（原文照搬，不加标题、不做成"介绍框"）
· 右栏只剩「前往」按钮 + 信任胶囊（文案搬走了）
· 页面下方的「本站介绍」（免责三段）位置不动
"""
import pathlib

p = pathlib.Path("public/index.html")
s = p.read_text(encoding="utf-8")

# 取出右栏里那段文案的原文（一字不改）
lead_start = s.find('          <p class="home-lead">')
lead_end = s.find('</p>', lead_start) + len('</p>')
assert lead_start != -1 and lead_end != -1, "找不到 .home-lead"
lead_raw = s[lead_start:lead_end]
lead_text = " ".join(lead_raw.split("\n")[0:6])            # 仅用于日志
text_only = lead_raw[lead_raw.find('>') + 1:lead_raw.rfind('</p>')]
text_only = " ".join(text_only.split())                     # 规范空白，内容不变

# ① 左栏：换成这段文案（纯文字，无标题、无卡片框）
i = s.find('        <div class="home-intro">')
j = s.find('        </div>', s.find('</p>', i))
assert i != -1 and j != -1, "定位左栏失败"
new_intro = '''        <p class="home-intro">
          %s
        </p>
''' % text_only
s = s[:i] + new_intro + s[j + len('        </div>'):]

# ② 右栏：删掉已经搬走的那段文案
s = s.replace(lead_raw, "")
# 清掉因此留下的多余空行
s = s.replace('<div class="home-hero-cta">\n\n\n', '<div class="home-hero-cta">\n')
s = s.replace('<div class="home-hero-cta">\n\n', '<div class="home-hero-cta">\n')
p.write_text(s, encoding="utf-8")
print("✓ index.html：文案已搬到左栏（原文照搬，无标题、无卡片）；右栏只剩按钮 + 胶囊")
print("   搬过去的文字长度：%d 字" % len(text_only))
print("   首句：%s…" % text_only[:34])
