/* ============================================================
   layout.js —— 三个页面共用的「骨架」
   顶栏（导航 + 搜索框）、页脚、详情弹窗、轻提示都在这里生成。
   这样首页 / 全部资源 / 资源分类三个页面就不用各贴一遍了，
   想改导航或页脚，只改这一个文件即可。
   ============================================================ */

const Layout = {
  /* 导航项：想加/改导航，改这个数组就行（左侧竖排菜单）。
     href 用「干净网址」（不带 .html 后缀），地址栏看着简洁，分享出去也好记。
     服务端 server/server.js 里的 PAGES 对照表负责把 /list 映射到 list.html */
  NAV: [
    {
      key: 'home', href: '/', label: '首页',
      icon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4.2 10.4 12 4.2l7.8 6.2"/><path d="M6.4 9.4V19a1.2 1.2 0 0 0 1.2 1.2h8.8a1.2 1.2 0 0 0 1.2-1.2V9.4"/></svg>'
    },
    {
      key: 'list', href: '/list', label: '全部资源', group: '中心',
      icon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3.6" y="3.6" width="7" height="7" rx="1.5"/><rect x="13.4" y="3.6" width="7" height="7" rx="1.5"/><rect x="3.6" y="13.4" width="7" height="7" rx="1.5"/><rect x="13.4" y="13.4" width="7" height="7" rx="1.5"/></svg>'
    },
    {
      // 精选是独立页面（/featured），不再挂在「全部资源」下面当子项
      key: 'featured', href: '/featured', label: '精选', group: '中心',
      icon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3.8l2.5 5.1 5.6.8-4.05 3.95.96 5.58L12 16.6l-5.01 2.63.96-5.58L3.9 9.7l5.6-.8z"/></svg>'
    },
    {
      // bottom: true —— 不进「中心」那一组，单独钉在侧栏最下方（层级更清楚）
      key: 'my', href: '/my', label: '我的中心', bottom: true,
      icon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="8.4" r="3.6"/><path d="M4.8 20c0-3.6 3.2-5.6 7.2-5.6s7.2 2 7.2 5.6"/></svg>'
    },
  ],

  /**
   * 渲染整个页面骨架
   * @param {string} current 当前页面的 key（home / list），用来高亮左侧导航
   * @param {object} opt     { wide: 是否用更宽的容器（列表页用） }
   */
  render(current, opt = {}) {
    const first = !document.querySelector('.topbar');
    this.renderTopbar(current);
    this.renderSideNav(current);
    this.renderFooter();
    this.renderModal();
    this.renderUserModals();
    this.renderToast();
    this.renderReportModal();
    document.body.classList.toggle('has-side-nav', !!document.querySelector('.site-side'));
    document.body.classList.toggle('wide-page', !!opt.wide);
    // 只有首次进站才初始化用户态；软导航时顶栏/弹窗都是同一份 DOM，不重复绑定
    if (first && typeof User !== 'undefined' && User.init) User.init();
  },

  /* 侧栏「分组」区块的数据（分组 → 分类 → 资源 的第一层）。
     由 list.js 在拿到 /api/site 后塞进来；只有「全部资源 / 精选」两页会用到。 */
  SIDE_GROUPS: [],

  /* ---------------- 左侧竖列：放「中心」的二级菜单 ----------------
     一级（首页 / 中心）在顶栏，二级（全部资源 / 精选）在这里，
     再下面是「分组」这一段 —— 每个分组都是独立页面（/group/<id>），
     「我的中心」不属于这些组，单独钉在侧栏最下方。

     ⚠️ 分组只属于「中心」这几个页面：别的页面（比如我的中心）
        侧栏里不该出现分组，所以下面用 onCenterPage 卡了一道。 */
  renderSideNav(current) {
    const host = document.getElementById('sideNavHost');
    if (!host) return;
    // 这个页面有左侧二级菜单（只有中心那几个页面有）——
    // 给 body 打个标记，页脚对齐等样式只对这些页面生效（首页没有左栏，就不该缩进）
    document.body.classList.add('has-side-nav');

    const onCenterPage = current === 'list' || current === 'featured' || current === 'group';
    const groups = onCenterPage
      ? ((this.SIDE_GROUPS && this.SIDE_GROUPS.length)
        ? this.SIDE_GROUPS
        : ((typeof UI !== 'undefined' && UI.groups) || []))
      : [];
    const groupsKey = groups.map(g => g.id).join(',');
    // 分组页（/group/<id>）：高亮网址里那个分组；全部资源/精选页正常高亮页面项
    // （这两页用工具栏的分组下拉原地筛内容，不产生 ?group= 网址，也不再跟侧栏选中态挂钩）
    const activeGroup = current === 'group'
      ? decodeURIComponent((location.pathname.match(/^\/group\/([^/]+)/) || [,''])[1] || '')
      : '';
    // ⚠️ 选中态互斥：分组页只高亮分组项；列表页只高亮页面项，绝不双高亮。
    const groupFilterOn = current === 'group';
    const isActiveItem = item => !!item && item.key === current && !groupFilterOn;

    const existing = host.querySelector('.side-nav');
    const renderedGroups = existing ? existing.querySelectorAll('[data-group]').length : -1;
    if (existing && existing.dataset.groups === groupsKey && renderedGroups === groups.length) {
      existing.querySelectorAll('.nav-link').forEach(a => {
        const gid = a.dataset.group;
        const item = this.NAV.find(n => n.href === a.getAttribute('href'));
        const active = gid ? (gid === activeGroup) : isActiveItem(item);
        a.classList.toggle('active', active);
        if (active) a.setAttribute('aria-current', 'page');
        else a.removeAttribute('aria-current');
      });
      return;
    }
    if (existing) existing.remove();      // 分组列表变了 / 换了页面 → 整体重画

    const sub = this.NAV.filter(item => item.group);
    // 「我的中心」这类 bottom 项不进上面的分组，单独放在菜单最下方
    const bottom = this.NAV.filter(item => item.bottom);
    const link = (item, sizeClass) => {
      const active = isActiveItem(item);
      return `<a class="nav-link ${sizeClass || ''} ${active ? 'active' : ''}" href="${item.href}"
        ${active ? 'aria-current="page"' : ''}>
        <span class="nav-icon" aria-hidden="true">${item.icon}</span>
        <span class="nav-label">${item.label}</span>
      </a>`;
    };
    // 分组项：图标统一用一个「盒子」，和页面区分开
    const groupIcon = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3.6 7.2a1.7 1.7 0 0 1 1.7-1.7h3.3l1.7 1.9h7.7a1.7 1.7 0 0 1 1.7 1.7v7.2a1.7 1.7 0 0 1-1.7 1.7H5.3a1.7 1.7 0 0 1-1.7-1.7z"/></svg>';
    // 每个分组都是独立页面：链接固定指向 /group/<id>，在哪一页点都一样

    host.innerHTML = `
    <nav class="side-nav" aria-label="中心" data-groups="${groupsKey}">
      <span class="side-nav-head">中心</span>
      ${sub.map(item => link(item)).join('')}
      ${groups.length ? `
      <span class="side-nav-head side-nav-head-sub">分组</span>
      ${groups.map(g => {
        const active = g.id === activeGroup;
        return `<a class="nav-link nav-group-link ${active ? 'active' : ''}"
          href="/group/${encodeURIComponent(g.id)}" data-group="${g.id}"
          ${active ? 'aria-current="page"' : ''}>
          <span class="nav-icon" aria-hidden="true">${groupIcon}</span>
          <span class="nav-label">${UI.esc(g.name)}</span>
        </a>`;
      }).join('')}` : ''}
      ${bottom.length ? `<div class="nav-bottom">${bottom.map(item => link(item)).join('')}</div>` : ''}
    </nav>`;
  },

  /* ---------------- 顶栏（导航已移到左侧竖排菜单，这里只放站名 / 搜索 / 账号 / 主题） ---------------- */
  renderTopbar(current) {
    const existing = document.querySelector('.topbar');
    if (existing) {
      existing.classList.toggle('on-home', current === 'home');
      existing.querySelectorAll('.top-link').forEach(a => {
        const href = a.getAttribute('href');
        const active = (current === 'home' && href === '/') || (current !== 'home' && href === '/list');
        a.classList.toggle('active', active);
        if (active) a.setAttribute('aria-current', 'page');
        else a.removeAttribute('aria-current');
      });
      return;
    }
    const host = document.getElementById('topbarHost');
    if (!host) return;

    host.outerHTML = `
  <header class="topbar ${current === 'home' ? 'on-home' : ''}">
    <div class="container topbar-inner">
      <a class="brand" href="/">
        <span class="brand-mark" id="brandMark" aria-hidden="true">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"
               stroke-linecap="round" stroke-linejoin="round">
            <path d="M4 7.5 12 3.2l8 4.3-8 4.3z" />
            <path d="M4 12.6 12 16.9l8-4.3" />
          </svg>
        </span>
        <span class="brand-name" id="siteName" data-site-name>拾光坞</span>
      </a>

      <!-- 一级导航：首页 + 中心 -->
      <nav class="top-nav">
        <a class="top-link ${current === 'home' ? 'active' : ''}" href="/">首页</a>
        <a class="top-link ${current === 'list' || current === 'my' || current === 'featured' || current === 'group' ? 'active' : ''}" href="/list" id="navCenter">中心</a>
      </nav>

      <!-- 搜索框：顶栏右侧「输入框 + 搜索按钮」一体式 -->
      <div class="search-wrap" id="searchWrap">
        <form class="search-box" id="searchForm" autocomplete="off" role="search">
          <span class="search-icon" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"
                 stroke-linecap="round" stroke-linejoin="round">
              <circle cx="11" cy="11" r="6.8" />
              <path d="M20 20l-3.7-3.7" />
            </svg>
          </span>
          <input id="searchInput" type="search" placeholder="Search resources or tags"
                 aria-label="搜索资源" />
          <button class="search-clear" id="searchClear" type="button" aria-label="清空搜索" hidden>
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
              <path d="M6.5 6.5l11 11M17.5 6.5l-11 11" />
            </svg>
          </button>
          <button class="search-submit" id="searchSubmit" type="submit" aria-label="搜索">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
                 stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <circle cx="11" cy="11" r="6.8" />
              <path d="M20 20l-3.7-3.7" />
            </svg>
            <span class="search-submit-text">搜索</span>
          </button>
        </form>
        <!-- 搜索联想 / 最近搜索 -->
        <div class="suggest" id="suggestBox" hidden></div>
      </div>

      <div class="topbar-actions">
        <div class="user-wrap" id="userWrap">
          <button class="user-btn" id="userBtn" type="button" title="登录" aria-label="登录">
            <span class="user-avatar" id="userAvatar" aria-hidden="true">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"
                   stroke-linecap="round" stroke-linejoin="round">
                <circle cx="12" cy="8" r="3.6" />
                <path d="M4.8 20c0-3.6 3.2-5.6 7.2-5.6s7.2 2 7.2 5.6" />
              </svg>
            </span>
            <span class="user-name" id="userName" hidden></span>
            <span class="user-caret" id="userCaret" aria-hidden="true" hidden>
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
                   stroke-linecap="round" stroke-linejoin="round">
                <path d="M6.5 9.5 12 15l5.5-5.5" />
              </svg>
            </span>
          </button>

  <div class="user-menu" id="authModal">
    <div class="auth-panel">
      <button class="modal-close is-plain" type="button" data-close aria-label="Close">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
          <path d="M6.5 6.5l11 11M17.5 6.5l-11 11" />
        </svg>
      </button>

      <div class="auth-split">
        <!-- ===== 左：品牌区（主色底） ===== -->
        <aside class="auth-brand">
          <span class="auth-brand-mark" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"
                 stroke-linecap="round" stroke-linejoin="round">
              <path d="M4 7.5 12 3.2l8 4.3-8 4.3z" />
              <path d="M4 12.6 12 16.9l8-4.3" />
            </svg>
          </span>
          <b class="auth-brand-name" data-site-name>拾光坞</b>
          <p class="auth-brand-desc">网盘资源分享导航</p>

          <ul class="auth-brand-list">
            <li>
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4"
                   stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12.5l4.2 4.2L19 7" /></svg>
              多网盘可选
            </li>
            <li>
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4"
                   stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12.5l4.2 4.2L19 7" /></svg>
              资源一站直达
            </li>
            <li>
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4"
                   stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12.5l4.2 4.2L19 7" /></svg>
              完全免费使用
            </li>
          </ul>
        </aside>

        <!-- ===== 右：登录 / 注册 / 我的账号 ===== -->
        <div class="auth-main">
          <!-- 未登录 -->
          <div id="authFormView">
            <h2 id="authTitle">登录</h2>
            <p class="auth-sub" id="authSub">输入用户名、邮箱或用户 ID，以及密码</p>

            <div class="auth-tabs">
              <button class="auth-tab active" type="button" data-auth="login">登录</button>
              <button class="auth-tab" type="button" data-auth="register">注册</button>
            </div>

            <form id="authForm">
              <div class="field" id="authAccountField">
                <label for="authAccount">用户名 / 邮箱 / 用户 ID</label>
                <input class="input" id="authAccount" autocomplete="username" placeholder="用户名、邮箱或用户 ID" />
              </div>
              <div class="field" id="authUsernameField" hidden>
                <label for="authUsername">用户名</label>
                <input class="input" id="authUsername" autocomplete="username" maxlength="12" placeholder="1～12 个字符" />
                <p class="auth-error" id="authError" hidden></p>
              </div>
              <div class="field" id="authEmailField" hidden>
                <label for="authEmail">邮箱</label>
                <input class="input" id="authEmail" type="email" autocomplete="email" placeholder="you@example.com" />
              </div>
              <div class="field">
                <label for="authPassword">密码</label>
                <input class="input" id="authPassword" type="password" autocomplete="current-password" placeholder="At least 6 chars" />
              </div>
              <button class="btn btn-primary btn-block" type="submit" id="authSubmit">登录</button>
              <p class="auth-tip">登录后可以点赞、收藏；账号只保存在本站</p>
            </form>
          </div>

          <!-- 已登录：我的账号 -->
          <div id="accountView" hidden>
            <h2>我的账号</h2>
            <p class="auth-sub">已登录，点赞等操作会记在你名下</p>

            <div class="account-card">
              <span class="account-avatar" id="accountAvatar"></span>
              <span class="account-id">
                <b class="account-name" id="accountName">—</b>
                <span class="account-mail" id="accountMail">—</span>
              </span>
            </div>


            <!-- ⚠️ 这里刻意不再放「修改密码」：改密码统一到「我的中心」里做（用户要求） -->
            <p class="account-uid">用户 ID：<b id="accountUid">—</b></p>

            <div class="account-foot" id="accountFoot">
              <a class="btn btn-ghost btn-block" href="/my" id="accountMy">我的中心</a>
              <button class="btn btn-ghost btn-block" type="button" id="authLogout">退出登录</button>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
        </div>
        <!-- 主题切换：单按钮。点一下在浅色 / 深色之间来回切，
             图标由 CSS 按 html[data-theme] 交叉淡入+旋转，无需 JS 换 DOM。
             role=switch + aria-checked 让读屏能播报「深色模式 开/关」。 -->
        <button class="theme-switch" id="themeBtn" type="button" role="switch"
                aria-checked="false" aria-label="Dark mode" title="Switch to dark mode">
          <svg class="icon-sun" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"
               stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <circle cx="12" cy="12" r="4.1" />
            <path d="M12 2.6v2.2M12 19.2v2.2M4.2 4.2l1.6 1.6M18.2 18.2l1.6 1.6M2.6 12h2.2M19.2 12h2.2M4.2 19.8l1.6-1.6M18.2 5.8l1.6-1.6" />
          </svg>
          <svg class="icon-moon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"
               stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <path d="M20.5 14.6A8.6 8.6 0 0 1 9.4 3.5a8.6 8.6 0 1 0 11.1 11.1z" />
          </svg>
        </button>
      </div>
    </div>
  </header>`;
  },

  /* ---------------- 页脚 ---------------- */
  renderFooter() {
    const host = document.getElementById('footerHost');
    if (!host) return;

    // 页脚只保留站点说明与版权（导航链接已按用户要求去掉）
    // 站名统一用 data-site-name 标记，由 UI.setSiteInfo() 跟着后台配置的站名走
    host.outerHTML = `
  <footer class="site-footer">
    <div class="container footer-inner">
      <div class="footer-brand">
        <b data-site-name>拾光坞</b>
        <p>网盘资源分享导航。把公开分享的软件、影视、教程、素材、电子书整理到一起，
           每条都写明网盘、提取码和文件大小，省掉"点进去才发现下不了"的时间。</p>
      </div>
      <div class="footer-cols">
        <div class="footer-col">
          <b>关于本站</b>
          <p>个人维护的资源导航站<br />资源来自网络公开分享<br />不做任何收费内容</p>
        </div>
        <div class="footer-col">
          <b>内容声明</b>
          <p>本站不存储任何文件<br />链接指向第三方网盘<br />仅供学习交流使用</p>
        </div>
        <div class="footer-col">
          <b>遇到问题</b>
          <p>链接失效、内容有误<br />都可以联系站长处理<br />核实后会尽快更新</p>
        </div>
      </div>
    </div>
    <div class="container footer-bottom">
      © <span id="year"></span> <span data-site-name>拾光坞</span> · 资源均来自网络收集，仅供学习交流使用
    </div>
  </footer>

  <button class="back-top" id="backTop" type="button" title="Back to top" aria-label="Back to top">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9"
         stroke-linecap="round" stroke-linejoin="round">
      <path d="M12 19.5V5M5.2 11.8 12 5l6.8 6.8" />
    </svg>
  </button>`;
  },

  /* ---------------- 资源详情弹窗（所有页面共用） ---------------- */
  renderModal() {
    const host = document.getElementById('modalHost');
    if (!host) return;
    host.outerHTML = `
  <div class="modal" id="modal" role="dialog" aria-modal="true" aria-label="Resource details">
    <div class="modal-mask" id="modalMask"></div>
    <div class="modal-panel" id="modalPanel"><!-- 内容由 js 填充 --></div>
  </div>`;
  },

  /* ---------------- 登录 / 注册 与 公告弹窗（三个页面共用） ---------------- */
  renderUserModals() {
    // authModal 在顶栏标记里，不是“用户弹窗已渲染”的标志；这里只判断公告弹窗
    if (document.getElementById('noticeModal')) return;
    document.body.insertAdjacentHTML('beforeend', `
  <!-- 登录 / 注册 / 我的账号 -->
  <!-- 站点公告（访客首次进入时弹出，看过后不再弹） -->
  <div class="modal" id="noticeModal" role="dialog" aria-modal="true" aria-label="Site announcement">
    <div class="modal-mask" data-close></div>
    <div class="modal-panel notice-panel-pop">
      <button class="modal-close is-plain" type="button" data-close aria-label="Close">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
          <path d="M6.5 6.5l11 11M17.5 6.5l-11 11" />
        </svg>
      </button>

      <header class="notice-hero">
        <h2>站点公告</h2>
        <p>了解站点最新动态与资源更新，重要变更都会在这里说明。</p>
      </header>

      <!-- 多条公告时出现：居中的分段标签，切换要看的公告 -->
      <div class="notice-tabs" id="noticeTabs" hidden></div>

      <!-- 只让这一块滚动，标题、标签、底部按钮都固定 -->
      <div class="notice-body" id="noticeBody"></div>

      <footer class="notice-foot">
        <button class="btn btn-ghost btn-sm" type="button" id="noticeSnooze">今日不再提示</button>
        <button class="btn btn-primary btn-sm" type="button" data-close>我知道了</button>
      </footer>
      <input type="hidden" id="noticeSignature" />
    </div>
  </div>`);
  },

  /* ---------------- 轻提示 ---------------- */
  renderToast() {
    if (document.getElementById('toast')) return;
    const host = document.getElementById('toastHost');
    if (!host) return;
    host.outerHTML = '<div class="toast" id="toast" role="status" aria-live="polite" aria-atomic="true"></div>';
  },

  /**
   * 「反馈链接失效」弹窗。
   * 只在这里注入一次（全站共用），内容由 UI.openReport 按资源的网盘列表动态渲染。
   * 放在 body 末尾，层级高于详情弹窗（z-index 见 components.css 的 .report-modal）。
   */
  renderReportModal() {
    if (document.getElementById('reportModal')) return;
    const div = document.createElement('div');
    div.innerHTML = `
  <div class="modal report-modal" id="reportModal" role="dialog" aria-modal="true"
       tabindex="-1" aria-labelledby="reportTitle">
    <div class="modal-mask" data-report-close></div>
    <div class="modal-panel report-panel">
      <div class="report-head">
        <h3 id="reportTitle">哪个网盘的链接打不开？</h3>
        <p>选一个就行，站长能直接定位到出问题的那一条。</p>
      </div>
      <div class="report-body" id="reportBody"></div>
      <div class="report-foot">
        <button class="btn btn-ghost" type="button" data-report-close>取消</button>
        <button class="btn btn-primary" type="button" id="reportSubmit">提交反馈</button>
      </div>
    </div>
  </div>`;
    document.body.appendChild(div.firstElementChild);
  },

  /* ---------------- 小工具：回到顶部 + 年份 ---------------- */
  bindCommon() {
    if (this._commonBound) return;
    this._commonBound = true;

    const year = document.getElementById('year');
    if (year) year.textContent = new Date().getFullYear();

    // 顶栏：往下滚一点就加一道细阴影，让顶栏"浮"在内容之上（纯视觉，不改布局）
    const topbar = document.querySelector('.topbar');
    if (topbar) {
      const onScroll = () => topbar.classList.toggle('is-scrolled', window.scrollY > 8);
      onScroll();                                   // 刷新时若已在滚动位置，状态要对
      window.addEventListener('scroll', onScroll, { passive: true });
    }

    /* 弹窗打开时把焦点留在弹窗里：Tab 在首尾之间循环，别跑到背后的页面上 */
    document.addEventListener('keydown', e => {
      if (e.key !== 'Tab') return;
      const dialog = document.getElementById('modal');
      const notice = document.getElementById('noticeModal');
      const avatar = document.getElementById('avatarModal');
      // 资源弹窗优先；没开资源弹窗时，公告/头像弹窗也要把 Tab 关在里面
      const host = (dialog && dialog.classList.contains('open')) ? dialog
        : (notice && notice.classList.contains('open')) ? notice
          : (avatar && avatar.classList.contains('open')) ? avatar : null;
      if (!host) return;
      const focusables = [...host.querySelectorAll(
        'a[href], button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex]:not([tabindex="-1"])'
      )].filter(el => el.offsetParent !== null);
      if (!focusables.length) return;
      const first = focusables[0];
      const last = focusables[focusables.length - 1];
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault(); last.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault(); first.focus();
      } else if (!host.contains(document.activeElement)) {
        e.preventDefault(); first.focus();
      }
    });

    const backTop = document.getElementById('backTop');
    if (backTop) {
      backTop.addEventListener('click', () => UI.scrollTop());
      window.addEventListener('scroll', () => {
        backTop.classList.toggle('show', window.scrollY > 460);
      });
    }

    /* 失效链接反馈：全站统一委托一次。
       「资源详情弹窗」和「资源独立页」里都有 [data-report]，
       点了先弹「选哪个网盘」的选项，不再是笼统地报一句「链接坏了」。 */
    if (!document.body.dataset.reportBound) {
      document.body.dataset.reportBound = '1';

      // ① 点「链接失效？」→ 打开弹窗（内容按这条资源的网盘列表动态生成）
      document.addEventListener('click', e => {
        const btn = e.target.closest('[data-report]');
        if (!btn || btn.disabled) return;
        e.preventDefault();
        UI.openReport();
      });

      // ② 弹窗内的关闭 / 提交
      document.addEventListener('click', e => {
        const modal = document.getElementById('reportModal');
        if (!modal || !modal.classList.contains('open')) return;
        if (e.target.closest('[data-report-close]')) { UI.closeReport(); return; }
        if (e.target.closest('#reportSubmit')) UI.submitReport();
      });

      // ③ 选中态：radio 变了就同步整行高亮（用委托，选项重建后不用重新绑）
      document.addEventListener('change', e => {
        if (!e.target.matches || !e.target.matches('input[name="reportNetdisk"]')) return;
        UI.syncReportOptions();
      });

      // ③ Esc 关弹窗：用捕获阶段截住，避免同时触发详情弹窗的 Esc（两个一起关）
      document.addEventListener('keydown', e => {
        if (e.key !== 'Escape') return;
        const modal = document.getElementById('reportModal');
        if (modal && modal.classList.contains('open')) {
          e.stopPropagation();
          e.preventDefault();
          UI.closeReport();
        }
      }, true);
    }

    // 主题切换按钮（顶栏是常驻 DOM，只绑一次，软导航不会叠加监听）
    const themeBtn = document.getElementById('themeBtn');
    if (themeBtn) {
      UI.syncThemeButton();                    // 首屏先把 aria/title 对齐当前主题
      themeBtn.addEventListener('click', () => UI.toggleTheme());
    }
  },

  /* ---------------- 主题（向后兼容的转发） ----------------
     真正的实现在 ui.js：Layout 与后台都调同一套，避免两处逻辑漂移。 */
  currentTheme() { return UI.currentTheme(); },
  applyTheme(theme, opts) { return UI.applyTheme(theme, opts); },
  toggleTheme() { return UI.toggleTheme(); },

  /** 打开弹窗前：记下焦点来自哪里，并把焦点送进弹窗 */
  focusModal(rootSelector) {
    this._modalReturnFocus = document.activeElement;
    const root = document.querySelector(rootSelector || '#modalPanel');
    if (!root) return;
    // ⚠️ 焦点放在弹窗容器本身，而不是关闭按钮：
    //    聚焦「X」会让它带上一圈焦点描边，看起来像默认被选中了。
    //    容器加 tabindex=-1 后可被脚本聚焦，按 Tab 仍会自然进入第一个可操作元素。
    if (!root.hasAttribute('tabindex')) root.setAttribute('tabindex', '-1');
    setTimeout(() => root.focus({ preventScroll: true }), 40);
  },

  /** 关弹窗后：焦点回到刚才那张卡片，键盘用户不会"迷路" */
  restoreFocus() {
    const el = this._modalReturnFocus;
    this._modalReturnFocus = null;
    if (el && el.focus && document.contains(el)) el.focus();
  },

  /**
   * 详情弹窗里的通用交互：复制提取码 / 复制链接 / 点赞 / 收藏
   * 「中心」「我的中心」「资源独立页」都调用它，避免几处各写一遍。
   * @param {Function} onChange 点赞或收藏成功后的回调，参数 { id, kind:'like'|'favorite', on, count }
   *                            （页面据此就地更新那张卡片，不要整表重载）
   * @param {string}   rootSelector 绑定在哪个容器上；默认是详情弹窗 `#modal`，
   *                                资源独立页传 `#detailBody`
   */
  bindModalActions(onChange, rootSelector = '#modal') {
    // 软导航会保留弹窗 DOM，但回调属于当前页面 —— 每次更新成最新的
    this._modalActionHandler = onChange;
    const modal = typeof rootSelector === 'string' ? document.querySelector(rootSelector) : rootSelector;
    if (!modal || modal.dataset.actionsBound) return;    // 只绑一次
    modal.dataset.actionsBound = '1';

    modal.addEventListener('click', async e => {
      const copyBtn = e.target.closest('[data-copy]');
      if (copyBtn) { UI.copy(copyBtn.dataset.copy); return; }

      const likeBtn = e.target.closest('[data-like]');
      const favBtn = e.target.closest('[data-fav]');
      const btn = likeBtn || favBtn;
      if (!btn || btn.disabled) return;                  // disabled = 上一次请求还没回来

      btn.disabled = true;
      try {
        // ⚠️ 回调只把结果交回页面**就地更新**，绝不在这里触发整表重载：
        //    重载会先渲染骨架屏，弹窗背后的列表就会"闪一下"。
        if (likeBtn) {
          const r = await API.addLike(likeBtn.dataset.like);
          this.markButton(likeBtn, r.liked, r.likes, '点赞');
          UI.toast(r.liked ? '已点赞' : '已取消点赞');
          if (typeof this._modalActionHandler === 'function') {
            this._modalActionHandler({ id: likeBtn.dataset.like, kind: 'like', on: !!r.liked, count: r.likes || 0 });
          }
        } else {
          const r = await API.addFavorite(favBtn.dataset.fav);
          this.markButton(favBtn, r.favorited, r.favs, '收藏');
          UI.toast(r.favorited ? '已收藏' : '已取消收藏');
          if (typeof this._modalActionHandler === 'function') {
            this._modalActionHandler({ id: favBtn.dataset.fav, kind: 'favorite', on: !!r.favorited, count: r.favs || 0 });
          }
        }
      } catch (err) {
        // 401 = 没登录：提示后送去登录页（登录后就能点赞收藏）
        if (err.status === 401) {
          UI.toast(err.message || '请先登录');
          setTimeout(() => { location.href = '/login'; }, 700);
        } else {
          UI.toast(err.message);
        }
      } finally {
        btn.disabled = false;
      }
    });
  },

  /** 更新点赞 / 收藏按钮的选中态与数字 */
  markButton(btn, on, count, label) {
    const icon = btn.querySelector('svg');
    btn.classList.toggle('is-on', !!on);
    btn.setAttribute('aria-pressed', on ? 'true' : 'false');
    btn.innerHTML = (icon ? icon.outerHTML : '') + label + ' <b>' + UI.formatNum(count || 0) + '</b>';
  }
};
