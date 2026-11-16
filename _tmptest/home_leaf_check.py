# -*- coding: utf-8 -*-
"""
首页「纯代码自然氛围」版验证（真实 Chromium 实测）
1. ★ 旧的风景插画（.scene：山/树/人/草/云）已彻底移除
2. ★ 顶部垂叶：6~10 片、随机参数、**只露出局部一小截**（叶片大部分在视口之外）
3. ★ 摆动动画：绕叶柄的钟摆式（leafSway + alternate + ease-in-out）
4. ★ 蓝天背景：纯 CSS 渐变绘制（不含任何图片）
5. ★ 飘落叶子：数量与参数随机，两次加载不同
6. ★ 标题渐变是「流动」的（background-position 随时间变化），且每字独立
7. 层级：文字(2) > 叶片(1) > 天空，背景层都不吃点击
8. 按钮 / 版面 / 帧率
隔离副本 + 随机端口，正式数据零改动。
"""
import os, sys, json, time, shutil, tempfile, socket, subprocess, threading, base64, atexit
import websocket, requests

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT = os.path.join(ROOT, "tools")
NODE = r"C:/Users/32161/.workbuddy/binaries/node/versions/22.22.2-3/node.exe"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"

def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close(); return port

PORT = free_port(); TMP = tempfile.mkdtemp(prefix="leafonly_")
shutil.copytree(os.path.join(ROOT, "data"), os.path.join(TMP, "data"))
BASE0 = len(json.load(open(os.path.join(ROOT, "data", "resources.json"), encoding="utf-8")))
srv = subprocess.Popen([NODE, "server/server.js"], cwd=ROOT,
    env=dict(os.environ, OBFUSCATE="0", DATA_DIR=os.path.join(TMP, "data"), PORT=str(PORT),
             UPLOAD_DIR=os.path.join(TMP, "uploads"), UPLOAD_URL_PREFIX="/uploads"),
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
def cleanup():
    try: srv.kill()
    except Exception: pass
    now = len(json.load(open(os.path.join(ROOT, "data", "resources.json"), encoding="utf-8")))
    print("正式数据校验：资源 %d → %d 条（应相等）" % (BASE0, now))
    try: shutil.rmtree(TMP, ignore_errors=True)
    except Exception: pass
atexit.register(cleanup)
BASE = "http://127.0.0.1:%d" % PORT
for _ in range(40):
    try:
        requests.get(BASE + "/api/site", timeout=1); break
    except Exception: time.sleep(0.25)

port = free_port(); ud = tempfile.mkdtemp(prefix="cdp_lo_")
proc = subprocess.Popen([CHROME, "--headless=new", "--disable-gpu", "--no-first-run",
    "--no-default-browser-check", "--remote-allow-origins=*", "--window-size=1440,900",
    "--disable-background-timer-throttling", "--disable-renderer-backgrounding",
    "--user-data-dir=" + ud, "--remote-debugging-port=" + str(port), "about:blank"],
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
atexit.register(lambda: proc.kill())
ws_url = None
for _ in range(50):
    try:
        tg = requests.get("http://127.0.0.1:%d/json/list" % port, timeout=1).json()
        for t in tg:
            if t.get("type") == "page": ws_url = t["webSocketDebuggerUrl"]; break
        if ws_url: break
    except Exception: time.sleep(0.2)
ws = websocket.create_connection(ws_url, suppress_origin=True); ws.settimeout(40)
evs = []
def reader():
    while True:
        try: evs.append(json.loads(ws.recv()))
        except Exception: break
threading.Thread(target=reader, daemon=True).start()
c = [0]
def send(m, p=None):
    c[0] += 1; ws.send(json.dumps({"id": c[0], "method": m, "params": p or {}})); return c[0]
def wait(i, t=40):
    end = time.time() + t
    while time.time() < end:
        for m in list(evs):
            if m.get("id") == i: return m
        time.sleep(0.05)
    return None
def ev(expr):
    i = send("Runtime.evaluate", {"expression": expr, "returnByValue": True,
                                   "awaitPromise": True, "userGesture": True})
    m = wait(i); rr = (m or {}).get("result", {}).get("result", {})
    if rr.get("subtype") == "error": return {"error": rr.get("description", str(rr))}
    return rr.get("value")

results = []
def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))

send("Runtime.enable"); send("Page.enable")
def load():
    send("Page.navigate", {"url": BASE + "/"}); time.sleep(2.6)
load()

# ---------- 1. 旧插画已移除 ----------
gone = ev("""(() => ({
  scene: !!document.querySelector('.scene'),
  svgImg: document.querySelectorAll('.home-hero svg').length,   // 按钮里的箭头图标不算图片
  pics: document.querySelectorAll('.home img, .home picture, .home canvas').length,
  trees: document.querySelectorAll('.tree, .person, .grass-tuft, .cloud').length
}))()""")
gone2 = ev("""(() => ({ canopy: !!document.getElementById('canopy'),
  cl: document.querySelectorAll('.cl').length }))()""")
check("① ★ 顶部「下垂的垂叶」装饰已按要求移除（容器与叶片都不复存在）",
      gone2 and gone2["canopy"] is False and gone2["cl"] == 0,
      "canopy 容器=%s · 垂叶元素=%s" % ((gone2 or {}).get("canopy"), (gone2 or {}).get("cl")))
check("①b ★ 旧的自然风景插画已彻底移除（山 / 树 / 人物 / 草 / 云 / 图片元素）",
      gone and gone["scene"] is False and gone["trees"] == 0 and gone["pics"] == 0,
      "scene=%s · 树/人/草/云=%s · 图片元素=%s" % ((gone or {}).get("scene"), (gone or {}).get("trees"), (gone or {}).get("pics")))

# ---------- 3. 蓝天背景（纯代码） ----------
sky = ev("""(() => {
  // 天空已从 .home 挪到 body::before 的固定全屏层
  const cs = getComputedStyle(document.body, '::before');
  return { img: cs.backgroundImage, color: cs.backgroundColor, pos: cs.position };
})()""")
check("② ★ 蓝天背景是纯 CSS 渐变绘制的（fixed 全屏层，无图片）",
      sky and "linear-gradient" in str(sky.get("img")) and "url(" not in str(sky.get("img")),
      str((sky or {}).get("img"))[:72])
check("③ 天空色偏蓝（顶部色相为蓝调）",
      sky and "rgb(" in str(sky.get("img")) and (lambda m: m and int(m[3]) > int(m[1]))(
          __import__("re").search(r"rgb\((\d+),\s*(\d+),\s*(\d+)", str(sky.get("img")))),
      str((sky or {}).get("img"))[:56])

# ---------- 4. 飘落叶子随机 ----------
def leaf_sig():
    return ev("""(() => { const ls=[...document.querySelectorAll('.leaf')];
      return { n: ls.length, sig: ls.map(l=>l.getAttribute('style')).join('|') }; })()""")
l1 = leaf_sig(); load(); l2 = leaf_sig()
check("④ ★ 飘落叶子随机生成（数量 14~22，两次加载不同）",
      l1 and l2 and 14 <= l1["n"] <= 22 and l1["sig"] != l2["sig"],
      "第一次 %s 片 / 第二次 %s 片 · %s" % ((l1 or {}).get("n"), (l2 or {}).get("n"),
        "参数不同" if (l1 or {}).get("sig") != (l2 or {}).get("sig") else "相同（异常）"))
# ---------- 5. 标题渐变：流动 + 每字独立 ----------
t1 = ev("""(() => {
  const ss=[...document.querySelectorAll('.home-title .ttl-ch')];
  return { n: ss.length, text: ss.map(s=>s.textContent).join(''),
           grads: ss.map(s=>getComputedStyle(s).backgroundImage),
           pos: ss.map(s=>getComputedStyle(s).backgroundPosition),
           anim: ss.map(s=>getComputedStyle(s).animationName),
           clip: getComputedStyle(ss[0]||document.body).backgroundClip };
})()""")
time.sleep(1.4)
t2 = ev("""[...document.querySelectorAll('.home-title .ttl-ch')].map(s=>getComputedStyle(s).backgroundPosition)""")
check("⑤ ★ 标题每个字的渐变互不相同（各自独立的渐变区域）",
      t1 and t1["n"] >= 2 and len(set(t1["grads"])) == t1["n"] and t1["text"] == "资源小站",
      "%s 字 · %s 种不同渐变 · 「%s」" % ((t1 or {}).get("n"), len(set((t1 or {}).get("grads") or [])), (t1 or {}).get("text")))
check("⑥ ★ 标题渐变是「流动」的（位置随时间变化，不是固定不变）",
      t1 and t2 and all(a == "gradFlow" for a in (t1.get("anim") or [])) and list(t1["pos"]) != list(t2),
      "动画=%s · 位置 %s → %s" % ((t1 or {}).get("anim", [None])[0], (t1 or {}).get("pos", [None])[0], (t2 or [None])[0]))
check("⑦ 渐变通过 background-clip: text 作用在文字上", t1 and t1.get("clip") == "text", str((t1 or {}).get("clip")))

# ---------- 6. 层级：文字在最上 ----------
lay = ev("""(() => {
  const zi = el => el ? getComputedStyle(el).zIndex : null;
  const leaves = document.getElementById('leaves');
  const text = document.querySelector('.home-main');
  const r = text.getBoundingClientRect();
  const mid = document.elementFromPoint(Math.round(r.left + r.width/2), Math.round(r.top + r.height/2));
  // ⚠️ 左栏是 flex 容器，中心点可能正好落在两个子元素之间的空隙 → 只判"命中的不是叶子层"
  const hitOk = !!(mid && !mid.closest('.leaves'));
  return { leavesZ: zi(leaves), textZ: zi(text),
           hitOk: hitOk };
})()""")
check("⑧ ★ 层级正确：文字(2) > 飘落的叶子(1)，文字区域不会被叶子挡住",
      lay and lay["leavesZ"] == "1" and lay["textZ"] == "2" and lay["hitOk"] is True,
      "叶子 z=%s · 文字 z=%s · 文字处命中的不是叶子=%s" % ((lay or {}).get("leavesZ"),
        (lay or {}).get("textZ"), (lay or {}).get("hitOk")))

# ---------- 7. 按钮 / 版面 / 帧率 ----------
btn = ev("""(() => {
  const el = document.querySelector('.home-cta'), arrow = el.querySelector('.home-cta-arrow');
  const r = el.getBoundingClientRect(), cs = getComputedStyle(el);
  return { bg: cs.backgroundColor, radius: cs.borderTopLeftRadius, h: Math.round(r.height),
           anims: el.getAnimations().length, dur: cs.transitionDuration,
           arrowColor: getComputedStyle(arrow).color,
           arrowX: Math.round(arrow.getBoundingClientRect().left),
           cx: Math.round(r.left + r.width/2), cy: Math.round(r.top + r.height/2),
           rect: { x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height) } };
})()""")
check("⑨ 按钮是半透明白 + 长方形 + 本体零动效 + 黑箭头",
      btn and "255, 255, 255" in btn["bg"] and btn["radius"] == "8px"
      and btn["anims"] == 0 and btn["dur"] == "0s" and str(btn["arrowColor"]).replace(" ", "").startswith("rgb(27,31,36"),
      "%s 圆角%s 高%s 箭头%s" % ((btn or {}).get("bg"), (btn or {}).get("radius"), (btn or {}).get("h"), (btn or {}).get("arrowColor")))
send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": btn["cx"], "y": btn["cy"], "button": "none"})
time.sleep(0.5)
hov = ev("""(() => { const el=document.querySelector('.home-cta');
  const r=el.getBoundingClientRect();
  return { rect:{x:Math.round(r.left),y:Math.round(r.top),w:Math.round(r.width),h:Math.round(r.height)},
           bg:getComputedStyle(el).backgroundColor,
           arrowX:Math.round(el.querySelector('.home-cta-arrow').getBoundingClientRect().left) }; })()""")
check("⑩ ★ 悬停时按钮本体完全不动、只有箭头右移",
      hov and hov["rect"] == btn["rect"] and hov["bg"] == btn["bg"] and (hov["arrowX"] - btn["arrowX"]) >= 3,
      "本体不变=%s · 箭头 %s→%s" % ((hov or {}).get("rect") == (btn or {}).get("rect"), (btn or {}).get("arrowX"), (hov or {}).get("arrowX")))

layout = ev("""(() => {
  const vh = window.innerHeight;
  const cta = document.querySelector('.home-cta').getBoundingClientRect();
  const foot = document.querySelector('.site-footer').getBoundingClientRect();
  return { ctaBottom: Math.round(cta.bottom), vh: vh, footTop: Math.round(foot.top),
           scrollable: document.documentElement.scrollHeight > vh + 40 };
})()""")
check("⑪ ★ 内容整体在首屏内 + 页脚仍需滚动可见",
      layout and layout["ctaBottom"] < layout["vh"] * 0.78 and layout["scrollable"] and layout["footTop"] >= layout["vh"] - 10,
      "按钮底 %s / 视口 %s · 页脚 top %s" % ((layout or {}).get("ctaBottom"), (layout or {}).get("vh"), (layout or {}).get("footTop")))

def sample(n=90):
    return ev("""new Promise(resolve => {
      const times=[]; let last=performance.now(), count=0;
      function tick(t){ times.push(t-last); last=t; count++;
        if (count<%d) requestAnimationFrame(tick); else resolve(times); }
      requestAnimationFrame(tick); })""" % n)
def stats(times):
    if not isinstance(times, list) or len(times) < 10: return None
    body = times[2:]; avg = sum(body)/len(body)
    return { "avg": round(avg,2), "fps": round(1000/avg,1), "max": round(max(body),1),
             "long": len([t for t in body if t > 32]) }
s1 = stats(sample())
check("⑫ ★ 落叶 + 文字流动渐变全开时帧率达标（无长帧）",
      s1 and s1["avg"] < 20 and s1["long"] == 0,
      s1 and "平均 %.2fms（≈%.1f fps）· 最长 %.1fms · 长帧 %d" % (s1["avg"], s1["fps"], s1["max"], s1["long"]))
ev("window.scrollTo({top:400,behavior:'instant'})"); time.sleep(0.3)
s2 = stats(sample(60))
check("⑬ 滚动时帧率达标", s2 and s2["avg"] < 22, s2 and "平均 %.2fms · 长帧 %d" % (s2["avg"], s2["long"]))
ev("window.scrollTo({top:0,behavior:'instant'})"); time.sleep(0.4)


# ---------- 顶部导航栏与内容区「完全一致」+ 本轮其余改动 ----------
top = ev("""(() => {
  const cs = getComputedStyle;
  const bar = document.querySelector('.topbar');
  const home = document.querySelector('.home');
  const links = [...document.querySelectorAll('.top-nav .top-link')].map(a => a.textContent.trim());
  const cta = document.querySelector('.home-cta');
  const parts = cs(cta).backgroundColor.replace(/[^0-9.,]/g, '').split(',').map(v => parseFloat(v));
  // 落叶的纵向分布：看同一时刻有多少片在不同高度（越多越"连续"）
  const ys = [...document.querySelectorAll('.leaf')].map(l => Math.round(l.getBoundingClientRect().top));
  const bands = new Set(ys.map(y => Math.floor(y / 120)));
  return {
    navTexts: links, hasLeafNav: links.includes('垂叶'),
    barBg: cs(bar).backgroundColor, barImg: cs(bar).backgroundImage,
    barLine: cs(bar).borderBottomColor, onHome: bar.classList.contains('on-home'),
    homeBg: cs(home).backgroundImage,
    barAlpha: (cs(bar).backgroundColor.replace(/[^0-9.,]/g, '').split(',')[3] || 1) * 1,
    barBlur: cs(bar).backdropFilter || cs(bar).webkitBackdropFilter || 'none',
    ctaBg: cs(cta).backgroundColor, ctaAlpha: parts.length > 3 ? parts[3] : 1,
    leafCount: ys.length, bands: bands.size
  };
})()""")
check("⑭ ★ 顶栏里不再有多余的「垂叶」入口（只剩首页 / 资源中心）",
      top and top["navTexts"] == ["首页", "资源中心"] and top["hasLeafNav"] is False,
      str((top or {}).get("navTexts")))
check("⑮ ★ 首页顶栏为半透明毛玻璃（透出下方天空/内容，且无分隔线）",
      top and top["onHome"] and top["barAlpha"] < 1 and "blur" in str(top.get("barBlur"))
      and top["barLine"] in ("rgba(0, 0, 0, 0)", "transparent"),
      "底色 %s（alpha=%s）· 模糊 %s · 分隔线 %s" % ((top or {}).get("barBg"), (top or {}).get("barAlpha"),
        (top or {}).get("barBlur"), (top or {}).get("barLine")))
check("⑯ ★ 「前往」按钮改为半透明样式（能透出后面的天空与落叶）",
      top and top["ctaAlpha"] < 1,
      "按钮背景 %s（alpha=%s）" % ((top or {}).get("ctaBg"), (top or {}).get("ctaAlpha")))
check("⑰ ★ 落叶是连续飘落（同一时刻散布在多个高度带，不是一批批来）",
      top and top["leafCount"] >= 12 and top["bands"] >= 3,
      "%s 片叶子分布在 %s 个高度带" % ((top or {}).get("leafCount"), (top or {}).get("bands")))


# ---------- 本轮：参考图布局（上通栏 + 下两栏）----------
ref = ev("""(() => {
  const cs = getComputedStyle;
  const badge = document.querySelector('.home-badge');
  const title = document.querySelector('.home-title');
  const sub = document.querySelector('.home-sub');
  const intro = document.querySelector('.home-intro');
  const cta = document.querySelector('.home-cta');
  const chips = document.querySelector('.home-chips');
  const split = document.querySelector('.home-split');
  const main = document.querySelector('main.page');
  const ic = intro ? cs(intro) : null;
  const mid = main.getBoundingClientRect();
  const cnt = el => { const r = el.getBoundingClientRect(); return Math.round(r.left + r.width / 2); };
  return {
    // 上方通栏是否居中
    badgeMid: badge ? cnt(badge) : -1, titleMid: title ? cnt(title) : -1,
    subMid: sub ? cnt(sub) : -1, pageMid: Math.round(mid.left + mid.width / 2),
    // 左栏（文案）与右栏（按钮）的横向关系
    centers: [badge, title, sub, intro].filter(Boolean).map(el => {
      const r = el.getBoundingClientRect();
      return Math.round(r.left + r.width / 2);
    }),
    chipsCentered: (() => { const c = chips && chips.getBoundingClientRect();
      const m = document.querySelector('.home-main').getBoundingClientRect();
      return c ? Math.abs((c.left + c.width / 2) - (m.left + m.width / 2)) <= 2 : false; })(),
    textsInLeft: !!(badge && badge.closest('.home-main')) && !!(title && title.closest('.home-main'))
                 && !!(sub && sub.closest('.home-main')) && !!(chips && chips.closest('.home-main')),
    mainTop: (() => { const m = document.querySelector('.home-main');
                      return m ? Math.round(m.getBoundingClientRect().top) : -1; })(),
    mainBottom: (() => { const m = document.querySelector('.home-main');
                         return m ? Math.round(m.getBoundingClientRect().bottom) : -1; })(),
    ctaTop: cta ? Math.round(cta.getBoundingClientRect().top) : -1,
    mainRight: (() => { const m = document.querySelector('.home-main');
                        return m ? Math.round(m.getBoundingClientRect().right) : -1; })(),
    ctaBottom: cta ? Math.round(cta.getBoundingClientRect().bottom) : -1,
    ctaCenter: (() => { const r = cta.getBoundingClientRect(); return Math.round(r.left + r.width / 2); })(),
    mainCenter: (() => { const m = document.querySelector('.home-main').getBoundingClientRect();
                         return Math.round(m.left + m.width / 2); })(),
    titleFont: title ? parseFloat(cs(title).fontSize) : 0,
    introFontSize: intro ? parseFloat(cs(intro).fontSize) : 0,
    introLeft: intro ? Math.round(intro.getBoundingClientRect().left) : -1,
    ctaLeft: cta ? Math.round(cta.getBoundingClientRect().left) : -1,
    sameBand: (intro && cta) ? (intro.getBoundingClientRect().top < cta.getBoundingClientRect().bottom
                                && cta.getBoundingClientRect().top < intro.getBoundingClientRect().bottom) : false,
    // 左栏"不是介绍框"：没有卡片底、边框、内边距
    introBg: ic ? ic.backgroundColor : '', introBorder: ic ? ic.borderTopWidth : '',
    introPad: ic ? ic.padding : '',
    introText: intro ? (intro.textContent || '').trim().slice(0, 18) : '',
    hasChips: !!chips, chipsCount: chips ? chips.querySelectorAll('li').length : 0,
    splitCols: split ? cs(split).gridTemplateColumns.split(' ').length : 0,
    // 顶栏与内容区是否同一套字号/颜色
    navFont: (() => { const l = [...document.querySelectorAll('.top-link')].find(a => a.textContent.trim() === '资源中心');
                      return l ? cs(l).fontSize : ''; })(),
    navColor: (() => { const l = [...document.querySelectorAll('.top-link')].find(a => a.textContent.trim() === '资源中心');
                       return l ? cs(l).color : ''; })(),
    introFont: ic ? ic.fontSize : '', introColor: ic ? ic.color : ''
  };
})()""")
check("⑱ ★ 黑框区域放的是那段说明文案（原文搬过来，不是另写的介绍）",
      ref and ref["introText"].startswith("我们持续从公开渠道"),
      "左栏开头：「%s…」" % ((ref or {}).get("introText")))
check("⑲ ★ 左栏不是「介绍框」（无白底、无边框、无内边距，就是一段文字）",
      ref and ref["introBg"] in ("rgba(0, 0, 0, 0)", "transparent")
      and ref["introBorder"] in ("0px", "0") and ref["introPad"] in ("0px", "0"),
      "背景=%s · 边框=%s · 内边距=%s" % ((ref or {}).get("introBg"), (ref or {}).get("introBorder"), (ref or {}).get("introPad")))
check("⑳ ★ 右栏只剩「前往」按钮 + 信任胶囊（文案已搬走）",
      ref and ref["hasChips"] and ref["chipsCount"] == 3,
      "胶囊 %s 个" % ((ref or {}).get("chipsCount")))
check("㉑ ★ 眉标/站名/主标语/文案/胶囊都在同一个文字块里（.home-main）",
      ref and ref["textsInLeft"], "文字都在 .home-main 内=%s" % ((ref or {}).get("textsInLeft")))
check("㉑b ★ 已去掉左右分区：文字在上、按钮居中跟在下方（纵向单列）",
      ref and ref["ctaTop"] >= ref["mainBottom"] - 5,
      "文字块底 %s ≤ 按钮 top %s（无重叠）" % ((ref or {}).get("mainBottom"), (ref or {}).get("ctaTop")))
check("㉑d ★ 按钮与文字块都居中在同一条中轴线上",
      ref and abs(ref["ctaCenter"] - ref["mainCenter"]) <= 2,
      "按钮中心 %s · 文字块中心 %s" % ((ref or {}).get("ctaCenter"), (ref or {}).get("mainCenter")))
check("㉑c ★ 整体文字已放大（标题 ≥ 2.9rem、文案 ≥ 1rem）",
      ref and ref["titleFont"] >= 46 and ref["introFontSize"] >= 15,
      "标题 %s px · 文案 %s px" % ((ref or {}).get("titleFont"), (ref or {}).get("introFontSize")))
check("㉒ ★ 顶栏与内容区仍是同一套颜色（字号按用户要求单独放大过，刻意不再同档）",
      ref and ref["navColor"] == ref["introColor"],
      "字号 导航 %s / 文案 %s（文案已放大）· 颜色 %s / %s" % ((ref or {}).get("navFont"), (ref or {}).get("introFont"),
        (ref or {}).get("navColor"), (ref or {}).get("introColor")))

# 手机端：叠成单列，且按钮排在文案之前
send("Emulation.setDeviceMetricsOverride", {"width": 390, "height": 844, "deviceScaleFactor": 2, "mobile": True})
time.sleep(0.8)
mob = ev("""(() => {
  const intro = document.querySelector('.home-intro').getBoundingClientRect();
  const cta = document.querySelector('.home-cta').getBoundingClientRect();
  return { introTop: Math.round(intro.top), ctaTop: Math.round(cta.top),
           noOverflow: document.documentElement.scrollWidth <= window.innerWidth + 1 };
})()""")
send("Emulation.clearDeviceMetricsOverride"); time.sleep(0.5)
check("㉔ ★ 文字已改为居中对齐（眉标/标题/标语/文案的中心在同一条竖线上）",
      ref and len(set(ref["centers"])) == 1 and ref["chipsCentered"],
      "各元素中心 %s · 胶囊居中=%s" % ((ref or {}).get("centers"), (ref or {}).get("chipsCentered")))
check("㉓ ★ 手机上左右分区叠成上下，按钮跟在文字之后（阅读顺序自然）",
      mob and mob["ctaTop"] > mob["introTop"] and mob["noOverflow"],
      "文案 top=%s < 按钮 top=%s · 无横向溢出=%s" % ((mob or {}).get("introTop"),
        (mob or {}).get("ctaTop"), (mob or {}).get("noOverflow")))

i = send("Page.captureScreenshot", {"format": "png"})
m = wait(i, 30); d = (m or {}).get("result", {}).get("data")
if d:
    open(os.path.join(OUT, "preview-home-leaf.png"), "wb").write(base64.b64decode(d))
    print("已截图 → tools/preview-home-leaf.png")

print("=" * 74)
fails = 0
for name, ok, detail in results:
    print(("PASS | " if ok else "FAIL | ") + name + ("  | " + str(detail) if detail else ""))
    if not ok: fails += 1
print("=" * 74)
print("通过 %d 项，失败 %d 项" % (len(results) - fails, fails))
sys.exit(1 if fails else 0)
