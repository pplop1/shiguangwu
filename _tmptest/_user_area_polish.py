# -*- coding: utf-8 -*-
"""
右上角用户区优化：
1. 顶栏只显示头像，不再显示用户名 / 「登录 / 注册」文字
2. 未登录时点击 → 直接跳登录页 /login（不在右上角弹登录窗）
3. 「我的账号」面板：删掉「注册时间」「最近登录」，并优化版式
"""
import pathlib, re

# ---------- ① 顶栏：去掉用户名文字（layout.js 生成的那份） ----------
p = pathlib.Path("public/js/layout.js")
s = p.read_text(encoding="utf-8")
old_name = """            <span class="user-name" id="userName">登录 / 注册</span>
"""
assert old_name in s, "找不到 user-name"
s = s.replace(old_name, "")
# 按钮的 title / aria 同步（不再提"注册"，因为这里是登录入口）
s = s.replace('<button class="user-btn" id="userBtn" type="button" title="登录 / 注册"',
              '<button class="user-btn" id="userBtn" type="button" title="登录"')
p.write_text(s, encoding="utf-8")
print("✓ layout.js：顶栏用户按钮只保留头像")

# ---------- ② 面板：删掉「注册时间」「最近登录」（layout.js + login.html 两处） ----------
def drop_meta(src):
    # 带 account-uid 的那份（layout.js）
    a = """            <p class="account-uid">用户 ID：<b id="accountUid">—</b></p>

            <div class="account-meta">
              <span class="item"><span>注册时间</span><b id="accountCreated">—</b></span>
              <span class="item"><span>最近登录</span><b id="accountLogin">—</b></span>
            </div>
"""
    # 不带 account-uid 的那份（login.html）
    b = """            <div class="account-meta">
              <span class="item"><span>注册时间</span><b id="accountCreated">—</b></span>
              <span class="item"><span>最近登录</span><b id="accountLogin">—</b></span>
            </div>
"""
    for blk in (a, b):
        if blk in src:
            return src.replace(blk, ""), True
    return src, False

for f in ["public/js/layout.js", "public/login.html"]:
    fp = pathlib.Path(f)
    t = fp.read_text(encoding="utf-8")
    t2, done = drop_meta(t)
    if done:
        fp.write_text(t2, encoding="utf-8")
        print("✓ %s：已删掉「注册时间 / 最近登录」" % f)
    else:
        print("· %s：没找到账号信息块（可能已删）" % f)

# ---------- ③ user.js：未登录点击跳登录页；不再写用户名；不再填那两项 ----------
u = pathlib.Path("public/js/user.js")
t = u.read_text(encoding="utf-8")
done = []

# 3a. 点击用户按钮：未登录 → 跳登录页
m = re.search(r"\n(\s*)document\.getElementById\('userBtn'\)[\s\S]{0,400}?\n\1\}\);\n", t)
if m:
    old_block = m.group(0)
    arrow = m.group(1)
    new_block = """
%sdocument.getElementById('userBtn').addEventListener('click', () => {
%s  // 未登录：直接去登录页（不在右上角弹登录窗了）
%s  if (!this.me) { location.href = '/login'; return; }
%s  this.openAuth();
%s});
""" % (arrow, arrow, arrow, arrow, arrow)
    t = t.replace(old_block, new_block)
    done.append("未登录点击改为跳转 /login")

# 3b. 顶栏按钮更新：不再设置用户名文字
t = t.replace("""    if (this.me) {
      // 登录后：头像里显示用户名首字母，右边同时显示名字
      btn.classList.add('is-in');
      btn.title = this.me.username + '（点击查看账号）';
      if (nameEl) nameEl.textContent = this.me.username;
      if (av) av.textContent = (String(this.me.username || '?').trim().charAt(0) || '?').toUpperCase();
    } else {
      btn.classList.remove('is-in');
      btn.title = '登录 / 注册';
      if (nameEl) nameEl.textContent = '登录 / 注册';
      if (av) av.innerHTML = iconHtml;
    }""",
"""    if (this.me) {
      // 登录后：只显示头像（用户名首字母），不再显示名字文字
      btn.classList.add('is-in');
      btn.title = this.me.username + '（点击查看账号）';
      if (nameEl) nameEl.textContent = this.me.username;   // 元素已从顶栏移除，这里只是兜底
      if (av) av.textContent = (String(this.me.username || '?').trim().charAt(0) || '?').toUpperCase();
    } else {
      btn.classList.remove('is-in');
      btn.title = '登录';
      if (av) av.innerHTML = iconHtml;
    }""")
done.append("顶栏按钮不再显示用户名")

# 3c. 不再填「最近登录」
t = re.sub(r"\n\s*set\('accountLogin'[^\n]*\n", "\n", t)
done.append("不再填充「最近登录」")

u.write_text(t, encoding="utf-8")
print("已完成：")
for d in done: print("  ✓", d)
