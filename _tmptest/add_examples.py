# -*- coding: utf-8 -*-
"""给资源库补 30 条完整案例（分类/来源/封面/标签/简介/版本/链接）"""
import json
import re
import time

import requests

BASE = 'http://127.0.0.1:3000'
cfg = open('server/config.js', encoding='utf-8').read()
PWD = cfg.split("adminPassword: '")[1].split("'")[0]
H = {'X-Admin-Token': PWD}


def get(p):
    return requests.get(BASE + p, headers=H, timeout=10).json()


def post(p, payload):
    r = requests.post(BASE + p, json=payload, headers=H, timeout=10)
    j = r.json()
    if r.status_code >= 300:
        raise RuntimeError('%s %s %s' % (p, r.status_code, j))
    return j.get('data', j)


cats = {c['name']: c for c in get('/api/categories')['data']}
for name, color in [('设计素材', '#8b5cf6'), ('学习教程', '#0ea5e9'), ('影音娱乐', '#f97316')]:
    if name not in cats:
        cats[name] = post('/api/categories', {'name': name, 'color': color})
        print('category +', name, cats[name].get('id'))
cat_id = {'software': cats['软件工具']['id'], 'design': cats['设计素材']['id'],
          'study': cats['学习教程']['id'], 'media': cats['影音娱乐']['id']}

nds = {n['name']: n for n in get('/api/netdisks')['data']}
for name, color in [('官方下载', '#10b981'), ('在线资源', '#0ea5e9'), ('GitHub', '#24292f')]:
    if name not in nds:
        nds[name] = post('/api/netdisks', {'name': name, 'color': color})
        print('netdisk +', name)

existing = {r['title'] for r in get('/api/resources?page=1&pageSize=100')['data']['list']}
rows = [
    ('Visual Studio Code 1.95 中文版', 'software', 'ex-01.svg', ['代码编辑器', '免费', '跨平台'],
     '微软官方出品的轻量代码编辑器，内置 Git、终端与智能补全，装好插件就能覆盖前端、Python、Go 等日常开发。',
     'v1.95', '120 MB', 'https://code.visualstudio.com/', True, [('GitHub', 'https://github.com/microsoft/vscode', '85 MB')]),
    ('7-Zip 24.08 压缩工具', 'software', 'ex-02.svg', ['压缩', '轻量', '开源'],
     '老牌开源压缩工具，体积小、速度快，支持 7z / ZIP / RAR 等常见格式，解压大文件也稳定。',
     'v24.08', '1.6 MB', 'https://www.7-zip.org/', False, []),
    ('Blender 4.2 LTS 三维创作', 'software', 'ex-03.svg', ['3D', '建模', '开源'],
     '开源三维创作套件，建模、绑定、动画、渲染一套打通，4.2 LTS 适合长期项目使用。',
     'v4.2 LTS', '320 MB', 'https://www.blender.org/download/', True, [('GitHub', 'https://github.com/', '源码')]),
    ('GIMP 2.10 图像处理', 'software', 'ex-04.svg', ['修图', '开源', '替代 PS'],
     '免费开源的图像处理软件，图层、蒙版、滤镜齐全，适合修图、合成与日常设计。',
     'v2.10.38', '260 MB', 'https://www.gimp.org/downloads/', False, [('GitHub', 'https://github.com/', '源码')]),
    ('OBS Studio 31 直播录制', 'software', 'ex-05.svg', ['录屏', '直播', '推流'],
     '开源直播与录屏工具，支持多场景切换、窗口采集和推流，做教程录制很方便。',
     'v31.0', '130 MB', 'https://obsproject.com/', False, []),
    ('VLC 3.0 万能播放器', 'software', 'ex-06.svg', ['播放器', '全格式', '开源'],
     '跨平台万能播放器，几乎通吃所有音视频格式，字幕、倍速、画中画都支持。',
     'v3.0.21', '42 MB', 'https://www.videolan.org/vlc/', False, []),
    ('Krita 5.2 数字绘画', 'software', 'ex-07.svg', ['绘画', '数位板', '免费'],
     '专为数字绘画打造的开源软件，笔刷引擎细腻，支持数位板压感和动画帧。',
     'v5.2.6', '180 MB', 'https://krita.org/', False, [('GitHub', 'https://github.com/', '源码')]),
    ('Inkscape 1.3 矢量绘图', 'software', 'ex-08.svg', ['矢量', 'SVG', '开源'],
     '开源矢量绘图工具，完整支持 SVG，做图标、插画和印刷物料都合适。',
     'v1.3.2', '120 MB', 'https://inkscape.org/release/', False, [('GitHub', 'https://github.com/', '源码')]),
    ('DaVinci Resolve 19 视频剪辑', 'software', 'ex-09.svg', ['剪辑', '调色', '免费版'],
     '专业级剪辑与调色软件，免费版功能已经很完整，适合短片、Vlog 和商业项目。',
     'v19', '3.2 GB', 'https://www.blackmagicdesign.com/products/davinciresolve', True, []),
    ('Everything 1.4 文件搜索', 'software', 'ex-10.svg', ['搜索', '效率', 'Windows'],
     'Windows 上极快的文件名搜索工具，建立索引后几乎秒出结果，支持正则和筛选。',
     'v1.4.1', '1.8 MB', 'https://www.voidtools.com/', False, []),
    ('2024 品牌设计素材合集', 'design', 'ex-11.svg', ['品牌', 'VI', '模板'],
     '整理品牌提案常用的版式、色卡与样机框架，适合快速搭 VI 手册和作品集。',
     '2024', '在线', 'https://www.figma.com/community', True, []),
    ('中文字体合集 1000 款', 'design', 'ex-12.svg', ['字体', '中文', '商用'],
     '收录常用中英文字体与搭配示例，附商用授权说明，做海报和品牌页时省去找字时间。',
     '2024', '680 MB', 'https://fonts.google.com/', False, []),
    ('4K 极简壁纸 200 张', 'design', 'ex-13.svg', ['壁纸', '4K', '极简'],
     '精选极简、自然、建筑三类 4K 壁纸，适配桌面与手机，构图干净不抢图标。',
     '2024', '1.2 GB', 'https://unsplash.com/', False, []),
    ('复古海报版式素材', 'design', 'ex-14.svg', ['海报', '复古', '版式'],
     '复古海报常用的网格、票根、印章和纸张纹理，适合做活动视觉和怀旧主题。',
     '2024', '320 MB', 'https://www.figma.com/community', False, []),
    ('扁平图标库 Lucide', 'design', 'ex-15.svg', ['图标', 'SVG', '开源'],
     '开源线性图标库，风格统一、可调线宽，提供 SVG 与多框架组件，适合后台和产品界面。',
     'v0.4', '18 MB', 'https://lucide.dev/', False, []),
    ('免费商用插画 500 张', 'design', 'ex-16.svg', ['插画', '商用', 'SVG'],
     '可商用扁平插画合集，覆盖办公、教育、科技场景，配色柔和，适合落地页和 PPT。',
     '2024', '260 MB', 'https://undraw.co/illustrations', False, []),
    ('设计灵感图库 3000 张', 'design', 'ex-17.svg', ['灵感', '作品集', '参考'],
     '按行业与风格整理的设计灵感索引，附配色和版式拆解，适合找方向而不是盲目刷图。',
     '2024', '在线', 'https://www.behance.net/', False, []),
    ('动态渐变背景素材', 'design', 'ex-18.svg', ['渐变', '背景', '动态'],
     '适合做封面与首屏的动态渐变背景，含多种角度和噪点质感，可直接导出图片或代码。',
     '2024', '120 MB', 'https://www.figma.com/community', False, []),
    ('考研英语真题 2010-2024', 'study', 'ex-19.svg', ['考研', '英语', '真题'],
     '按年份整理的考研英语一/二真题与答案解析，附高频词汇和长难句拆解。',
     '2024', '86 MB', 'https://www.neea.edu.cn/', False, []),
    ('计算机科学电子书 300 本', 'study', 'ex-20.svg', ['电子书', 'CS', '经典'],
     '计算机科学经典教材与公开课讲义索引，按算法、系统、网络、AI 分类，方便系统补基础。',
     '2024', '1.4 GB', 'https://www.gutenberg.org/', False, []),
    ('Python 从入门到实战', 'study', 'ex-21.svg', ['Python', '入门', '实战'],
     '从语法、数据结构到小项目实战的 Python 学习路线，配套练习和参考答案。',
     '2024', '在线', 'https://www.freecodecamp.org/', True, []),
    ('Excel 函数与数据透视', 'study', 'ex-22.svg', ['Excel', '函数', '报表'],
     '覆盖常用函数、透视表、图表与 Power Query 的实战案例，适合做报表和数据分析。',
     '2024', '420 MB', 'https://support.microsoft.com/excel', False, []),
    ('前端面试题库 2024', 'study', 'ex-23.svg', ['前端', '面试', 'JavaScript'],
     '整理前端高频面试题与手写代码题，按 JavaScript、浏览器、框架和工程化分类。',
     '2024', '在线', 'https://github.com/', False, []),
    ('产品经理原型模板', 'study', 'ex-24.svg', ['原型', '产品', '模板'],
     '产品需求、用户旅程、信息架构等常用 Figma 原型模板，改一改就能用于评审。',
     '2024', '160 MB', 'https://www.figma.com/community', False, []),
    ('简历模板 200 套', 'study', 'ex-25.svg', ['简历', '求职', 'Word'],
     '按行业和岗位分类的简历版式，含中英文对照与投递建议，Word/PDF 均可编辑。',
     '2024', '320 MB', 'https://www.canva.com/resumes/templates/', False, []),
    ('4K 经典电影合集', 'media', 'ex-26.svg', ['电影', '4K', '经典'],
     '公共版权与经典电影片单索引，附画质、字幕和观看来源说明，适合做片单收藏。',
     '2024', '在线', 'https://archive.org/details/movies', True, []),
    ('国漫高分作品合集', 'media', 'ex-27.svg', ['国漫', '动画', '高分'],
     '按口碑与年代整理的国漫作品索引，附观看顺序和制作公司，方便补番。',
     '2024', '在线', 'https://www.bilibili.com/', False, []),
    ('动漫原声 BGM 合集', 'media', 'ex-28.svg', ['BGM', '动漫', '配乐'],
     '动漫配乐与场景 BGM 合集，按情绪和用途分类，适合剪辑、直播和自习背景音。',
     '2024', '2.1 GB', 'https://www.youtube.com/', False, []),
    ('周杰伦无损音乐合集', 'media', 'ex-29.svg', ['音乐', '无损', '华语'],
     '华语流行无损音乐专题索引，附专辑年份与曲目信息，支持正版平台在线试听。',
     '2024', '3.8 GB', 'https://music.163.com/', False, []),
    ('3A 游戏原声精选', 'media', 'ex-30.svg', ['游戏', '原声', '纯音乐'],
     '精选 3A 游戏原声与战斗配乐，按史诗、悬疑、舒缓分类，适合视频配乐参考。',
     '2024', '1.6 GB', 'https://open.spotify.com/', False, []),
]

created = 0
for i, (title, kind, cover, tags, desc, version, size, url, featured, extra) in enumerate(rows, 1):
    if title in existing:
        print('skip existing', title)
        continue
    if kind == 'software':
        source = '官方下载'
    elif 'github' in url or 'lucide' in url:
        source = 'GitHub'
    else:
        source = '在线资源'
    links = [{'netdisk': source, 'link': url, 'code': '', 'size': size}]
    for nd, link, sz in extra:
        links.append({'netdisk': nd, 'link': link, 'code': '', 'size': sz})
    payload = {
        'title': title, 'category': cat_id[kind], 'tags': tags, 'description': desc,
        'cover': '/assets/covers/examples/' + cover, 'version': version,
        'featured': featured, 'links': links
    }
    try:
        r = post('/api/resources', payload)
        created += 1
        print('+', i, title, r.get('id'))
    except Exception as e:
        print('FAIL', i, title, e)

print('created', created)
print('total', len(get('/api/resources?page=1&pageSize=100')['data']['list']))
