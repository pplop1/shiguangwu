# -*- coding: utf-8 -*-
"""
顶栏改为「半透明毛玻璃」：
· 半透明 → 透出下方的天空 / 内容，跟随页面背景变化（不再是固定单一颜色）
· 背景模糊（backdrop-filter）→ 透出来的内容被虚化，导航文字始终清晰
· @supports 降级 → 不支持毛玻璃的浏览器退回不透明，优先保证可读性
· 首页保留"无分隔线"，其它页面保留一条极淡分隔线
"""
import pathlib

# ---------- ① base.css：玻璃色变量 ----------
b = pathlib.Path("public/css/base.css")
s = b.read_text(encoding="utf-8")
s = s.replace("""  --topbar-bg: #fbfdff;          /* 顶栏底色：与天空色同色系（不是死白） */""",
"""  --topbar-bg: #fbfdff;          /* 顶栏不透明底色：仅用于"不支持毛玻璃"时的降级 */
  --topbar-glass: rgba(252, 253, 255, 0.58);   /* 顶栏毛玻璃底色：半透明，透出下方背景 */""")
s = s.replace("""  --topbar-bg: #121a24;""",
"""  --topbar-bg: #121a24;
  --topbar-glass: rgba(15, 22, 31, 0.56);""")
b.write_text(s, encoding="utf-8")
print("✓ base.css：新增 --topbar-glass（浅色/深色）")

# ---------- ② layout.css：顶栏改毛玻璃 + 降级 ----------
c = pathlib.Path("public/css/layout.css")
t = c.read_text(encoding="utf-8")
t = t.replace("""  height: var(--header-h);
  background: var(--topbar-bg);          /* 与内容区天空色同色系 */
  border-bottom: 1px solid var(--topbar-line);
  transition: box-shadow var(--dur) var(--ease), border-color var(--dur) var(--ease);""",
"""  height: var(--header-h);
  /* 半透明 + 背景模糊：透出下方的天空与内容，同时把透出来的东西虚化，
     保证导航文字始终清晰可读（不透明度 0.56~0.58 是"能看见背景、又不糊字"的平衡点）。 */
  background: var(--topbar-glass);
  -webkit-backdrop-filter: saturate(165%) blur(12px);
  backdrop-filter: saturate(165%) blur(12px);
  border-bottom: 1px solid var(--topbar-line);
  transition: box-shadow var(--dur) var(--ease), border-color var(--dur) var(--ease);
}
/* ⚠️ 降级：不支持 backdrop-filter 的浏览器（老 Safari / 老 Firefox）直接退回不透明底色，
   宁可看不见背景，也不能让文字叠在穿透的内容上变得难读。 */
@supports not ((backdrop-filter: blur(2px)) or (-webkit-backdrop-filter: blur(2px))) {
  .topbar { background: var(--topbar-bg); }""")
t = t.replace("""/* 首页：顶栏与下方内容区**用完全相同的底色**（都是天空渐变的起始色），
   并且去掉分隔线 —— 两者在视觉上连成一片，没有"上面一条、下面一块"的割裂感。
   （其它页面仍用常规顶栏底色，因为它们的背景不是天空。） */
.topbar.on-home {
  background: var(--sky-1);
  border-bottom-color: transparent;
}""",
"""/* 首页：去掉分隔线 —— 顶栏透出的是同一片天空，视觉上与内容连成一片。
   （底色由上面的毛玻璃统一提供，不再写死成某个固定颜色。） */
.topbar.on-home { border-bottom-color: transparent; }""")
c.write_text(t, encoding="utf-8")
print("✓ layout.css：顶栏改半透明毛玻璃 + 降级 + 首页无分隔线")
