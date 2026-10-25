# -*- coding: utf-8 -*-
"""同步测试脚本：移除已删掉的「垂叶」相关断言，并补上「顶栏与内容区统一」的验证"""
import pathlib, re

# ---------- ① home_leaf_check.py：删掉顶部垂叶整段 ----------
p = pathlib.Path("_tmptest/home_leaf_check.py")
s = p.read_text(encoding="utf-8")
i = s.find("# ---------- 2. 顶部垂叶：仿写实 + 随机 ----------")
j = s.find("# ---------- 3. 蓝天背景（纯代码） ----------")
assert i != -1 and j != -1, "定位失败"
s = s[:i] + s[j:]
s = s.replace('check("⑨ ★ 蓝天背景', 'check("② ★ 蓝天背景')
s = s.replace('check("⑩ 天空色偏蓝', 'check("③ 天空色偏蓝')
s = s.replace('check("⑪ ★ 飘落叶子随机生成', 'check("④ ★ 飘落叶子随机生成')
s = s.replace('check("⑫ ★ 顶部垂叶每次加载都重新随机（两次参数不同）",',
              'check("⑤ ★ 叶子每次加载都重新随机（两次参数不同）",')
s = s.replace('''can2 = ev("""[...document.querySelectorAll('.cl')].map(l=>l.getAttribute('style')).join('|')""")
check("⑤ ★ 叶子每次加载都重新随机（两次参数不同）",
      canopy and isinstance(can2, str) and can2 != (canopy or {}).get("sig"),
      "第一次 %s 片 / 第二次 %s 片 · 参数%s" % ((canopy or {}).get("n"),
        len(can2.split("|")) if isinstance(can2, str) else 0,
        "不同" if can2 != (canopy or {}).get("sig") else "相同（异常）"))''',
'''l2b = ev("""[...document.querySelectorAll('.leaf')].map(l=>l.getAttribute('style')).join('|')""")
check("⑤ ★ 叶子每次加载都重新随机（两次参数不同）",
      isinstance(l2b, str) and l2b != (l2 or {}).get("sig"),
      "参数%s" % ("不同" if l2b != (l2 or {}).get("sig") else "相同（异常）"))''')
s = s.replace('check("⑬ ★ 标题每个字的渐变互不相同', 'check("⑥ ★ 标题每个字的渐变互不相同')
s = s.replace('check("⑭ ★ 标题渐变是「流动」的', 'check("⑦ ★ 标题渐变是「流动」的')
s = s.replace('check("⑮ 渐变通过 background-clip', 'check("⑧ 渐变通过 background-clip')
s = s.replace('check("⑯ ★ 层级正确', 'check("⑨ ★ 层级正确')
s = s.replace('check("⑰ 按钮仍是白底长方形', 'check("⑩ 按钮仍是白底长方形')
s = s.replace('check("⑱ ★ 悬停时按钮本体完全不动', 'check("⑪ ★ 悬停时按钮本体完全不动')
s = s.replace('check("⑲ ★ 内容整体上移', 'check("⑫ ★ 内容整体上移')
s = s.replace('check("⑳ ★ 垂叶摆动 + 落叶 + 文字流动渐变全开时帧率达标（无长帧）",',
              'check("⑬ ★ 落叶 + 文字流动渐变全开时帧率达标（无长帧）",')
s = s.replace('check("㉑ 滚动时帧率达标', 'check("⑭ 滚动时帧率达标')
# 层级断言里去掉 canopy 的引用
s = s.replace('''  const leaves = document.getElementById('leaves'), canopy = document.getElementById('canopy');''',
              '''  const leaves = document.getElementById('leaves');''')
s = s.replace('''  const cr = canopy.getBoundingClientRect();
  const cmid = document.elementFromPoint(Math.round(cr.left + cr.width/2), Math.round(cr.top + 40));
  return { leavesZ: zi(leaves), canopyZ: zi(canopy), textZ: zi(text),
           hitText: !!(mid && mid.closest('.home-hero-text')),
           hitCanopyArea: cmid ? (cmid.tagName + '.' + (cmid.className || '')) : '' };''',
'''  return { leavesZ: zi(leaves), textZ: zi(text),
           hitText: !!(mid && mid.closest('.home-hero-text')) };''')
s = s.replace('''check("⑨ ★ 层级正确：文字(2) > 树叶(1)，且文字区域不会被叶子挡住",
      lay and lay["leavesZ"] == "1" and lay["canopyZ"] == "1" and lay["textZ"] == "2" and lay["hitText"] is True,
      "叶子 z=%s · 垂叶 z=%s · 文字 z=%s · 文字处命中=%s" % ((lay or {}).get("leavesZ"), (lay or {}).get("canopyZ"),
        (lay or {}).get("textZ"), (lay or {}).get("hitText")))''',
'''check("⑨ ★ 层级正确：文字(2) > 飘落的叶子(1)，文字区域不会被叶子挡住",
      lay and lay["leavesZ"] == "1" and lay["textZ"] == "2" and lay["hitText"] is True,
      "叶子 z=%s · 文字 z=%s · 文字处命中=%s" % ((lay or {}).get("leavesZ"),
        (lay or {}).get("textZ"), (lay or {}).get("hitText")))''')
# 「顶部垂叶已彻底移除」作为新断言补进第一段
s = s.replace('''check("① ★ 旧的自然风景插画已彻底移除（山 / 树 / 人物 / 草 / 云 / 图片元素）",''',
'''gone2 = ev("""(() => ({ canopy: !!document.getElementById('canopy'),
  cl: document.querySelectorAll('.cl').length }))()""")
check("① ★ 顶部「下垂的垂叶」装饰已按要求移除（容器与叶片都不复存在）",
      gone2 and gone2["canopy"] is False and gone2["cl"] == 0,
      "canopy 容器=%s · 垂叶元素=%s" % ((gone2 or {}).get("canopy"), (gone2 or {}).get("cl")))
check("①b ★ 旧的自然风景插画已彻底移除（山 / 树 / 人物 / 草 / 云 / 图片元素）",''')
p.write_text(s, encoding="utf-8")
print("✓ home_leaf_check.py 已同步")
