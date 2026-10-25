# -*- coding: utf-8 -*-
"""
后台新增「网盘管理」页：
· admin.html：分页标签 + 分页区块（复用 .cat-card/.cat-add/.input/.btn 等已有样式，风格自然统一）
· api.js   ：4 个网盘方法
· admin.js ：渲染列表 + 新增/改名/换色/删除 + 切页钩子
· admin.css：只为"每行"补最小样式
"""
import pathlib, re

# ---------- ① admin.html：分页标签 + 分页区块 ----------
p = pathlib.Path("public/admin.html")
s = p.read_text(encoding="utf-8")

tab_anchor = """                <span class="tab-label">管理分类</span>
              </button>"""
assert tab_anchor in s, "找不到分类分页标签"
s = s.replace(tab_anchor, tab_anchor + """
                <button class="page-tab rail-sub" type="button" data-page="netdisks">
                <span class="tab-icon" aria-hidden="true">
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"
                       stroke-linecap="round" stroke-linejoin="round">
                    <path d="M7.2 17.4a4.2 4.2 0 0 1-.5-8.37 5.4 5.4 0 0 1 10.36-1.02A3.9 3.9 0 0 1 17.6 17.4z" />
                    <path d="M12 10.6v5.6M9.8 13.6h4.4" />
                  </svg>
                </span>
                <span class="tab-label">网盘管理</span>
              </button>""")

page_anchor = """            <div class="cat-card">
              <form class="cat-add" id="catForm">"""
assert page_anchor in s, "找不到分类页区块"
# 找到分类页 section 的结束位置，把网盘页插在它后面
i = s.find('<section class="admin-page" id="pageCategories"')
assert i != -1
j = s.find("</section>", i) + len("</section>")
nd_page = '''

          <section class="admin-page" id="pageNetdisks" hidden>
            <div class="admin-head">
              <h2 class="admin-title">网盘管理</h2>
              <p class="admin-desc">这里配置的网盘类型，会出现在前台「网盘」筛选和资源编辑的表单里；改名会自动同步到已经用了它的资源</p>
            </div>

            <div class="cat-card">
              <form class="cat-add" id="ndForm">
                <input class="input" id="ndName" placeholder="新网盘名称，例如：迅雷云盘" maxlength="12" />
                <input class="color-input" type="color" id="ndColor" value="#2b6cff" title="选一个网盘颜色" />
                <button class="btn btn-primary" type="submit">添加网盘</button>
              </form>

              <ul class="cat-list" id="ndList"></ul>
            </div>

            <p class="cat-tip">
              小提示：网盘下面还有资源时不允许删除，先把资源改成别的网盘即可；
              改名是安全的 —— 系统会把引用它的资源一起改过来。
            </p>
          </section>'''
s = s[:j] + nd_page + s[j:]
p.write_text(s, encoding="utf-8")
print("✓ admin.html：已加「网盘管理」分页与区块")

# ---------- ② api.js：网盘 API ----------
a = pathlib.Path("public/js/api.js")
t = a.read_text(encoding="utf-8")
anchor = "    return this.request('/categories/' + id + '/move', {"
assert anchor in t, "找不到 categories API 结尾"
# 在该方法结束后插入网盘系列
k = t.find("});", t.find(anchor)) 
k = t.find("\n", k) + 1
nd_api = """
  /* ---------------- 网盘类型（后台可增删改） ---------------- */
  getNetdisks() {
    return this.request('/netdisks');
  },
  addNetdisk(data) {
    return this.request('/netdisks', { method: 'POST', body: data, admin: true });
  },
  updateNetdisk(name, data) {
    return this.request('/netdisks/' + encodeURIComponent(name), { method: 'PUT', body: data, admin: true });
  },
  deleteNetdisk(name, rev) {
    return this.request('/netdisks/' + encodeURIComponent(name),
      { method: 'DELETE', params: rev ? { rev } : undefined, admin: true });
  },
"""
t = t[:k] + nd_api + t[k:]
a.write_text(t, encoding="utf-8")
print("✓ api.js：已加 4 个网盘方法")

# ---------- ③ admin.js：渲染 + 事件 + 切页 ----------
j2 = pathlib.Path("public/js/admin.js")
u = j2.read_text(encoding="utf-8")

# 3a. 渲染函数（插在"分类管理"段之前）
anchor3 = "  /* ============ 分类管理 ============ */"
assert anchor3 in u, "找不到分类管理段"
render = '''  /* ============ 网盘管理 ============ */
  /** 渲染网盘列表：色点 + 名字 + 资源数 + 改色 + 保存 / 删除 */
  renderNdList() {
    const box = document.getElementById('ndList');
    if (!box) return;
    const list = this.netdisks || [];
    if (!list.length) {
      box.innerHTML = '<li class="cat-empty">还没有网盘类型，先在上面添加一个</li>';
      return;
    }
    box.innerHTML = list.map(n => `
      <li class="cat-item" data-name="${UI.esc(n.name)}">
        <span class="cat-dot" style="background:${UI.esc(n.color)}"></span>
        <input class="input nd-name" value="${UI.esc(n.name)}" maxlength="12" data-name-input
               title="改名字会同步更新用到它的资源" />
        <span class="cat-usage">${n.count || 0} 个资源</span>
        <input class="color-input" type="color" value="${UI.esc(n.color)}" data-color title="换个颜色" />
        <button class="btn btn-sm" type="button" data-save>保存</button>
        <button class="btn btn-sm btn-ghost" type="button" data-del>删除</button>
      </li>`).join('');
  },

  /** 网盘管理的事件（都在 #ndList 上委托） */
  bindNdList() {
    const box = document.getElementById('ndList');
    if (!box) return;
    const findItem = el => el.closest('.cat-item');
    box.addEventListener('click', async e => {
      const li = findItem(e.target);
      if (!li) return;
      const name = li.dataset.name;
      const input = li.querySelector('[data-name-input]');
      const color = li.querySelector('[data-color]');

      if (e.target.closest('[data-save]')) {
        try {
          const item = await API.updateNetdisk(name, { name: input.value.trim(), color: color.value });
          UI.toast('已保存');
          await this.refreshAll();
          this.renderNdList();
        } catch (err) { UI.toast(err.message); }
        return;
      }
      if (e.target.closest('[data-del]')) {
        if (!confirm('确定删除网盘类型「' + name + '」吗？')) return;
        try {
          await API.deleteNetdisk(name);
          UI.toast('已删除');
          await this.refreshAll();
          this.renderNdList();
        } catch (err) { UI.toast(err.message); }
      }
    });
  },

  /** 添加网盘的表单提交 */
  bindNdForm() {
    const form = document.getElementById('ndForm');
    if (!form) return;
    form.addEventListener('submit', async e => {
      e.preventDefault();
      try {
        await API.addNetdisk({
          name: document.getElementById('ndName').value.trim(),
          color: document.getElementById('ndColor').value
        });
        document.getElementById('ndName').value = '';
        UI.toast('网盘类型已添加');
        await this.refreshAll();
        this.renderNdList();
      } catch (err) { UI.toast(err.message); }
    });
  },

'''
u = u.replace(anchor3, render + anchor3, 1)

# 3b. 初始化时绑定（挂在分类的初始化旁边，容错处理）
init_anchor = "    /* ---------- 分类管理 ---------- */"
if init_anchor in u:
    u = u.replace(init_anchor, """    this.bindNdForm();
    this.bindNdList();

    /* ---------- 分类管理 ---------- */""", 1)

j2.write_text(u, encoding="utf-8")
print("✓ admin.js：已加渲染/事件/表单绑定")

# ---------- ④ admin.css：网盘行用到的最小样式 ----------
c = pathlib.Path("public/css/admin.css")
cs = c.read_text(encoding="utf-8")
if ".nd-name" not in cs:
    cs = cs.rstrip() + """

/* 网盘管理：每行的名字输入框与用量文字（其余沿用分类管理那套样式） */
.nd-name { flex: 1 1 auto; min-width: 6rem; max-width: 14rem; }
.cat-usage { font-size: 0.8rem; color: var(--text-3); white-space: nowrap; }
"""
    c.write_text(cs, encoding="utf-8")
    print("✓ admin.css：已补网盘行样式")
print("admin.css 配平：", cs.count("{") == cs.count("}"))
