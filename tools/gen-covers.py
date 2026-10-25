# -*- coding: utf-8 -*-
"""批量生成资源封面图 SVG 到 public/assets/covers/

什么时候用：想批量换一批封面图时执行
    python tools/gen-covers.py
然后改下面 ITEMS 里的文件名 / 文字 / 图形 / 配色即可。
"""
import os

OUT = r"D:\项目\share\public\assets\covers"
os.makedirs(OUT, exist_ok=True)


def ic(name, c="#ffffff", w=1.9):
    """返回一个 24x24 坐标系的小图标（用基础图形拼的，不依赖任何图标库）"""
    s = ('fill="none" stroke="%s" stroke-width="%s" stroke-linecap="round" '
         'stroke-linejoin="round"' % (c, w))
    paths = {
        "window": '<g %s><rect x="3" y="4" width="18" height="16" rx="2.6"/><path d="M3 9.2h18"/>'
                  '<path d="M6.6 6.7h.01M9.4 6.7h.01M12.2 6.7h.01"/></g>' % s,
        "play": '<g %s><rect x="3" y="4" width="18" height="16" rx="3"/><path d="M10.2 9.2v5.6l4.8-2.8z" '
                'fill="%s" stroke="none"/></g>' % (s, c),
        "music": '<g %s><circle cx="7" cy="17.4" r="2.7"/><circle cx="17.2" cy="15.6" r="2.7"/>'
                 '<path d="M9.7 17.4V6.6l10.2-2.2v11.2"/></g>' % s,
        "book": '<g %s><path d="M12 6.6C10.4 5.1 7.8 4.5 4.8 4.5v12.9c3 0 5.6.6 7.2 2.1 1.6-1.5 4.2-2.1 7.2-2.1V4.5'
                'c-3 0-5.6.6-7.2 2.1z"/><path d="M12 6.6v12.9"/></g>' % s,
        "palette": '<g %s><circle cx="12" cy="12" r="8.8"/><circle cx="9" cy="9.6" r="1.15" fill="%s" stroke="none"/>'
                   '<circle cx="15" cy="9.6" r="1.15" fill="%s" stroke="none"/>'
                   '<circle cx="12" cy="15.6" r="1.15" fill="%s" stroke="none"/></g>' % (s, c, c, c),
        "cap": '<g %s><path d="M3 9.1l9-4.2 9 4.2-9 4.2z"/><path d="M7 11.4v4.4c0 1.5 2.2 2.6 5 2.6s5-1.1 5-2.6v-4.4"/></g>' % s,
        "game": '<g %s><rect x="2.6" y="7" width="18.8" height="10" rx="4.2"/><path d="M7.6 10v3.4M5.9 11.7h3.4"/>'
                '<circle cx="16" cy="11" r="1.05" fill="%s" stroke="none"/>'
                '<circle cx="18" cy="13.6" r="1.05" fill="%s" stroke="none"/></g>' % (s, c, c),
        "image": '<g %s><rect x="3" y="5" width="18" height="14" rx="2.6"/><circle cx="8.4" cy="10" r="1.6"/>'
                 '<path d="M4 17.4l5-5 3.8 3.8 2.9-2.6 4.3 3.8"/></g>' % s,
        "chart": '<g %s><path d="M4.2 19.6V10M11 19.6V4.8M17.8 19.6v-6.6"/><path d="M3 20.4h18.4"/></g>' % s,
        "disc": '<g %s><circle cx="12" cy="12" r="8.6"/><circle cx="12" cy="12" r="2.5"/>'
                '<path d="M12 3.4v3M12 17.6v3"/></g>' % s,
        "brush": '<g %s><path d="M14.6 3.6l5.8 5.8-8.2 8.2-5.8-5.8z"/><path d="M6.4 11.8L3.6 20.4l8.6-2.8"/></g>' % s,
        "font": '<g %s><path d="M5.4 19.4L12 4.6l6.6 14.8"/><path d="M8 14.6h8"/></g>' % s,
        "doc": '<g %s><path d="M6 3.4h7.6L19 8.8v11.8H6z"/><path d="M13.4 3.4v5.6H19"/><path d="M9 13h6M9 16.6h4"/></g>' % s,
        "beaker": '<g %s><path d="M9 3.6v5.8L4.6 18a2 2 0 001.7 3h11.4a2 2 0 001.7-3L15 9.4V3.6"/>'
                  '<path d="M8.4 3.6h7.2M7.4 14.4h9.2"/></g>' % s,
        "cpu": '<g %s><rect x="7" y="7" width="10" height="10" rx="2"/>'
               '<path d="M10.4 3.4v3.2M13.6 3.4v3.2M10.4 17.4v3.2M13.6 17.4v3.2M3.4 10.4h3.2M3.4 13.6h3.2'
               'M17.4 10.4h3.2M17.4 13.6h3.2"/></g>' % s,
    }
    return paths.get(name, paths["window"])


def make(filename, label, icon, c1, c2, sub="网盘资源分享"):
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 400" width="640" height="400">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="{c1}"/>
      <stop offset="1" stop-color="{c2}"/>
    </linearGradient>
  </defs>
  <rect width="640" height="400" fill="url(#bg)"/>
  <g fill="#ffffff" opacity="0.10">
    <circle cx="556" cy="52" r="168"/>
    <circle cx="76" cy="392" r="128"/>
  </g>
  <g transform="translate(392,96) scale(9.6)" opacity="0.14">{ic(icon)}</g>
  <g transform="translate(48,44)">
    <rect width="80" height="80" rx="22" fill="#ffffff" opacity="0.18"/>
    <rect width="80" height="80" rx="22" fill="none" stroke="#ffffff" stroke-opacity="0.35" stroke-width="1.5"/>
    <g transform="translate(11,11) scale(2.42)">{ic(icon)}</g>
  </g>
  <rect x="48" y="252" width="56" height="5" rx="2.5" fill="#ffffff" opacity="0.9"/>
  <text x="48" y="308" font-family="'Microsoft YaHei','PingFang SC','Hiragino Sans GB',sans-serif"
        font-size="37" font-weight="700" fill="#ffffff" letter-spacing="1">{label}</text>
  <text x="49" y="344" font-family="'Microsoft YaHei','PingFang SC',sans-serif"
        font-size="15" fill="#ffffff" opacity="0.75" letter-spacing="4">{sub}</text>
</svg>
'''
    with open(os.path.join(OUT, filename), "w", encoding="utf-8") as f:
        f.write(svg)


# 文件名, 封面上的大字, 图标, 起始色, 结束色
ITEMS = [
    ("ps2024.svg",     "Photoshop 2024", "palette", "#1d4ed8", "#7c3aed"),
    ("office2021.svg", "Office 2021",    "window",  "#0f766e", "#22c55e"),
    ("idm.svg",        "IDM 满速下载",    "disc",    "#c2410c", "#f59e0b"),
    ("bcompare.svg",   "Beyond Compare", "chart",   "#0e7490", "#38bdf8"),
    ("movie4k.svg",    "4K 电影精选",     "play",    "#7f1d1d", "#ef4444"),
    ("guoman.svg",     "经典国漫合集",    "play",    "#4c1d95", "#a855f7"),
    ("planet.svg",     "地球脉动 4K",     "image",   "#065f46", "#14b8a6"),
    ("jayflac.svg",    "周杰伦 无损",     "music",   "#831843", "#ec4899"),
    ("bgm1000.svg",    "热门 BGM",        "music",   "#581c87", "#8b5cf6"),
    ("ebook3000.svg",  "豆瓣高分书单",    "book",    "#075985", "#0ea5e9"),
    ("csbook.svg",     "计算机经典书",    "book",    "#1e3a8a", "#3b82f6"),
    ("ppt20000.svg",   "2 万套 PPT",      "chart",   "#be123c", "#fb7185"),
    ("designpack.svg", "设计素材包",      "brush",   "#9d174d", "#f472b6"),
    ("fonts1000.svg",  "可商用字体",      "font",    "#155e75", "#06b6d4"),
    ("python.svg",     "Python 全栈",     "beaker",  "#1e40af", "#0ea5e9"),
    ("kaoyan.svg",     "考研英语",        "cap",     "#065f46", "#10b981"),
    ("game3a.svg",     "3A 游戏合集",     "game",    "#7c2d12", "#f97316"),
    ("retro.svg",      "怀旧模拟器",      "game",    "#312e81", "#6366f1"),
    ("wall4k.svg",     "4K 高清壁纸",     "image",   "#166534", "#4ade80"),
    ("anime.svg",      "动态壁纸",        "image",   "#5b21b6", "#c084fc"),
    ("excel1000.svg",  "Excel 模板",      "chart",   "#166534", "#22c55e"),
    ("resume.svg",     "简历模板",        "doc",     "#1e40af", "#60a5fa"),
    ("win11.svg",      "Win11 镜像",      "window",  "#334155", "#0ea5e9"),
    ("pe.svg",         "装机工具",        "cpu",     "#3730a3", "#818cf8"),
]

for args in ITEMS:
    make(*args)

# 默认封面（资源没填封面图时使用）
make("default.svg", "资源分享", "window", "#4f46e5", "#8b5cf6")

print("已生成 %d 张封面图到 %s" % (len(ITEMS) + 1, OUT))
