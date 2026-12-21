

const ListApp = {
  _loadSeq: 0,       
  _detailSeq: 0,     
  mode: 'list',      
  state: {
    keyword: '',
    group: 'all',      
    category: 'all',
    netdisk: 'all',
    sort: 'new',
    featured: false,
    page: 1,
    view: 'grid'
  },
  site: null,
  pageSize: 15,

  
  async init() {
    
    this.mode = document.body.dataset.page === 'featured' ? 'featured' : 'list';
    this.state.featured = this.mode === 'featured';

    
    
    if (API.loginRequired() && !API.userToken) {
      location.replace('/login?next=' + encodeURIComponent(location.pathname + location.search));
      return;
    }

    this.initTheme();
    Layout.render(this.mode);
    Layout.bindCommon();

    try {
      this.site = await API.getSite();
    } catch (err) {
      this.showFatal(err);
      return;
    }

    UI.setSiteInfo(this.site);
    // 设置可能刚被后台改过：拿到最新开关后再次确认是否必须登录
    if (API.loginRequired() && !API.userToken) {
      location.replace('/login?next=' + encodeURIComponent(location.pathname + location.search));
      return;
    }
    
    Layout.SIDE_GROUPS = this.site.groups || [];
    Layout.renderSideNav(this.mode);
    const siteName = this.site.siteName || '拾光坞';
    document.getElementById('siteName').textContent = siteName;

    this.pageSize = this.site.pageSize || 12;

    
    const openId = new URLSearchParams(location.search).get('open');

    
    this.readUrlFromAddress();

    UI.renderGroupOptions(this.state.group);
    UI.renderCategoryOptions(this.state.category, this.state.group);
    UI.renderNetdiskOptions(this.state.netdisk);

    Search.init();
    this.bindEvents();
    this.syncControls();
    this.loadList();
    if (openId) this.openDetail(openId);
  },

  
  initTheme() {
    const saved = localStorage.getItem('theme');
    const systemDark = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
    
    
    this.applyTheme(saved || (systemDark ? 'dark' : 'light'), { persist: !!saved });
  },

  applyTheme(theme, opts) {
    
    return UI.applyTheme(theme, opts);
  },

  
  bindEvents() {
    
    
    const gsel = document.getElementById('groupSelect');
    if (gsel) gsel.addEventListener('change', e => this.applyGroup(e.target.value));

    
    document.getElementById('categorySelect').addEventListener('change', e => {
      this.state.category = e.target.value || 'all';
      this.state.page = 1;
      this.syncChips();
      this.loadList();
    });

    
    document.getElementById('netdiskSelect').addEventListener('change', e => {
      this.state.netdisk = e.target.value;
      this.state.page = 1;
      this.loadList();
    });
    document.getElementById('sortSelect').addEventListener('change', e => {
      this.state.sort = e.target.value;
      this.state.page = 1;
      this.loadList();
    });

    
    document.getElementById('viewToggle').addEventListener('click', e => {
      const btn = e.target.closest('.view-btn');
      if (!btn) return;
      this.state.view = btn.dataset.view;
      document.querySelectorAll('.view-btn').forEach(b => b.classList.toggle('active', b === btn));
      document.getElementById('resourceGrid').classList.toggle('list-view', this.state.view === 'list');
      localStorage.setItem('view', this.state.view);
    });

    
    

    
    const gridEl = document.getElementById('resourceGrid');
    gridEl.addEventListener('click', e => {
      if (e.target.closest('[data-reset]')) return this.resetFilters();
      const card = e.target.closest('.card');
      if (card) this.openDetail(card.dataset.id);
    });
    
    gridEl.addEventListener('keydown', e => {
      if (e.key !== 'Enter' && e.key !== ' ' && e.key !== 'Spacebar') return;
      const card = e.target.closest('.card');
      if (!card) return;
      e.preventDefault();
      this.openDetail(card.dataset.id);
    });

    
    document.getElementById('pagination').addEventListener('click', e => {
      const btn = e.target.closest('.page-btn');
      if (!btn || btn.disabled) return;
      this.state.page = Number(btn.dataset.page);
      this.loadList();
      this.scrollTop();
    });

    document.getElementById('clearFilterBtn').addEventListener('click', () => {
      this.resetFilters();
      this.scrollTop();
    });

    
    const modal = document.getElementById('modal');
    modal.addEventListener('click', e => {
      if (e.target.closest('[data-close]') || e.target.closest('.modal-mask')) this.closeModal();
    });
    Layout.bindModalActions(info => this.syncCard(info));

    if (!this._docBound) {
      this._docBound = true;
      document.addEventListener('keydown', e => {
        if (e.key === 'Escape') { Search.close(); this.closeModal(); }
      });
    }
  },

  
  
  onSubmitSearch(keyword) {
    this.state.keyword = keyword;
    this.state.page = 1;
    this.syncControls();
    this.loadList();
    
  },

  
  onKeywordTyping(keyword) {
    if (keyword === this.state.keyword) return;
    this.state.keyword = keyword;
    this.state.page = 1;
    this.loadList();
  },

  onClearKeyword() {
    if (!this.state.keyword) return;
    this.state.keyword = '';
    this.state.page = 1;
    this.loadList();
  },

  
  async loadList() {
    const seq = ++this._loadSeq;
    
    const ep = UI.pageEpoch();
    UI.renderSkeleton(this.pageSize || 15);
    const gridEl = document.getElementById('resourceGrid');
    if (gridEl) gridEl.setAttribute('aria-busy', 'true');
    document.getElementById('resultCount').textContent = '正在加载…';
    document.getElementById('clearFilterBtn').hidden = !this.hasFilter();

    try {
      const data = await API.getResources({
        keyword: this.state.keyword,
        group: this.state.group === 'all' ? undefined : this.state.group,
        category: this.state.category,
        netdisk: this.state.netdisk,
        sort: this.state.sort,
        featured: this.state.featured ? 'true' : undefined,
        page: this.state.page,
        pageSize: this.pageSize
      });
      
      if (seq !== this._loadSeq || !UI.stillCurrent(ep)) return;

      if (!data.list.length) {
        UI.renderEmpty(this.state.keyword);
      } else {
        UI.renderList(data.list, this.state.keyword);
      }

      this.state.page = data.page;
      document.getElementById('resultCount').textContent =
        `共 ${data.total} 个${this.mode === 'featured' ? '精选' : '资源'} · 第 ${data.page} / ${data.totalPages} 页`;
      UI.renderPagination(data.page, data.totalPages);
      this.writeUrlToAddress();
      this.syncChips();
    } catch (err) {
      if (seq !== this._loadSeq || !UI.stillCurrent(ep)) return;
      if (err && err.status === 401 && API.loginRequired()) {
        location.replace('/login?next=' + encodeURIComponent(location.pathname + location.search));
        return;
      }
      document.getElementById('resourceGrid').innerHTML = `
        <div class="empty">
          <h3>数据加载失败</h3>
          <p>${UI.esc(err.message)}</p>
          <button class="btn btn-ghost btn-sm" type="button" onclick="ListApp.loadList()">重新加载</button>
        </div>`;
      document.getElementById('resultCount').textContent = '加载失败';
    }
  },

  
  async openDetail(id) {
    const seq = ++this._detailSeq;
    const ep = UI.pageEpoch();
    try {
      const item = await API.getResource(id);
      
      if (seq !== this._detailSeq || !UI.stillCurrent(ep)) return;
      document.getElementById('modalPanel').innerHTML = UI.renderModal(item);
      document.getElementById('modal').classList.add('open');
      UI.lockScroll();                       
      Layout.focusModal();                   
      API.addView(id).catch(() => {});
    } catch (err) {
      UI.toast(err.message);
    }
  },

  closeModal() {
    this._detailSeq += 1;                        
    const modal = document.getElementById('modal');
    if (modal) modal.classList.remove('open');
    UI.unlockScroll();
    Layout.restoreFocus();
  },

  
  destroy() {
    this._loadSeq += 1;
    this._detailSeq += 1;
    try { this.closeModal(); } catch (e) {  }
  },

  
  syncCard(info) {
    if (!info || !info.id || info.kind !== 'like') return;   
    const card = document.querySelector('#resourceGrid .card[data-id="' + CSS.escape(info.id) + '"]');
    if (!card) return;
    const meta = card.querySelector('.foot-meta[data-like-meta]');
    if (!meta) return;
    meta.classList.toggle('is-on', !!info.on);
    meta.title = info.on ? '你已点赞' : '点赞数';
    meta.innerHTML = UI.icons.heart + UI.formatNum(info.count);
  },

  
  
  applyGroup(gid) {
    const next = gid || 'all';
    if (next === this.state.group) return;
    this.state.group = next;
    const cats = next === 'all'
      ? (this.site.categories || [])
      : (this.site.categories || []).filter(c => c.groupId === next);
    
    if (this.state.category !== 'all' && !cats.some(c => c.id === this.state.category)) {
      this.state.category = 'all';
    }
    this.state.page = 1;
    UI.renderCategoryOptions(this.state.category, this.state.group);
    this.syncChips();
    this.loadList();
    this.scrollTop();
  },

  hasFilter() {
    return !!this.state.keyword || this.state.group !== 'all'
      || this.state.category !== 'all' || this.state.netdisk !== 'all';
  },

  resetFilters() {
    this.state.keyword = '';
    this.state.group = 'all';
    this.state.category = 'all';
    this.state.netdisk = 'all';
    this.state.sort = 'new';
    this.state.featured = this.mode === 'featured';   
    this.state.page = 1;
    UI.renderGroupOptions('all');
    UI.renderCategoryOptions('all', 'all');
    this.syncControls();
    this.loadList();
  },

  
  syncControls() {
    const input = document.getElementById('searchInput');
    if (input) {
      input.value = this.state.keyword;
      const clearBtn = document.getElementById('searchClear');
      if (clearBtn) clearBtn.hidden = !this.state.keyword;
    }
    document.getElementById('netdiskSelect').value = this.state.netdisk;
    document.getElementById('sortSelect').value = this.state.sort;
    this.syncChips();

    
    const savedView = localStorage.getItem('view');
    if (savedView === 'list') {
      this.state.view = 'list';
      document.querySelectorAll('.view-btn').forEach(b => b.classList.toggle('active', b.dataset.view === 'list'));
      document.getElementById('resourceGrid').classList.add('list-view');
    }
  },

  
  syncChips() {
    const gsel = document.getElementById('groupSelect');
    if (gsel) gsel.value = this.state.group;
    const sel = document.getElementById('categorySelect');
    if (sel) sel.value = this.state.category;
  },

  
  readUrlFromAddress() {
    const params = new URLSearchParams(location.search);
    
    this.state.keyword = params.get('keyword') || '';
    
    
    this.state.group = 'all';
    this.state.category = params.get('category') || 'all';
    this.state.netdisk = params.get('netdisk') || 'all';
    this.state.sort = params.get('sort') || 'new';
    
    this.state.featured = this.mode === 'featured';
    this.state.page = Math.max(1, Number(params.get('page')) || 1);
  },

  writeUrlToAddress() {
    const params = new URLSearchParams();
    if (this.state.keyword) params.set('keyword', this.state.keyword);
    
    if (this.state.category !== 'all') params.set('category', this.state.category);
    if (this.state.netdisk !== 'all') params.set('netdisk', this.state.netdisk);
    if (this.state.sort !== 'new') params.set('sort', this.state.sort);
    if (this.state.page > 1) params.set('page', this.state.page);
    const qs = params.toString();
    
    history.replaceState(null, '', qs ? location.pathname + '?' + qs : location.pathname);
  },

  scrollTop() {
    UI.scrollTop();
  },

  showFatal(err) {
    document.getElementById('resourceGrid').innerHTML = `
      <div class="empty">
        <h3>连接不上后端服务</h3>
        <p>请先双击项目根目录的「start.bat」，或在命令行执行：<code>node server/server.js</code></p>
        <p class="text-sm" style="margin-top:10px">错误信息：${UI.esc(err.message)}</p>
        <button class="btn btn-ghost btn-sm" type="button" onclick="location.reload()">重新连接</button>
      </div>`;
    document.getElementById('resultCount').textContent = '服务未连接';
  }
};

window.ListApp = ListApp;
window.Pages = window.Pages || {};
window.Pages.list = ListApp;

window.Pages.featured = ListApp;

document.addEventListener('DOMContentLoaded', () => ListApp.init());
