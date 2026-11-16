/* ============================================================
   ui.js —— 只负责「把数据变成页面上的 HTML」
   不写业务逻辑，不请求接口，方便单独改样式结构
   ============================================================ */

const UI = {
  categories: [],
  netdisks: [],
  defaultCover: '/assets/covers/default.svg',

  // 常用小图标（线性 SVG，保持界面统一克制）
  icons: {
    search: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.6-3.6"/></svg>',
    clock: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="8.6"/><path d="M12 7.4V12l3.2 2"/></svg>',
    close: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg>',
    eye: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M2.6 12S6 5.8 12 5.8 21.4 12 21.4 12 18 18.2 12 18.2 2.6 12 2.6 12z"/><circle cx="12" cy="12" r="2.7"/></svg>',
    heart: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 20s-7.3-4.5-7.3-9.4A4.15 4.15 0 0 1 12 8.3a4.15 4.15 0 0 1 7.3 2.3C19.3 15.5 12 20 12 20z"/></svg>',
    star: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 4.6l2.3 4.7 5.1.75-3.7 3.6.88 5.1L12 16.35 7.42 18.75l.88-5.1-3.7-3.6 5.1-.75z"/></svg>'
  },

  /* -------------------- 基础工具 -------------------- */

  /** 保存站点配置（分类、网盘） */
  setSiteInfo(site) {
    this.categories = site.categories || [];
    this.groups = site.groups || [];          // 分组（分类的上一层）
    this.netdisks = site.netdisks || [];
    // 服务端代码版本对不上 = 只强刷了页面、没重启进程（会表现成"接口不存在"这类迷之故障）
    this.checkBuild(site.build);
    this.avatars = site.avatars || [];
    this.siteName = site.siteName || '拾光坞';
    this.siteTitle = site.siteTitle || this.siteName;   // 非空：显示站点名，不回退 URL/IP
    this.siteIcon = site.siteIcon || '';
    // 页面里所有标了 data-site-name 的地方（顶栏站名 / 页脚站名…）都同步成后台配置的站名
    document.querySelectorAll('[data-site-name]').forEach(el => { el.textContent = this.siteName; });

    // 浏览器标签页的标题/图标由服务端在返回 HTML 时注入。
    // ⚠️ 这里**绝对不要**再赋值 document.title / favicon href：
    //    每次切页都重新赋值会让浏览器重新处理标签页图标，表现为标题和图标闪一下。
    //    改了站点信息后刷新页面即可，服务端会直接返回新标题/图标。

    // 顶栏品牌图标：后台传了自定义图标才替换，没传保持原来的线性图标
    const mark = document.getElementById('brandMark');
    if (mark && this.siteIcon) {
      mark.classList.add('has-image');
      mark.innerHTML = `<img src="${this.esc(this.siteIcon)}" alt="" />`;
    }

    // 自定义页脚：后台配了 text / html 就用配的；没配（default）保持默认页脚不动
    this.applyFooter(site.footer);
  },

  /**
   * 检查「页面里的磁盘版本」和「正在跑的进程版本」是否一致。
   * 不一致说明改了 server/ 但没重启 —— 新接口会一律 404（历史上最难自查的一类问题），
   * 这里直接在页面顶部挂一条醒目提示，省得对着一句「接口不存在」猜半天。
   */
  checkBuild(serverBuild) {
    const disk = window.__BUILD__;
    if (!disk || !serverBuild || disk === serverBuild) return;
    if (document.getElementById('buildWarn')) return;      // 只提示一次

    const bar = document.createElement('div');
    bar.id = 'buildWarn';
    bar.className = 'build-warn';
    bar.setAttribute('role', 'status');
    bar.innerHTML =
      '<b>服务端代码已更新，但当前进程还是旧版本</b>' +
      '<span>请重启服务：关掉启动窗口，重新双击 <code>restart.bat</code>（或 start.bat），再刷新本页；' +
      '否则新功能会报「接口不存在」。</span>' +
      '<button type="button" class="build-warn-close" aria-label="Close tip">×</button>';
    bar.querySelector('.build-warn-close').addEventListener('click', () => bar.remove());
    document.body.insertBefore(bar, document.body.firstChild);
  },

  /** 应用后台自定义的页脚：只有一段内容，是文字还是代码自动判断 */
  applyFooter(footer) {
    const box = document.querySelector('.site-footer');
    if (!box || !footer) return;
    const content = String(footer.footerContent || '').trim();
    if (!content) return;                       // 没填 → 保持默认页脚不动

    // 判断逻辑：出现成对的 HTML 标签就当成代码，否则当普通文字
    const looksLikeCode = /<\/?[a-z][a-z0-9-]*(\s[^<>]*)?>/i.test(content);

    box.innerHTML = '<div class="container footer-custom">' +
      (looksLikeCode ? this.sanitizeFooter(content) : this.esc(content).replace(/\n/g, '<br />')) +
      '</div>';
  },

  /**
   * 页脚 HTML 白名单清洗
   * ⚠️ 后台「站点设置」权限可以给协助管理员；如果直接 innerHTML 渲染，
   *    一个有页脚权限的人就能往全站注入 <img onerror> / <script>，
   *    偷走访客（包括站长）的 localStorage 令牌。这里只留排版标签。
   */
  sanitizeFooter(html) {
    if (typeof DOMParser === 'undefined') return this.esc(html);

    // 用 template 解析，避免内容里出现 </div> 把外层容器提前闭合
    const doc = new DOMParser().parseFromString('<!doctype html><body></body>', 'text/html');
    const tpl = doc.createElement('template');
    tpl.innerHTML = String(html || '');
    const root = doc.createElement('div');
    root.appendChild(tpl.content);

    const ALLOWED = {
      A: 1, B: 1, STRONG: 1, I: 1, EM: 1, U: 1, S: 1, BR: 1, P: 1,
      SPAN: 1, DIV: 1, SMALL: 1, UL: 1, OL: 1, LI: 1, CODE: 1
    };
    const DROP = {
      SCRIPT: 1, STYLE: 1, IFRAME: 1, OBJECT: 1, EMBED: 1, LINK: 1, META: 1,
      SVG: 1, MATH: 1, IMG: 1, VIDEO: 1, AUDIO: 1, SOURCE: 1, FORM: 1,
      INPUT: 1, BUTTON: 1, TEXTAREA: 1, SELECT: 1, OPTION: 1
    };

    const walk = parent => {
      [...parent.childNodes].forEach(node => {
        if (node.nodeType === 3) return;                 // 文本：保留
        if (node.nodeType !== 1) { node.remove(); return; }
        if (DROP[node.tagName]) { node.remove(); return; }

        if (!ALLOWED[node.tagName]) {
          // 不认识的标签：保留文字，丢掉标签
          node.replaceWith(doc.createTextNode(node.textContent || ''));
          return;
        }

        [...node.attributes].forEach(attr => {
          const name = attr.name.toLowerCase();
          if (node.tagName === 'A' && name === 'href') {
            const href = String(attr.value || '').trim();
            if (!/^(https?:\/\/|mailto:|\/|#)/i.test(href)) {
              node.removeAttribute('href');
            } else {
              node.setAttribute('rel', 'noopener noreferrer');
              if (/^(https?:)?\/\//i.test(href)) node.setAttribute('target', '_blank');
            }
          } else if (name !== 'title') {
            node.removeAttribute(attr.name);
          }
        });
        walk(node);
      });
    };

    walk(root);
    return root.innerHTML;
  },

  /** 只放行 http(s) 链接，挡住 javascript: / data: */
  safeUrl(url) {
    const s = String(url || '').trim();
    return /^https?:\/\//i.test(s) ? s : '';
  },

  /** 防止用户输入的内容被当成 HTML 执行（安全必备） */
  esc(str) {
    return String(str == null ? '' : str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  },

  /* ---------- 弹窗期间锁滚动：关键是**不能让页面几何发生变化** ----------
     ⚠️ 直接写 body.style.overflow = 'hidden' 会让滚动条消失 → 内容区瞬间变宽 →
        固定列数的卡片网格整片重排、右下角固定定位的按钮也会跳一下
        （用户反馈的"点开卡片界面会变一下"就是这个）。
     做法：样式里给 html 加了 scrollbar-gutter: stable 预留滚动条位置；
          万一浏览器不支持，再量出滚动条宽度用 padding-right 补回去
          （⚠️ 必须先量、后隐藏，反过来量到的是 0，补不上）。 */
  lockScroll() {
    const body = document.body;
    if (body.dataset.scrollLocked === '1') return;
    const supportsGutter = typeof CSS !== 'undefined' && CSS.supports && CSS.supports('scrollbar-gutter', 'stable');
    if (!supportsGutter) {
      const gap = window.innerWidth - document.documentElement.clientWidth;
      if (gap > 0) body.style.paddingRight = gap + 'px';
    }
    body.dataset.scrollLocked = '1';
    body.style.overflow = 'hidden';
  },

  /** 关闭弹窗时恢复滚动（只在锁过的时候恢复） */
  unlockScroll() {
    const body = document.body;
    if (body.dataset.scrollLocked !== '1') return;
    body.dataset.scrollLocked = '0';
    body.style.overflow = '';
    body.style.paddingRight = '';
  },

  /** 根据分类 id 拿到分类信息（后台表格会用到 color） */
  categoryInfo(id) {
    return this.categories.find(c => c.id === id) || { id, name: '未分类', icon: '', color: '#8b93a1' };
  },

  /** 分类的主色（分类页那块小圆点用；没配置就用中性的浅灰） */
  catColor(id) {
    const cat = this.categories.find(c => c.id === id);
    // 颜色会拼进 style 属性：只接受 #rrggbb，防止老数据/脏数据注入 CSS
    const color = String((cat && cat.color) || '');
    return /^#[0-9a-f]{6}$/i.test(color) ? color : '#8b93a1';
  },

  /** 根据网盘名称拿到品牌色（后台表格用） */
  netdiskColor(name) {
    const found = this.netdisks.find(n => n.name === name);
    const color = String((found && found.color) || '');
    return /^#[0-9a-f]{6}$/i.test(color) ? color : '#8b93a1';
  },

  /** 数字美化：12800 → 1.3万 */
  formatNum(n) {
    n = Number(n || 0);
    if (n >= 10000) return (n / 10000).toFixed(1).replace(/\.0$/, '') + '万';
    return String(n);
  },

  /** 日期美化：2026-09-01T09:12:00Z → 2026-09-01 */
  formatDate(iso) {
    if (!iso) return '—';
    const d = new Date(iso);
    if (isNaN(d.getTime())) return '—';
    const p = n => String(n).padStart(2, '0');
    return d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate());
  },

  /** 拿封面图地址，没有就用默认图 */
  coverOf(item) {
    return item.cover || this.defaultCover;
  },

  /** 一条资源可能挂了多个网盘，这里统一取出来（兼容老数据） */
  linksOf(item) {
    if (Array.isArray(item.links) && item.links.length) return item.links;
    // 万一遇到老格式数据，现场兜一下
    if (item.link) {
      return [{ netdisk: item.netdisk || '其他网盘', link: item.link, code: item.code || '', size: item.size || '' }];
    }
    return [];
  },

  /** 主链接（第一个网盘），列表卡片上显示它 */
  primaryLink(item) {
    return this.linksOf(item)[0] || { netdisk: '其他网盘', link: '', code: '', size: '' };
  },

  /** 网盘名列表 */
  netdiskNames(item) {
    return this.linksOf(item).map(l => l.netdisk);
  },

  /**
   * 把命中的关键词高亮出来（搜索结果里用，方便一眼看到匹配在哪）
   * 不用正则，逐段拼接，避免把 &amp; 这类转义符切坏
   */
  highlight(text, keyword) {
    const raw = String(text == null ? '' : text);
    const kw = String(keyword || '').trim();
    if (!kw) return this.esc(raw);

    const lower = raw.toLowerCase();
    const target = kw.toLowerCase();
    let html = '';
    let cursor = 0;

    while (true) {
      const at = lower.indexOf(target, cursor);
      if (at === -1) { html += this.esc(raw.slice(cursor)); break; }
      html += this.esc(raw.slice(cursor, at)) + '<mark>' + this.esc(raw.slice(at, at + target.length)) + '</mark>';
      cursor = at + target.length;
    }
    return html;
  },

  /** 复制文字到剪贴板（带兼容方案） */
  async copy(text, silent) {
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(text);
      } else {
        const ta = document.createElement('textarea');
        ta.value = text;
        ta.style.position = 'fixed';
        ta.style.opacity = '0';
        document.body.appendChild(ta);
        ta.select();
        document.execCommand('copy');
        document.body.removeChild(ta);
      }
      if (!silent) this.toast('已复制到剪贴板');
      return true;
    } catch (e) {
      if (!silent) this.toast('复制失败，请手动选中复制');
      return false;
    }
  },

  /** 底部轻提示 */
  toast(message) {
    // ⚠️ 并发冲突提示（"这条数据刚被别人改过了…"）按用户要求**完全不显示、不渲染任何内容**：
    //    出现冲突时 api.js 会广播 admin:conflict 事件，后台页面静默拉回最新数据，无需打扰用户。
    if (typeof message === 'string' && message.indexOf('被别人改过了') !== -1) return;
    const el = document.getElementById('toast');
    if (!el) return;
    el.textContent = message;
    el.classList.add('show');
    clearTimeout(this._toastTimer);
    this._toastTimer = setTimeout(() => el.classList.remove('show'), 2000);
  },

  /* -------------------- 分类 -------------------- */

  /** 分类筛选下拉框（与顶部的分类胶囊是同一份数据，互为同步） */
  /** 分组筛选下拉框 */
  renderGroupOptions(active = 'all') {
    const box = document.getElementById('groupSelect');
    if (!box) return;
    box.innerHTML = '<option value="all">全部分组</option>' +
      this.groups.map(g =>
        `<option value="${this.esc(g.id)}" ${active === g.id ? 'selected' : ''}>${this.esc(g.name)}</option>`
      ).join('');
  },

  /**
   * 分类筛选下拉框
   * @param {string} groupId 当前选中的分组（'all' = 不限）；给了就只列这个组下的分类
   */
  renderCategoryOptions(active = 'all', groupId = 'all') {
    const box = document.getElementById('categorySelect');
    if (!box) return;
    const cats = (groupId && groupId !== 'all')
      ? this.categories.filter(c => c.groupId === groupId)
      : this.categories;
    box.innerHTML = '<option value="all">全部分类</option>' +
      cats.map(cat =>
        `<option value="${this.esc(cat.id)}" ${active === cat.id ? 'selected' : ''}>${this.esc(cat.name)}</option>`
      ).join('');
  },

  /** 网盘筛选下拉框 */
  renderNetdiskOptions(active = 'all') {
    const box = document.getElementById('netdiskSelect');
    if (!box) return;
    box.innerHTML = '<option value="all">全部网盘</option>' +
      this.netdisks.map(n =>
        `<option value="${this.esc(n.name)}" ${active === n.name ? 'selected' : ''}>${this.esc(n.name)}</option>`
      ).join('');
  },

  /* -------------------- 资源卡片 -------------------- */

  renderCard(item, keyword = '') {
    // 卡片上最多展示 3 个标签，用浅灰小字 + 间隔点，避免抢视觉
    const tags = (item.tags || []).slice(0, 3).map(t => `<span>${this.esc(t)}</span>`).join('');

    // ⚠️ 封面上不再压分类名与网盘名（用户要求）：
    //    分类名挪到下方文字区（标题上方），网盘名只在详情弹窗里展示。
    const cat = this.categoryInfo(item.category);
    // ⚠️ 卡片底部不再放文件大小：窄卡片里会被截断成「大…」，详情弹窗里本来就有这一项
    // ⚠️ 卡片是站点最核心的交互，必须能用键盘打开：
    //    以前只有 cursor:pointer 和 hover 位移，纯键盘/读屏用户完全点不开（WCAG 2.1.1）。
    //    做成可聚焦 + role=button 之后，列表页再补 Enter/Space 的键盘处理。
    return `
      <article class="card" data-id="${this.esc(item.id)}" role="button" tabindex="0"
               aria-label="View resource details: ${this.esc(item.title)}">
        <div class="card-cover">
          <img src="${this.esc(this.coverOf(item))}" alt="${this.esc(item.title)}" loading="lazy"
               onerror="this.onerror=null;this.src='${this.defaultCover}'" />
          ${item.featured ? '<span class="badge badge-featured">精选</span>' : ''}
        </div>

        <div class="card-body">
          <span class="card-cat"><i class="cat-dot" style="background:${this.catColor(item.category)}"></i>${this.esc(cat.name)}</span>
          <h3 class="card-title">${this.highlight(item.title, keyword)}</h3>
          <p class="card-desc">${this.esc(item.description)}</p>
          ${tags ? `<p class="card-tags">${tags}</p>` : ''}
        </div>

        <div class="card-foot">
          <!-- ⚠️ 前台不再展示浏览次数（后端照旧记录，后台管理页仍能看到） -->
          <span class="foot-meta ${item.liked ? 'is-on' : ''}" data-like-meta="${this.esc(item.id)}"
                title="${item.liked ? '你已点赞' : '点赞数'}">${this.icons.heart}${this.formatNum(item.likes)}</span>
          <span class="spacer"></span>
          <span class="more">详情 →</span>
        </div>
      </article>`;
  },

  renderList(list, keyword = '', boxId = 'resourceGrid') {
    const grid = document.getElementById(boxId);
    if (!grid) return;
    grid.innerHTML = list.map(item => this.renderCard(item, keyword)).join('');
    grid.setAttribute('aria-busy', 'false');
  },

  /* ---------------- 页面代数（软导航防串页） ----------------
     由 router.js 提供：每切一次页 +1。页面在 await 之后调用 stillCurrent(ep)，
     发现已经换了页面就直接丢弃这次响应（详见 router.js 里的说明）。 */
  pageEpoch() {
    return (typeof window.PageEpoch === 'function') ? window.PageEpoch() : 0;
  },
  stillCurrent(ep) {
    return ep === this.pageEpoch();
  },

  /**
   * 回到顶部。
   * ⚠️ CSS 里已经有 prefers-reduced-motion 的全局降级，但 JS 的
   *    scrollTo({behavior:'smooth'}) 会绕过它 —— 对动效敏感的用户还是会看到滑动。
   */
  scrollTop() {
    const reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    window.scrollTo({ top: 0, behavior: reduce ? 'auto' : 'smooth' });
  },

  /* -------------------- 主题 --------------------
     全站唯一的主题入口：前台顶栏按钮、各页面的 initTheme、后台都走这里，
     避免「有的地方只改属性、有的地方还写 localStorage」导致状态不同步。 */

  /** 当前主题：'light' | 'dark' */
  currentTheme() {
    return document.documentElement.getAttribute('data-theme') === 'dark' ? 'dark' : 'light';
  },

  /**
   * 应用主题（唯一入口）
   * @param {'light'|'dark'} theme
   * @param {{persist?: boolean}} opts persist 默认 true；初始化时若只是「跟随系统」，传 false 别固化偏好
   */
  applyTheme(theme, opts) {
    const next = theme === 'dark' ? 'dark' : 'light';
    document.documentElement.setAttribute('data-theme', next);
    const persist = !opts || opts.persist !== false;
    if (persist) {
      // 无痕模式 / 禁用存储时 setItem 会抛错，不该影响切换本身
      try { localStorage.setItem('theme', next); } catch (e) { /* ignore */ }
    }
    this.syncThemeButton(next);
    return next;
  },

  /**
   * 让顶栏的主题按钮跟上当前主题。
   * 图标显示由 CSS 按 html[data-theme] 交叉切换，这里只同步无障碍状态与提示文案：
   * 读屏用户听到的是「深色模式，开关，已开启 / 未开启」，鼠标用户看到的是下一步动作。
   */
  syncThemeButton(theme) {
    const btn = document.getElementById('themeBtn');
    if (!btn) return;
    const dark = (theme || this.currentTheme()) === 'dark';
    btn.setAttribute('aria-checked', dark ? 'true' : 'false');
    btn.setAttribute('title', dark ? '切换到浅色模式' : '切换到深色模式');
  },

  /** 在浅色 / 深色之间来回切换（同一个按钮点一次切一次） */
  toggleTheme() {
    return this.applyTheme(this.currentTheme() === 'dark' ? 'light' : 'dark');
  },

  /**
   * 搜索联想：命中的资源列表
   * @param {Array}  list        命中的资源
   * @param {string} keyword     当前输入的关键词（用于高亮）
   * @param {number} activeIndex 键盘选中的第几项，-1 表示没选中
   */
  renderSuggestItems(list, keyword, activeIndex = -1) {
    if (!list.length) {
      return `<div class="suggest-empty">没有匹配「${this.esc(keyword)}」的资源，换个词试试</div>`;
    }
    return list.map((item, i) => `
      <button class="suggest-item ${i === activeIndex ? 'active' : ''}" type="button" data-index="${i}"
              data-id="${this.esc(item.id)}">
        <img src="${this.esc(this.coverOf(item))}" alt=""
             onerror="this.onerror=null;this.src='${this.defaultCover}'" />
        <span class="st">${this.highlight(item.title, keyword)}</span>
        <span class="sc">${this.esc(this.categoryInfo(item.category).name)}</span>
      </button>`).join('');
  },

  /** 搜索联想：最近搜过的词 */
  renderRecent(words) {
    return `
      <div class="suggest-head"><span>最近搜索</span><button type="button" data-clear-recent>清空</button></div>` +
      words.map(w => `
      <button class="suggest-item" type="button" data-word="${this.esc(w)}">
        <span class="sicon">${this.icons.clock}</span>
        <span class="st">${this.esc(w)}</span>
      </button>`).join('');
  },

  /** 加载中的骨架屏 */
  renderSkeleton(count = 6, boxId = 'resourceGrid') {
    const grid = document.getElementById(boxId);
    if (!grid) return;
    grid.innerHTML = Array.from({ length: count }).map(() => `
      <div class="skeleton-card">
        <div class="sk-line sk-cover"></div>
        <div class="sk-body">
          <div class="sk-line" style="height:1rem;width:78%"></div>
          <div class="sk-line" style="height:0.7333rem;width:100%"></div>
          <div class="sk-line" style="height:0.7333rem;width:58%"></div>
        </div>
      </div>`).join('');
  },

  /**
   * 空结果提示
   * @param {string} keyword 搜的关键词（有值时提示换个词）
   * @param {string} boxId   渲染到哪个容器
   * @param {object} opt     { title, text, action } 自定义文案
   */
  renderEmpty(keyword, boxId = 'resourceGrid', opt = {}) {
    const grid = document.getElementById(boxId);
    if (!grid) return;

    const title = opt.title || '没有找到相关资源';
    const text = opt.text || (keyword
      ? '换个关键词试试，比如「PS」「4K」「教程」'
      : '当前筛选条件下暂无资源');
    // 默认给个「清除筛选」按钮，调用方可以用 action: false 去掉
    const action = opt.action === false ? '' :
      (opt.action || `<button class="btn btn-ghost btn-sm" type="button" data-reset>清除全部筛选</button>`);

    grid.innerHTML = `
      <div class="empty">
        <div class="empty-icon">${this.icons.search}</div>
        <h3>${this.esc(title)}</h3>
        <p>${this.esc(text)}</p>
        ${action}
      </div>`;
  },

  /* -------------------- 分页 -------------------- */

  renderPagination(page, totalPages, boxId = 'pagination') {
    const box = document.getElementById(boxId);
    if (!box) return;
    if (totalPages <= 1) { box.innerHTML = ''; return; }

    box.setAttribute('role', 'navigation');
    box.setAttribute('aria-label', '分页');
    const nums = [];
    const add = n => nums.push(`<button class="page-btn ${n === page ? 'active' : ''}" type="button" data-page="${n}"`
      + `${n === page ? ' aria-current="page"' : ''}>${n}</button>`);

    if (totalPages <= 7) {
      for (let i = 1; i <= totalPages; i++) add(i);
    } else {
      add(1);
      if (page > 3) nums.push('<span class="page-dots">···</span>');
      for (let i = Math.max(2, page - 1); i <= Math.min(totalPages - 1, page + 1); i++) add(i);
      if (page < totalPages - 2) nums.push('<span class="page-dots">···</span>');
      add(totalPages);
    }

    box.innerHTML = `
      <button class="page-btn" type="button" data-page="${page - 1}" ${page <= 1 ? 'disabled' : ''}>上一页</button>
      ${nums.join('')}
      <button class="page-btn" type="button" data-page="${page + 1}" ${page >= totalPages ? 'disabled' : ''}>下一页</button>`;
  },

  /* -------------------- 详情弹窗 -------------------- */

  renderModal(item) {
    // 记住当前详情：底部「链接失效？」要按这条资源的网盘列表动态生成选项
    this._detail = item;
    const cat = this.categoryInfo(item.category);
    const links = this.linksOf(item).filter(l => this.safeUrl(l.link));
    const primary = links[0] || {};

    // 分享链接：/r/:id 会 302 到 /list?open=id，直接用最终地址更好读
    const shareUrl = location.origin + '/list?open=' + encodeURIComponent(item.id);

    // 顶部标签：分类 / 精选 / 多网盘
    const chips = [
      `<span class="chip-sm"><i class="rdm-dot" style="background:${this.catColor(item.category)}"></i>${this.esc(cat.name)}</span>`,
      item.featured ? '<span class="chip-sm is-primary">站长精选</span>' : '',
      links.length > 1 ? `<span class="chip-sm is-primary">${links.length} 个网盘</span>` : ''
    ].filter(Boolean).join('');

    // 一行速览：大小 / 版本 / 更新时间
    const meta = [
      primary.size ? `<li><span>大小</span><b>${this.esc(primary.size)}</b></li>` : '',
      item.version ? `<li><span>版本</span><b>${this.esc(item.version)}</b></li>` : '',
      `<li><span>更新</span><b>${this.formatDate(item.updatedAt || item.createdAt)}</b></li>`
    ].filter(Boolean).join('');

    const tags = (item.tags || []).slice(0, 6)
      .map(t => `<span>#${this.esc(t)}</span>`).join('');

    // 每个网盘一行：品牌点 + 名称 + 大小 + 提取码（点一下复制）+ 复制链接 / 打开
    const linkRows = links.map(l => `
      <li class="rdm-link">
        <span class="rdm-disk"><i class="rdm-dot" style="background:${this.netdiskColor(l.netdisk)}"></i><b>${this.esc(l.netdisk)}</b></span>
        ${l.size ? `<span class="rdm-size">${this.esc(l.size)}</span>` : ''}
        ${l.code ? `<button class="rdm-code" type="button" data-copy="${this.esc(l.code)}"
          title="点击复制提取码" aria-label="Copy access code ${this.esc(l.code)}">
          <span>提取码</span><b>${this.esc(l.code)}</b>
        </button>` : ''}
        <span class="rdm-link-actions">
          <button class="btn btn-ghost btn-sm" type="button" data-copy="${this.esc(l.link)}">复制链接</button>
          <a class="btn btn-primary btn-sm" href="${this.esc(l.link)}" target="_blank" rel="noopener noreferrer">打开
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"
                 stroke-linecap="round" stroke-linejoin="round"><path d="M7.5 16.5 16.5 7.5"/><path d="M9 7.5h7.5V15"/></svg>
          </a>
        </span>
      </li>`).join('');

    return `
      <button class="modal-close" type="button" data-close aria-label="Close">${this.icons.close}</button>

      <div class="rdm">
        <!-- ===== 固定区 ①：封面 + 标签/标题/速览（标题最多两行，超出省略） ===== -->
        <div class="rdm-top">
          <div class="rdm-cover">
            <img src="${this.esc(this.coverOf(item))}" alt="${this.esc(item.title)}"
                 onerror="this.onerror=null;this.src='${this.defaultCover}'" />
          </div>

          <div class="rdm-head">
            <div class="rdm-chips">${chips}</div>
            <h2 class="rdm-title" title="${this.esc(item.title)}">${this.esc(item.title)}</h2>
            <ul class="rdm-meta">${meta}</ul>
            <p class="rdm-tags">${tags}</p>
          </div>
        </div>

        <!-- ===== 可滚动区：下载地址 + 资源介绍（内容再多也只在这里滚） =====
             两个 section 恒定渲染，保证每条资源的弹窗结构完全一致 -->
        <div class="rdm-body" tabindex="0" role="region" aria-label="Resource details">
          <div class="rdm-sec">
            <div class="rdm-sec-head">
              <h3>打开 / 下载</h3>
              <span>${links.length > 1 ? links.length + ' 个网盘 · 任选其一' : '点「打开」直达网盘'}</span>
            </div>
            <ul class="rdm-links">${linkRows}</ul>
            <p class="rdm-note">提取码点一下就复制；链接指向第三方网盘，请自行确认文件内容。</p>
          </div>

          <div class="rdm-sec">
            <div class="rdm-sec-head"><h3>资源介绍</h3></div>
            <p class="rdm-desc${item.description ? '' : ' is-empty'}">${item.description
              ? this.esc(item.description)
              : '这条资源暂时没有填写介绍。'}</p>
          </div>
        </div>

        <!-- ===== 固定区 ②：互动 + 反馈（不随内容滚动） ===== -->
        <div class="rdm-foot">
          <div class="rdm-social">
            <button class="btn btn-ghost btn-sm act-like ${item.liked ? 'is-on' : ''}" type="button"
                    data-like="${this.esc(item.id)}" aria-pressed="${item.liked ? 'true' : 'false'}"
                    title="${item.liked ? '再点一次取消点赞' : '点赞这条资源'}">
              ${this.icons.heart}点赞 <b>${this.formatNum(item.likes)}</b>
            </button>
            <button class="btn btn-ghost btn-sm act-fav ${item.favorited ? 'is-on' : ''}" type="button"
                    data-fav="${this.esc(item.id)}" aria-pressed="${item.favorited ? 'true' : 'false'}"
                    title="${item.favorited ? '再点一次取消收藏' : '收藏这条资源'}">
              ${this.icons.star}收藏 <b>${this.formatNum(item.favs || 0)}</b>
            </button>
          </div>

          <div class="rdm-foot-right">
            <button class="rdm-report" type="button" data-report="${this.esc(item.id)}">链接失效？</button>
            <button class="btn btn-ghost btn-sm" type="button" data-copy="${this.esc(shareUrl)}"
                    title="复制这一页的链接发给朋友">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"
                   stroke-linecap="round" stroke-linejoin="round"><path d="M10.2 13.8a4.1 4.1 0 0 0 5.8 0l2.2-2.2a4.1 4.1 0 0 0-5.8-5.8l-1.1 1.1"/><path d="M13.8 10.2a4.1 4.1 0 0 0-5.8 0l-2.2 2.2a4.1 4.1 0 1 0 5.8 5.8l1.1-1.1"/></svg>
              分享
            </button>
          </div>
        </div>
      </div>`;
  },

  /* -------------------- 反馈链接失效 --------------------
     点详情底部「链接失效？」时打开：选项按这条资源的网盘**动态生成**，
     有几个网盘就有几项、一一对应，选一个提交，后台就知道坏的是哪一个。
     radio 用原生控件 —— 键盘、读屏、触摸天然可用，不需要额外造轮子。 */

  /** 可反馈的网盘链接（规则和详情里展示的那份一致：必须有网盘名 + 合法 http(s) 链接） */
  reportLinksOf(item) {
    return this.linksOf(item || this._detail || {})
      .filter(l => l && l.netdisk && this.safeUrl(l.link));
  },

  /** 链接特征：域名 + 末两段路径，用来区分「同一网盘的多条链接」 */
  linkTail(url) {
    const raw = String(url || '').trim();
    if (!raw) return '';
    try {
      const u = new URL(raw);
      const segs = u.pathname.split('/').filter(Boolean).slice(-2);
      return (u.hostname.replace(/^www\./, '') + (segs.length ? '/' + segs.join('/') : '')).slice(0, 48);
    } catch (e) {
      return raw.replace(/^https?:\/\//, '').slice(0, 48);
    }
  },

  /** 打开反馈弹窗 */
  openReport() {
    const item = this._detail;
    if (!item) return;
    const links = this.reportLinksOf(item);
    if (!links.length) {
      this.toast('这条资源还没有可用的网盘链接，暂时无法反馈');
      return;
    }
    const modal = document.getElementById('reportModal');
    if (!modal) return;

    document.getElementById('reportBody').innerHTML = this.renderReportOptions(links);
    const err = document.getElementById('reportErr');
    if (err) { err.hidden = true; err.textContent = ''; }

    const submit = document.getElementById('reportSubmit');
    if (submit) {
      submit.disabled = false;
      submit.textContent = links.length > 1 ? '提交反馈' : '确认反馈';
    }

    modal.classList.add('open');
    this.lockScroll();
    this.syncReportOptions();
    if (window.Layout && Layout.focusModal) Layout.focusModal('#reportModal .report-panel');
  },

  /** 选中态跟着 radio 走（不依赖 CSS :has，兼容性更稳） */
  syncReportOptions() {
    const modal = document.getElementById('reportModal');
    if (!modal) return;
    modal.querySelectorAll('.report-opt').forEach(el => {
      const input = el.querySelector('input[type="radio"]');
      el.classList.toggle('is-on', !!(input && input.checked));
    });
  },

  /** 选项列表：横向排列的胶囊，只显示精简后的网盘名（如「夸克网盘」→「夸克」） */
  renderReportOptions(links) {
    // 同一个网盘挂了多条链接时，光看名字分不清是哪条 —— 这时才加序号后缀；
    // 只有一个的保持干净，不加任何多余字符。
    const counts = {};
    links.forEach(l => { counts[l.netdisk] = (counts[l.netdisk] || 0) + 1; });
    const seen = {};

    const rows = links.map((l, i) => {
      const base = this.shortNetdisk(l.netdisk);
      let label = base;
      if (counts[l.netdisk] > 1) {
        seen[l.netdisk] = (seen[l.netdisk] || 0) + 1;
        const marks = ['①', '②', '③', '④', '⑤'];
        label = base + (marks[seen[l.netdisk] - 1] || String(seen[l.netdisk]));
      }
      return `
      <label class="report-opt" title="${this.esc(l.netdisk)}">
        <input type="radio" name="reportNetdisk" value="${i}"${i === 0 ? ' checked' : ''} />
        <span class="report-opt-tick" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3"
               stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.5l4.2 4.2L19 7"/></svg>
        </span>
        <span class="report-opt-name">${this.esc(label)}</span>
      </label>`;
    }).join('');

    const tip = links.length > 1
      ? `共 ${links.length} 个网盘，选打不开的那个就行。`
      : '只有 1 个网盘，确认后提交即可。';

    return `<p class="report-tip">${tip}</p>
      <div class="report-opts" role="radiogroup" aria-label="Select the broken netdisk">${rows}</div>
      <p class="report-err" id="reportErr" role="alert" hidden></p>`;
  },

  /**
   * 网盘名精简：去掉「网盘 / 云盘 / 盘」这类后缀。
   * 「夸克网盘」→「夸克」；「阿里云盘」→「阿里」；「115网盘」→「115」。
   * 去掉后太短（空或单字）就保留原名，避免出现没法辨认的标签。
   */
  shortNetdisk(name) {
    const raw = String(name || '').trim();
    if (!raw) return '';
    const stripped = raw.replace(/(网盘|云盘)$/, '').replace(/盘$/, '').trim();
    return stripped.length >= 2 ? stripped : raw;
  },

  /** 关闭反馈弹窗（详情还开着时不解滚动锁，否则背后会跟着滚） */
  closeReport() {
    const modal = document.getElementById('reportModal');
    if (modal) modal.classList.remove('open');
    const detail = document.getElementById('modal');
    if (!detail || !detail.classList.contains('open')) this.unlockScroll();
    if (window.Layout && Layout.restoreFocus) Layout.restoreFocus();
  },

  /** 提交反馈：成功关弹窗 + toast 说明「已反馈哪个网盘」，失败在弹窗内就地提示 */
  async submitReport() {
    const modal = document.getElementById('reportModal');
    const item = this._detail;
    if (!modal || !modal.classList.contains('open') || !item) return;

    const links = this.reportLinksOf(item);
    const picked = modal.querySelector('input[name="reportNetdisk"]:checked');
    const err = document.getElementById('reportErr');
    const submit = document.getElementById('reportSubmit');
    const idx = picked ? Number(picked.value) : -1;

    if (!picked || !links[idx]) {
      if (err) { err.hidden = false; err.textContent = '请先选中一个网盘，再提交'; }
      return;
    }

    const chosen = links[idx];
    const label = chosen.netdisk;
    const oldText = submit ? submit.textContent : '';
    if (submit) { submit.disabled = true; submit.textContent = '提交中…'; }
    if (err) { err.hidden = true; err.textContent = ''; }

    try {
      const r = await API.reportBroken(item.id, {
        netdisk: label,
        // 同一个网盘挂多条链接时，靠这个特征让服务端定位到具体那一条
        linkTail: this.linkTail(chosen.link)
      });
      this.closeReport();
      this.toast(r && r.duplicated
        ? `「${label}」这条已经反馈过了，站长会尽快核实`
        : `已反馈「${label}」链接失效，站长会尽快核实，谢谢！`);
    } catch (e) {
      if (err) { err.hidden = false; err.textContent = e.message || '提交失败，请稍后再试'; }
      if (submit) { submit.disabled = false; submit.textContent = oldText || '提交反馈'; }
    }
  }
};
