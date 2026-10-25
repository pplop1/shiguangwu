# -*- coding: utf-8 -*-
"""
顶栏与内容区风格统一：把「颜色 / 间距 / 字体 / 对齐」抽成共享变量，两处共用。
· --pad-x      ：容器水平内边距（顶栏与内容区同一条左右轴线）
· --nav-font   ：导航项字号（与内容区的说明文字同一字号体系）
· --topbar-bg  ：顶栏底色（与内容区的天空色同色系，不再是生硬的一条白）
· --topbar-line：顶栏分隔线（更柔和，与天空过渡衔接）
"""
import pathlib

# ---------- ① base.css：新增共享变量（浅色 / 深色各一套） ----------
b = pathlib.Path("public/css/base.css")
s = b.read_text(encoding="utf-8")
s = s.replace("""  /* 首页专属的天空与叶片色（只有首页用，其它页面不受影响） */""",
"""  /* 顶栏与内容区共享的"同一套语言"：间距 / 字号 / 颜色都用这里的变量，
     改一处两处一起变，不会出现"顶栏一套、内容区另一套"的割裂感。 */
  --pad-x: 1.6rem;               /* 容器左右内边距：顶栏与内容区共用同一条轴线 */
  --nav-font: 0.9333rem;         /* 导航项字号：与内容区的说明文字同一档 */
  --topbar-bg: #fbfdff;          /* 顶栏底色：与天空色同色系（不是死白） */
  --topbar-line: rgba(185, 217, 245, 0.6);   /* 顶栏分隔线：柔和过渡，不割裂 */

  /* 首页专属的天空与叶片色（只有首页用，其它页面不受影响） */""")
s = s.replace("""  /* 深色模式：夜空 + 更暗的叶片 */""",
"""  --topbar-bg: #121a24;
  --topbar-line: rgba(255, 255, 255, 0.07);

  /* 深色模式：夜空 + 更暗的叶片 */""")
b.write_text(s, encoding="utf-8")
print("✓ base.css：新增 --pad-x / --nav-font / --topbar-bg / --topbar-line")

# ---------- ② layout.css：容器、导航项、顶栏都改用共享变量 ----------
c = pathlib.Path("public/css/layout.css")
t = c.read_text(encoding="utf-8")
t = t.replace(".container { width: 100%; max-width: var(--maxw); margin: 0 auto; padding: 0 1.6rem; }",
              ".container { width: 100%; max-width: var(--maxw); margin: 0 auto; padding: 0 var(--pad-x); }")
t = t.replace("""  padding: 0.4667rem 0.8rem;
  border-radius: var(--radius-sm);
  font-size: 0.9333rem;
  color: var(--text-2);""",
"""  padding: 0.4667rem 0.8rem;
  border-radius: var(--radius-sm);
  font-size: var(--nav-font);            /* 与内容区说明文字同字号 */
  color: var(--text-2);                  /* 与内容区次级文字同颜色 */""")
t = t.replace("""  height: var(--header-h);
  background: var(--surface);
  border-bottom: 1px solid var(--border);
  transition: box-shadow var(--dur) var(--ease), border-color var(--dur) var(--ease);""",
"""  height: var(--header-h);
  background: var(--topbar-bg);          /* 与内容区天空色同色系 */
  border-bottom: 1px solid var(--topbar-line);
  transition: box-shadow var(--dur) var(--ease), border-color var(--dur) var(--ease);""")
c.write_text(t, encoding="utf-8")
print("✓ layout.css：容器 / 导航项 / 顶栏已接入共享变量")

# ---------- ③ responsive.css：小屏只改一个变量，顶栏与内容区一起跟着变 ----------
r = pathlib.Path("public/css/responsive.css")
u = r.read_text(encoding="utf-8")
u = u.replace("""  .container { padding: 0 1.0667rem; }""",
"""  /* 只改共享变量：顶栏与内容区的左右边距一起收窄，永远保持同一条轴线 */
  :root { --pad-x: 1.0667rem; }""")
r.write_text(u, encoding="utf-8")
print("✓ responsive.css：小屏改用 --pad-x 变量（顶栏与内容区同步）")
