

const User = {
  me: null,                 
  notices: [],              
  mode: 'login',            

  async init() {
    this.bind();
    this.applyAuthFlags();
    
    await this.refreshMe();
    this.loadNotices();     
    this.watchNoticePublish();   
  },

  /**
   * 按后台「用户设置」调整登录/注册界面：
   * - 注册关闭：隐藏注册标签，强制停在登录模式
   * - 登录开关关闭：登录页说明改成「可选登录」，不制造必须登录的错觉
   */
  applyAuthFlags() {
    if (typeof API === 'undefined' || !API.getAuthFlags) return;
    const flags = API.getAuthFlags();
    const regTab = document.querySelector('#authModal .auth-tab[data-auth="register"]');
    if (regTab) regTab.hidden = !flags.registerEnabled;
    if (!flags.registerEnabled && this.mode === 'register') this.setMode('login');

    const tagline = document.querySelector('.login-tagline');
    if (tagline) {
      tagline.textContent = flags.loginRequired
        ? '登录后即可进入中心；点赞、收藏也会记在你名下'
        : '本站无需登录即可浏览资源；登录后可点赞、收藏并使用我的中心';
    }
    const tip = document.querySelector('#authForm .auth-tip');
    if (tip) {
      tip.textContent = flags.loginRequired
        ? '登录后可以点赞、收藏；账号只保存在本站'
        : '登录 / 注册为可选：不登录也能正常浏览全部资源';
    }
  },

  
  watchNoticePublish() {
    if (this._noticeTimer) return;
    this._noticeTimer = setInterval(() => {
      if (document.visibilityState === 'visible') this.loadNotices();
    }, 60 * 1000);
    document.addEventListener('visibilitychange', () => {
      if (document.visibilityState === 'visible') this.loadNotices();
    });
  },

  
  bind() {

    
    ['authModal', 'noticeModal'].forEach(id => {
      const box = document.getElementById(id);
      if (!box) return;
      box.addEventListener('click', e => {
        if (e.target.closest('[data-close]') || e.target.closest('.modal-mask')) this.close(id);
      });
    });

    
    const tabs = document.querySelectorAll('#authModal .auth-tab');
    tabs.forEach(tab => tab.addEventListener('click', () => this.setMode(tab.dataset.auth)));

    
    const form = document.getElementById('authForm');
    if (form) form.addEventListener('submit', e => { e.preventDefault(); this.submit(); });
    const unameInput = document.getElementById('authUsername');
    if (unameInput) unameInput.addEventListener('input', () => this.showAuthError(''));

    
    
    document.addEventListener('click', e => {
      if (this.me) return;                       
      const a = e.target.closest && e.target.closest('a[href]');
      if (!a) return;
      const href = a.getAttribute('href') || '';
      // 「我的中心」永远需要登录；/list、/featured、分组页仅在用户登录开关开启时需要登录
      const isMy = /^\/my([?#]|$)/.test(href);
      const isContent = /^\/(list|featured|group\/[^/]+|categories)([?#]|$)/.test(href);
      if (!isMy && !(isContent && API.loginRequired())) return;
      e.preventDefault();
      const next = isMy ? '/my' : href;
      location.href = '/login?next=' + encodeURIComponent(next);
    }, true);

    
    const userBtn = document.getElementById('userBtn');
    if (userBtn) {
      userBtn.addEventListener('click', e => {
        e.stopPropagation();
        
        if (!this.me) { location.href = '/login'; return; }
        const box = document.getElementById('authModal');
        if (box && box.classList.contains('open')) this.close('authModal');
        else this.openAuth();
      });
    }
    
    document.addEventListener('click', e => {
      const wrap = document.getElementById('userWrap');
      if (wrap && !wrap.contains(e.target)) this.close('authModal');
    });

    
    const logoutBtn = document.getElementById('authLogout');
    if (logoutBtn) logoutBtn.addEventListener('click', () => this.logout());

    

    
    const snoozeBtn = document.getElementById('noticeSnooze');
    if (snoozeBtn) snoozeBtn.addEventListener('click', () => this.snoozeNotice());

    
    document.addEventListener('keydown', e => {
      if (e.key === 'Escape') { this.close('authModal'); this.close('noticeModal'); }
    });
  },

  

  open(id) {
    const box = document.getElementById(id);
    if (!box) return;
    box.classList.add('open');
    const btn = document.getElementById('userBtn');
    if (btn && id === 'authModal') btn.setAttribute('aria-expanded', 'true');
    
    if (id === 'noticeModal' && typeof Layout !== 'undefined') Layout.focusModal('#noticeModal');
  },

  close(id, skipRemember) {
    const box = document.getElementById(id);
    const wasOpen = !!(box && box.classList.contains('open'));
    
    if (id === 'noticeModal' && !skipRemember) this.rememberNotice();
    if (box) box.classList.remove('open');
    if (id === 'noticeModal' && wasOpen && typeof Layout !== 'undefined') Layout.restoreFocus();
    const btn = document.getElementById('userBtn');
    if (btn && id === 'authModal') btn.setAttribute('aria-expanded', 'false');
  },

  
  async refreshMe() {
    if (!API.userToken) { this.me = null; this.renderButton(); return; }
    try {
      this.me = await API.currentUser();
      
      
      
      
      if (!this.me) API.setUserToken('');
    } catch (e) {
      
      this.me = null;
    }
    this.renderButton();
  },

  
  paintAvatar(el, avatar) {
    if (!el) return;
    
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
      btn.title = API.loginRequired() ? '登录' : '登录 / 注册（可选）';
      btn.setAttribute('aria-label', API.loginRequired() ? 'Log in' : 'Optional login');
      btn.removeAttribute('aria-haspopup');
      btn.removeAttribute('aria-expanded');

      if (nameEl) { nameEl.textContent = ''; nameEl.hidden = true; }
      if (caret) caret.hidden = true;
      if (av) { av.classList.remove('has-image'); av.innerHTML = iconHtml; }
    }
  },

  
  openAuth() {
    const formView = document.getElementById('authFormView');
    const accountView = document.getElementById('accountView');
    if (this.me) {
      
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

  
  renderAccount() {
    const u = this.me || {};
    const set = (id, text) => { const el = document.getElementById(id); if (el) el.textContent = text; };
    this.paintAvatar(document.getElementById('accountAvatar'), u.avatar);
    set('accountName', u.username || '—');
    set('accountMail', u.email || '未填写邮箱');
    set('accountUid', u.uid || '—');
  },

  setMode(mode) {
    let want = mode === 'register' ? 'register' : 'login';
    if (want === 'register' && !API.registerEnabled()) want = 'login';
    this.mode = want;
    const isReg = this.mode === 'register';

    document.querySelectorAll('#authModal .auth-tab').forEach(t =>
      t.classList.toggle('active', t.dataset.auth === this.mode));

    document.getElementById('authTitle').textContent = isReg ? '注册账号' : '登录';
    document.getElementById('authSub').textContent = isReg
      ? '注册后会自动登录，方便收藏与点赞'
      : (API.loginRequired() ? '输入用户名（或邮箱）和密码' : '登录为可选操作，不登录也能正常浏览资源');

    document.getElementById('authAccountField').hidden = isReg;
    document.getElementById('authUsernameField').hidden = !isReg;
    document.getElementById('authEmailField').hidden = !isReg;
    document.getElementById('authSubmit').textContent = isReg ? '注册并登录' : '登录';
    this.showAuthError('');
  },

  
  showAuthError(message) {
    const box = document.getElementById('authError');
    if (!box) return;
    box.textContent = message || '';
    box.hidden = !message;
  },

  async submit() {
    const isReg = this.mode === 'register';
    if (isReg && !API.registerEnabled()) {
      this.showAuthError('本站暂未开放注册');
      return;
    }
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

  
  goAfterLogin() {
    const next = new URLSearchParams(location.search).get('next') || '';
    let safe = '/list';
    try {
      const url = new URL(next, location.origin);
      if (url.origin === location.origin) safe = url.pathname + url.search + url.hash;
    } catch (e) {  }
    location.replace(safe);
  },

  async logout() {
    await API.userLogout();
    this.me = null;
    this.renderButton();
    this.close('authModal');
    UI.toast('已退出登录');
  },



  
  async loadNotices() {
    try {
      this.notices = await API.getNotices() || [];
    } catch (e) {
      this.notices = [];
    }
    if (!this.notices.length) return;

    
    const modal = document.getElementById('noticeModal');
    if (modal && modal.classList.contains('open')) return;

    const DAY = 24 * 60 * 60 * 1000;
    const now = Date.now();
    
    const signature = this.notices.map(n => n.id + '@' + (n.updatedAt || '')).join('|');

    
    let lastShown = {};
    try { lastShown = JSON.parse(localStorage.getItem('noticeLastShown') || '{}') || {}; } catch (e) { lastShown = {}; }

    
    const repeatDue = this.notices.some(n => {
      const days = Number(n.repeatDays) || 0;
      if (days <= 0) return false;
      const at = Number(lastShown[n.id] || 0);
      return !at || now - at >= days * DAY;
    });
    if (localStorage.getItem('noticeSeen') === signature && !repeatDue) return;

    
    let snooze = null;
    try { snooze = JSON.parse(localStorage.getItem('noticeSnooze') || 'null'); } catch (e) { snooze = null; }
    if (snooze && snooze.signature === signature && Number(snooze.until) > now) return;

    const body = document.getElementById('noticeBody');
    if (!body) return;
    document.getElementById('noticeSignature').value = signature;

    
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
    this.rememberShown();      
  },

  
  rememberShown() {
    const map = {};
    const now = Date.now();
    (this.notices || []).forEach(n => { if (n && n.id) map[n.id] = now; });
    try {
      localStorage.setItem('noticeLastShown', JSON.stringify(map));
    } catch (e) {  }
  },

  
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

  
  showNotice(index) {
    const n = this.notices[index];
    if (!n) return;
    const body = document.getElementById('noticeBody');
    if (!body) return;

    const title = String(n.title || '').trim() || '站点公告';
    const content = String(n.content || '').trim();

    
    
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

  
  formatNoticeText(text) {
    return String(text || '').split('\n').map(raw => {
      const line = raw.trim();
      if (!line) return '<div class="notice-gap"></div>';
      if (/^【.+】$/.test(line)) return `<p class="notice-h">${UI.esc(line)}</p>`;
      if (/^[一二三四五六七八九十]+、/.test(line)) return `<p class="notice-h2">${UI.esc(line)}</p>`;
      return `<p>${UI.esc(raw)}</p>`;
    }).join('');
  },

  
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

  
  rememberNotice() {
    const box = document.getElementById('noticeSignature');
    if (box && box.value) localStorage.setItem('noticeSeen', box.value);
  }
};
