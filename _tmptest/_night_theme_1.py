# -*- coding: utf-8 -*-
"""
深色主题整体视觉重设计：夜空 + 雪花
1. base.css：深色变量从"灰蓝"改成真正的夜空（深蓝→蓝紫→地平线微光），新增星/月/银河色；
   顺手清掉深色块里重复定义的 --side-bg
2. layout.css：
   · 深色下 body.sky-bg::before 换成「夜空」——月亮 + 三层星点 + 银河斜带 + 夜空渐变（全部纯 CSS 绘制）
   · 深色下 .leaf 由「叶子」变「雪花」——隐藏内部 SVG、改用雪花 data-URI、换更慢更直的飘落动画
   · 浅色主题完全不动
"""
import pathlib, re

# ============ ① base.css：夜空变量 ============
b = pathlib.Path("public/css/base.css")
s = b.read_text(encoding="utf-8")
done = []

# 1a. 深色天空色 → 夜空（天顶近黑蓝 → 地平线蓝紫微光）
old_sky = """  --sky-1: #0a121c;
  --sky-2: #101b26;
  --sky-3: #141f2a;
  --sky-4: #18232e;"""
new_sky = """  /* 夜空：天顶近黑的深蓝 → 地平线附近的蓝紫微光（与浅色的"白天蓝天"形成明显区分） */
  --sky-1: #05080f;
  --sky-2: #0a1120;
  --sky-3: #121a2e;
  --sky-4: #1b2440;
  --star: rgba(255, 255, 255, 0.92);
  --star-dim: rgba(206, 222, 255, 0.55);
  --moon-core: #fdfbf2;
  --moon-glow: rgba(255, 246, 214, 0.22);
  --galaxy: rgba(132, 158, 255, 0.07);"""
assert old_sky in s, "找不到深色天空变量"
s = s.replace(old_sky, new_sky); done.append("深色天空 → 夜空配色（含星/月/银河色）")

# 1b. 清掉重复的 --side-bg（浅色那份误写进了深色块）
old_dup = """  --side-bg: rgba(247, 251, 255, 0.72);   /* 侧栏底：半透明淡天空白，透出背景不刺眼 */
  --topbar-bg: #121a24;
  --side-bg: rgba(18, 26, 36, 0.66);"""
new_dup = """  --side-bg: rgba(14, 21, 38, 0.62);      /* 侧栏：半透明夜空，透出星月 */
  --topbar-bg: #121a24;"""
if old_dup in s:
    s = s.replace(old_dup, new_dup); done.append("清理 --side-bg 重复 + 深色侧栏改夜空半透明")

b.write_text(s, encoding="utf-8")
print("base.css：")
for d in done: print("  ✓", d)

# ============ ② layout.css：夜空背景 + 雪花 ============
c = pathlib.Path("public/css/layout.css")
t = c.read_text(encoding="utf-8")

snow_svg = ("url(\"data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' "
            "fill='none' stroke='%23ffffff' stroke-width='1.25' stroke-linecap='round'>"
            "<path d='M12 2.6v18.8M3.9 7.3l16.2 9.4M20.1 7.3L3.9 16.7'/>"
            "<path d='M12 2.6 9.9 4.9M12 2.6l2.1 2.3M12 21.4l-2.1-2.3M12 21.4l2.1-2.3'/>"
            "<path d='M3.9 7.3l3.5-.4M3.9 16.7l3.5.4M20.1 7.3l-3.5-.4M20.1 16.7l-3.5.4'/>"
            "</svg>\")")

night = '''
/* ===============================================================
   深色主题：夜空场景（纯代码绘制，不用任何图片）
   · 月亮在右上，带两圈柔光
   · 三层星点：亮的近星 / 中距星 / 远处的暗星（用不同尺寸与亮度拉开层次）
   · 一条斜向银河带，把画面从左上拉到右下
   · 底部残留一点"城市地平线"的蓝紫微光，避免下半屏死黑
   ⚠️ 全部是 radial/linear-gradient，静态绘制 —— 零动画、零重绘，对性能无影响
   ⚠️ 浅色主题完全不受影响（选择器带 html[data-theme='dark']）
   =============================================================== */
html[data-theme='dark'] body.sky-bg::before {
  background-image:
    /* 月亮本体 + 内圈光晕 + 外圈柔光 */
    radial-gradient(circle at 83% 15%, var(--moon-core) 0 1.35%, var(--moon-glow) 1.6%, transparent 2.4%),
    radial-gradient(circle at 83% 15%, var(--moon-glow) 0 4.5%, transparent 11%),
    radial-gradient(circle at 83% 15%, rgba(255, 246, 214, 0.07) 0 12%, transparent 26%),
    /* 近星（大而亮） */
    radial-gradient(2px 2px at 9% 11%, var(--star), transparent),
    radial-gradient(1.9px 1.9px at 27% 7%, var(--star), transparent),
    radial-gradient(2.1px 2.1px at 46% 16%, var(--star), transparent),
    radial-gradient(1.8px 1.8px at 68% 6%, var(--star), transparent),
    radial-gradient(2px 2px at 15% 33%, var(--star), transparent),
    radial-gradient(1.9px 1.9px at 38% 41%, var(--star), transparent),
    radial-gradient(2px 2px at 91% 29%, var(--star), transparent),
    /* 中距星 */
    radial-gradient(1.3px 1.3px at 20% 19%, var(--star-dim), transparent),
    radial-gradient(1.4px 1.4px at 33% 26%, var(--star-dim), transparent),
    radial-gradient(1.3px 1.3px at 57% 11%, var(--star-dim), transparent),
    radial-gradient(1.4px 1.4px at 75% 22%, var(--star-dim), transparent),
    radial-gradient(1.3px 1.3px at 62% 37%, var(--star-dim), transparent),
    radial-gradient(1.4px 1.4px at 6% 47%, var(--star-dim), transparent),
    radial-gradient(1.3px 1.3px at 86% 45%, var(--star-dim), transparent),
    radial-gradient(1.4px 1.4px at 49% 55%, var(--star-dim), transparent),
    /* 远处的暗星（更密，铺出星空密度） */
    radial-gradient(1px 1px at 13% 58%, var(--star-dim), transparent),
    radial-gradient(1px 1px at 24% 66%, var(--star-dim), transparent),
    radial-gradient(1px 1px at 41% 28%, var(--star-dim), transparent),
    radial-gradient(1px 1px at 54% 47%, var(--star-dim), transparent),
    radial-gradient(1px 1px at 71% 55%, var(--star-dim), transparent),
    radial-gradient(1px 1px at 79% 34%, var(--star-dim), transparent),
    radial-gradient(1px 1px at 96% 62%, var(--star-dim), transparent),
    radial-gradient(1px 1px at 3% 25%, var(--star-dim), transparent),
    /* 银河：一条从左上到右下的柔光斜带 */
    linear-gradient(118deg, transparent 26%, var(--galaxy) 42%, rgba(186, 158, 255, 0.055) 50%, var(--galaxy) 58%, transparent 74%),
    /* 夜空本体 */
    linear-gradient(180deg, var(--sky-1) 0%, var(--sky-2) 36%, var(--sky-3) 70%, var(--sky-4) 100%);
}
/* 深色下内容层依旧浮在背景之上 */
html[data-theme='dark'] main.page { position: relative; z-index: 1; }

/* ---------------------------------------------------------------
   深色主题：飘落的「雪花」（浅色主题的落叶在深色下自动换形）
   做法：不动 JS —— 只把叶子元素重绘成雪花：
   1. 隐藏叶子内部的 SVG 叶形；
   2. 用 data-URI 的六角雪花做背景（矢量、任意大小都清晰）；
   3. 飘落动画换成更慢、更直的 snowFall（雪比叶子轻，横摆更小、旋转更缓）。
   ⚠️ 依然只动 transform / opacity —— 守住性能红线；不用 filter/box-shadow 动画。
   --------------------------------------------------------------- */
html[data-theme='dark'] .leaf {
  background: none;
  border-radius: 0;
  opacity: 0.8;
  background-image: SNOW_SVG;
  background-size: 100% 100%;
  background-repeat: no-repeat;
  animation-name: snowFall;
  animation-duration: var(--sd, 26s);         /* 雪落得比叶子慢 */
  animation-timing-function: linear;
}
html[data-theme='dark'] .leaf svg { display: none; }

@keyframes snowFall {
  0%   { transform: translate3d(0, 0, 0) rotate(0deg); opacity: 0; }
  6%   { opacity: 0.85; }
  88%  { opacity: 0.85; }
  100% { transform: translate3d(var(--sdx, 3vw), 118vh, 0) rotate(var(--srot, 220deg)); opacity: 0; }
}
/* 减少动态效果时：雪也静止（与叶子的降级规则保持一致） */
@media (prefers-reduced-motion: reduce) {
  html[data-theme='dark'] .leaf { animation-name: none; opacity: 0; }
}
'''

anchor = "/* 深色模式下叶子更淡，夜里不刺眼 */\nhtml[data-theme='dark'] .leaf { opacity: 0.22; }"
assert anchor in t, "找不到深色叶子规则"
t = t.replace(anchor, night.replace("SNOW_SVG", snow_svg))
c.write_text(t, encoding="utf-8")
print("layout.css：✓ 深色夜空背景 + 雪花替换（原「深色叶子变淡」规则已被新方案取代）")
print("大括号配平：", t.count("{") == t.count("}"))
