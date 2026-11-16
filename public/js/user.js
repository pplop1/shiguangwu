/* ============================================================
   user.js —— 前台共用的「登录 / 注册」与「公告弹窗」
   三个前台页面（首页 / 全部资源 / 资源分类）都会加载它。
   顶栏右上角的用户按钮、登录注册弹窗、公告弹窗都在这里处理。
   登录状态存在浏览器本地（localStorage 的 userToken），后端用内存会话校验。
   ============================================================ */

const User = {
  me: null,                 // 当前登录用户（没登录是 null）
  notices: [],              // 已发布的公告
  mode: 'login',            // 弹窗当前是「登录」还是「注册」

  async init() {
    this.bind();
    // 顶栏按钮 / 弹窗由 Layout 生成，这里只负责行为
    await this.refreshMe();
    this.loadNotices();     // 顺便看看要不要弹公告
    this.watchNoticePublish();   // 定时发布的公告到点后自动弹
  },

  /**
   * 定时发布的公告：进站时已经会检查一次，这里补上「人一直待在页面上」的情况 ——
   * 每分钟看一次（只在页面可见时发请求），切回标签页时也补一次。
   * 请求很小（公告列表），且已读判断在 loadNotices 里，不会重复弹。
   */
  watchNoticePublish() {
    if (this._noticeTimer) return;
    this._noticeTimer = setInterval(() => {
      if (document.visibilityState === 'visible') this.loadNotices();
    }, 60 * 1000);
    document.addEventListener('visibilitychange', () => {
      if (document.visibilityState === 'visible') this.loadNotices();
    });
  },

  /* ---------------- 事件绑定 ---------------- */
  bind() {

    // 弹窗：点遮罩 / 关闭按钮关掉
    ['authModal', 'noticeModal'].forEach(id => {
      const box = document.getElementById(id);
      if (!box) return;
      box.addEventListener('click', e => {
        if (e.target.closest('[data-close]') || e.target.closest('.modal-mask')) this.close(id);
      });
    });

    // 登录 / 注册 切换
    const tabs = document.querySelectorAll('#authModal .auth-tab');
    tabs.forEach(tab => tab.addEventListener('click', () => this.setMode(tab.dataset.auth)));

    // 提交表单
    const form = document.getElementById('authForm');
    if (form) form.addEventListener('submit', e => { e.preventDefault(); this.submit(); });
    const unameInput = document.getElementById('authUsername');
    if (unameInput) unameInput.addEventListener('input', () => this.showAuthError(''));

    // 未登录时：**任何**通往中心（/list、/categories）的链接，都先送去登录页
    // 用捕获阶段拦，保证比页面自己的点击逻辑更早生效
    document.addEventListener('click', e => {
      if (this.me) return;                       // 已登录：一律放行
      const a = e.target.closest && e.target.closest('a[href]');
      if (!a) return;
      const href = a.getAttribute('href') || '';
      if (/^\/(list|categories|my)([?#]|$)/.test(href)) {
        e.preventDefault();
        location.href = '/login';
      }
    }, true);

    // 账号按钮：展开 / 收起右上角的下拉菜单
    const userBtn = document.getElementById('userBtn');
    if (userBtn) {
      userBtn.addEventListener('click', e => {
        e.stopPropagation();
        // 未登录：直接去登录页（右上角不再弹登录窗）
        if (!this.me) { location.href = '/login'; return; }
        const box = document.getElementById('authModal');
        if (box && box.classList.contains('open')) this.close('authModal');
        else this.openAuth();
      });
    }
    // 点菜单和按钮以外的任何地方，菜单自动收起
    document.addEventListener('click', e => {
      const wrap = document.getElementById('userWrap');
      if (wrap && !wrap.contains(e.target)) this.close('authModal');
    });

    // 退出登录
    const logoutBtn = document.getElementById('authLogout');
    if (logoutBtn) logoutBtn.addEventListener('click', () => this.logout());

    // ⚠️ 修改密码已挪到「我的中心」页面（server: /my），这里不再处理

    // 「今日不再提示」：只压到今天 24 点，明天还会再弹
    const snoozeBtn = document.getElementById('noticeSnooze');
    if (snoozeBtn) snoozeBtn.addEventListener('click', () => this.snoozeNotice());

    // Esc 关闭
    document.addEventListener('keydown', e => {
      if (e.key === 'Escape') { this.close('authModal'); this.close('noticeModal'); }
    });
  },

  /* ⚠️ 修改密码已挪到「我的中心」页面（/my），这里不再有 bindPwForm / showPwForm / savePassword */

  open(id) {
    const box = document.getElementById(id);
    if (!box) return;
    box.classList.add('open');
    const btn = document.getElementById('userBtn');
    if (btn && id === 'authModal') btn.setAttribute('aria-expanded', 'true');
    // 公告弹窗是自动弹出的：把焦点送进去，Tab 不会跑到背后的页面
    if (id === 'noticeModal' && typeof Layout !== 'undefined') Layout.focusModal('#noticeModal');
  },

  close(id, skipRemember) {
    const box = document.getElementById(id);
    const wasOpen = !!(box && box.classList.contains('open'));
    // 公告看过了就记下来，下次不再弹（「今日不再提示」走 skipRemember）
    if (id === 'noticeModal' && !skipRemember) this.rememberNotice();
    if (box) box.classList.remove('open');
    if (id === 'noticeModal' && wasOpen && typeof Layout !== 'undefined') Layout.restoreFocus();
    const btn = document.getElementById('userBtn');
    if (btn && id === 'authModal') btn.setAttribute('aria-expanded', 'false');
  },

  /* ---------------- 顶栏显示状态 ---------------- */
  async refreshMe() {
    if (!API.userToken) { this.me = null; this.renderButton(); return; }
    try {
      this.me = await API.currentUser();
      // ⚠️ 服务重启后（内存会话丢失）这个接口返回的是 200 + data:null，**不是 401**，
      //    所以"过期"根本不会进 catch。以前只在 catch 里清令牌，结果：
      //    顶栏显示未登录、令牌却还在，点"中心"被拦去登录页，登录页又认为不需要登录
      //    —— 状态自相矛盾，用户描述为"登录了没用 / 有些功能点不了"。
      if (!this.me) API.setUserToken('');
    } catch (e) {
      // 网络抖动 / 服务没起来：保留令牌，别把用户静默登出（他刷新一下就能恢复）
      this.me = null;
    }
    this.renderButton();
  },

  /** 把头像 URL / 文字首字画到圆形头像容器里（顶栏、账号面板、我的中心共用） */
  paintAvatar(el, avatar) {
    if (!el) return;
    // 只用图片头像；历史空值兜底到默认图，绝不再生成文字头像
    const src = avatar || '/assets/avatars/av-01.svg';
    el.classList.add('has-image');
    el.innerHTML = '<img src="' + UI.esc(src) + '" alt="" />';
  },

  renderButton() {
    const btn = document.getElementById('userBtn');
    const nameEl = document.getElementById('userName');
    const caret = document.getElementById('userCaret');
    const av = document.getElementById('userAvatar');
    if (!btn) return;

    const iconHtml = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" ' +
      'stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="8" r="3.6"/>' +
      '<path d="M4.8 20c0-3.6 3.2-5.6 7.2-5.6s7.2 2 7.2 5.6"/></svg>';

    if (this.me) {
      const name = String(this.me.username || '').trim() || '用户';
      const initial = Array.from(name)[0] || '?';

      btn.classList.add('is-in');
      btn.title = name + '（点击查看账号）';
      btn.setAttribute('aria-label', name + ', open account menu');
      btn.setAttribute('aria-haspopup', 'true');
      if (!btn.hasAttribute('aria-expanded')) btn.setAttribute('aria-expanded', 'false');

      if (nameEl) {
        nameEl.textContent = name;
        nameEl.hidden = false;
      }
      if (caret) caret.hidden = false;
      if (av) this.paintAvatar(av, this.me.avatar);
    } else {
      btn.classList.remove('is-in');
      btn.title = '登录';
      btn.setAttribute('aria-label', 'Log in');
      btn.removeAttribute('aria-haspopup');
      btn.removeAttribute('aria-expanded');

      if (nameEl) { nameEl.textContent = ''; nameEl.hidden = true; }
      if (caret) caret.hidden = true;
      if (av) { av.classList.remove('has-image'); av.innerHTML = iconHtml; }
    }
  },

  /* ---------------- 登录 / 注册弹窗 ---------------- */
  openAuth() {
    const formView = document.getElementById('authFormView');
    const accountView = document.getElementById('accountView');
    if (this.me) {
      // 已登录：整块换成「我的账号」，不再出现「登录 / 注册」标签
      this.renderAccount();
      formView.hidden = true;
      accountView.hidden = false;
    } else {
      accountView.hidden = true;
      formView.hidden = false;
      this.setMode('login');
    }
    this.open('authModal');
    setTimeout(() => {
      const first = document.getElementById('authAccount');
      if (first && !first.closest('.field').hidden) first.focus();
    }, 80);
  },

  /** 把当前用户的信息填进「我的账号」面板 */
  renderAccount() {
    const u = this.me || {};
    const set = (id, text) => { const el = document.getElementById(id); if (el) el.textContent = text; };
    this.paintAvatar(document.getElementById('accountAvatar'), u.avatar);
    set('accountName', u.username || '—');
    set('accountMail', u.email || '未填写邮箱');
    set('accountUid', u.uid || '—');
  },

  setMode(mode) {
    this.mode = mode === 'register' ? 'register' : 'login';
    const isReg = this.mode === 'register';

    document.querySelectorAll('#authModal .auth-tab').forEach(t =>
      t.classList.toggle('active', t.dataset.auth === this.mode));

    document.getElementById('authTitle').textContent = isReg ? '注册账号' : '登录';
    document.getElementById('authSub').textContent = isReg
      ? '注册后会自动登录，方便收藏与点赞' : '输入用户名（或邮箱）和密码';

    document.getElementById('authAccountField').hidden = isReg;
    document.getElementById('authUsernameField').hidden = !isReg;
    document.getElementById('authEmailField').hidden = !isReg;
    document.getElementById('authSubmit').textContent = isReg ? '注册并登录' : '登录';
    this.showAuthError('');
  },

  /** 注册时在用户名下方显示的明确错误 */
  showAuthError(message) {
    const box = document.getElementById('authError');
    if (!box) return;
    box.textContent = message || '';
    box.hidden = !message;
  },

  async submit() {
    const isReg = this.mode === 'register';
    const btn = document.getElementById('authSubmit');
    const payload = isReg
      ? {
          username: document.getElementById('authUsername').value.trim(),
          email: document.getElementById('authEmail').value.trim(),
          password: document.getElementById('authPassword').value
        }
      : {
          account: document.getElementById('authAccount').value.trim(),
          password: document.getElementById('authPassword').value
        };

    if (isReg) {
      const len = Array.from(payload.username).length;
      if (len < 1 || len > 12) {
        this.showAuthError('用户名请填 1～12 个字符');
        const input = document.getElementById('authUsername');
        if (input) input.focus();
        return;
      }
    }

    btn.disabled = true;
    try {
      const res = isReg ? await API.register(payload) : await API.userLogin(payload);
      this.me = res.user;
      this.renderButton();
      this.close('authModal');
      UI.toast(isReg ? '注册成功，欢迎！' : '登录成功，欢迎回来');
      if (location.pathname === '/login') this.goAfterLogin();
    } catch (err) {
      UI.toast(err.message);
    } finally {
      btn.disabled = false;
    }
  },

  /** 登录/注册成功后回跳：只接受同源地址，避免开放重定向 */
  goAfterLogin() {
    const next = new URLSearchParams(location.search).get('next') || '';
    let safe = '/list';
    try {
      const url = new URL(next, location.origin);
      if (url.origin === location.origin) safe = url.pathname + url.search + url.hash;
    } catch (e) { /* 地址不合法就用默认页 */ }
    location.replace(safe);
  },

  async logout() {
    await API.userLogout();
    this.me = null;
    this.renderButton();
    this.close('authModal');
    UI.toast('已退出登录');
  },



  /* ---------------- 公告弹窗 ---------------- */
  async loadNotices() {
    try {
      this.notices = await API.getNotices() || [];
    } catch (e) {
      this.notices = [];
    }
    if (!this.notices.length) return;

    // 弹窗已经开着就别重复渲染（每分钟的定时检查会走到这里）
    const modal = document.getElementById('noticeModal');
    if (modal && modal.classList.contains('open')) return;

    const DAY = 24 * 60 * 60 * 1000;
    const now = Date.now();
    // 同一条公告看过就不再反复弹：签名 = 最新公告的 id + 更新时间
    const signature = this.notices.map(n => n.id + '@' + (n.updatedAt || '')).join('|');

    // 每条公告上次弹出的时间（「每隔 N 天弹一次」按这个算）
    let lastShown = {};
    try { lastShown = JSON.parse(localStorage.getItem('noticeLastShown') || '{}') || {}; } catch (e) { lastShown = {}; }

    // 有公告设了循环间隔，且距上次弹出已经够久 → 即使整体签名读过也要再弹一次
    const repeatDue = this.notices.some(n => {
      const days = Number(n.repeatDays) || 0;
      if (days <= 0) return false;
      const at = Number(lastShown[n.id] || 0);
      return !at || now - at >= days * DAY;
    });
    if (localStorage.getItem('noticeSeen') === signature && !repeatDue) return;

    // 「今日不再提示」：当天有效，第二天还会再弹
    let snooze = null;
    try { snooze = JSON.parse(localStorage.getItem('noticeSnooze') || 'null'); } catch (e) { snooze = null; }
    if (snooze && snooze.signature === signature && Number(snooze.until) > now) return;

    const body = document.getElementById('noticeBody');
    if (!body) return;
    document.getElementById('noticeSignature').value = signature;

    // 多条公告才显示分段标签；只有一条时直接看正文，避免出现“只有一项的分段控件”
    const tabs = document.getElementById('noticeTabs');
    if (tabs) {
      if (this.notices.length > 1) {
        tabs.hidden = false;
        tabs.innerHTML = this.notices.map((n, i) => `
          <button class="notice-tab ${i === 0 ? 'active' : ''}" type="button" data-index="${i}">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"
                 stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <path d="M6 3.8h8l4 4V20a.8.8 0 0 1-.8.8H6.8A.8.8 0 0 1 6 20z" />
              <path d="M14 3.8V8h4" />
              <path d="M8.6 12h6.8M8.6 15.4h4.6" />
            </svg>
            <span>${UI.esc(String(n.title || '').trim() || ('公告 ' + (i + 1)))}</span>
          </button>`).join('');
        this.bindNoticeTabs();
      } else {
        tabs.hidden = true;
        tabs.innerHTML = '';
      }
    }

    this.showNotice(0);
    this.open('noticeModal');
    this.rememberShown();      // 记下这次弹出的时间，「每隔 N 天弹一次」从这里开始算
  },

  /** 记录每条公告最近一次弹出的时间（只保留当前这批公告，旧的自动清掉） */
  rememberShown() {
    const map = {};
    const now = Date.now();
    (this.notices || []).forEach(n => { if (n && n.id) map[n.id] = now; });
    try {
      localStorage.setItem('noticeLastShown', JSON.stringify(map));
    } catch (e) { /* 隐私模式写不进去就算了，退化成"每次进站都可能弹" */ }
  },

  /** 标签栏只绑一次（内容会被整体重绘） */
  bindNoticeTabs() {
    const tabs = document.getElementById('noticeTabs');
    if (!tabs || tabs.dataset.bound) return;
    tabs.dataset.bound = '1';
    tabs.addEventListener('click', e => {
      const btn = e.target.closest('.notice-tab');
      if (!btn) return;
      this.showNotice(Number(btn.dataset.index) || 0);
    });
  },

  /** 显示第 index 条公告 */
  showNotice(index) {
    const n = this.notices[index];
    if (!n) return;
    const body = document.getElementById('noticeBody');
    if (!body) return;

    const title = String(n.title || '').trim() || '站点公告';
    const content = String(n.content || '').trim();

    // 标题行始终渲染（空标题用「站点公告」兜底），
    // 这样切换不同公告时正文的起始位置不会上下跳。
    body.innerHTML = `
      <article class="notice-doc">
        <div class="notice-doc-head">
          <h3>${UI.esc(title)}</h3>
          ${n.pinned ? '<span class="notice-badge">置顶</span>' : ''}
        </div>
        <div class="notice-doc-text">${content
          ? this.formatNoticeText(content)
          : '<p class="notice-doc-empty">这条公告暂时没有正文。</p>'}</div>
        <time class="notice-doc-time">${UI.formatDate(n.updatedAt || n.createdAt)}</time>
      </article>`;
    body.scrollTop = 0;

    const tabs = document.getElementById('noticeTabs');
    if (tabs) {
      [...tabs.querySelectorAll('.notice-tab')].forEach((t, i) => t.classList.toggle('active', i === index));
    }
  },

  /**
   * 公告正文是纯文本，这里按行做一点轻量排版：
   * 【…】整行 = 小标题；「一、」这种 = 二级标题；其余按段落。
   * 只改样式，不增删文字。
   */
  formatNoticeText(text) {
    return String(text || '').split('\n').map(raw => {
      const line = raw.trim();
      if (!line) return '<div class="notice-gap"></div>';
      if (/^【.+】$/.test(line)) return `<p class="notice-h">${UI.esc(line)}</p>`;
      if (/^[一二三四五六七八九十]+、/.test(line)) return `<p class="notice-h2">${UI.esc(line)}</p>`;
      return `<p>${UI.esc(raw)}</p>`;
    }).join('');
  },

  /** 「今日不再提示」：压到今天 24 点，不写永久已读 */
  snoozeNotice() {
    const sig = document.getElementById('noticeSignature');
    if (sig && sig.value) {
      const end = new Date();
      end.setHours(24, 0, 0, 0);
      localStorage.setItem('noticeSnooze', JSON.stringify({
        signature: sig.value,
        until: end.getTime()
      }));
    }
    this.close('noticeModal', true);
  },

  /** 记下"已读"，避免每次进站都弹 */
  rememberNotice() {
    const box = document.getElementById('noticeSignature');
    if (box && box.value) localStorage.setItem('noticeSeen', box.value);
  }
};
