/* ============================================================
   group.js —— 分组独立页面的逻辑（/group/<分组id>）
   「分组」是侧栏二级菜单里的独立页面（每个分组一个网址），
   与「全部资源 /list」「精选 /featured」互不共用：
     · 筛选器是这里新写的一套（gCatSelect / gDiskSelect / gSortSelect），
       刻意没有「分组」选项 —— 已经在分组页里了，再选分组就乱套；
     · 全部资源 / 精选页的筛选器在 list.js 里，两边互不干扰。
   数据固定按当前分组取（服务端 /api/resources?group=<id>）。
   ============================================================ */

const GroupApp = {
  _loadSeq: 0,       // 列表请求序号：只认最后一次
  _detailSeq: 0,     // 详情请求序号：关闭/再点时丢弃旧响应
  _docBound: false,  // 文档级事件只绑一次（软导航回到本页时不叠加）
  gid: '',           // 当前分组 id（从网址 /group/<id> 解析）
  group: null,       // 当前分组对象（含 name；找不到 = 分组已被删）
  state: {
    keyword: '',
    category: 'all',   // 只会在本分组的分类里选
    netdisk: 'all',
    sort: 'new',
    page: 1,
    view: 'grid'
  },
  site: null,
  pageSize: 15,

  /* ============ 启动 ============ */
  async init() {
    // 分组 id 在网址路径里：/group/<id>（服务端对中文 id 做过解码）
    this.gid = decodeURIComponent((location.pathname.match(/^\/group\/([^/]+)/) || [,''])[1] || '');

    // 分组页和中心一样要登录才能进
    if (!API.userToken) {
      location.replace('/login?next=' + encodeURIComponent(location.pathname + location.search));
      return;
    }

    this.initTheme();
    Layout.render('group');
    Layout.bindCommon();

    try {
      this.site = await API.getSite();
    } catch (err) {
      this.showFatal(err);
      return;
    }

    UI.setSiteInfo(this.site);
    this.group = (this.site.groups || []).find(g => g.id === this.gid) || null;
    // 分组不存在（被删了 / 网址写错）：回「全部资源」，不停留在坏页面
    if (!this.group) { location.replace('/list'); return; }

    // 侧栏「分组」区块的数据 + 高亮当前分组（renderSideNav 按 /group/<id> 识别）
    Layout.SIDE_GROUPS = this.site.groups || [];
    Layout.renderSideNav('group');
    document.getElementById('siteName').textContent = this.site.siteName || '拾光坞';

    this.pageSize = this.site.pageSize || 12;

    // 页头：分组名 + 说明
    const cats = (this.site.categories || []).filter(c => c.groupId === this.gid);
    document.getElementById('pageTitle').textContent = this.group.name;
    document.getElementById('pageDesc').textContent = cats.length
      ? '「' + this.group.name + '」下的全部资源，可以用下面的分类、网盘继续筛选'
      : '「' + this.group.name + '」下还没有分类，先在后台「分组管理」里给这个分组添加分类，再往里加资源';

    // 老分享链接 /group/<id>?open=xxx：进来先把那条资源的弹窗打开
    const openId = new URLSearchParams(location.search).get('open');

    // 支持用网址分享筛选条件，如 /group/game?category=xxx&sort=hot
    this.readUrlFromAddress();

    this.renderFilters();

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
    // 手动选过就沿用（并保留已存的值）；没选过则跟随系统，且不写 localStorage ——
    // 否则「跟随系统」会在第一次访问时就被固化成固定主题。
    this.applyTheme(saved || (systemDark ? 'dark' : 'light'), { persist: !!saved });
  },

  applyTheme(theme, opts) {
    // 统一走 UI.applyTheme：同一个入口，顺带同步顶栏按钮的 aria / title
    return UI.applyTheme(theme, opts);
  },

  /* ============ 筛选器渲染（分组页自己的一套，不借用 list 的） ============ */
  renderFilters() {
    // 分类：只列「当前分组」下的分类 —— 分组页里不该看到别的组的分类
    const cats = (this.site.categories || []).filter(c => c.groupId === this.gid);
    const catSel = document.getElementById('gCatSelect');
    catSel.innerHTML = '<option value="all">全部分类</option>' + cats.map(c =>
      `<option value="${UI.esc(c.id)}">${UI.esc(c.name)}</option>`).join('');

    // 网盘
    const diskSel = document.getElementById('gDiskSelect');
    diskSel.innerHTML = '<option value="all">全部网盘</option>' + (this.site.netdisks || []).map(n =>
      `<option value="${UI.esc(n.name)}">${UI.esc(n.name)}</option>`).join('');
  },

  /* ============ 事件绑定 ============ */
  bindEvents() {
    // 分类筛选
    document.getElementById('gCatSelect').addEventListener('change', e => {
      this.state.category = e.target.value || 'all';
      this.state.page = 1;
      this.loadList();
    });

    // 网盘筛选 / 排序
    document.getElementById('gDiskSelect').addEventListener('change', e => {
      this.state.netdisk = e.target.value;
      this.state.page = 1;
      this.loadList();
    });
    document.getElementById('gSortSelect').addEventListener('change', e => {
      this.state.sort = e.target.value;
      this.state.page = 1;
      this.loadList();
    });

    // 网格 / 列表视图
    document.getElementById('gViewToggle').addEventListener('click', e => {
      const btn = e.target.closest('.view-btn');
      if (!btn) return;
      this.state.view = btn.dataset.view;
      document.querySelectorAll('#gViewToggle .view-btn').forEach(b => b.classList.toggle('active', b === btn));
      document.getElementById('resourceGrid').classList.toggle('list-view', this.state.view === 'list');
      localStorage.setItem('view', this.state.view);
    });

    // 点卡片开详情；点「清除筛选」重置
    const gridEl = document.getElementById('resourceGrid');
    gridEl.addEventListener('click', e => {
      if (e.target.closest('[data-reset]')) return this.resetFilters();
      const card = e.target.closest('.card');
      if (card) this.openDetail(card.dataset.id);
    });
    // 键盘：卡片可聚焦，Enter / 空格打开详情
    gridEl.addEventListener('keydown', e => {
      if (e.key !== 'Enter' && e.key !== ' ' && e.key !== 'Spacebar') return;
      const card = e.target.closest('.card');
      if (!card) return;
      e.preventDefault();
      this.openDetail(card.dataset.id);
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

  /* ============ 加载资源列表 ============ */
  async loadList() {
    const seq = ++this._loadSeq;
    const ep = UI.pageEpoch();      // 切页后回来的响应要丢掉（见 router.js）
    UI.renderSkeleton(this.pageSize || 15);
    const gridEl = document.getElementById('resourceGrid');
    if (gridEl) gridEl.setAttribute('aria-busy', 'true');
    document.getElementById('resultCount').textContent = '正在加载…';
    document.getElementById('clearFilterBtn').hidden = !this.hasFilter();

    try {
      // 分组由网址决定，永远传当前 gid；分类 / 网盘 / 排序来自分组页自己的筛选器
      const data = await API.getResources({
        keyword: this.state.keyword,
        group: this.gid,
        category: this.state.category,
        netdisk: this.state.netdisk,
        sort: this.state.sort,
        page: this.state.page,
        pageSize: this.pageSize
      });
      // 期间用户又改了筛选/翻了页，或者已经切到别的页面了：这份响应已经过期，直接丢掉
      if (seq !== this._loadSeq || !UI.stillCurrent(ep)) return;

      if (!data.list.length) {
        UI.renderEmpty(this.state.keyword);
      } else {
        UI.renderList(data.list, this.state.keyword);
      }

      this.state.page = data.page;
      document.getElementById('resultCount').textContent =
        `共 ${data.total} 个资源 · 第 ${data.page} / ${data.totalPages} 页`;
      UI.renderPagination(data.page, data.totalPages);
      this.writeUrlToAddress();
    } catch (err) {
      if (seq !== this._loadSeq || !UI.stillCurrent(ep)) return;
      document.getElementById('resourceGrid').innerHTML = `
        <div class="empty">
          <h3>数据加载失败</h3>
          <p>${UI.esc(err.message)}</p>
          <button class="btn btn-ghost btn-sm" type="button" onclick="GroupApp.loadList()">重新加载</button>
        </div>`;
      document.getElementById('resultCount').textContent = '加载失败';
    }
  },

  /* ============ 详情 / 弹窗 ============ */
  async openDetail(id) {
    const seq = ++this._detailSeq;
    const ep = UI.pageEpoch();
    try {
      const item = await API.getResource(id);
      // 已经关了 / 又点了别的卡片 / 已经切到别的页面 → 丢弃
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

  /** 离开本页时由 router 调用：让在飞的请求与弹窗失效，避免串到新页面 */
  destroy() {
    this._loadSeq += 1;
    this._detailSeq += 1;
    try { this.closeModal(); } catch (e) { /* ignore */ }
  },

  /** 点赞后就地更新那张卡片（不重排列表，所以背后不会闪） */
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

  /* ============ 筛选状态 ============ */
  hasFilter() {
    return !!this.state.keyword || this.state.category !== 'all' || this.state.netdisk !== 'all';
  },

  resetFilters() {
    this.state.keyword = '';
    this.state.category = 'all';
    this.state.netdisk = 'all';
    this.state.sort = 'new';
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
    document.getElementById('gCatSelect').value = this.state.category;
    document.getElementById('gDiskSelect').value = this.state.netdisk;
    document.getElementById('gSortSelect').value = this.state.sort;

    // 视图模式（记住上次选择）
    const savedView = localStorage.getItem('view');
    if (savedView === 'list') {
      this.state.view = 'list';
      document.querySelectorAll('#gViewToggle .view-btn').forEach(b => b.classList.toggle('active', b.dataset.view === 'list'));
      document.getElementById('resourceGrid').classList.add('list-view');
    }
  },

  /* ============ 网址参数读写（方便分享筛选结果；分组本身在路径里，不进参数） ============ */
  readUrlFromAddress() {
    const params = new URLSearchParams(location.search);
    // 软导航时状态会保留，所以这里必须按 URL 全量重置，不能只在有值时覆盖
    this.state.keyword = params.get('keyword') || '';
    this.state.category = params.get('category') || 'all';
    // 网址带了个不属于本分组的分类（旧链接 / 手改）→ 退回「全部分类」，避免空结果的假故障
    const cats = (this.site.categories || []).filter(c => c.groupId === this.gid);
    if (this.state.category !== 'all' && !cats.some(c => c.id === this.state.category)) {
      this.state.category = 'all';
    }
    this.state.netdisk = params.get('netdisk') || 'all';
    this.state.sort = params.get('sort') || 'new';
    this.state.page = Math.max(1, Number(params.get('page')) || 1);
  },

  writeUrlToAddress() {
    const params = new URLSearchParams();
    if (this.state.category !== 'all') params.set('category', this.state.category);
    if (this.state.netdisk !== 'all') params.set('netdisk', this.state.netdisk);
    if (this.state.sort !== 'new') params.set('sort', this.state.sort);
    if (this.state.page > 1) params.set('page', this.state.page);
    const qs = params.toString();
    // 路径保持 /group/<id>，只改查询串
    history.replaceState(null, '', location.pathname + (qs ? '?' + qs : ''));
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

window.GroupApp = GroupApp;
window.Pages = window.Pages || {};
window.Pages.group = GroupApp;

document.addEventListener('DOMContentLoaded', () => GroupApp.init());
