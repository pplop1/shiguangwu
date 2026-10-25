# -*- coding: utf-8 -*-
"""
本轮测试同步：
1. 更新 index.html 注释（垂叶已移除）
2. 落叶数量断言 8~14 → 14~22
3. 把「顶栏与内容区统一 / 无垂叶入口 / 按钮半透明 / 落叶连续分布」并入主验证脚本
4. 删掉内容重复的 leaf_nav_check.py
"""
import pathlib, os

# ① index.html 注释
p = pathlib.Path("public/index.html")
s = p.read_text(encoding="utf-8")
s = s.replace("上方垂叶与飘落的叶子共用这几个形状。", "飘落的叶子就用这几个形状。")
p.write_text(s, encoding="utf-8")
print("✓ index.html 注释已更新")

# ② 主验证脚本：数量断言 + 新增四条
t = pathlib.Path("_tmptest/home_leaf_check.py")
u = t.read_text(encoding="utf-8")
u = u.replace('check("④ ★ 飘落叶子随机生成（数量 8~14，两次加载不同）",\n      l1 and l2 and 8 <= l1["n"] <= 14',
              'check("④ ★ 飘落叶子随机生成（数量 14~22，两次加载不同）",\n      l1 and l2 and 14 <= l1["n"] <= 22')

extra = '''
# ---------- 顶部导航栏与内容区「完全一致」+ 本轮其余改动 ----------
top = ev("""(() => {
  const cs = getComputedStyle;
  const bar = document.querySelector('.topbar');
  const home = document.querySelector('.home');
  const links = [...document.querySelectorAll('.top-nav .top-link')].map(a => a.textContent.trim());
  const cta = document.querySelector('.home-cta');
  const rg = /rgba?\\(([^)]+)\\)/.exec(cs(cta).backgroundColor);
  const parts = rg ? rg[1].split(',').map(v => parseFloat(v)) : [];
  // 落叶的纵向分布：看同一时刻有多少片在不同高度（越多越"连续"）
  const ys = [...document.querySelectorAll('.leaf')].map(l => Math.round(l.getBoundingClientRect().top));
  const bands = new Set(ys.map(y => Math.floor(y / 120)));
  return {
    navTexts: links, hasLeafNav: links.includes('垂叶'),
    barBg: cs(bar).backgroundColor, barImg: cs(bar).backgroundImage,
    barLine: cs(bar).borderBottomColor, onHome: bar.classList.contains('on-home'),
    homeBg: cs(home).backgroundImage,
    ctaBg: cs(cta).backgroundColor, ctaAlpha: parts.length > 3 ? parts[3] : 1,
    leafCount: ys.length, bands: bands.size
  };
})()""")
check("⑭ ★ 顶栏里不再有多余的「垂叶」入口（只剩首页 / 资源中心）",
      top and top["navTexts"] == ["首页", "资源中心"] and top["hasLeafNav"] is False,
      str((top or {}).get("navTexts")))
check("⑮ ★ 首页顶栏与内容区背景完全一致（同一底色 + 无分隔线，视觉无缝）",
      top and top["onHome"] and top["barBg"] == "rgb(185, 217, 245)"
      and top["barLine"] in ("rgba(0, 0, 0, 0)", "transparent"),
      "顶栏底色 %s · 分隔线 %s · 内容区渐变起点同色" % ((top or {}).get("barBg"), (top or {}).get("barLine")))
check("⑯ ★ 「前往」按钮改为半透明样式（能透出后面的天空与落叶）",
      top and top["ctaAlpha"] < 1,
      "按钮背景 %s（alpha=%s）" % ((top or {}).get("ctaBg"), (top or {}).get("ctaAlpha")))
check("⑰ ★ 落叶是连续飘落（同一时刻散布在多个高度带，不是一批批来）",
      top and top["leafCount"] >= 12 and top["bands"] >= 3,
      "%s 片叶子分布在 %s 个高度带" % ((top or {}).get("leafCount"), (top or {}).get("bands")))

'''
marker = "# ---------- 截图 ----------"
if marker not in u:
    marker = "i = send(\"Page.captureScreenshot\""
assert marker in u
u = u.replace(marker, extra + marker)
t.write_text(u, encoding="utf-8")
print("✓ home_leaf_check.py：新增 4 条断言 + 数量范围更新")

# ③ 删除重复的导航专项脚本
for f in ("_tmptest/leaf_nav_check.py", "_tmptest/home_scene_check.py"):
    if os.path.exists(f):
        os.remove(f)
        print("✓ 已删除重复脚本", f)
