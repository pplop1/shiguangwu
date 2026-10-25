# -*- coding: utf-8 -*-
"""
本轮改动：
1. 移除顶部「下垂的垂叶」装饰（HTML 容器 / CSS 样式 / 摆动动画 / JS 生成逻辑）
2. 叶形模具保留给「飘落的叶子」复用 —— 飘落叶改成仿写实的矢量叶形，观感不减
3. 导航项「垂叶」保留（用户上一轮明确要求新增），行为改为：让飘落的叶子进入观赏模式
"""
import pathlib, re

# ---------- ① index.html：删掉 canopy 容器；飘落叶改为容器（内容由 JS 生成） ----------
p = pathlib.Path("public/index.html")
s = p.read_text(encoding="utf-8")
s = s.replace("""    <!-- 背景层 2：从页面上方垂下的树叶（只露出一小截，随微风来回摆）
         数量 / 位置 / 尺寸 / 叶形 / 颜色 / 倾角 / 摆动节奏全部由 home.js 随机生成 -->
    <div class="canopy" id="canopy" aria-hidden="true"></div>

""", "")
s = s.replace("""    <!-- 背景层 1：绿叶飘落（内容由 home.js 随机生成：数量/位置/速度/轨迹/旋转每次都不同）
         z-index 0，且 pointer-events: none —— 绝不遮挡、也不影响文字的点击与阅读 -->""",
"""    <!-- 背景层：绿叶飘落（内容由 home.js 随机生成：数量/位置/速度/轨迹/旋转每次都不同；
         叶片形状复用下面的矢量模具）。pointer-events:none —— 绝不遮挡、也不影响阅读 -->""")
p.write_text(s, encoding="utf-8")
print("✓ index.html：canopy 容器已移除")

# ---------- ② layout.css：删掉 canopy 与摆动动画 ----------
c = pathlib.Path("public/css/layout.css")
t = c.read_text(encoding="utf-8")
i = t.find("/* ---------------------------------------------------------------\n   从页面上方垂下来的树叶")
assert i != -1, "找不到 canopy 样式块"
j = t.find("/* 手机上少挂几片，省电也更清爽 */")
k = t.find("}", t.find("@media (max-width: 780px) {", j)) + 1
t = t[:i] + t[k:].lstrip("\n")
# 飘落叶改用 SVG 叶形：给 .leaf 里的 svg 定尺寸
t = t.replace("""@keyframes leafFall {""",
"""/* 飘落的叶子用的矢量叶形（复用 #lf-a/#lf-b/#lf-c 模具） */
.leaf svg { width: 100%; height: 100%; display: block; }
.leaf { color: var(--c, #4f9e6b); }

@keyframes leafFall {""")
c.write_text(t, encoding="utf-8")
print("✓ layout.css：canopy 样式与摆动动画已删除；飘落叶接入矢量叶形")

# ---------- ③ home.js：删掉 buildCanopy，飘落叶改用叶形模具 ----------
h = pathlib.Path("public/js/home.js")
u = h.read_text(encoding="utf-8")
u = u.replace("""    const leafMode = /[?&]leaf=1/.test(location.search);
    this.buildCanopy(leafMode);
    this.buildLeaves(leafMode);""",
"""    const leafMode = /[?&]leaf=1/.test(location.search);
    this.buildLeaves(leafMode);""")
# 删掉整个 buildCanopy 方法（从注释块到方法结束）
i2 = u.find("  /**\n   * 顶部垂叶：从页面上边缘垂下来")
assert i2 != -1, "找不到 buildCanopy"
i3 = u.find("  /**\n   * 绿叶飘落层")
u = u[:i2] + u[i3:]
# 飘落叶：改用三种矢量叶形 + 随机翻转，颜色沿用随机绿
u = u.replace("""      const color = colors[Math.floor(Math.random() * colors.length)];
      html += '<i class="leaf" style="--x:' + x + '%;--d:' + dur + 's;--dl:' + delay +
              's;--s:' + size + 'px;--dx:' + dx + 'vw;--rot:' + rot + 'deg;--c:' + color + '"></i>';""",
"""      const color = colors[Math.floor(Math.random() * colors.length)];
      const shape = shapes[Math.floor(Math.random() * shapes.length)];
      const flip = Math.random() < 0.5 ? -1 : 1;
      html += '<i class="leaf" style="--x:' + x + '%;--d:' + dur + 's;--dl:' + delay +
              's;--s:' + size + 'px;--dx:' + dx + 'vw;--rot:' + rot + 'deg;--c:' + color +
              ';--flip:' + flip + '"><svg viewBox="0 0 100 120" aria-hidden="true">' +
              '<use href="#' + shape + '"></use></svg></i>';""")
u = u.replace("""    const colors = ['#8fcaa2', '#a9d9b6', '#7cbd92', '#b6dfc0', '#6fb98a'];
    const rnd = (a, b) => a + Math.random() * (b - a);""",
"""    const colors = ['#8fcaa2', '#a9d9b6', '#7cbd92', '#b6dfc0', '#6fb98a'];
    const shapes = ['lf-a', 'lf-b', 'lf-c'];
    const rnd = (a, b) => a + Math.random() * (b - a);""")
h.write_text(u, encoding="utf-8")
print("✓ home.js：buildCanopy 已删除；buildLeaves 改用矢量叶形")

# ---------- ④ layout.js：导航项 title 改为贴合新行为 ----------
l = pathlib.Path("public/js/layout.js")
w = l.read_text(encoding="utf-8")
w = w.replace('title="让首页的垂叶进入观赏模式">垂叶</a>',
              'title="让首页飘落的叶子更茂盛">垂叶</a>')
l.write_text(w, encoding="utf-8")
print("✓ layout.js：导航项提示语已更新")
