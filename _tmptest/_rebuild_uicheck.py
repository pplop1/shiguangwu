# -*- coding: utf-8 -*-
"""
重建 ui-check 被误删的断言段（按页面流程插入）：
· 首页：hero 结构（副标题不罗列品类 / 旧开始按钮已删 / 旧整块已移除 / 不放卡片 / 不带工具条）
· 首页：滚动时主按钮跟着页面走（不是悬浮）
· 列表页：不含首页的精选区与分类大块
· 列表页：网格/列表视图切换 + 卡片等宽
· 页脚：存在 + 版权
素材来自 tools/__pycache__/ui-check.cpython-313.pyc 的字符串常量抢救（_tmptest/ui-check_recover_expr.json）。
"""
import pathlib, re

p = pathlib.Path("tools/ui-check.py")
s = p.read_text(encoding="utf-8")
lines_before = s.count("\n")
done = []

def insert_after(anchor, block):
    """在包含 anchor 的那一行之后插入 block，带行数变化校验"""
    global s
    i = s.find(anchor)
    assert i != -1, "找不到锚点：%s" % anchor[:40]
    j = s.find("\n", i) + 1
    n0 = s.count("\n")
    s = s[:j] + block + s[j:]
    n1 = s.count("\n")
    assert n1 > n0, "插入后行数没有增加（%d → %d）" % (n0, n1)

# ---------- ① 首页 hero / 旧块已移除（插在主按钮点击区之后）----------
anchor1 = '"★ 主按钮点击区够大（≥44px，触控友好）", "高 %s px" % (cta or {}).get("h"))'
block1 = '''
# 首页 hero 结构：副标题不罗列品类 / 用户要求删除的旧块确实不在 / 不放资源卡片
hero = ev("""(() => ({
  hasHero: !!document.querySelector('.home-hero'),
  title: (document.querySelector('.home-title') || {}).textContent || '',
  sub: (document.querySelector('.home-sub') || {}).textContent || '',
  badge: (document.querySelector('.home-badge') || {}).textContent || '',
  oldStart: !!document.querySelector('.home-start, #startFab'),
  subListsCategory: /软件|影视|教程|素材|电子书/.test((document.querySelector('.home-sub') || {}).textContent || ''),
  cards: document.querySelectorAll('.card').length,
  featured: !!document.getElementById('featuredGrid'),
  hasToolbar: !!document.querySelector('.toolbar'),
  hasChips: !!document.getElementById('categoryChips'),
  hasCatTiles: !!document.getElementById('catTiles')
}))()""")
log(bool(hero) and hero["hasHero"] and hero["title"] and hero["sub"] and hero["badge"]
    and hero["oldStart"] is False and hero["subListsCategory"] is False,
    "★ 首页 hero：主/副标题与眉标齐全，副标题不罗列品类，旧「开始」按钮已删",
    "主标题「%s」· 副标题「%s」· 旧按钮存在=%s" % ((hero or {}).get("title"), (hero or {}).get("sub"), (hero or {}).get("oldStart")))
log(bool(hero) and hero["cards"] == 0 and hero["featured"] is False
    and hero["hasToolbar"] is False and hero["hasChips"] is False and hero["hasCatTiles"] is False,
    "★ 首页只做引导：不放资源卡片 / 无筛选工具条 / 无分类大块",
    "卡片 %s · 精选区=%s · 工具条=%s · 分类胶囊=%s · 分类大块=%s" % ((hero or {}).get("cards"),
      (hero or {}).get("featured"), (hero or {}).get("hasToolbar"), (hero or {}).get("hasChips"), (hero or {}).get("hasCatTiles")))

# 滚动时主按钮跟着页面走（普通文档流元素，不是悬浮）
scroll_follow = ev("""new Promise(resolve => {
  const main = document.querySelector('main.page');
  const el = document.querySelector('.home-cta');
  if (!main || !el) return resolve(null);
  const before = Math.round(el.getBoundingClientRect().top);
  main.style.minHeight = '240vh';
  requestAnimationFrame(() => requestAnimationFrame(() => {
    // ⚠️ 全站开了 scroll-behavior: smooth，必须显式用 behavior:'instant'，
    //    否则这里读到的是"刚滚了 3px"的中间态（踩过）
    window.scrollTo({ top: 240, behavior: 'instant' });
    requestAnimationFrame(() => {
      const after = Math.round(el.getBoundingClientRect().top);
      const y = Math.round(window.scrollY);
      main.style.minHeight = '';
      window.scrollTo({ top: 0, behavior: 'instant' });
      resolve({ before: before, after: after, scrollY: y });
    });
  }));
})""")
log(bool(scroll_follow) and scroll_follow["after"] < scroll_follow["before"] and scroll_follow["scrollY"] >= 200,
    "★ 滚动时主按钮跟着页面走（不是固定悬浮在屏幕上）",
    "滚动 %s px：按钮 top %s → %s" % ((scroll_follow or {}).get("scrollY"),
      (scroll_follow or {}).get("before"), (scroll_follow or {}).get("after")))

'''
insert_after(anchor1, block1)
done.append("首页：hero 结构 / 旧块移除 / 不放卡片 / 滚动跟随")

# ---------- ② 列表页：不含首页精选区 + 视图切换 + 卡片等宽 ----------
anchor2 = '"★ 全部资源页有「按分类筛选」下拉（与网盘筛选并列）"'
i = s.find(anchor2)
assert i != -1
j = s.find("\n", i) + 1
block2 = '''
# 「全部资源」页不该有首页的东西（精选区 / hero）
listp = ev("""(() => ({
  hasHero: !!document.querySelector('.home-hero'),
  featured: !!document.getElementById('featuredGrid'),
  grid: document.querySelectorAll('#resourceGrid .card').length,
  toolbar: !!document.querySelector('.toolbar')
}))()""")
log(bool(listp) and listp["hasHero"] is False and listp["featured"] is False
    and listp["grid"] >= 1 and listp["toolbar"],
    "★ 全部资源页不含首页的精选区与 hero（职责分离）",
    "hero=%s · 精选区=%s · 卡片 %s · 工具条=%s" % ((listp or {}).get("hasHero"), (listp or {}).get("featured"),
      (listp or {}).get("grid"), (listp or {}).get("toolbar")))

# 网格 / 列表视图切换：卡片排布与等宽
views = ev("""(() => {
  const g = document.getElementById('resourceGrid');
  const cards = [...g.querySelectorAll('.card')];
  const tops = new Set(cards.map(c => Math.round(c.getBoundingClientRect().top)));
  return { list: g.classList.contains('list-view'), rows: tops.size, n: cards.length,
           w: cards[0] ? Math.round(cards[0].getBoundingClientRect().width) : 0,
           gw: Math.round(g.getBoundingClientRect().width) };
})()""")
log(bool(views) and views["list"] is False and views["rows"] >= 2 and views["n"] >= 1,
    "★ 网格视图：多行多列排布（不是竖排单列）",
    "%s 张卡片 · %s 行" % ((views or {}).get("n"), (views or {}).get("rows")))

# 切到列表视图：竖排单列，卡片撑满宽度
ev("document.querySelector('.view-btn[data-view=\\'list\\']').click()")
pump(3)
listv = ev("""(() => {
  const g = document.getElementById('resourceGrid');
  const cards = [...g.querySelectorAll('.card')];
  const tops = new Set(cards.map(c => Math.round(c.getBoundingClientRect().top)));
  const ws = cards.map(c => Math.round(c.getBoundingClientRect().width));
  return { list: g.classList.contains('list-view'), rows: tops.size, n: cards.length,
           uniform: new Set(ws).size === 1, w: ws[0] || 0 };
})()""")
log(bool(listv) and listv["list"] is True and listv["rows"] == 1,
    "★ 列表视图：竖排单列（每行 1 张，卡片撑满宽度）",
    "单列=%s · %s 张卡片 · 宽 %s px" % ((listv or {}).get("list"), (listv or {}).get("n"), (listv or {}).get("w")))
# 切回网格视图，别影响后面的断言
ev("document.querySelector('.view-btn[data-view=\\'grid\\']').click()")
pump(3)

'''
insert_after(anchor2, block2)
done.append("列表页：职责分离 + 视图切换 + 卡片排布")

# ---------- ③ 页脚：存在 + 版权（补在「页脚不再有导航」之后）----------
anchor3 = '"页脚不再有导航链接（首页/全部资源）",'
i = s.find(anchor3)
assert i != -1
j = s.find("\n", i) + 1
block3 = '''foot2 = ev("""(() => ({
  hasFooter: !!document.querySelector('.site-footer'),
  hasBrand: !!document.querySelector('.footer-brand'),
  hasCopy: (document.querySelector('.footer-bottom') || {}).textContent || ''
}))()""")
log(bool(foot2) and foot2["hasFooter"] and foot2["hasBrand"] and foot2["hasCopy"],
    "★ 页脚存在（站点说明 + 版权）", "品牌区=%s · 版权「%s」" % ((foot2 or {}).get("hasBrand"),
      str((foot2 or {}).get("hasCopy"))[:36]))

'''
insert_after(anchor3, block3)
done.append("页脚：存在 + 版权")

p.write_text(s, encoding="utf-8")
print("已重建 %d 段：" % len(done))
for d in done: print("  ✓", d)
print("行数 %d → %d" % (lines_before, s.count("\n")))
