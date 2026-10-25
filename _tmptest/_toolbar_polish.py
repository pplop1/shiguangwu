# -*- coding: utf-8 -*-
"""
1. 删除列表页顶部的「分类胶囊」行（工具栏已有「按分类筛选」下拉，重复了）
2. 工具栏美化：三个下拉前面加标签（分类：/ 网盘：/ 排序：）
3. 工具栏底色改为与侧栏同款的半透明，统一整体主题
"""
import pathlib, re

# ---------- ① list.html：删胶囊行 + 给下拉加标签 ----------
p = pathlib.Path("public/list.html")
s = p.read_text(encoding="utf-8")
# 先备份行数做合理性校验
lines_before = s.count("\n")

old_chips = """    <!-- ==================== 分类快捷筛选 ==================== -->
    <div class="chips" id="categoryChips"></div>

"""
if old_chips not in s:
    old_chips = '    <div class="chips" id="categoryChips"></div>\n\n'
assert old_chips in s, "找不到分类胶囊行"
s = s.replace(old_chips, "")
print("✓ 已删除顶部「分类胶囊」行")

old_tb = """        <label class="select-wrap">
          <select id="categorySelect" title="按分类筛选" aria-label="按分类筛选"></select>
        </label>
        <label class="select-wrap">
          <select id="netdiskSelect" title="按网盘筛选" aria-label="按网盘筛选"></select>
        </label>
        <label class="select-wrap">
          <select id="sortSelect" title="排序方式" aria-label="排序方式">"""
new_tb = """        <label class="select-wrap">
          <span class="select-label">分类：</span>
          <select id="categorySelect" title="按分类筛选" aria-label="按分类筛选"></select>
        </label>
        <label class="select-wrap">
          <span class="select-label">网盘：</span>
          <select id="netdiskSelect" title="按网盘筛选" aria-label="按网盘筛选"></select>
        </label>
        <label class="select-wrap">
          <span class="select-label">排序：</span>
          <select id="sortSelect" title="排序方式" aria-label="排序方式">"""
assert old_tb in s, "找不到工具栏下拉"
s = s.replace(old_tb, new_tb)
p.write_text(s, encoding="utf-8")
print("✓ 三个下拉已加上「分类：/ 网盘：/ 排序：」标签")

# ---------- ② list.js：移除胶囊相关逻辑，只保留下拉 ----------
l = pathlib.Path("public/js/list.js")
c = l.read_text(encoding="utf-8")
# 2a. 删掉胶囊的渲染调用（下拉已在 init 里渲染）
c = re.sub(r"\n *UI\.renderChips\(\(this\.site\.stats && this\.site\.stats\.byCategory\) \|\| \{\}, this\.state\.category\);", "", c)
# 2b. 删掉胶囊点击事件整块
m = re.search(r"\n *document\.getElementById\('categoryChips'\)\.addEventListener\('click',[\s\S]*?\n *\}\);\n", c)
assert m, "找不到胶囊点击事件"
c = c[:m.start()] + "\n" + c[m.end():]
# 2c. syncChips 现在只负责同步下拉
c = c.replace("""  syncChips() {
    document.querySelectorAll('.chip').forEach(c => {
      c.classList.toggle('active', c.dataset.category === this.state.category);
    });
    // 顶部的分类胶囊与工具栏的分类下拉是同一个条件，一并同步选中值
    const sel = document.getElementById('categorySelect');
    if (sel) sel.value = this.state.category;
  },""",
"""  /** 分类条件现在只有工具栏那一个下拉，这里把它的选中值刷成当前状态即可 */
  syncChips() {
    const sel = document.getElementById('categorySelect');
    if (sel) sel.value = this.state.category;
  },""")
l.write_text(c, encoding="utf-8")
print("✓ list.js：胶囊逻辑已移除，syncChips 收敛为只同步下拉")

# ---------- ③ CSS：标签样式 + 工具栏统一半透明 ----------
for fname in ["layout.css"]:
    cp = pathlib.Path("public/css/" + fname)
    t = cp.read_text(encoding="utf-8")
    # 3a. 下拉标签
    if ".select-label" not in t:
        t = t.replace(".select-wrap { position: relative; display: inline-flex; align-items: center; }",
""".select-wrap { position: relative; display: inline-flex; align-items: center; gap: 0.4rem; }
/* 下拉前面的说明标签（分类：/ 网盘：/ 排序：），让每个选项的用途一眼可见 */
.select-label {
  font-size: 0.8667rem;
  color: var(--text-2);
  white-space: nowrap;
  user-select: none;
}""")
    # 3b. 工具栏底色 → 与侧栏同款半透明（统一主题）
    m2 = re.search(r"\.toolbar \{[^}]*\}", t)
    assert m2, "找不到 .toolbar"
    blk = m2.group(0)
    if "background: var(--surface);" in blk:
        t = t.replace(blk, blk.replace("background: var(--surface);", "background: var(--side-bg);   /* 与侧栏同款半透明，统一整体主题 */"))
        print("✓ 工具栏底色改为半透明（与侧栏一致）")
    if "border: 1px solid var(--border);" in t[t.find(".toolbar {"):t.find(".toolbar {") + 400]:
        t = t.replace("border: 1px solid var(--border);\n  border-radius: var(--radius);\n}\n.select-wrap" if False else "", "")
    cp.write_text(t, encoding="utf-8")
    print("✓ 已加 .select-label 样式")
    print("  layout.css 配平：", t.count("{") == t.count("}"))
