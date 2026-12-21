

const UI = {
  /**
   * 净化管理员填写的 HTML（首页「关于本站」的代码模式用）。
   * 零依赖白名单：删危险标签、删 on* 事件、删 javascript:/data: 协议、删 style。
   * 站长的输入也只有站内可见，但没有中间层过滤的 innerHTML 一律走这里。
   */
  /**
   * 把纯文本里的网址识别成可点击链接（其余内容照旧转义，不会被当成 HTML）。
   *
   * 识别：http(s)://…  /  www.…  /  裸域名（含常见后缀）
   * 只生成 http(s) 链接，并强制 target="_blank" + rel="noopener noreferrer"。
   * 结尾的标点（句号、逗号、右括号）会留在链接外面，不会被吃进地址里。
   */
  linkify(text) {
    const safe = this.esc(String(text || ''));
    const TLD = 'com|cn|net|org|top|xyz|io|cc|me|tv|co|info|site|app|dev|link|cloud';
    const re = new RegExp(
      '(?:https?:\\/\\/|www\\.)[^\\s<>"\'，。！？、）】」]+' +
      '|(?:[a-z0-9][a-z0-9-]*\\.)+(?:' + TLD + ')(?:\\/[^\\s<>"\'，。！？、）】」]*)?',
      'gi'
    );
    return safe.replace(re, (raw) => {
      const trail = (raw.match(/[.,;:!?)\]}]+$/) || [''])[0];
      const url = trail ? raw.slice(0, -trail.length) : raw;
      if (!url) return raw;
      // 避免把已经是链接一部分的内容重复处理
      if (!/^https?:|^www\./i.test(url) && !/\.[a-z]{2,}$|\//i.test(url)) return raw;
      const href = /^https?:/i.test(url) ? url : 'https://' + url.replace(/^\/\//, '');
      return '<a class="desc-link" href="' + href + '" target="_blank" rel="noopener noreferrer" ' +
        'title="' + url + '">' + url + '</a>' + trail;
    });
  },

  /**
   * 判断一段内容该按 HTML 还是纯文字渲染 —— 全站统一的自动识别规则。
   * 规则：出现 <tag ...> 或 </tag> 就当作 HTML；否则按纯文字（保留换行）。
   * 和后台「页脚内容」的既有行为保持一致，不需要用户手动选形式。
   */
  looksLikeHtml(input) {
    return /<\/?[a-z][a-z0-9-]*(\s[^<>]*)?\/?>/i.test(String(input || ''));
  },

  /**
   * 把用户填写的富文本渲染成 HTML 片段：
   * 含标签 → 走白名单净化；纯文字 → 转义 + 换行转 <br>。
   */
  renderRichText(input) {
    const s = String(input || '');
    if (!s.trim()) return '';
    if (this.looksLikeHtml(s)) return this.sanitizeHtml(s);
    return this.esc(s).replace(/\n/g, '<br>');
  },

  sanitizeHtml(input) {
    const tpl = document.createElement('template');
    tpl.innerHTML = String(input || '');

    const DROP = new Set(['script', 'style', 'iframe', 'frame', 'object', 'embed', 'applet',
      'form', 'input', 'textarea', 'select', 'button', 'link', 'meta', 'base',
      'svg', 'math', 'audio', 'video', 'source', 'track', 'portal']);
    const SAFE_TAGS = new Set(['P', 'BR', 'HR', 'STRONG', 'B', 'EM', 'I', 'U', 'S', 'DEL', 'INS',
      'MARK', 'SMALL', 'SUB', 'SUP', 'A', 'UL', 'OL', 'LI', 'DL', 'DT', 'DD',
      'H2', 'H3', 'H4', 'H5', 'H6', 'BLOCKQUOTE', 'CODE', 'PRE', 'SPAN', 'DIV',
      'IMG', 'FIGURE', 'FIGCAPTION', 'TABLE', 'THEAD', 'TBODY', 'TFOOT', 'TR', 'TD', 'TH', 'CAPTION']);

    const walk = (node) => {
      Array.from(node.children).forEach((el) => {
        const tag = el.tagName;
        const low = tag.toLowerCase();

        if (DROP.has(low) || !SAFE_TAGS.has(tag)) { el.remove(); return; }

        Array.from(el.attributes).forEach((a) => {
          const name = a.name.toLowerCase();
          const val = String(a.value || '');
          if (name.startsWith('on')) { el.removeAttribute(a.name); return; }
          if (name === 'style') { el.removeAttribute(a.name); return; }
          if (name === 'href' || name === 'src' || name === 'action') {
            if (/^\s*(javascript|vbscript|data):/i.test(val)) el.removeAttribute(a.name);
            else if (!/^(https?:|mailto:tel:|\/|#|\.\/)/i.test(val)) el.removeAttribute(a.name);
          }
        });

        if (tag === 'A') {
          el.setAttribute('target', '_blank');
          el.setAttribute('rel', 'noopener noreferrer');
        }
        if (tag === 'IMG') {
          const src = el.getAttribute('src') || '';
          if (!/^(https?:|\/)/i.test(src)) { el.remove(); return; }
          if (!el.getAttribute('alt')) el.setAttribute('alt', '');
        }
        walk(el);
      });
    };

    walk(tpl.content);
    return tpl.innerHTML;
  },


  categories: [],
  netdisks: [],
  defaultCover: '/assets/covers/default.svg',

  
  icons: {
    search: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.6-3.6"/></svg>',
    clock: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="8.6"/><path d="M12 7.4V12l3.2 2"/></svg>',
    close: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg>',
    eye: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M2.6 12S6 5.8 12 5.8 21.4 12 21.4 12 18 18.2 12 18.2 2.6 12 2.6 12z"/><circle cx="12" cy="12" r="2.7"/></svg>',
    heart: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 20s-7.3-4.5-7.3-9.4A4.15 4.15 0 0 1 12 8.3a4.15 4.15 0 0 1 7.3 2.3C19.3 15.5 12 20 12 20z"/></svg>',
    star: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 4.6l2.3 4.7 5.1.75-3.7 3.6.88 5.1L12 16.35 7.42 18.75l.88-5.1-3.7-3.6 5.1-.75z"/></svg>'
  },

  

  
  setSiteInfo(site) {
    this.categories = site.categories || [];
    this.groups = site.groups || [];          
    this.netdisks = site.netdisks || [];
    
    this.checkBuild(site.build);
    this.avatars = site.avatars || [];
    this.siteName = site.siteName || '拾光坞';
    this.siteTitle = site.siteTitle || this.siteName;   
    this.siteIcon = site.siteIcon || '';
    
    document.querySelectorAll('[data-site-name]').forEach(el => { el.textContent = this.siteName; });

    
    
    
    

    
    const mark = document.getElementById('brandMark');
    if (mark && this.siteIcon) {
      mark.classList.add('has-image');
      mark.innerHTML = `<img src="${this.esc(this.siteIcon)}" alt="" />`;
    }

    
    this.applyFooter(site.footer);

    // 同步「用户登录 / 注册开关」：页面内拿到最新设置后再更新一次
    if (site && site.footer) {
      if (typeof API !== 'undefined' && API.setAuthFlags) API.setAuthFlags(site.footer);
      if (typeof User !== 'undefined' && User.applyAuthFlags) User.applyAuthFlags();
    }
  },

  
  checkBuild(serverBuild) {
    const disk = window.__BUILD__;
    if (!disk || !serverBuild || disk === serverBuild) return;
    if (document.getElementById('buildWarn')) return;      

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

  
  applyFooter(footer) {
    const box = document.querySelector('.site-footer');
    if (!box || !footer) return;
    const content = String(footer.footerContent || '').trim();
    if (!content) return;                       

    
    const looksLikeCode = /<\/?[a-z][a-z0-9-]*(\s[^<>]*)?>/i.test(content);

    box.innerHTML = '<div class="container footer-custom">' +
      (looksLikeCode ? this.sanitizeFooter(content) : this.esc(content).replace(/\n/g, '<br />')) +
      '</div>';
  },

  
  sanitizeFooter(html) {
    if (typeof DOMParser === 'undefined') return this.esc(html);

    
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
        if (node.nodeType === 3) return;                 
        if (node.nodeType !== 1) { node.remove(); return; }
        if (DROP[node.tagName]) { node.remove(); return; }

        if (!ALLOWED[node.tagName]) {
          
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

  
  safeUrl(url) {
    const s = String(url || '').trim();
    return /^https?:\/\//i.test(s) ? s : '';
  },

  
  esc(str) {
    return String(str == null ? '' : str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  },

  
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

  
  unlockScroll() {
    const body = document.body;
    // 兼容历史上直接写 body.style.overflow 的弹窗：即使没记 scrollLocked 标记也要恢复滚动
    if (body.dataset.scrollLocked !== '1' && body.style.overflow !== 'hidden') return;
    body.dataset.scrollLocked = '0';
    body.style.overflow = '';
    body.style.paddingRight = '';
  },

  
  categoryInfo(id) {
    return this.categories.find(c => c.id === id) || { id, name: '未分类', icon: '', color: '#8b93a1' };
  },

  
  catColor(id) {
    const cat = this.categories.find(c => c.id === id);
    
    const color = String((cat && cat.color) || '');
    return /^#[0-9a-f]{6}$/i.test(color) ? color : '#8b93a1';
  },

  
  netdiskColor(name) {
    const found = this.netdisks.find(n => n.name === name);
    const color = String((found && found.color) || '');
    return /^#[0-9a-f]{6}$/i.test(color) ? color : '#8b93a1';
  },

  
  formatNum(n) {
    n = Number(n || 0);
    if (n >= 10000) return (n / 10000).toFixed(1).replace(/\.0$/, '') + '万';
    return String(n);
  },

  
  formatDate(iso) {
    if (!iso) return '—';
    const d = new Date(iso);
    if (isNaN(d.getTime())) return '—';
    const p = n => String(n).padStart(2, '0');
    return d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate());
  },

  
  coverOf(item) {
    return item.cover || this.defaultCover;
  },

  
  linksOf(item) {
    if (Array.isArray(item.links) && item.links.length) return item.links;
    
    if (item.link) {
      return [{ netdisk: item.netdisk || '其他网盘', link: item.link, code: item.code || '', size: item.size || '' }];
    }
    return [];
  },

  
  primaryLink(item) {
    return this.linksOf(item)[0] || { netdisk: '其他网盘', link: '', code: '', size: '' };
  },

  
  netdiskNames(item) {
    return this.linksOf(item).map(l => l.netdisk);
  },

  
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

  
  toast(message) {
    
    
    if (typeof message === 'string' && message.indexOf('被别人改过了') !== -1) return;
    const el = document.getElementById('toast');
    if (!el) return;
    el.textContent = message;
    el.classList.add('show');
    clearTimeout(this._toastTimer);
    this._toastTimer = setTimeout(() => el.classList.remove('show'), 2000);
  },

  

  
  
  renderGroupOptions(active = 'all') {
    const box = document.getElementById('groupSelect');
    if (!box) return;
    box.innerHTML = '<option value="all">全部分组</option>' +
      this.groups.map(g =>
        `<option value="${this.esc(g.id)}" ${active === g.id ? 'selected' : ''}>${this.esc(g.name)}</option>`
      ).join('');
  },

  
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

  
  renderNetdiskOptions(active = 'all') {
    const box = document.getElementById('netdiskSelect');
    if (!box) return;
    box.innerHTML = '<option value="all">全部网盘</option>' +
      this.netdisks.map(n =>
        `<option value="${this.esc(n.name)}" ${active === n.name ? 'selected' : ''}>${this.esc(n.name)}</option>`
      ).join('');
  },

  

  renderCard(item, keyword = '') {
    
    const tags = (item.tags || []).slice(0, 3).map(t => `<span>${this.esc(t)}</span>`).join('');

    
    
    const cat = this.categoryInfo(item.category);
    
    
    
    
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

  
  pageEpoch() {
    return (typeof window.PageEpoch === 'function') ? window.PageEpoch() : 0;
  },
  stillCurrent(ep) {
    return ep === this.pageEpoch();
  },

  
  scrollTop() {
    const reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    window.scrollTo({ top: 0, behavior: reduce ? 'auto' : 'smooth' });
  },

  

  
  currentTheme() {
    return document.documentElement.getAttribute('data-theme') === 'dark' ? 'dark' : 'light';
  },

  
  applyTheme(theme, opts) {
    const next = theme === 'dark' ? 'dark' : 'light';
    document.documentElement.setAttribute('data-theme', next);
    const persist = !opts || opts.persist !== false;
    if (persist) {
      
      try { localStorage.setItem('theme', next); } catch (e) {  }
    }
    this.syncThemeButton(next);
    return next;
  },

  
  syncThemeButton(theme) {
    const btn = document.getElementById('themeBtn');
    if (!btn) return;
    const dark = (theme || this.currentTheme()) === 'dark';
    btn.setAttribute('aria-checked', dark ? 'true' : 'false');
    btn.setAttribute('title', dark ? '切换到浅色模式' : '切换到深色模式');
  },

  
  toggleTheme() {
    return this.applyTheme(this.currentTheme() === 'dark' ? 'light' : 'dark');
  },

  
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

  
  renderRecent(words) {
    return `
      <div class="suggest-head"><span>最近搜索</span><button type="button" data-clear-recent>清空</button></div>` +
      words.map(w => `
      <button class="suggest-item" type="button" data-word="${this.esc(w)}">
        <span class="sicon">${this.icons.clock}</span>
        <span class="st">${this.esc(w)}</span>
      </button>`).join('');
  },

  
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

  
  renderEmpty(keyword, boxId = 'resourceGrid', opt = {}) {
    const grid = document.getElementById(boxId);
    if (!grid) return;

    const title = opt.title || '没有找到相关资源';
    const text = opt.text || (keyword
      ? '换个关键词试试，比如「PS」「4K」「教程」'
      : '当前筛选条件下暂无资源');
    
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

  

  renderModal(item) {
    
    this._detail = item;
    const cat = this.categoryInfo(item.category);
    const links = this.linksOf(item).filter(l => this.safeUrl(l.link));
    const primary = links[0] || {};

    
    const shareUrl = location.origin + '/list?open=' + encodeURIComponent(item.id);

    
    const chips = [
      `<span class="chip-sm"><i class="rdm-dot" style="background:${this.catColor(item.category)}"></i>${this.esc(cat.name)}</span>`,
      item.featured ? '<span class="chip-sm is-primary">站长精选</span>' : '',
      links.length > 1 ? `<span class="chip-sm is-primary">${links.length} 个网盘</span>` : ''
    ].filter(Boolean).join('');

    
    const meta = [
      primary.size ? `<li><span>大小</span><b>${this.esc(primary.size)}</b></li>` : '',
      item.version ? `<li><span>版本</span><b>${this.esc(item.version)}</b></li>` : '',
      `<li><span>更新</span><b>${this.formatDate(item.updatedAt || item.createdAt)}</b></li>`
    ].filter(Boolean).join('');

    const tags = (item.tags || []).slice(0, 6)
      .map(t => `<span>#${this.esc(t)}</span>`).join('');

    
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
              ? this.linkify(item.description)
              : '这条资源暂时没有填写介绍。'}</p>
          </div>
        </div>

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

  

  
  reportLinksOf(item) {
    return this.linksOf(item || this._detail || {})
      .filter(l => l && l.netdisk && this.safeUrl(l.link));
  },

  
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

  
  syncReportOptions() {
    const modal = document.getElementById('reportModal');
    if (!modal) return;
    modal.querySelectorAll('.report-opt').forEach(el => {
      const input = el.querySelector('input[type="radio"]');
      el.classList.toggle('is-on', !!(input && input.checked));
    });
  },

  
  renderReportOptions(links) {
    
    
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

  
  shortNetdisk(name) {
    const raw = String(name || '').trim();
    if (!raw) return '';
    const stripped = raw.replace(/(网盘|云盘)$/, '').replace(/盘$/, '').trim();
    return stripped.length >= 2 ? stripped : raw;
  },

  
  closeReport() {
    const modal = document.getElementById('reportModal');
    if (modal) modal.classList.remove('open');
    const detail = document.getElementById('modal');
    if (!detail || !detail.classList.contains('open')) this.unlockScroll();
    if (window.Layout && Layout.restoreFocus) Layout.restoreFocus();
  },

  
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
