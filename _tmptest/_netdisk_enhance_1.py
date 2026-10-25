# -*- coding: utf-8 -*-
"""
网盘管理功能增强（第一波：后端）
1. 修统计：资源没有顶层 netdisk 字段，网盘在 links[].netdisk 里 → 统计口径改成「链接条数」，
   与看板 stats() 的 byNetdisk 完全一致
2. 加排序：move(name, direction) 交换相邻两项的 order（照 categories.move 的思路）
"""
import pathlib, re

p = pathlib.Path("server/netdisks.js")
s = p.read_text(encoding="utf-8")
done = []

# ① 修统计口径
old_count = """/** 带资源数量的网盘列表（后台用） */
function withCounts() {
  const counts = {};
  db.readAll().forEach(r => {
    if (r.netdisk) counts[r.netdisk] = (counts[r.netdisk] || 0) + 1;
  });
  return readAll().map(n => ({ ...n, count: counts[n.name] || 0 }));
}"""
new_count = """/**
 * 带数量的网盘列表（后台用）
 * ⚠️ 口径：统计的是**链接条数**，不是资源条数 ——
 *    资源身上没有 netdisk 字段，网盘信息在 links[].netdisk 里，
 *    而且一个资源可以同时挂多个网盘。（与看板 stats() 的 byNetdisk 口径保持一致）
 */
function withCounts() {
  const counts = {};
  db.readAll().forEach(r => {
    (r.links || []).forEach(link => {
      if (link && link.netdisk) counts[link.netdisk] = (counts[link.netdisk] || 0) + 1;
    });
  });
  return readAll().map(n => ({ ...n, count: counts[n.name] || 0 }));
}"""
assert old_count in s, "找不到 withCounts"
s = s.replace(old_count, new_count); done.append("统计口径改为 links[].netdisk（链接条数）")

# ② 加 move（上移 / 下移）
anchor = "function withCounts() {"
assert anchor in s
move_fn = """/**
 * 上移 / 下移：把相邻两项的 order 对调
 * （和「管理分类」同一套做法：order 数字越小越靠前）
 */
function move(name, direction) {
  const list = readAll();                        // 已按 order 排好
  const index = list.findIndex(n => n.name === name);
  if (index === -1) return null;

  const target = direction === 'up' ? index - 1 : index + 1;
  if (target < 0 || target >= list.length) return list;   // 已经在最前 / 最后，不动

  // 万一两个 order 填成一样，先拉开，保证对调一定有效
  if (list[index].order === list[target].order) {
    list[target].order = list[index].order + (direction === 'up' ? -1 : 1);
  }
  const tmp = list[index].order;
  list[index].order = list[target].order;
  list[target].order = tmp;
  sync.bump(list[index]); sync.bump(list[target]);
  writeAll(list);
  return readAll();
}

"""
s = s.replace(anchor, move_fn + "/** 带数量的网盘列表（后台用） */\n" + anchor, 1)
done.append("新增 move()（上移/下移，交换 order）")

# ③ 导出 move
s = s.replace("module.exports = { readAll, withCounts, get, create, update, remove, COLORS, FILE };",
              "module.exports = { readAll, withCounts, get, create, update, remove, move, COLORS, FILE };")
done.append("导出 move")

p.write_text(s, encoding="utf-8")
print("已完成：")
for d in done: print("  ✓", d)
