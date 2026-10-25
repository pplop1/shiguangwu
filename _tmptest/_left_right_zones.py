# -*- coding: utf-8 -*-
"""
按设计图还原：左 = 文字内容块（红框），右 = 按钮区（蓝框），形成左右分区
· 按钮仍在文字块**之外**（保持上一轮"分离"的要求），但移到右侧
· 按钮纵向位置略低于文字块底部（对齐参考图里蓝框的位置）
"""
import pathlib

# ---------- ① HTML：用 .home-split 把文字块与按钮重新组成左右分区 ----------
p = pathlib.Path("public/index.html")
s = p.read_text(encoding="utf-8")
i = s.find('      <div class="home-main">')
j = s.find('    </section>', i)
assert i != -1 and j != -1, "定位内容块失败"
block = s[i:j].rstrip("\n")
inner = "\n".join("  " + ln if ln.strip() else ln for ln in block.split("\n"))   # 整体缩进一层
new = '''      <!-- 左右分区：左侧文字内容块（设计图红框）/ 右侧按钮区（设计图蓝框） -->
      <div class="home-split">
''' + inner + '''
      </div>

'''
s = s[:i] + new + s[j:]
p.write_text(s, encoding="utf-8")
print("✓ index.html：文字块与按钮已组成左右分区（.home-split）")

# ---------- ② CSS：左文右按钮的横向布局 ----------
c = pathlib.Path("public/css/layout.css")
t = c.read_text(encoding="utf-8")

# 2a. 新增 .home-split（横向 flex：左文右按钮）
anchor = """.home-main {
  width: 100%;
  max-width: 46rem;
  margin: 0 auto;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  min-width: 0;
}"""
new_main = """/* 左右分区：左 = 文字内容块，右 = 按钮区（对应设计图的红框 / 蓝框） */
.home-split {
  width: 100%;
  max-width: 56rem;
  margin: 0 auto;
  display: flex;
  align-items: flex-end;                    /* 按钮与文字块底部区域对齐 */
  gap: 3.2rem;
  text-align: left;
}
.home-main {
  flex: 1 1 auto;
  min-width: 0;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
}"""
assert anchor in t, "找不到 .home-main"
t = t.replace(anchor, new_main)

# 2b. 按钮：挪到右侧、略高于文字块底部
t = t.replace("""/* 独立出来的主按钮：与文字块拉开距离、自己居中 */
.home-hero-cta {
  align-self: center;
  margin-top: 3.2rem;
  display: flex;
  flex-direction: column;
  align-items: center;
}""",
"""/* 右侧的按钮区：独立于文字块，纵向落在文字块偏下的位置（对齐设计图蓝框） */
.home-hero-cta {
  flex: 0 0 auto;
  margin-bottom: 4rem;
  display: flex;
  flex-direction: column;
  align-items: center;
}""")

# 2c. 小屏：改回上下排列（按钮跟在文字之后）
t = t.replace("""@media (max-width: 1024px) {
  .home-main { max-width: none; }
  .home-hero-cta { margin-top: 2.4rem; }     /* 手机上按钮同样独立跟在文字之后 */
}""",
"""@media (max-width: 1024px) {
  /* 手机上左右分区叠成上下：文字在上、按钮跟在后面 */
  .home-split { flex-direction: column; align-items: stretch; gap: 2.4rem; max-width: 42rem; }
  .home-hero-cta { margin-bottom: 0; align-self: flex-start; }
}""")
c.write_text(t, encoding="utf-8")
print("✓ layout.css：左文右按钮的横向分区已就位")
