# -*- coding: utf-8 -*-
"""首屏两栏布局样式：左栏介绍卡片（黑框位置）/ 右栏文案+按钮+胶囊（红框位置）"""
import pathlib

c = pathlib.Path("public/css/layout.css")
s = c.read_text(encoding="utf-8")

# ① 首屏底部不再需要为"自然场景"留空
s = s.replace("""  padding-top: clamp(1.2rem, 5vh, 3.2rem);
  padding-bottom: 34vh;                     /* 底部整块让给风景 */""",
"""  padding-top: clamp(1.2rem, 5vh, 3.2rem);
  padding-bottom: clamp(2rem, 6vh, 4rem);""")

# ② 右栏（文案 + 按钮 + 胶囊）的排布微调
s = s.replace(""".home-hero-cta {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 1.4667rem;
  margin-top: 2.1333rem;
}""",
""".home-hero-cta {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 1.3333rem;
  margin-top: 0.4rem;                       /* 与左栏卡片顶部大致齐平 */
  text-align: center;
}""")

# ③ 两栏结构 + 左栏介绍卡片（替换掉原来的 .home-about 整段样式）
old_about = s[s.find("/* ---------------------------------------------------------------\n   内容说明区块"):]
assert old_about, "找不到 .home-about 样式段"
end = old_about.find(".home-about p:last-child { margin-bottom: 0; }")
assert end != -1
old_about = old_about[:end + len(".home-about p:last-child { margin-bottom: 0; }")]
new_block = """/* ---------------------------------------------------------------
   首屏下部：左右两栏（2026-09-29 按参考图改版）
   左 = 网站介绍内容（一张卡片，对应参考图的黑框）
   右 = 说明文案 + 「前往」按钮（对应参考图的红框）+ 信任胶囊
   ⚠️ 上方「眉标 / 站名 / 主标语」仍是通栏居中，与参考图的层级一致。
   --------------------------------------------------------------- */
.home-split {
  width: 100%;
  max-width: 58rem;                         /* 参考图里内容区不铺满，两侧留白 */
  display: grid;
  grid-template-columns: minmax(0, 0.92fr) minmax(0, 1.08fr);   /* 左略窄、右略宽 */
  gap: 2.4rem;
  margin-top: 2.6667rem;
  align-items: start;
  text-align: left;                         /* 介绍是成段文字，左对齐更好读 */
}
/* 左栏：网站介绍卡片 */
.home-intro {
  padding: 1.6rem 1.7333rem;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-sm);
  animation: fadeUp var(--dur-slow) var(--ease-out) backwards;
}
.home-intro-title {
  display: flex;
  align-items: center;
  font-size: 1.0667rem;
  font-weight: 700;
  letter-spacing: -0.2px;
  margin-bottom: 1.0667rem;
}
.home-intro-title::before {
  content: '';
  width: 4px;
  height: 18px;
  border-radius: 99px;
  background: var(--primary);
  margin-right: 0.6rem;
  flex-shrink: 0;
}
.home-intro p {
  font-size: 0.8667rem;
  line-height: 1.95;
  color: var(--text-2);
  margin-bottom: 0.9333rem;
}
.home-intro p:last-child { margin-bottom: 0; }

/* 平板及以下：两栏叠成单列，并且让「按钮区」排在介绍前面（手机上先看到入口） */
@media (max-width: 1024px) {
  .home-split { grid-template-columns: 1fr; gap: 1.7333rem; max-width: 40rem; }
  .home-hero-cta { order: 1; margin-top: 0; }
  .home-intro { order: 2; }
}"""
s = s.replace(old_about, new_block)
c.write_text(s, encoding="utf-8")
print("✓ layout.css：两栏布局 + 左栏介绍卡片已就位；.home-about 样式已替换")
