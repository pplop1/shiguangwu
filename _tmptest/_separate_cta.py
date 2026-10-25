# -*- coding: utf-8 -*-
"""
本轮三项改动：
1. 内容整体往上移一点点
2. 整体文字放大一档（更美观）
3. 「前往」按钮从两栏里**分离出来** —— 不再和文字并排成一体，独立居中放在文字下方
"""
import pathlib

# ---------- ① 修掉上一步留下的断言 KeyError ----------
t = pathlib.Path("_tmptest/home_leaf_check.py")
ts = t.read_text(encoding="utf-8")
ts = ts.replace("           hitText: !!(mid && mid.closest('.home-hero-text')) };",
                "           hitOk: hitOk };")
t.write_text(ts, encoding="utf-8")
print("✓ 断言取值已修好")

# ---------- ② HTML：按钮移出两栏，独立放在文字块之后 ----------
p = pathlib.Path("public/index.html")
s = p.read_text(encoding="utf-8")
i = s.find('      <div class="home-split">')
j = s.find('    </section>', i)
assert i != -1 and j != -1, "定位两栏失败"
btn_start = s.find('        <div class="home-hero-cta">', i)
btn_end = s.find('        </div>', s.find('</a>', btn_start)) + len('        </div>')
btn_block = s[btn_start:btn_end]
texts = s[s.find('        <div class="home-main">', i):s.find('        </div>', s.find('</ul>', i)) + len('        </div>')]
assert btn_block and texts, "抽取失败"
# 去掉一层缩进（原本在 .home-split 里）
texts = "\n".join(ln[2:] if ln.startswith("  ") else ln for ln in texts.split("\n"))
btn_block = "\n".join(ln[2:] if ln.startswith("  ") else ln for ln in btn_block.split("\n"))
new = "      <!-- 文字内容块（左对齐、整体居中）；按钮**独立**放在它下方，与文字分离 -->\n"
new += texts + "\n\n" + btn_block + "\n\n"
s = s[:i] + new + s[j:]
p.write_text(s, encoding="utf-8")
print("✓ index.html：按钮已从两栏里分离出来")

# ---------- ③ CSS：单列 + 上移 + 文字放大 + 按钮独立 ----------
c = pathlib.Path("public/css/layout.css")
u = c.read_text(encoding="utf-8")

# 3a. 首屏上移
u = u.replace("""  align-items: center;                      /* 两栏整体在页面水平居中 */
  justify-content: center;                  /* 整块在视口里垂直居中 */
  text-align: left;
  min-height: calc(100vh - var(--header-h));
  padding-top: clamp(1.2rem, 5vh, 3.2rem);
  padding-bottom: clamp(2rem, 6vh, 4rem);""",
"""  align-items: center;                      /* 内容块在页面水平居中 */
  justify-content: flex-start;              /* 内容整体靠上（用户要求"往上改一点点"） */
  text-align: left;
  min-height: calc(100vh - var(--header-h));
  padding-top: clamp(0.8rem, 3vh, 1.8rem);
  padding-bottom: clamp(2rem, 6vh, 4rem);""")

# 3b. 两栏 → 单列文字块；按钮独立
old_split = u[u.find("/* ---------------------------------------------------------------\n   首屏下部：左右两栏"):]
old_split = old_split[:old_split.find("/* 平板及以下")]
assert old_split, "找不到两栏样式"
new_split = """/* ---------------------------------------------------------------
   首屏内容（2026-09-29 定稿）
   · 文字内容块：眉标 / 站名 / 主标语 / 说明文案 / 信任胶囊，统一左对齐、整块居中
   · 「前往」按钮**独立**在文字块下方居中 —— 不再与文字并排成一体
   --------------------------------------------------------------- */
.home-main {
  width: 100%;
  max-width: 46rem;
  margin: 0 auto;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  min-width: 0;
}
/* 说明文字（用户要求：直接把文案放过来，不做成"介绍框" —— 无底、无边框） */
.home-intro {
  margin-top: 1.2rem;
  font-size: 1rem;                          /* 整体放大一档 */
  line-height: 2;
  color: var(--text-2);
  letter-spacing: 0.1px;
  animation: fadeUp var(--dur-slow) var(--ease-out) backwards;
}
.home-main .home-chips { margin-top: 1.6rem; justify-content: flex-start; }

/* 独立出来的主按钮：与文字块拉开距离、自己居中 */
.home-hero-cta {
  align-self: center;
  margin-top: 3.2rem;
  display: flex;
  flex-direction: column;
  align-items: center;
}

"""
u = u.replace(old_split, new_split + u[u.find("/* 平板及以下"):])
# 3c. 小屏：不再需要两栏相关的覆盖，改成只调文字块宽度
u = u.replace("""@media (max-width: 1024px) {
  .home-split { grid-template-columns: 1fr; gap: 2rem; max-width: 42rem; }
  .home-hero-cta { align-self: flex-start; margin-top: 0; }   /* 手机上按钮跟在文字之后 */
}""",
"""@media (max-width: 1024px) {
  .home-main { max-width: none; }
  .home-hero-cta { margin-top: 2.4rem; }     /* 手机上按钮同样独立跟在文字之后 */
}""")
# 3d. 文字整体放大一档
u = u.replace(".home-badge {\n  display: inline-block;\n  padding: 0.2rem 0.6667rem;\n  border-radius: 99px;\n  background: var(--primary-soft);\n  color: var(--primary);\n  font-size: 0.8rem;\n}",
              ".home-badge {\n  display: inline-block;\n  padding: 0.2667rem 0.8rem;\n  border-radius: 99px;\n  background: var(--primary-soft);\n  color: var(--primary);\n  font-size: 0.8667rem;\n}")
u = u.replace(".home-title { margin-top: 0.8rem; font-size: 2.5333rem;",
              ".home-title { margin-top: 0.9333rem; font-size: 2.9333rem;")
u = u.replace(".home-sub {\n  margin-top: 0.9333rem;\n  font-size: 1.2rem;",
              ".home-sub {\n  margin-top: 1rem;\n  font-size: 1.3333rem;")
u = u.replace(".home-chips li {\n  padding: 0.2667rem 0.8rem;", ".home-chips li {\n  padding: 0.3333rem 0.9333rem;")
u = u.replace("  color: var(--text-2);\n  font-size: 0.8rem;\n  letter-spacing: 0.2px;\n}", "  color: var(--text-2);\n  font-size: 0.8667rem;\n  letter-spacing: 0.2px;\n}")
c.write_text(u, encoding="utf-8")
print("✓ layout.css：单列文字块 + 上移 + 文字放大 + 按钮独立")
