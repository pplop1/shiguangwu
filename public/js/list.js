/* ============================================================
   list.js —— 资源列表页的逻辑
   一套代码服务两个独立页面：
     · /list      →「全部资源」（body[data-page="list"]）
     · /featured  →「精选资源」（body[data-page="featured"]，数据限定 featured=true）
   两页的 HTML 骨架、工具条、卡片、分页完全一致，只是取数条件不同。
   筛选条件会同步到网址上，可以直接复制给别人。
   ============================================================ */

const ListApp = {
  _loadSeq: 0,       // 列表请求序号：只认最后一次
  _detailSeq: 0,     // 详情请求序号：关闭/再点时丢弃旧响应
  mode: 'list',      // 'list' = 全部资源；'featured' = 精选页（init 时按 body 标记确定）
  state: {
    keyword: '',
    group: 'all',      // 分组筛选（分类的上一层）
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
    // 哪个页面：由 HTML 的 body[data-page] 决定（软导航时 router 会先写好）
    this.mode = document.body.dataset.page === 'featured' ? 'featured' : 'list';
    this.state.featured = this.mode === 'featured';

    // 中心要登录才能进：没登录直接送去登录页
    // ⚠️ 带上 next：分享链接 /list?open=xxx 在登录后才能回到原来那条资源，而不是一落地就丢了
    if (!API.userToken) {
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
    // 侧栏「分组」区块要等站点数据回来才知道有哪些分组（我的中心页不显示，见 layout.js 的页面判断）
    Layout.SIDE_GROUPS = this.site.groups || [];
    Layout.renderSideNav(this.mode);
    const siteName = this.site.siteName || '拾光坞';
    document.getElementById('siteName').textContent = siteName;

    this.pageSize = this.site.pageSize || 12;

    // 老分享链接 /r/:id 会 302 到 /list?open=xxx：进来先把那条资源的弹窗打开
    const openId = new URLSearchParams(location.search).get('open');

    // 支持用网址分享筛选条件，如 /list?category=movie&keyword=4K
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
    // 分组筛选：入口在左侧「分组」区块（点一下 = /list?group=xxx），工具栏只留分类/网盘/排序。
    // 这里保留下拉的绑定：万一以后又把「分组」下拉加回工具栏，直接就能用。
    const gsel = document.getElementById('groupSelect');
    if (gsel) gsel.addEventListener('change', e => {
      this.state.group = e.target.value || 'all';
      const cats = this.state.group === 'all'
        ? (this.site.categories || [])
        : (this.site.categories || []).filter(c => c.groupId === this.state.group);
      // 原来选的分类不在新分组里 → 自动退回「全部分类」，避免出现"空结果"的假故障
      if (this.state.category !== 'all' && !cats.some(c => c.id === this.state.category)) {
        this.state.category = 'all';
      }
      this.state.page = 1;
      UI.renderCategoryOptions(this.state.category, this.state.group);
      this.loadList();
    });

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

    // 侧栏「分组」：在原地换筛选，**不跳页面**（拦住 router.js 的软导航，
    // 否则 /list → /featured 会整页重绘、看起来像跳了一页）
    const sideHost = document.getElementById('sideNavHost');
    if (sideHost && !sideHost.dataset.groupBound) {
      sideHost.dataset.groupBound = '1';
      sideHost.addEventListener('click', e => {
        const a = e.target.closest('[data-group]');
        if (!a) return;
        e.preventDefault();
        e.stopPropagation();
        this.applyGroup(a.dataset.group);
      });
    }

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
        group: this.state.group === 'all' ? undefined : this.state.group,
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
        `共 ${data.total} 个${this.mode === 'featured' ? '精选' : '资源'} · 第 ${data.page} / ${data.totalPages} 页`;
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
  /**
   * 点侧栏分组：原地换筛选，不跳页面。
   * URL 只改查询串（由 loadList → writeUrlToAddress 负责），路径保持 /list 或 /featured。
   */
  applyGroup(gid) {
    const next = gid || 'all';
    if (next === this.state.group) return;
    this.state.group = next;
    const cats = next === 'all'
      ? (this.site.categories || [])
      : (this.site.categories || []).filter(c => c.groupId === next);
    // 原来选的分类不属于新分组 → 退回「全部分类」，避免出现空结果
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
    this.state.featured = this.mode === 'featured';   // 精选页永远是精选，不会被清掉
    this.state.page = 1;
    UI.renderGroupOptions('all');
    UI.renderCategoryOptions('all', 'all');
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

    // 视图模式（记住上次选择）
    const savedView = localStorage.getItem('view');
    if (savedView === 'list') {
      this.state.view = 'list';
      document.querySelectorAll('.view-btn').forEach(b => b.classList.toggle('active', b.dataset.view === 'list'));
      document.getElementById('resourceGrid').classList.add('list-view');
    }
  },

  /** 分类条件现在只有工具栏那一个下拉，这里把它的选中值刷成当前状态即可 */
  syncChips() {
    const gsel = document.getElementById('groupSelect');
    if (gsel) gsel.value = this.state.group;
    const sel = document.getElementById('categorySelect');
    if (sel) sel.value = this.state.category;
  },

  /* ============ 网址参数读写（方便分享筛选结果） ============ */
  readUrlFromAddress() {
    const params = new URLSearchParams(location.search);
    // 软导航时状态会保留，所以这里必须按 URL 全量重置，不能只在有值时覆盖
    this.state.keyword = params.get('keyword') || '';
    this.state.group = params.get('group') || 'all';
    this.state.category = params.get('category') || 'all';
    this.state.netdisk = params.get('netdisk') || 'all';
    this.state.sort = params.get('sort') || 'new';
    // 「精选」是独立页面，不再走网址参数
    this.state.featured = this.mode === 'featured';
    this.state.page = Math.max(1, Number(params.get('page')) || 1);
  },

  writeUrlToAddress() {
    const params = new URLSearchParams();
    if (this.state.keyword) params.set('keyword', this.state.keyword);
    if (this.state.group !== 'all') params.set('group', this.state.group);
    if (this.state.category !== 'all') params.set('category', this.state.category);
    if (this.state.netdisk !== 'all') params.set('netdisk', this.state.netdisk);
    if (this.state.sort !== 'new') params.set('sort', this.state.sort);
    if (this.state.page > 1) params.set('page', this.state.page);
    const qs = params.toString();
    // 路径沿用当前页面：/list 还是 /featured 由页面决定，这里只改查询串
    history.replaceState(null, '', qs ? location.pathname + '?' + qs : location.pathname);
    // 侧栏里的分组入口要跟着高亮（?group=xxx）
    if (typeof Layout !== 'undefined' && Layout.renderSideNav) Layout.renderSideNav(this.mode);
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
// 精选页复用同一套逻辑，只是取数条件是 featured=true
window.Pages.featured = ListApp;

document.addEventListener('DOMContentLoaded', () => ListApp.init());
