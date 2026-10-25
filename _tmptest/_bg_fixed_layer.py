# -*- coding: utf-8 -*-
"""
首页背景改为「fixed 全屏纯 CSS 层」：
问题：原先天空渐变挂在 .home（内容区）上 → ① 页脚那段没有背景，露出灰底；
     ② 渐变高度 = 内容高度，内容一变长天空就被拉扁，颜色分布不均。
做法：把天空做成 body::before 的固定全屏层（inset:0 + z-index:-1），
     · 永远覆盖整个视口（不随内容/滚动变化）→ 全区域完整、均匀
     · inset:0 而不是 height:100vh → 不受 iOS 地址栏的 vh 抖动影响
     · 纯 CSS 渐变，零图片资源
"""
import pathlib

# ---------- ① index.html：body 加类 ----------
p = pathlib.Path("public/index.html")
s = p.read_text(encoding="utf-8")
s = s.replace("<body>", '<body class="page-home">')
p.write_text(s, encoding="utf-8")
print("✓ index.html：<body class=\"page-home\">")

# ---------- ② layout.css：背景从 .home 挪到 body::before 的固定全屏层 ----------
c = pathlib.Path("public/css/layout.css")
t = c.read_text(encoding="utf-8")
old = """.home {
  /* 天空：上深下浅的四段渐变 + 顶部一层柔光，纯 CSS 绘制、不含任何图片 */
  background-image:
    radial-gradient(60rem 30rem at 50% -8%, rgba(255, 255, 255, 0.9), transparent 72%),
    linear-gradient(180deg, var(--sky-1) 0%, var(--sky-2) 34%, var(--sky-3) 68%, var(--sky-4) 100%);
  background-repeat: no-repeat;
}"""
new = """/* ---------------------------------------------------------------
   首页背景：纯 CSS 绘制的天空（渐变 + 顶部柔光），**零图片资源**
   ⚠️ 为什么挂在 body::before 的 fixed 全屏层上，而不是挂在内容区上：
   1. 挂在内容区时，页脚那一段会露出底色 → 背景出现"缺失"；
   2. 而且渐变高度会被内容长度撑开、压扁 → 天空颜色分布不均、每页深浅不一。
   做成固定全屏层之后，无论内容多长、滚到哪里，天空都完整均匀地铺满视口。
   ⚠️ 用 `inset: 0` 而不是 `height: 100vh` —— 手机上（iOS 地址栏收缩）vh 会跳，
      inset 铺满定位容器，尺寸始终等于视口。
   --------------------------------------------------------------- */
body.page-home::before {
  content: '';
  position: fixed;
  inset: 0;
  z-index: -1;                 /* 压在内容之下、底色之上 */
  pointer-events: none;        /* 纯装饰，不吃点击 */
  background-image:
    radial-gradient(60rem 30rem at 50% -8%, rgba(255, 255, 255, 0.9), transparent 72%),
    linear-gradient(180deg, var(--sky-1) 0%, var(--sky-2) 34%, var(--sky-3) 68%, var(--sky-4) 100%);
  background-repeat: no-repeat;
  background-size: 100% 100%;
}"""
assert old in t, "找不到 .home 背景定义"
t = t.replace(old, new)
c.write_text(t, encoding="utf-8")
print("✓ layout.css：背景改为 body.page-home::before 固定全屏层")
