/* ============================================================
   my.js —— 「我的中心」页面逻辑
   账号信息 + 修改密码 + 我点赞的 / 我收藏的
   （改密码原来在右上角下拉菜单里，按用户要求挪到这里）
   ============================================================ */

const My = {
  _detailSeq: 0,
  _loadSeq: 0,
  site: null,
  me: null,
  tab: 'likes',                 // likes | favorites
  page: 1,
  pageSize: 15,
  counts: { likes: 0, favorites: 0 },
  countsLoaded: {},

  async init() {
    // 我的中心要登录才能进：没登录直接送去登录页
    if (!API.userToken) { location.replace('/login'); return; }

    this.initTheme();
    Layout.render('my');
    Layout.bindCommon();

    try {
      this.site = await API.getSite();
    } catch (err) {
      UI.toast('连不上后端服务：' + err.message);
      return;
    }
    UI.setSiteInfo(this.site);
    const siteName = this.site.siteName || '拾光坞';
    document.getElementById('siteName').textContent = siteName;
    this.pageSize = this.site.pageSize || 15;

    Search.init();
    Layout.bindModalActions(info => this.applyMark(info));
    this.bindEvents();

    try { this.me = await API.currentUser(); } catch (err) { this.me = null; }
    if (!this.me) { API.setUserToken(''); location.replace('/login'); return; }

    this.renderAccount();
    await this.loadTab('likes');
    // 两个侧边模块并行加载，不影响主列表
    this.loadMyReports();
    this.loadQuickNotices();
  },

  initTheme() {
    const saved = localStorage.getItem('theme');
    const dark = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
    UI.applyTheme(saved || (dark ? 'dark' : 'light'), { persist: !!saved });
  },

  bindEvents() {
    // 两个分段：我点赞的 / 我收藏的
    document.getElementById('myTabs').addEventListener('click', e => {
      const btn = e.target.closest('.my-tab');
      if (!btn || btn.dataset.tab === this.tab) return;
      this.loadTab(btn.dataset.tab);
    });

    // 更换头像
    document.getElementById('myAvatarBtn').addEventListener('click', () => this.openAvatarPicker());
    const avatarModal = document.getElementById('avatarModal');
    if (avatarModal) {
      avatarModal.addEventListener('click', e => {
        if (e.target.closest('[data-close]') || e.target.closest('.modal-mask')) this.closeAvatar();
      });
    }
    document.getElementById('avatarGrid').addEventListener('click', e => {
      const btn = e.target.closest('[data-avatar]');
      if (btn) this.pickAvatar(btn);
    });

    // 修改密码
    document.getElementById('myPwToggle').addEventListener('click', () => this.showPwForm(true));

    /* ---------- 新增：编辑资料 ---------- */
    document.getElementById('myEditBtn').addEventListener('click', () => this.openProfile());
    const profileModal = document.getElementById('profileModal');
    if (profileModal) {
      profileModal.addEventListener('click', e => {
        if (e.target.closest('[data-close]')) this.closeProfile();
      });
    }
    document.getElementById('profileForm').addEventListener('submit', e => {
      e.preventDefault();
      this.saveProfile();
    });

    /* ---------- 新增：复制用户 ID ---------- */
    document.getElementById('myUidCopy').addEventListener('click', () => this.copyUid());

    /* ---------- 新增：退出所有设备（两次点击确认，防误触） ---------- */
    document.getElementById('myLogoutAll')
      .addEventListener('click', e => this.confirmLogoutAll(e.currentTarget));

    /* ---------- 新增：我的反馈 / 站点公告 ---------- */
    document.getElementById('myReportRefresh')
      .addEventListener('click', () => this.loadMyReports(true));
    document.getElementById('myNoticeAll').addEventListener('click', () => {
      // ⚠️ user.js 里是 `const User = {...}`，const 不会挂到 window 上，
      //    所以必须用 typeof 判断 —— 写 window.User 会永远是 undefined。
      if (typeof User !== 'undefined' && User.open) User.open('noticeModal');
    });

    // 公告条目：点一条就看这一条的全文
    document.getElementById('myNoticeList').addEventListener('click', e => {
      const btn = e.target.closest('[data-notice]');
      if (!btn) return;
      this.openNoticeDetail(Number(btn.dataset.notice));
    });
    const ndModal = document.getElementById('noticeDetailModal');
    if (ndModal) {
      ndModal.addEventListener('click', e => {
        if (e.target.closest('[data-close]')) this.closeNoticeDetail();
      });
    }

    /* ---------- 编辑资料：字数计数 + 弹窗内换头像 ---------- */
    const nameInput = document.getElementById('pfName');
    if (nameInput) nameInput.addEventListener('input', () => this.updateNameCount());
    document.getElementById('pfAvatarBtn').addEventListener('click', () => {
      // 选完头像后自动回到资料弹窗，不用用户再点一次
      this._reopenProfile = true;
      this.closeProfile();
      this.openAvatarPicker();
    });
    document.getElementById('pwCancel').addEventListener('click', () => this.showPwForm(false));
    document.getElementById('passwordForm').addEventListener('submit', e => {
      e.preventDefault();
      this.savePassword();
    });

    // 点卡片开详情
    const gridEl = document.getElementById('resourceGrid');
    gridEl.addEventListener('click', e => {
      // 错误态里的「重新加载」按钮
      if (e.target.closest('[data-retry]')) return this.loadList();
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
      this.page = Number(btn.dataset.page);
      this.loadList();
      UI.scrollTop();
    });

    // 弹窗：关闭由本页处理，复制/点赞/收藏在 Layout.bindModalActions 里统一处理
    document.getElementById('modal').addEventListener('click', e => {
      if (e.target.closest('[data-close]') || e.target.closest('.modal-mask')) this.closeModal();
    });

    if (!this._docBound) {
      this._docBound = true;
      document.addEventListener('keydown', e => {
        if (e.key === 'Escape') { Search.close(); this.closeNoticeDetail(); this.closeProfile(); this.closeModal(); this.closeAvatar(); }
      });
    }
  },

  /* ---------------- 账号信息 ---------------- */
  renderAccount() {
    const u = this.me || {};
    const set = (id, text) => { const el = document.getElementById(id); if (el) el.textContent = text; };
    User.paintAvatar(document.getElementById('myAvatar'), u.avatar);
    set('myName', u.username || '—');
    set('myMail', u.email || '未填写邮箱');
    set('myUid', u.uid || '—');
    set('myStatus', u.active === false ? '已停用' : '正常');
    // ⚠️ 注册时间 / 上次登录：用户要求删除（对用户没有决策价值），
    //    后端字段仍保留 —— 后台用户列表和「新增用户」统计还在用。
  },

  /* ---------------- 编辑资料（昵称 / 邮箱） ---------------- */
  openProfile() {
    if (!this.me) return;
    const modal = document.getElementById('profileModal');
    if (!modal) return;
    document.getElementById('pfName').value = this.me.username || '';
    document.getElementById('pfMail').value = this.me.email || '';
    User.paintAvatar(document.getElementById('pfAvatar'), this.me.avatar);
    this.updateNameCount();
    const err = document.getElementById('pfErr');
    if (err) { err.hidden = true; err.textContent = ''; }
    this._reopenProfile = false;
    modal.classList.add('open');
    UI.lockScroll();
    if (window.Layout && Layout.focusModal) Layout.focusModal('#profileModal .profile-panel');
    setTimeout(() => {
      const el = document.getElementById('pfName');
      if (el) { el.focus(); el.select(); }
    }, 60);
  },

  /** 昵称输入框右上角的「已输入/上限」，让人知道还能打几个字 */
  updateNameCount() {
    const el = document.getElementById('pfName');
    const cnt = document.getElementById('pfNameCount');
    if (!el || !cnt) return;
    const max = Number(el.getAttribute('maxlength')) || 12;
    cnt.textContent = (el.value || '').length + '/' + max;
    cnt.classList.toggle('is-full', (el.value || '').length >= max);
  },

  closeProfile() {
    const modal = document.getElementById('profileModal');
    if (!modal || !modal.classList.contains('open')) return;
    modal.classList.remove('open');
    // 详情弹窗还开着就别解锁滚动（两者可能叠在一起）
    const detail = document.getElementById('modal');
    if (!detail || !detail.classList.contains('open')) UI.unlockScroll();
    if (window.Layout && Layout.restoreFocus) Layout.restoreFocus();
  },

  async saveProfile() {
    const nameEl = document.getElementById('pfName');
    const mailEl = document.getElementById('pfMail');
    const err = document.getElementById('pfErr');
    const btn = document.getElementById('pfSave');
    const username = (nameEl.value || '').trim();
    const email = (mailEl.value || '').trim();
    const fail = msg => {
      if (err) { err.hidden = false; err.textContent = msg; }
      nameEl.setAttribute('aria-invalid', msg && !username ? 'true' : 'false');
    };

    if (!username) { fail('昵称不能为空'); nameEl.focus(); return; }
    if (username.length > 12) { fail('昵称最多 12 个字符'); nameEl.focus(); return; }
    if (email && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) { fail('邮箱格式不对'); mailEl.focus(); return; }
    if (err) { err.hidden = true; err.textContent = ''; }

    if (btn) { btn.disabled = true; btn.textContent = '保存中…'; }
    try {
      const data = await API.updateProfile({ username, email });
      this.me = Object.assign({}, this.me, data || {});
      this.renderAccount();
      this.closeProfile();
      UI.toast('资料已保存');
    } catch (e) {
      fail(e.message || '保存失败，请稍后再试');
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = '保存资料'; }
    }
  },

  /* ---------------- 复制用户 ID ---------------- */
  copyUid() {
    const uid = (this.me && this.me.uid) || '';
    if (!uid) return;
    // 复用全站的复制实现（带非 https 环境下的兜底）
    UI.copy(String(uid));
  },

  /**
   * 退出所有设备：**两次点击**确认（第一次变成「确认退出？」，4 秒内不再点就复原）。
   * 用二次点击而不是原生 confirm，保持和全站一致的交互观感。
   */
  async confirmLogoutAll(btn) {
    if (!btn) return;
    if (btn.dataset.armed !== '1') {
      btn.dataset.armed = '1';
      btn.textContent = '确认退出？';
      btn.classList.add('is-danger');
      clearTimeout(this._logoutTimer);
      this._logoutTimer = setTimeout(() => {
        btn.dataset.armed = '0';
        btn.textContent = '退出所有设备';
        btn.classList.remove('is-danger');
      }, 4000);
      return;
    }
    clearTimeout(this._logoutTimer);
    btn.disabled = true;
    btn.textContent = '正在退出…';
    try {
      await API.logoutAll();
      UI.toast('已退出所有设备，即将回到登录页');
      setTimeout(() => {
        API.setUserToken('');
        location.replace('/login');
      }, 900);
    } catch (e) {
      UI.toast(e.message || '操作失败，请稍后再试');
      btn.disabled = false;
      btn.dataset.armed = '0';
      btn.textContent = '退出所有设备';
      btn.classList.remove('is-danger');
    }
  },

  /* ---------------- 我的反馈（只显示自己提交的） ---------------- */
  async loadMyReports(manual) {
    const box = document.getElementById('myReportList');
    if (!box) return;
    if (manual) box.innerHTML = '<li class="my-empty">正在刷新…</li>';
    try {
      const data = await API.getMyReports();
      this.renderMyReports((data && data.list) || []);
    } catch (e) {
      box.innerHTML = '<li class="my-empty">' + UI.esc(e.message || '加载失败') + '</li>';
    }
  },

  renderMyReports(list) {
    const box = document.getElementById('myReportList');
    const count = document.getElementById('myReportCount');
    if (!box) return;
    if (count) {
      count.textContent = list.length ? String(list.length) : '';
      count.hidden = !list.length;
    }
    if (!list.length) {
      box.innerHTML = '<li class="my-empty">你还没有反馈过问题。在资源详情里点「链接失效？」就能告诉站长。</li>';
      return;
    }
    const statusText = { pending: '待处理', resolved: '已修复', ignored: '已忽略' };
    box.innerHTML = list.map(r => {
      const st = r.status || 'pending';
      return `
      <li class="my-report">
        <span class="my-report-main">
          <span class="my-report-title">${UI.esc(r.resourceTitle || '（资源已删除）')}</span>
          <span class="my-report-meta">
            ${r.netdisk ? `<b class="my-report-disk">${UI.esc(r.netdisk)}</b>` : ''}
            <span>${UI.formatDate(r.createdAt)}</span>
          </span>
        </span>
        <span class="my-report-status is-${UI.esc(st)}">${statusText[st] || '待处理'}</span>
      </li>`;
    }).join('');
  },

  /* ---------------- 站点公告（最新 3 条，点条目看全文） ---------------- */
  async loadQuickNotices() {
    const box = document.getElementById('myNoticeList');
    if (!box) return;
    try {
      const list = await API.getNotices();
      const items = (Array.isArray(list) ? list : []).slice(0, 3);
      this.notices = items;
      if (!items.length) {
        box.innerHTML = '<li class="my-empty">暂时没有公告</li>';
        return;
      }
      // 用 button 而不是 div：键盘能 Tab 到、能回车打开，读屏也知道"可以点"
      box.innerHTML = items.map((n, i) => `
        <li>
          <button class="my-notice" type="button" data-notice="${i}">
            <span class="my-notice-main">
              <span class="my-notice-title">${UI.esc(n.title || '站点公告')}</span>
              <span class="my-notice-date">${UI.formatDate(n.updatedAt || n.createdAt)}</span>
            </span>
            <svg class="my-notice-arrow" viewBox="0 0 24 24" fill="none" stroke="currentColor"
                 stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <path d="M9 6l6 6-6 6" />
            </svg>
          </button>
        </li>`).join('');
    } catch (e) {
      box.innerHTML = '<li class="my-empty">公告加载失败</li>';
    }
  },

  /** 打开某条公告的全文（正文是纯文本，复用全站的轻排版） */
  openNoticeDetail(index) {
    const n = (this.notices || [])[index];
    if (!n) return;
    const modal = document.getElementById('noticeDetailModal');
    if (!modal) return;

    document.getElementById('ndTitle').textContent = String(n.title || '').trim() || '站点公告';
    const meta = document.getElementById('ndMeta');
    meta.textContent = (n.pinned ? '置顶 · ' : '') + UI.formatDate(n.updatedAt || n.createdAt);

    const body = document.getElementById('ndBody');
    const content = String(n.content || '').trim();
    body.innerHTML = content
      // 复用全站的公告轻排版（【小标题】、编号列表、空行都会保留）——
      // 直接塞纯文本会把换行折叠成空格，读起来是一整段
      ? ((typeof User !== 'undefined' && User.formatNoticeText)
        ? User.formatNoticeText(content)
        : UI.esc(content))
      : '<p class="nd-empty">这条公告暂时没有正文。</p>';
    body.scrollTop = 0;

    modal.classList.add('open');
    UI.lockScroll();
    if (window.Layout && Layout.focusModal) Layout.focusModal('#noticeDetailModal .notice-detail-panel');
  },

  closeNoticeDetail() {
    const modal = document.getElementById('noticeDetailModal');
    if (!modal || !modal.classList.contains('open')) return;
    modal.classList.remove('open');
    // 详情/资料弹窗还开着就别解锁滚动
    const still = ['modal', 'profileModal'].some(id => {
      const el = document.getElementById(id);
      return el && el.classList.contains('open');
    });
    if (!still) UI.unlockScroll();
    if (window.Layout && Layout.restoreFocus) Layout.restoreFocus();
  },

  /* ---------------- 更换头像 ---------------- */
  openAvatarPicker() {
    if (!this.me) return;
    this._avatarReturnFocus = document.getElementById('myAvatarBtn');
    this.renderAvatarGrid();
    const modal = document.getElementById('avatarModal');
    if (!modal) return;
    modal.classList.add('open');
    UI.lockScroll();
    Layout.focusModal('#avatarModal .modal-panel');
  },

  closeAvatar() {
    const modal = document.getElementById('avatarModal');
    if (!modal || !modal.classList.contains('open')) return;
    modal.classList.remove('open');
    UI.unlockScroll();
    const back = this._avatarReturnFocus;
    if (back && document.contains(back)) back.focus({ preventScroll: true });
  },

  renderAvatarGrid() {
    const grid = document.getElementById('avatarGrid');
    if (!grid) return;
    const me = this.me || {};
    const current = me.avatar || '';
    const avatars = (UI.avatars || []);
    const options = avatars;
    grid.innerHTML = options.map(opt => {
      const active = (opt.url || '') === current;
      const pic = `<img src="${UI.esc(opt.url)}" alt="" loading="eager" decoding="async" />`;
      return `<button class="avatar-option ${active ? 'active' : ''}" type="button"
                data-avatar="${UI.esc(opt.url)}" aria-label="${UI.esc(opt.name)}">
        <span class="avatar-pic">${pic}</span>
        <span class="avatar-name">${UI.esc(opt.name)}</span>
        <span class="avatar-check" aria-hidden="true">✓</span>
      </button>`;
    }).join('');
  },

  async pickAvatar(btn) {
    if (!btn || this._avatarBusy || !this.me) return;
    const url = btn.dataset.avatar || '';
    if (!url) return;
    if (url === (this.me.avatar || '')) { this.closeAvatar(); return; }

    this._avatarBusy = true;
    const options = [...document.querySelectorAll('.avatar-option')];
    options.forEach(b => b.classList.toggle('active', b === btn));
    btn.classList.add('is-busy');
    try {
      const updated = await API.setAvatar(url);
      this.me = updated;
      if (typeof User !== 'undefined') {
        User.me = updated;
        User.renderButton();
        User.renderAccount();
      }
      this.renderAccount();
      this.closeAvatar();
      // 如果是从「编辑资料」里点进来换头像的，选完自动回到资料弹窗
      if (this._reopenProfile) {
        this._reopenProfile = false;
        this.openProfile();
      }
      UI.toast('头像已更新');
    } catch (err) {
      UI.toast(err.message);
      this.renderAvatarGrid();
    } finally {
      this._avatarBusy = false;
      btn.classList.remove('is-busy');
    }
  },

  showPwForm(show) {
    const box = document.getElementById('myPwBox');
    if (!box) return;
    box.hidden = !show;
    if (show) {
      ['pwOld', 'pwNew', 'pwConfirm'].forEach(id => { const el = document.getElementById(id); if (el) el.value = ''; });
      setTimeout(() => { const el = document.getElementById('pwOld'); if (el) el.focus(); }, 60);
    }
  },

  async savePassword() {
    const oldP = document.getElementById('pwOld').value;
    const newP = document.getElementById('pwNew').value;
    const confirmP = document.getElementById('pwConfirm').value;

    if (!oldP) return UI.toast('请输入当前密码');
    if (newP.length < 6) return UI.toast('新密码请至少 6 位');
    if (newP !== confirmP) return UI.toast('两次输入的新密码不一样');
    if (newP === oldP) return UI.toast('新密码不能和当前密码一样');

    const btn = document.getElementById('pwSave');
    btn.disabled = true;
    try {
      await API.changePassword(oldP, newP);
      UI.toast('密码已修改，下次登录用新密码');
      this.showPwForm(false);
    } catch (err) {
      UI.toast(err.message);
    } finally {
      btn.disabled = false;
    }
  },

  /* ---------------- 列表 ---------------- */
  loadTab(tab) {
    this.tab = tab === 'favorites' ? 'favorites' : 'likes';
    this.page = 1;
    document.querySelectorAll('#myTabs .my-tab').forEach(b =>
      b.classList.toggle('active', b.dataset.tab === this.tab));
    return this.loadList();
  },

  async loadList() {
    const seq = ++this._loadSeq;
    const ep = UI.pageEpoch();      // 切页后回来的响应要丢掉（见 router.js）
    UI.renderSkeleton(5);
    document.getElementById('resultCount').textContent = '正在加载…';

    try {
      const data = this.tab === 'likes'
        ? await API.getMyLikes({ page: this.page, pageSize: this.pageSize })
        : await API.getMyFavorites({ page: this.page, pageSize: this.pageSize });

      if (seq !== this._loadSeq || !UI.stillCurrent(ep)) return;   // 快速切「点赞 / 收藏」或切页时丢弃旧响应
      this.page = data.page;
      this.counts[this.tab] = data.total;
      this.countsLoaded[this.tab] = true;
      this.renderCounts();

      if (!data.list.length) {
        UI.renderEmpty('', 'resourceGrid', {
          title: this.tab === 'likes' ? '还没有点赞过的资源' : '还没有收藏过的资源',
          text: '去中心逛逛，点开任意一条资源就能点赞或收藏',
          action: '<a class="btn btn-ghost btn-sm" href="/list">去中心</a>'
        });
        document.getElementById('pagination').innerHTML = '';
        document.getElementById('resultCount').textContent = '共 0 个资源';
        return;
      }

      UI.renderList(data.list);
      document.getElementById('resultCount').textContent =
        `共 ${data.total} 个资源 · 第 ${data.page} / ${data.totalPages} 页`;
      UI.renderPagination(data.page, data.totalPages);
    } catch (err) {
      if (err.status === 401) { API.setUserToken(''); location.replace('/login'); return; }
      if (seq !== this._loadSeq || !UI.stillCurrent(ep)) return;
      // 错误态也要可操作：给一个「重新加载」，别逼用户刷新整页（还会丢掉当前分段）
      document.getElementById('resourceGrid').innerHTML =
        '<div class="empty"><h3>数据加载失败</h3><p>' + UI.esc(err.message) + '</p>'
        + '<button class="btn btn-ghost btn-sm" type="button" data-retry>重新加载</button></div>';
      document.getElementById('resultCount').textContent = '加载失败';
    }
  },

  /** 两个分段上的数量都要显示：另一个分段只取一次总数（pageSize=1 拿 total） */
  async renderCounts() {
    const put = () => {
      document.getElementById('cntLikes').textContent = UI.formatNum(this.counts.likes);
      document.getElementById('cntFavs').textContent = UI.formatNum(this.counts.favorites);
    };
    put();
    const other = this.tab === 'likes' ? 'favorites' : 'likes';
    if (this.countsLoaded[other]) return;
    try {
      const d = other === 'likes'
        ? await API.getMyLikes({ page: 1, pageSize: 1 })
        : await API.getMyFavorites({ page: 1, pageSize: 1 });
      this.counts[other] = d.total;
      this.countsLoaded[other] = true;
      put();
    } catch (e) { /* 数字拿不到不影响主流程 */ }
  },

  /* ---------------- 点赞/收藏后：就地更新列表 ---------------- */
  /**
   * @param {Object} info { id, kind:'like'|'favorite', on, count }
   *  - 当前分段正好是这一类、且是「取消」→ 把那张卡直接移除、数量减 1
   *  - 其它情况 → 只更新数字与徽标
   * 全程不重新拉列表（不会出现骨架屏闪烁）
   */
  applyMark(info) {
    if (!info || !info.id) return;
    const tabKey = info.kind === 'like' ? 'likes' : 'favorites';
    const card = document.querySelector('#resourceGrid .card[data-id="' + CSS.escape(info.id) + '"]');

    if (card && info.kind === 'like') {
      const meta = card.querySelector('.foot-meta[data-like-meta]');
      if (meta) {
        meta.classList.toggle('is-on', !!info.on);
        meta.title = info.on ? '你已点赞' : '点赞数';
        meta.innerHTML = UI.icons.heart + UI.formatNum(info.count);
      }
    }

    if (this.countsLoaded[tabKey]) {
      this.counts[tabKey] = Math.max(0, (this.counts[tabKey] || 0) + (info.on ? 1 : -1));
      this.renderCounts();
    } else {
      this.refreshCount(tabKey);             // 还没加载过这一类：问一次真实总数，别凭空加减
    }
    if (this.tab === tabKey) this.afterMarkList(tabKey, info, card);
  },

  /** 取消标记后把当前分段里的那张卡移除，并同步总数文案 */
  afterMarkList(tabKey, info, card) {
    if (!info.on && card) card.remove();
    const left = document.querySelectorAll('#resourceGrid .card').length;
    const total = this.counts[tabKey] || 0;
    if (!left) {
      UI.renderEmpty('', 'resourceGrid', {
        title: tabKey === 'likes' ? '还没有点赞过的资源' : '还没有收藏过的资源',
        text: '去中心逛逛，点开任意一条资源就能点赞或收藏',
        action: '<a class="btn btn-ghost btn-sm" href="/list">去中心</a>'
      });
      document.getElementById('pagination').innerHTML = '';
      document.getElementById('resultCount').textContent = '共 0 个资源';
      return;
    }
    document.getElementById('resultCount').textContent =
      '共 ' + total + ' 个资源 · 第 ' + this.page + ' / ' +
      Math.max(1, Math.ceil(total / this.pageSize)) + ' 页';
  },

  /** 某一类还没加载过时，只取一次总数（pageSize=1，很轻） */
  async refreshCount(tabKey) {
    try {
      const d = tabKey === 'likes'
        ? await API.getMyLikes({ page: 1, pageSize: 1 })
        : await API.getMyFavorites({ page: 1, pageSize: 1 });
      this.counts[tabKey] = d.total;
      this.countsLoaded[tabKey] = true;
      this.renderCounts();
    } catch (e) { /* 数字拿不到不影响主流程 */ }
  },

  /* ---------------- 详情弹窗 ---------------- */
  async openDetail(id) {
    const seq = ++this._detailSeq;
    const ep = UI.pageEpoch();
    try {
      const item = await API.getResource(id);
      if (seq !== this._detailSeq || !UI.stillCurrent(ep)) return;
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
  }
};

window.Pages = window.Pages || {};
window.Pages.my = My;

document.addEventListener('DOMContentLoaded', () => My.init());
