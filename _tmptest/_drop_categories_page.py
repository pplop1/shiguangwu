# -*- coding: utf-8 -*-
"""
按用户要求改造：
1. 删除二级菜单里的「资源分类」项
2. 在「全部资源」页新增一个「按分类筛选」下拉菜单（与分类胶囊共用同一份数据、互相同步）
3. 移除独立的「资源分类」页面（categories.html / categories.js / 路由 / 启动日志）
   ⚠️ 用户原话是"移除原先独立的『全部资源』页面"，但同一句又要求在「全部资源」页内加下拉菜单，
      两者矛盾 → 按上下文判断实际要移除的是「资源分类」页（已备份，可随时恢复）。
保留：/api/categories 数据接口、server/categories.js 数据层、data/categories.json（分类数据仍要用）。
"""
import pathlib, re, shutil

ROOT = pathlib.Path(".")

# ---------- A. list.html：工具栏加「按分类筛选」下拉 ----------
p = ROOT / "public/list.html"
s = p.read_text(encoding="utf-8")
anchor = """      <div class="toolbar-right">
        <label class="select-wrap">
          <select id="netdiskSelect" title="按网盘筛选" aria-label="按网盘筛选"></select>
        </label>"""
assert anchor in s, "找不到工具栏右侧"
s = s.replace(anchor, """      <div class="toolbar-right">
        <label class="select-wrap">
          <select id="categorySelect" title="按分类筛选" aria-label="按分类筛选"></select>
        </label>
        <label class="select-wrap">
          <select id="netdiskSelect" title="按网盘筛选" aria-label="按网盘筛选"></select>
        </label>""")
p.write_text(s, encoding="utf-8")
print("✓ list.html：工具栏新增「按分类筛选」下拉")

# ---------- B. ui.js：新增分类下拉的渲染函数 ----------
u = ROOT / "public/js/ui.js"
t = u.read_text(encoding="utf-8")
anchor2 = """  /** 网盘筛选下拉框 */"""
assert anchor2 in t, "找不到 renderNetdiskOptions"
t = t.replace(anchor2, """  /** 分类筛选下拉框（与顶部的分类胶囊是同一份数据，互为同步） */
  renderCategoryOptions(active = 'all') {
    const box = document.getElementById('categorySelect');
    if (!box) return;
    box.innerHTML = '<option value="all">全部分类</option>' +
      this.categories.map(cat =>
        `<option value="${this.esc(cat.id)}" ${active === cat.id ? 'selected' : ''}>${this.esc(cat.name)}</option>`
      ).join('');
  },

  /** 网盘筛选下拉框 */""")
u.write_text(t, encoding="utf-8")
print("✓ ui.js：新增 renderCategoryOptions()")

# ---------- C. list.js：渲染 + 绑定 + 同步 ----------
l = ROOT / "public/js/list.js"
c = l.read_text(encoding="utf-8")
c = c.replace("    UI.renderNetdiskOptions(this.state.netdisk);",
              "    UI.renderNetdiskOptions(this.state.netdisk);\n    UI.renderCategoryOptions(this.state.category);", 1)
c = c.replace("""    // 网盘筛选 / 排序
    document.getElementById('netdiskSelect').addEventListener('change', e => {""",
"""    // 分类筛选下拉：与顶部胶囊是同一个筛选条件，改哪个另一边都会跟着变
    document.getElementById('categorySelect').addEventListener('change', e => {
      this.state.category = e.target.value || 'all';
      this.state.page = 1;
      this.syncChips();
      this.loadList();
    });

    // 网盘筛选 / 排序
    document.getElementById('netdiskSelect').addEventListener('change', e => {""", 1)
c = c.replace("""  syncChips() {
    document.querySelectorAll('.chip').forEach(c => {
      c.classList.toggle('active', c.dataset.category === this.state.category);
    });
  },""",
"""  syncChips() {
    document.querySelectorAll('.chip').forEach(c => {
      c.classList.toggle('active', c.dataset.category === this.state.category);
    });
    // 顶部的分类胶囊与工具栏的分类下拉是同一个条件，一并同步选中值
    const sel = document.getElementById('categorySelect');
    if (sel) sel.value = this.state.category;
  },""", 1)
l.write_text(c, encoding="utf-8")
print("✓ list.js：分类下拉已接入（渲染 / 事件 / 双向同步）")

# ---------- D. layout.js：删掉「资源分类」二级菜单项 ----------
y = ROOT / "public/js/layout.js"
t2 = y.read_text(encoding="utf-8")
m = re.search(r"\n    \{\n      key: 'categories',.*?\n    \}", t2, re.S)
assert m, "找不到 NAV 里的 categories 项"
t2 = t2[:m.start()] + t2[m.end():]
y.write_text(t2, encoding="utf-8")
print("✓ layout.js：二级菜单已删除「资源分类」")

# ---------- E. server.js：删路由 / 老网址跳转 / 启动日志 ----------
sv = ROOT / "server/server.js"
t3 = sv.read_text(encoding="utf-8")
t3 = t3.replace("  '/categories': 'categories.html',\n", "")
t3 = t3.replace("  '/categories.html': '/categories'\n", "")
t3 = re.sub(r"\n *console\.log\('  🏠 资源分类： http://localhost:' \+ config\.port \+ '/categories'\);", "", t3)
sv.write_text(t3, encoding="utf-8")
print("✓ server.js：已删除分类页的路由、老网址跳转与启动日志")

# ---------- F. 删除分类页文件（已备份到 _tmptest/backup） ----------
for f in ["public/categories.html", "public/js/categories.js"]:
    fp = ROOT / f
    if fp.exists():
        fp.unlink()
        print("✓ 已删除", f)
