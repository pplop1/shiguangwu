# -*- coding: utf-8 -*-
"""
本轮四项改动：
A. 顶栏背景与内容区「完全相同」→ 首页顶栏直接用天空渐变的起始色、去掉分隔线，无缝衔接
B. 移除多余的「垂叶」导航项（用户确认没要求过）
C. 「前往」按钮改为半透明样式
D. 落叶改为连续不断（数量更多、时长与相位拉得更散，任何时刻空中都有叶子）
"""
import pathlib

# ---------- A. layout.js：顶栏加 on-home 类；移除「垂叶」项 ----------
l = pathlib.Path("public/js/layout.js")
s = l.read_text(encoding="utf-8")
s = s.replace('  <header class="topbar">',
              '  <header class="topbar ${current === \'home\' ? \'on-home\' : \'\'}">')
old_nav = """      <!-- 一级导航：首页 + 资源中心 + 垂叶（都用同一个 .top-link 类，样式天然一致） -->
      <nav class="top-nav">
        <a class="top-link ${current === 'home' && !leafMode ? 'active' : ''}" href="/">首页</a>
        <a class="top-link ${['list', 'categories'].includes(current) ? 'active' : ''}" href="/list" id="navCenter">资源中心</a>
        <a class="top-link ${leafMode ? 'active' : ''}" href="/?leaf=1" title="让首页飘落的叶子更茂盛">垂叶</a>
      </nav>"""
new_nav = """      <!-- 一级导航：首页 + 资源中心 -->
      <nav class="top-nav">
        <a class="top-link ${current === 'home' ? 'active' : ''}" href="/">首页</a>
        <a class="top-link ${['list', 'categories'].includes(current) ? 'active' : ''}" href="/list" id="navCenter">资源中心</a>
      </nav>"""
assert old_nav in s, "找不到导航结构"
s = s.replace(old_nav, new_nav)
s = s.replace("""  renderTopbar(current) {
    // 首页的「垂叶」观赏模式：由地址栏的 ?leaf=1 决定（点导航项就会带上它）
    const leafMode = /[?&]leaf=1/.test(location.search);""",
"""  renderTopbar(current) {""")
l.write_text(s, encoding="utf-8")
print("✓ layout.js：移除「垂叶」导航项；顶栏在首页加 on-home 类")

# ---------- A2. layout.css：首页顶栏与内容区同底色、无分隔线 ----------
c = pathlib.Path("public/css/layout.css")
t = c.read_text(encoding="utf-8")
t = t.replace("""/* 滚动后：边框让位给一道细阴影，顶栏像"浮"在内容上（由 layout.js 加类） */""",
"""/* 首页：顶栏与下方内容区**用完全相同的底色**（都是天空渐变的起始色），
   并且去掉分隔线 —— 两者在视觉上连成一片，没有"上面一条、下面一块"的割裂感。
   （其它页面仍用常规顶栏底色，因为它们的背景不是天空。） */
.topbar.on-home {
  background: var(--sky-1);
  border-bottom-color: transparent;
}
/* 滚动后：边框让位给一道细阴影，顶栏像"浮"在内容上（由 layout.js 加类） */""")
# C. 「前往」按钮半透明
t = t.replace("""  background: var(--surface);
  color: var(--text);
  /* 边框比常态略深一档：白底按钮要有一条清晰的轮廓线才不"发飘" */
  border: 1px solid var(--border-strong);""",
"""  /* 半透明玻璃感：能透出后面的天空与落叶，又不影响文字对比度 */
  background: var(--cta-bg);
  color: var(--text);
  border: 1px solid var(--cta-line);""")
c.write_text(t, encoding="utf-8")
print("✓ layout.css：首页顶栏同底色；「前往」按钮改半透明")

# ---------- A3/C2. base.css：按钮半透明色变量 ----------
b = pathlib.Path("public/css/base.css")
u = b.read_text(encoding="utf-8")
u = u.replace("""  --topbar-bg: #fbfdff;          /* 顶栏底色：与天空色同色系（不是死白） */""",
"""  --topbar-bg: #fbfdff;          /* 顶栏底色：与天空色同色系（不是死白） */
  --cta-bg: rgba(255, 255, 255, 0.55);       /* 「前往」按钮：半透明玻璃感 */
  --cta-line: rgba(255, 255, 255, 0.72);""")
u = u.replace("""  --topbar-bg: #121a24;""",
"""  --topbar-bg: #121a24;
  --cta-bg: rgba(255, 255, 255, 0.14);
  --cta-line: rgba(255, 255, 255, 0.22);""")
b.write_text(u, encoding="utf-8")
print("✓ base.css：新增半透明按钮色变量")

# ---------- D. home.js：落叶更连续 ----------
h = pathlib.Path("public/js/home.js")
w = h.read_text(encoding="utf-8")
w = w.replace("""    const base = 8 + Math.floor(Math.random() * 7);           // 8~14 片
    const count = boost ? Math.round(base * 1.8) : base;       // 观赏模式：数量 ×1.8""",
"""    const base = 14 + Math.floor(Math.random() * 9);           // 14~22 片（足够密，任何时刻空中都有叶子）
    const count = boost ? Math.round(base * 1.8) : base;       // 观赏模式：数量 ×1.8""")
w = w.replace("""      const dur = rnd(11, 24).toFixed(1);                     // 下落时长 → 速度随机""",
"""      const dur = rnd(10, 30).toFixed(1);                     // 下落时长拉得更散 → 节奏不齐、无空窗""")
w = w.replace("""   * 数量 / 起始位置 / 下落速度 / 飘落轨迹 / 旋转角度 / 尺寸 / 颜色 —— 全部随机，
   * 所以刷新几次看到的画面都不一样，不会像固定贴图那样重复。""",
"""   * 数量 / 起始位置 / 下落速度 / 飘落轨迹 / 旋转角度 / 尺寸 / 颜色 —— 全部随机，
   * 所以刷新几次看到的画面都不一样，不会像固定贴图那样重复。
   * ⚠️ "连续飘落"的三个要点：数量够多（14~22 片）+ 时长跨度大（10~30s）+
   *    每片用**负延迟**错开相位 → 任何时刻空中都同时有好几片在不同高度飘着，
   *    不会出现"一批落完、等下一批"的一轮一轮感。""")
h.write_text(w, encoding="utf-8")
print("✓ home.js：落叶 14~22 片、时长 10~30s（连续不断）")
