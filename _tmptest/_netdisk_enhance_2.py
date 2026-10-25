# -*- coding: utf-8 -*-
"""
网盘管理增强（第二波：接口 + 界面）
· server.js：加 POST /api/netdisks/:name/move（放在单个网盘路由之前，避免 /move 被当成名字）
· api.js   ：加 moveNetdisk
· admin.js ：网盘行重排 —— 色点 + 名字 + 数量徽标 + 颜色 + 保存 + 排序/删除按钮组
· admin.css：网盘行的美化（对齐、hover、数量徽标）
"""
import pathlib, re, json

# ---------- ① server.js：move 路由（必须排在 /api/netdisks/:name 之前） ----------
p = pathlib.Path("server/server.js")
s = p.read_text(encoding="utf-8")
anchor = "  const netdiskMatch = pathname.match(/^\\/api\\/netdisks\\/([^/]+)$/);"
assert anchor in s, "找不到单个网盘路由"
move_route = '''  const netdiskMoveMatch = pathname.match(/^\\/api\\/netdisks\\/([^/]+)\\/move$/);
  if (netdiskMoveMatch && method === 'POST') {
    if (!can(req, 'resource')) return sendJson(res, 401, { ok: false, message: denied(req) });
    const body = await readBody(req);
    const targetNd = netdisks.get(netdiskMoveMatch[1]);
    const list = netdisks.move(netdiskMoveMatch[1], body.direction);
    if (list === null) return sendJson(res, 404, { ok: false, message: '网盘类型不存在' });
    logAction(req, '调整网盘顺序', { type: '网盘', id: netdiskMoveMatch[1], name: (targetNd || {}).name },
      null, { direction: body.direction });
    return sendJson(res, 200, { ok: true, data: netdisks.withCounts() });
  }

'''
assert "netdiskMoveMatch" not in s, "move 路由似乎已存在"
s = s.replace(anchor, move_route + anchor, 1)
# 文档注释补一行
s = s.replace(" *   PUT    /api/netdisks/:name           修改网盘（改名会级联更新资源）🔒",
              " *   PUT    /api/netdisks/:name           修改网盘（改名会级联更新资源）🔒\n"
              " *   POST   /api/netdisks/:name/move      网盘上移 / 下移（调整前台下拉顺序）🔒")
p.write_text(s, encoding="utf-8")
print("✓ server.js：已加 move 路由")

# ---------- ② api.js：moveNetdisk ----------
a = pathlib.Path("public/js/api.js")
t = a.read_text(encoding="utf-8")
if "moveNetdisk" not in t:
    t = t.replace("""  deleteNetdisk(name, rev) {
    return this.request('/netdisks/' + encodeURIComponent(name),
      { method: 'DELETE', params: rev ? { rev } : undefined, admin: true });
  },""",
"""  deleteNetdisk(name, rev) {
    return this.request('/netdisks/' + encodeURIComponent(name),
      { method: 'DELETE', params: rev ? { rev } : undefined, admin: true });
  },
  /** 网盘排序：direction = 'up' | 'down' */
  moveNetdisk(name, direction) {
    return this.request('/netdisks/' + encodeURIComponent(name) + '/move',
      { method: 'POST', body: { direction }, admin: true });
  },""")
    a.write_text(t, encoding="utf-8")
    print("✓ api.js：已加 moveNetdisk")

# ---------- ③ admin.js：重写 renderNdList + 事件加排序 ----------
j = pathlib.Path("public/js/admin.js")
u = j.read_text(encoding="utf-8")

old_render_start = u.find("  /** 渲染网盘列表：色点 + 名字 + 资源数 + 改色 + 保存 / 删除 */")
old_render_end = u.find("  /** 网盘管理的事件（都在 #ndList 上委托） */")
assert old_render_start != -1 and old_render_end != -1, "找不到 renderNdList"
new_render = '''  /**
   * 渲染网盘列表
   * 每行：色点 · 名字（可直接改）· 链接数徽标 · 颜色 · 保存 · 上移/下移/删除
   * ⚠️ 列表顺序就是前台下拉的顺序（由 order 决定，上移/下移即交换相邻 order）
   */
  renderNdList() {
    const box = document.getElementById('ndList');
    if (!box) return;
    const list = this.netdisks || [];
    if (!list.length) {
      box.innerHTML = '<li class="cat-empty">还没有网盘类型，先在上面添加一个</li>';
      return;
    }
    box.innerHTML = list.map((n, i) => `
      <li class="cat-item nd-item" data-name="${UI.esc(n.name)}">
        <span class="cat-dot" style="background:${UI.esc(n.color)}"></span>
        <input class="input nd-name" value="${UI.esc(n.name)}" maxlength="12" data-name-input
               title="改名字会同步更新用到它的资源" />
        <span class="nd-usage" title="该网盘下共有多少条链接（一个资源可以挂多个网盘）">
          <b>${n.count || 0}</b> 条链接
        </span>
        <input class="color-input" type="color" value="${UI.esc(n.color)}" data-color title="换个颜色" />
        <button class="btn btn-sm" type="button" data-save>保存</button>
        <span class="ops">
          <button class="icon-op" type="button" data-move="up" title="上移" ${i === 0 ? 'disabled' : ''}>${ICONS.up}</button>
          <button class="icon-op" type="button" data-move="down" title="下移" ${i === list.length - 1 ? 'disabled' : ''}>${ICONS.down}</button>
          <button class="icon-op danger" type="button" data-del title="删除">${ICONS.trash}</button>
        </span>
      </li>`).join('');
  },

'''
u = u[:old_render_start] + new_render + u[old_render_end:]

# 事件里加排序分支
u = u.replace("""      if (e.target.closest('[data-save]')) {""",
"""      if (e.target.closest('[data-move]')) {
        const direction = e.target.closest('[data-move]').dataset.move;
        try {
          await API.moveNetdisk(name, direction);
          await this.refreshAll();
          this.renderNdList();
        } catch (err) { UI.toast(err.message); }
        return;
      }
      if (e.target.closest('[data-save]')) {""")
j.write_text(u, encoding="utf-8")
print("✓ admin.js：网盘行已加入数量徽标与排序按钮")

# ---------- ④ admin.css：网盘行美化 ----------
c = pathlib.Path("public/css/admin.css")
cs = c.read_text(encoding="utf-8")
old_css_start = cs.find("/* 网盘管理：每行的名字输入框与用量文字（其余沿用分类管理那套样式） */")
if old_css_start != -1:
    cs = cs[:old_css_start].rstrip() + "\n"
cs = cs.rstrip() + """

/* ---------------------------------------------------------------
   网盘管理：每一行的排版与美化（外层 .cat-item / .cat-list 沿用分类管理那套）
   --------------------------------------------------------------- */
.nd-item {
  display: flex;
  align-items: center;
  gap: 0.6667rem;
  flex-wrap: wrap;                 /* 窄屏自动换行，不挤成一团 */
  border-radius: var(--radius-sm);
  transition: background var(--dur-fast) var(--ease);
}
.nd-item:hover { background: var(--surface-2); }     /* 指到哪一行，那一行轻轻亮一下 */
.nd-name { flex: 1 1 8rem; min-width: 6rem; max-width: 14rem; }
/* 链接数徽标：数字加重，一眼能看出哪个网盘在用 */
.nd-usage {
  flex: 0 0 auto;
  padding: 0.2rem 0.6rem;
  border-radius: 99px;
  background: var(--primary-soft);
  color: var(--primary);
  font-size: 0.8rem;
  white-space: nowrap;
}
.nd-usage b { font-weight: 700; }
/* 第 0 条链接的网盘用中性色，避免"全是蓝标"看不出重点 */
.nd-usage.is-zero { background: var(--surface-2); color: var(--text-3); }
"""
c.write_text(cs, encoding="utf-8")
print("✓ admin.css：网盘行美化完成")
print("admin.css 配平：", cs.count("{") == cs.count("}"))
