# -*- coding: utf-8 -*-
"""CSS 配合：文字全在左栏、右栏只放按钮且位置下移"""
import pathlib

c = pathlib.Path("public/css/layout.css")
s = c.read_text(encoding="utf-8")

# ① 首屏：内容左对齐、整块在视口里垂直居中
old_hero = s[s.find("/* 首屏：居中单列"):s.find(".home-hero-text { display: flex")]
assert old_hero, "找不到 .home-hero 段"
new_hero = """/* 首屏：左栏文字 + 右栏按钮（2026-09-29 按参考图定稿） */
.home-hero {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;                      /* 两栏整体在页面水平居中 */
  justify-content: center;                  /* 整块在视口里垂直居中 */
  text-align: left;
  min-height: calc(100vh - var(--header-h));
  padding-top: clamp(1.2rem, 5vh, 3.2rem);
  padding-bottom: clamp(2rem, 6vh, 4rem);
}
"""
s = s.replace(old_hero, new_hero)

# ② 删掉已无人使用的 .home-hero-text 规则
i = s.find(".home-hero-text { display: flex; flex-direction: column; align-items: center; }")
if i != -1:
    j = s.find("\n", i) + 1
    s = s[:i] + s[j:]
# 顺带清掉旧的叠放注释（那三行还提到 .home-hero-text）
s = s.replace("""/* ⚠️ 叠放顺序（从下到上）：自然场景 0 → 飘落的叶子 1 → 文字内容 2。
   文字永远在最上层，绿叶与风景只是背景，不遮挡、也不吃点击。 */
.home-hero-text, .home-hero-cta { position: relative; z-index: 2; }""",
"""/* ⚠️ 叠放顺序：天空(−1) → 飘落的叶子(1) → 文字与按钮(2)。
   文字与按钮永远在最上层，叶子只是背景，不遮挡、也不吃点击。 */
.home-main, .home-hero-cta { position: relative; z-index: 2; }""")

# ③ 两栏比例 + 左栏排版
old_split = s[s.find("/* ---------------------------------------------------------------\n   首屏下部：左右两栏"):]
old_split = old_split[:old_split.find(".home-intro p:last-child") if False else old_split.find("/* 平板及以下")]
assert old_split, "找不到两栏样式段"
new_split = """/* ---------------------------------------------------------------
   首屏下部：左右两栏（2026-09-29 按参考图定稿）
   左栏 = 眉标 / 站名 / 主标语 / 说明文案 / 信任胶囊（全部文字）
   右栏 = 只有「前往」按钮，位置比左栏中部再往下一点
   --------------------------------------------------------------- */
.home-split {
  width: 100%;
  max-width: 62rem;
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;   /* 左栏占满剩余宽度，右栏按按钮自身宽度 */
  gap: 3.6rem;
  align-items: center;
  text-align: left;
}
/* 左栏：所有文字内容，统一左对齐 */
.home-main {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  min-width: 0;
}
/* 左栏里那段说明文字（用户要求：直接把文案放过来，不做成"介绍框" —— 无底、无边框） */
.home-intro {
  margin-top: 1.2rem;
  font-size: 0.9333rem;
  line-height: 2.05;
  color: var(--text-2);
  letter-spacing: 0.1px;
  animation: fadeUp var(--dur-slow) var(--ease-out) backwards;
}
/* 信任胶囊：跟着左栏左对齐 */
.home-main .home-chips { margin-top: 1.4667rem; justify-content: flex-start; }

/* 右栏：只有按钮。align-self 让它在左栏高度内居中，再整体下移一点 */
.home-hero-cta {
  align-self: center;
  margin-top: 5rem;
  display: flex;
  flex-direction: column;
  align-items: center;
}

"""
s = s.replace(old_split, new_split + s[s.find("/* 平板及以下"):])

# ④ 响应式：手机上叠成单列，按钮跟在文字之后
s = s.replace("""@media (max-width: 1024px) {
  .home-split { grid-template-columns: 1fr; gap: 1.7333rem; max-width: 40rem; }
  .home-hero-cta { order: 1; margin-top: 0; }
  .home-intro { order: 2; }
}""",
"""@media (max-width: 1024px) {
  .home-split { grid-template-columns: 1fr; gap: 2rem; max-width: 42rem; }
  .home-hero-cta { align-self: flex-start; margin-top: 0; }   /* 手机上按钮跟在文字之后 */
}""")
c.write_text(s, encoding="utf-8")
print("✓ layout.css：两栏重排完成")
