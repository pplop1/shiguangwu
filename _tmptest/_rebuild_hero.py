# -*- coding: utf-8 -*-
"""
按参考图重构首页首屏：
· 上方通栏居中：眉标 / 站名 / 主标语
· 下方左右两栏：左 = 网站介绍内容（黑框位置）；右 = 支撑文案 + 「前往」按钮（红框位置）+ 信任胶囊
· 原本放在页面下方的介绍段（.home-about）内容移进左栏，避免重复
"""
import pathlib

p = pathlib.Path("public/index.html")
s = p.read_text(encoding="utf-8")

# ① 取出下方介绍段的内容（三段），改造成左栏的网站介绍
i = s.find('    <!-- 内容说明：围绕「资源来自网络收集、仅供学习交流」展开（向下滚动才看得到） -->')
j = s.find('  </main>')
assert i != -1 and j != -1, "找不到下方介绍段"
about_block = s[i:j]
# 抽三段正文
import re
paras = re.findall(r'<p>\s*(.*?)\s*</p>', about_block, re.S)
assert len(paras) >= 3, "介绍段不足三段（拿到 %d）" % len(paras)
intro_paras = "\n".join(
    "          <p>%s</p>" % " ".join(x.split()) for x in paras[:3]
)
s = s[:i] + s[j:]

# ② 首屏改造成「上通栏 + 下两栏」
old_hero = s[s.find('      <div class="home-hero-text">'):s.find('    </section>')]
new_hero = '''      <!-- 上：通栏居中（眉标 / 站名 / 主标语） -->
      <div class="home-hero-text">
        <p class="home-badge">精选资源 · 一站直达</p>
        <h1 class="home-title" id="homeTitle" data-site-name>资源小站</h1>
        <p class="home-sub">好资源，值得被一次找到</p>
      </div>

      <!-- 下：左右两栏 —— 左栏放网站介绍内容，右栏放说明文字 + 主按钮 + 信任胶囊 -->
      <div class="home-split">
        <div class="home-intro">
          <h2 class="home-intro-title">关于本站</h2>
%s
        </div>

        <div class="home-hero-cta">
          <p class="home-lead">
            我们持续从公开渠道甄选与收录各类优质资源，按主题分类归档，并标注清晰的基本信息与
            适用范围，方便你按需取用。无论你是在准备考试、赶一份项目材料，还是只想随手逛逛，
            都能在这里快速定位到真正需要的那份内容——打开即用，不必反复试错。
          </p>

          <!-- 主按钮：普通的页面元素（跟着文档流走）。本体悬停时完全不动，只有右侧箭头有滑动反馈。 -->
          <a class="home-cta" href="/list" title="前往资源库">
            <span>前往</span>
            <span class="home-cta-arrow" aria-hidden="true">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
                   stroke-linecap="round" stroke-linejoin="round">
                <path d="M5 12h13M13 6.5 18.5 12 13 17.5" />
              </svg>
            </span>
          </a>

          <ul class="home-chips">
            <li>免费获取</li>
            <li>持续更新</li>
            <li>分类清晰</li>
          </ul>
        </div>
      </div>

''' % intro_paras
assert old_hero in s, "定位首屏内容失败"
s = s.replace(old_hero, new_hero)
p.write_text(s, encoding="utf-8")
print("✓ index.html：首屏重构为「上通栏 + 下两栏」")
print("  左栏介绍段落数：", intro_paras.count("<p>"))
