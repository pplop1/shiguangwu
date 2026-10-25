# -*- coding: utf-8 -*-
"""server.js：接入网盘数据层 —— 加 require、/_api/site 改读文件、加 CRUD 路由与文档注释"""
import pathlib

p = pathlib.Path("server/server.js")
s = p.read_text(encoding="utf-8")
done = []

# ① require
if "require('./netdisks')" not in s:
    s = s.replace("const categories = require('./categories');",
                  "const categories = require('./categories');\nconst netdisks = require('./netdisks');")
    done.append("接入 netdisks 数据层")

# ② /api/site 改为从文件读（这样后台改完立刻生效）
if "        netdisks: config.netdisks," in s:
    s = s.replace("        netdisks: config.netdisks,",
                  "        netdisks: netdisks.readAll(),   // 来自 data/netdisks.json（后台可改）")
    done.append("/api/site 改读网盘文件")

# ③ 文档注释
anchor_doc = " *   GET    /api/categories                分类列表（带每个分类下的资源数）"
if anchor_doc in s:
    s = s.replace(anchor_doc, """ *   GET    /api/netdisks                 网盘类型列表（带每个网盘的资源数）
 *   POST   /api/netdisks                 新增网盘类型 🔒
 *   PUT    /api/netdisks/:name           修改网盘（改名会级联更新资源）🔒
 *   DELETE /api/netdisks/:name           删除网盘（有资源在用则拒绝）🔒
 *
""" + anchor_doc)
    done.append("接口文档注释已补")

# ④ CRUD 路由：插在分类路由之后（读到"封面图"那段之前）
anchor = "  /* ---------- 封面图：内置图库 / 已上传列表 / 上传 ---------- */"
assert anchor in s, "找不到插入锚点"
routes = '''  /* ---------- 网盘类型：后台可增删改（改名会级联更新资源里的引用） ---------- */
  if (pathname === '/api/netdisks' && method === 'GET') {
    return sendJson(res, 200, { ok: true, data: netdisks.withCounts() });
  }

  if (pathname === '/api/netdisks' && method === 'POST') {
    if (!can(req, 'resource')) return sendJson(res, 401, { ok: false, message: denied(req) });
    const body = await readBody(req);
    const item = netdisks.create(body);
    logAction(req, '添加网盘类型', { type: '网盘', id: item.name, name: item.name },
      null, { name: item.name, color: item.color });
    return sendJson(res, 200, { ok: true, data: item, message: '网盘类型已添加' });
  }

  const netdiskMatch = pathname.match(/^\\/api\\/netdisks\\/([^/]+)$/);
  if (netdiskMatch) {
    const name = netdiskMatch[1];
    if (method === 'PUT') {
      if (!can(req, 'resource')) return sendJson(res, 401, { ok: false, message: denied(req) });
      const body = await readBody(req);
      const before = netdisks.get(name);
      const result = netdisks.update(name, body);
      if (!result) return sendJson(res, 404, { ok: false, message: '网盘类型不存在' });
      logAction(req, '修改网盘类型', { type: '网盘', id: name, name: result.item.name },
        before ? { name: before.name, color: before.color } : null,
        { name: result.item.name, color: result.item.color,
          ...(result.renamed ? { 级联更新资源: result.renamed + ' 个' } : {}) });
      return sendJson(res, 200, {
        ok: true, data: result.item,
        message: result.renamed ? '已保存，并同步更新了 ' + result.renamed + ' 个资源' : '已保存'
      });
    }
    if (method === 'DELETE') {
      if (!can(req, 'resource')) return sendJson(res, 401, { ok: false, message: denied(req) });
      const target = netdisks.get(name);
      const okDel = netdisks.remove(name, query.rev);
      if (!okDel) return sendJson(res, 404, { ok: false, message: '网盘类型不存在' });
      logAction(req, '删除网盘类型', { type: '网盘', id: name, name: (target || {}).name },
        target ? { name: target.name } : null, null);
      console.log('🗑️  删除网盘类型：' + name);
      return sendJson(res, 200, { ok: true, message: '网盘类型已删除' });
    }
  }

'''
s = s.replace(anchor, routes + anchor, 1)
done.append("已加 4 条网盘路由（GET 公开 / POST·PUT·DELETE 需权限 + 审计）")

p.write_text(s, encoding="utf-8")
print("已完成：")
for d in done: print("  ✓", d)
