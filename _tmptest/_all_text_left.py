# -*- coding: utf-8 -*-
"""
按用户要求再调：
· 眉标 / 站名 / 主标语 / 说明文案 / 信任胶囊 → **全部移进左栏**
· 右栏只剩「前往」按钮，并且**位置往下移**
"""
import pathlib

p = pathlib.Path("public/index.html")
s = p.read_text(encoding="utf-8")

# 取出现有的几个片段
def grab(marker_start, marker_end):
    i = s.find(marker_start)
    j = s.find(marker_end, i) + len(marker_end)
    assert i != -1 and j != -1, "定位 %s 失败" % marker_start[:36]
    return s[i:j]

badge = grab('<p class="home-badge">', '</p>')
title = grab('<h1 class="home-title"', '</h1>')
sub = grab('<p class="home-sub">', '</p>')
intro = grab('<p class="home-intro">', '</p>')
chips = grab('<ul class="home-chips">', '</ul>')

# ① 删掉原来的上方通栏块
i = s.find('      <!-- 上：通栏居中（眉标 / 站名 / 主标语） -->')
j = s.find('      <!-- 下：左右两栏')
assert i != -1 and j != -1, "定位通栏块失败"
s = s[:i] + s[j:]

# ② 两栏内部重排：左栏 = 全部文字；右栏 = 只有按钮
i = s.find('      <div class="home-split">')
j = s.find('    </section>', i)
assert i != -1 and j != -1, "定位两栏失败"
new_split = '''      <!-- 左右两栏：左栏放全部文字内容，右栏只放「前往」按钮（位置偏下） -->
      <div class="home-split">
        <div class="home-main">
          <p class="home-badge">精选资源 · 一站直达</p>
          <h1 class="home-title" id="homeTitle" data-site-name>资源小站</h1>
          <p class="home-sub">好资源，值得被一次找到</p>
          <p class="home-intro">
            %s
          </p>
          <ul class="home-chips">
            <li>免费获取</li>
            <li>持续更新</li>
            <li>分类清晰</li>
          </ul>
        </div>

        <div class="home-hero-cta">
          <!-- 主按钮：普通页面元素（跟着文档流走）。本体悬停时完全不动，只有右侧箭头有滑动反馈。 -->
          <a class="home-cta" href="/list" title="前往资源库">
            <span>前往</span>
            <span class="home-cta-arrow" aria-hidden="true">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
                   stroke-linecap="round" stroke-linejoin="round">
                <path d="M5 12h13M13 6.5 18.5 12 13 17.5" />
              </svg>
            </span>
          </a>
        </div>
      </div>

''' % " ".join(intro[intro.find('>') + 1:intro.rfind('</p>')].split())
s = s[:i] + new_split + s[j:]
p.write_text(s, encoding="utf-8")
print("✓ index.html：文字全部进左栏，右栏只留按钮")
print("   左栏含：眉标 / 站名 / 主标语 / 文案（%d 字）/ 胶囊" % len(" ".join(intro[intro.find('>') + 1:intro.rfind('</p>')].split())))
