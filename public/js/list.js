/* ============================================================
   list.js —— 「全部资源」页的逻辑
   这里才是完整的资源库：搜索、分类/网盘筛选、排序、翻页、双视图。
   筛选条件会同步到网址上，可以直接复制给别人。
   ============================================================ */

const ListApp = {
  _loadSeq: 0,       // 列表请求序号：只认最后一次
  _detailSeq: 0,     // 详情请求序号：关闭/再点时丢弃旧响应
  state: {
    keyword: '',
    category: 'all',
    netdisk: 'all',
    sort: 'new',
    featured: false,
    page: 1,
    view: 'grid'
  },
  site: null,
  pageSize: 15,

  /* ============ 启动 ============ */
  async init() {
    // 资源中心要登录才能进：没登录直接送去登录页
    // ⚠️ 带上 next：分享链接 /list?open=xxx 在登录后才能回到原来那条资源，而不是一落地就丢了
    if (!API.userToken) {
      location.replace('/login?next=' + encodeURIComponent(location.pathname + location.search));
      return;
    }

    this.initTheme();
    Layout.render('list');
    Layout.bindCommon();

    try {
      this.site = await API.getSite();
    } catch (err) {
      this.showFatal(err);
      return;
    }

    UI.setSiteInfo(this.site);
    const siteName = this.site.siteName || '拾光坞';
    document.getElementById('siteName').textContent = siteName;

    this.pageSize = this.site.pageSize || 12;

    // 老分享链接 /r/:id 会 302 到 /list?open=xxx：进来先把那条资源的弹窗打开
    const openId = new URLSearchParams(location.search).get('open');

    // 支持用网址分享筛选条件，如 /list?category=movie&keyword=4K
    this.readUrlFromAddress();

    UI.renderNetdiskOptions(this.state.netdisk);
    UI.renderCategoryOptions(this.state.category);

    Search.init();
    this.bindEvents();
    this.syncControls();
    this.loadList();
    if (openId) this.openDetail(openId);
  },

  /* ============ 主题 ============ */
  initTheme() {
    const saved = localStorage.getItem('theme');
    const systemDark = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
    this.applyTheme(saved || (systemDark ? 'dark' : 'light'));
  },

  applyTheme(theme) {
    document.documentElement.setAttribute('data-theme', theme);
    localStorage.setItem('theme', theme);
  },

  /* ============ 事件绑定 ============ */
  bindEvents() {
    // 分类胶囊

    // 分类筛选下拉：与顶部胶囊是同一个筛选条件，改哪个另一边都会跟着变
    document.getElementById('categorySelect').addEventListener('change', e => {
      this.state.category = e.target.value || 'all';
      this.state.page = 1;
      this.syncChips();
      this.loadList();
    });

    // 网盘筛选 / 排序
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

    // 网格 / 列表视图
    document.getElementById('viewToggle').addEventListener('click', e => {
      const btn = e.target.closest('.view-btn');
      if (!btn) return;
      this.state.view = btn.dataset.view;
      document.querySelectorAll('.view-btn').forEach(b => b.classList.toggle('active', b === btn));
      document.getElementById('resourceGrid').classList.toggle('list-view', this.state.view === 'list');
      localStorage.setItem('view', this.state.view);
    });

    // 点卡片开详情；点「清除筛选」重置
    document.getElementById('resourceGrid').addEventListener('click', e => {
      if (e.target.closest('[data-reset]')) return this.resetFilters();
      const card = e.target.closest('.card');
      if (card) this.openDetail(card.dataset.id);
    });

    // 分页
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

    // 弹窗：关闭由本页处理；复制 / 点赞 / 收藏交给 Layout 的统一实现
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

  /* ============ 搜索框回调（由 search.js 调用） ============ */
  /** 已经在「全部资源」页，回车就直接原地搜 */
  onSubmitSearch(keyword) {
    this.state.keyword = keyword;
    this.state.page = 1;
    this.syncControls();
    this.loadList();
    // 关键词同步进网址由 search.js 的 submit() 统一处理，这里不用再写一遍
  },

  /** 打字停顿后自动筛列表 */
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

  /* ============ 加载资源列表 ============ */
  async loadList() {
    const seq = ++this._loadSeq;
    UI.renderSkeleton(this.pageSize || 15);
    document.getElementById('resultCount').textContent = '正在加载…';
    document.getElementById('clearFilterBtn').hidden = !this.hasFilter();

    try {
      const data = await API.getResources({
        keyword: this.state.keyword,
        category: this.state.category,
        netdisk: this.state.netdisk,
        sort: this.state.sort,
        featured: this.state.featured ? 'true' : undefined,
        page: this.state.page,
        pageSize: this.pageSize
      });
      // 期间用户又改了筛选/翻了页：这份响应已经过期，直接丢掉
      if (seq !== this._loadSeq) return;

      if (!data.list.length) {
        UI.renderEmpty(this.state.keyword);
      } else {
        UI.renderList(data.list, this.state.keyword);
      }

      this.state.page = data.page;
      document.getElementById('resultCount').textContent =
        `共 ${data.total} 个${this.state.featured ? '精选' : '资源'} · 第 ${data.page} / ${data.totalPages} 页`;
      UI.renderPagination(data.page, data.totalPages);
      this.writeUrlToAddress();
      this.syncChips();
    } catch (err) {
      if (seq !== this._loadSeq) return;
      document.getElementById('resourceGrid').innerHTML = `
        <div class="empty">
          <h3>数据加载失败</h3>
          <p>${UI.esc(err.message)}</p>
          <button class="btn btn-ghost btn-sm" type="button" onclick="ListApp.loadList()">重新加载</button>
        </div>`;
      document.getElementById('resultCount').textContent = '加载失败';
    }
  },

  /* ============ 详情 / 弹窗 ============ */
  async openDetail(id) {
    const seq = ++this._detailSeq;
    try {
      const item = await API.getResource(id);
      if (seq !== this._detailSeq) return;      // 已经关了 / 又点了别的卡片
      document.getElementById('modalPanel').innerHTML = UI.renderModal(item);
      document.getElementById('modal').classList.add('open');
      UI.lockScroll();                       // 带滚动条占位，页面不会重排
      Layout.focusModal();                   // 无障碍：焦点进弹窗
      API.addView(id).catch(() => {});
    } catch (err) {
      UI.toast(err.message);
    }
  },

  closeModal() {
    this._detailSeq += 1;                        // 让还在飞的详情请求作废
    const modal = document.getElementById('modal');
    if (modal) modal.classList.remove('open');
    UI.unlockScroll();
    Layout.restoreFocus();
  },

  /**
   * 点赞后就地更新那张卡片（不重排列表，所以背后不会闪）
   * @param {Object} info { id, kind, on, count }
   */
  syncCard(info) {
    if (!info || !info.id || info.kind !== 'like') return;   // 卡片上只展示点赞
    const card = document.querySelector('#resourceGrid .card[data-id="' + CSS.escape(info.id) + '"]');
    if (!card) return;
    const meta = card.querySelector('.foot-meta[data-like-meta]');
    if (!meta) return;
    meta.classList.toggle('is-on', !!info.on);
    meta.title = info.on ? '你已点赞' : '点赞数';
    meta.innerHTML = UI.icons.heart + UI.formatNum(info.count);
  },

  /* ============ 筛选状态 ============ */
  hasFilter() {
    return !!this.state.keyword || this.state.category !== 'all'
      || this.state.netdisk !== 'all' || this.state.featured;
  },

  resetFilters() {
    this.state.keyword = '';
    this.state.category = 'all';
    this.state.netdisk = 'all';
    this.state.sort = 'new';
    this.state.featured = false;
    this.state.page = 1;
    this.syncControls();
    this.loadList();
  },

  /** 把状态同步到界面控件上 */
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
    this.syncFeaturedChrome();

    // 视图模式（记住上次选择）
    const savedView = localStorage.getItem('view');
    if (savedView === 'list') {
      this.state.view = 'list';
      document.querySelectorAll('.view-btn').forEach(b => b.classList.toggle('active', b.dataset.view === 'list'));
      document.getElementById('resourceGrid').classList.add('list-view');
    }
  },

  /** 精选视图：页头文案 + 金色状态，和侧栏子项保持一致 */
  syncFeaturedChrome() {
    const featured = !!this.state.featured;
    const page = document.querySelector('main.page');
    if (page) page.classList.toggle('is-featured', featured);
    const title = document.querySelector('.page-title');
    if (title) title.textContent = featured ? '精选资源' : '全部资源';
    const desc = document.querySelector('.page-desc');
    if (desc) {
      desc.textContent = featured
        ? '站长从全部资源里挑出的高质量条目，少而精，值得优先打开'
        : '搜索、按分类或网盘筛选，也可以用下面的排序换个角度看';
    }
  },

  /** 分类条件现在只有工具栏那一个下拉，这里把它的选中值刷成当前状态即可 */
  syncChips() {
    const sel = document.getElementById('categorySelect');
    if (sel) sel.value = this.state.category;
  },

  /* ============ 网址参数读写（方便分享筛选结果） ============ */
  readUrlFromAddress() {
    const params = new URLSearchParams(location.search);
    // 软导航时状态会保留，所以这里必须按 URL 全量重置，不能只在有值时覆盖
    this.state.keyword = params.get('keyword') || '';
    this.state.category = params.get('category') || 'all';
    this.state.netdisk = params.get('netdisk') || 'all';
    this.state.sort = params.get('sort') || 'new';
    this.state.featured = params.get('featured') === '1' || params.get('featured') === 'true';
    this.state.page = Math.max(1, Number(params.get('page')) || 1);
  },

  writeUrlToAddress() {
    const params = new URLSearchParams();
    if (this.state.keyword) params.set('keyword', this.state.keyword);
    if (this.state.category !== 'all') params.set('category', this.state.category);
    if (this.state.netdisk !== 'all') params.set('netdisk', this.state.netdisk);
    if (this.state.sort !== 'new') params.set('sort', this.state.sort);
    if (this.state.featured) params.set('featured', '1');
    if (this.state.page > 1) params.set('page', this.state.page);
    const qs = params.toString();
    history.replaceState(null, '', qs ? location.pathname + '?' + qs : location.pathname);
    // 精选开关也会影响侧栏选中态，地址更新后同步一次
    if (typeof Layout !== 'undefined' && Layout.renderSideNav) Layout.renderSideNav('list');
  },

  scrollTop() {
    window.scrollTo({ top: 0, behavior: 'smooth' });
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

document.addEventListener('DOMContentLoaded', () => ListApp.init());
