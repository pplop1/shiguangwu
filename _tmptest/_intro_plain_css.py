# -*- coding: utf-8 -*-
"""
CSS 配合：
· .home-intro 从"白卡片"改成**纯文字排版**（用户要求不做成介绍框）
· 两栏比例调成"左文略宽 / 右按钮略窄"，与参考图接近
· 删掉不再使用的 .home-intro-title（介绍框标题）与 .home-lead（已搬去左栏）
"""
import pathlib

c = pathlib.Path("public/css/layout.css")
s = c.read_text(encoding="utf-8")

# ① 两栏比例 + 左栏改为纯文字
old = """.home-split {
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
.home-intro p:last-child { margin-bottom: 0; }"""
new = """.home-split {
  width: 100%;
  max-width: 56rem;                         /* 参考图里内容区不铺满，两侧留白 */
  display: grid;
  grid-template-columns: minmax(0, 1.08fr) minmax(0, 0.92fr);   /* 左文略宽、右按钮区略窄 */
  gap: 3.2rem;
  margin-top: 2.6667rem;
  align-items: start;
  text-align: left;
}
/* 左栏：一段排布舒服的说明文字
   ⚠️ 按要求**不做成"介绍框"** —— 没有白底、没有边框、没有标题，就是一段文字。 */
.home-intro {
  font-size: 0.9333rem;
  line-height: 2.05;
  color: var(--text-2);
  letter-spacing: 0.1px;
  animation: fadeUp var(--dur-slow) var(--ease-out) backwards;
}"""
assert old in s, "找不到两栏/左栏样式段"
s = s.replace(old, new)

# ② 删掉已无人使用的 .home-lead（那段文案已搬进左栏）
i = s.find("/* 支撑文案：比主标语再轻一档")
if i != -1:
    j = s.find("}", s.find(".home-lead {", i)) + 1
    s = s[:i] + s[j:].lstrip("\n")
    print("✓ 已删除不再使用的 .home-lead 样式")
c.write_text(s, encoding="utf-8")
print("✓ layout.css：左栏改为纯文字；两栏比例已调")
