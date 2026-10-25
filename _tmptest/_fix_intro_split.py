# -*- coding: utf-8 -*-
"""
按用户澄清调整：
1. 黑框（左栏卡片）内容 → 改成「资源小站」这个站点的介绍文字
2. 「本站介绍」（三段免责说明）→ 回到它原来的位置：页面下方、页脚之前（一字不改，从备份取回）
3. 其余布局（上通栏 + 下两栏、按钮位置）保持不动
"""
import re, pathlib

# ---------- ① 从备份取回三段免责说明（保证原文一致） ----------
bak = pathlib.Path("_tmptest/index.html.bak").read_text(encoding="utf-8")
i = bak.find('<!-- 内容说明：围绕') 
j = bak.find('  </main>')
block = bak[i:j].rstrip("\n")
paras = re.findall(r'<p>\s*(.*?)\s*</p>', block, re.S)
assert len(paras) == 3, "备份里的介绍段不是 3 段"
about_html = "\n".join("      <p>\n        %s\n      </p>" % " ".join(x.split()) for x in paras)

# ---------- ② 改 index.html ----------
p = pathlib.Path("public/index.html")
s = p.read_text(encoding="utf-8")

# 2a. 左栏卡片内容 → 站点介绍
old_intro_start = s.find('        <div class="home-intro">')
old_intro_end = s.find('        </div>', s.find('</p>', old_intro_start))
assert old_intro_start != -1 and old_intro_end != -1, "定位左栏卡片失败"
new_intro = '''        <div class="home-intro">
          <h2 class="home-intro-title">关于资源小站</h2>
          <p>
            资源小站是一个专注「找得到、用得上」的资源导航站。我们把散落在各处的公开资源
            按主题收拢到一处，标注清楚分类、适用范围与基本信息，让你不必在十几个页面之间
            来回翻找，打开就能看到真正需要的那一份。
          </p>
          <p>
            无论你是学生、上班族，还是只想随手逛逛，都能在这里快速定位到目标内容。我们
            持续更新收录，也在持续打磨分类与检索体验——目标是让「找资源」这件事，变得
            简单一些。
          </p>
'''
s = s[:old_intro_start] + new_intro + s[old_intro_end:]

# 2b. 页面下方恢复「本站介绍」段（页脚之前，位置与原来一致）
anchor = '  </main>'
assert anchor in s
restore = '''
    <!-- 内容说明：围绕「资源来自网络收集、仅供学习交流」展开（向下滚动才看得到） -->
    <section class="home-about">
      <h2 class="home-about-title">关于本站内容</h2>
%s
    </section>

''' % about_html
s = s.replace(anchor, restore + anchor, 1)
p.write_text(s, encoding="utf-8")
print("✓ index.html：黑框改为站点介绍；免责说明已回到页脚之前")

# ---------- ③ CSS：把 .home-about 样式加回来（放在两栏样式之后） ----------
c = pathlib.Path("public/css/layout.css")
t = c.read_text(encoding="utf-8")
add = '''
/* ---------------------------------------------------------------
   页面下方的「本站介绍」（免责说明三段）：保持在页脚之前的位置不动
   --------------------------------------------------------------- */
.home-about {
  max-width: 46rem;
  margin: 3.2rem auto 4rem;
  padding: 2.1333rem 2.4rem;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-sm);
  text-align: left;
  animation: fadeUp var(--dur-slow) var(--ease-out) backwards;
}
.home-about-title {
  display: flex;
  align-items: center;
  font-size: 1.2rem;
  font-weight: 700;
  letter-spacing: -0.3px;
  margin-bottom: 1.3333rem;
}
.home-about-title::before {
  content: '';
  width: 4px;
  height: 18px;
  border-radius: 99px;
  background: var(--primary);
  margin-right: 0.6667rem;
  flex-shrink: 0;
}
.home-about p {
  font-size: 0.9rem;
  line-height: 2;
  color: var(--text-2);
  margin-bottom: 1.2rem;
}
.home-about p:last-child { margin-bottom: 0; }
'''
t = t.rstrip() + "\n" + add
c.write_text(t, encoding="utf-8")
print("✓ layout.css：.home-about 样式已恢复")
