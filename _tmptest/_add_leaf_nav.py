# -*- coding: utf-8 -*-
"""给顶栏加「垂叶」导航项，并让首页支持观赏模式（?leaf=1）"""
import pathlib

# ① layout.js：新增导航项 + leafMode 判定
p = pathlib.Path("public/js/layout.js")
s = p.read_text(encoding="utf-8")

old = """      <!-- 一级导航：首页（直接点）+ 资源中心（下拉，二级项在左侧竖列里也有） -->
      <nav class="top-nav">
        <a class="top-link ${current === 'home' ? 'active' : ''}" href="/">首页</a>
        <a class="top-link ${['list', 'categories'].includes(current) ? 'active' : ''}" href="/list" id="navCenter">资源中心</a>
      </nav>"""
new = """      <!-- 一级导航：首页 + 资源中心 + 垂叶（都用同一个 .top-link 类，样式天然一致） -->
      <nav class="top-nav">
        <a class="top-link ${current === 'home' && !leafMode ? 'active' : ''}" href="/">首页</a>
        <a class="top-link ${['list', 'categories'].includes(current) ? 'active' : ''}" href="/list" id="navCenter">资源中心</a>
        <a class="top-link ${leafMode ? 'active' : ''}" href="/?leaf=1" title="让首页的垂叶进入观赏模式">垂叶</a>
      </nav>"""
assert old in s, "找不到 nav 结构"
s = s.replace(old, new)

old2 = "  renderTopbar(current) {"
new2 = """  renderTopbar(current) {
    // 首页的「垂叶」观赏模式：由地址栏的 ?leaf=1 决定（点导航项就会带上它）
    const leafMode = /[?&]leaf=1/.test(location.search);"""
assert old2 in s, "找不到 renderTopbar"
s = s.replace(old2, new2, 1)
p.write_text(s, encoding="utf-8")
print("✓ layout.js：新增「垂叶」导航项 + leafMode 判定")

# ② home.js：观赏模式下把叶片与落叶都加密
h = pathlib.Path("public/js/home.js")
t = h.read_text(encoding="utf-8")
t = t.replace("""    this.buildCanopy();         // 顶部垂下来的树叶
    this.buildLeaves();         // 空中飘落的树叶""",
"""    // 地址栏带 ?leaf=1 时进入「垂叶观赏模式」：垂叶与落叶都加密，看得更尽兴
    const leafMode = /[?&]leaf=1/.test(location.search);
    this.buildCanopy(leafMode);
    this.buildLeaves(leafMode);""")
t = t.replace("""  buildCanopy() {
    const box = document.getElementById('canopy');
    if (!box) return;""",
"""  buildCanopy(boost) {
    const box = document.getElementById('canopy');
    if (!box) return;""")
t = t.replace("""    const count = 7 + Math.floor(Math.random() * 4);       // 7~10 片""",
"""    const base = 7 + Math.floor(Math.random() * 4);        // 7~10 片
    const count = boost ? Math.round(base * 1.8) : base;    // 观赏模式：数量 ×1.8""")
t = t.replace("""  buildLeaves() {
    const box = document.getElementById('leaves');
    if (!box) return;""",
"""  buildLeaves(boost) {
    const box = document.getElementById('leaves');
    if (!box) return;""")
t = t.replace("""    const count = 8 + Math.floor(Math.random() * 7);          // 8~14 片""",
"""    const base = 8 + Math.floor(Math.random() * 7);           // 8~14 片
    const count = boost ? Math.round(base * 1.8) : base;       // 观赏模式：数量 ×1.8""")
t = t.replace("""   *   · 数量：7~10 片""",
"""   *   · 数量：7~10 片（导航点「垂叶」进入观赏模式时 ×1.8）""")
h.write_text(t, encoding="utf-8")
print("✓ home.js：观赏模式支持")
