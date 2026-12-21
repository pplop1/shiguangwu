


const ICONS = {
  up: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M12 19V6M6.5 11.5 12 6l5.5 5.5"/></svg>',
  down: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M12 5v13M6.5 12.5 12 18l5.5-5.5"/></svg>',
  edit: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 20h4l10.5-10.5a2.1 2.1 0 0 0-3-3L5 17v3z"/><path d="M14.5 6.5l3 3"/></svg>',
  trash: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4.5 7h15M9.5 7V5.2A1.2 1.2 0 0 1 10.7 4h2.6a1.2 1.2 0 0 1 1.2 1.2V7"/><path d="M6.5 7l.9 12.1A1.9 1.9 0 0 0 9.3 21h5.4a1.9 1.9 0 0 0 1.9-1.9L17.5 7"/></svg>'
};

const Admin = {
  site: null,
  covers: { builtin: [], uploaded: [] },
  _siteIcon: '',
  galleryTab: 'builtin',
  editingCatId: null,             
  editorCatId: null,              
  currentGroupId: null,           
  selected: new Set(),            
  state: { keyword: '', category: 'all', netdisk: 'all', sort: 'new', page: 1, pageSize: 10, editingId: null },
  notices: [],                    
  users: [],                      
  userKeyword: '',
  userSettings: null,             // 用户登录 / 注册开关
  page: 'dashboard',              

  
  randomPassword(len = 10) {
    const chars = 'abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789';
    const arr = new Uint32Array(len);
    crypto.getRandomValues(arr);
    let out = '';
    for (let i = 0; i < len; i++) out += chars[arr[i] % chars.length];
    return out;
  },

  
  async init() {
    this.initTheme();

    
    
    
    
    
    this.bindEvents();

    
    
    
    
    
    
    
    if (API.staffToken && window.__ADMIN_ENTRY__ === 'staff') {
      try {
        const me = await API.staffMe();
        if (me) {
          this.myPerms = me.perms || {};
          
          
          try {
            this.site = await API.getSite();
            UI.setSiteInfo(this.site);
            this.fillSelects();
            this.renderSide();
            await this.loadGallery();
          } catch (err) {  }
          this.showStaffPanel(me);
          return;
        }
        API.setStaffToken('');                    
      } catch (err) { API.setStaffToken(''); }
    }

    try {
      this.site = await API.getSite();
    } catch (err) {
      UI.toast('连接不上后端服务，请先运行 node server/server.js');
      
      
      
      this.showLogin();
      return;
    }
    UI.setSiteInfo(this.site);
    this.fillSelects();
    this.renderSide();
    
    
    if (API.token || (window.__ADMIN_ENTRY__ === 'staff' && API.staffToken)) {
      await this.loadGallery();
    }

    
    
    const staffEntry = window.__ADMIN_ENTRY__ === 'staff';
    if (API.token && !staffEntry) {
      try {
        
        
        
        await API.getSync();
        this.showPanel();
        return;
      } catch (e) { API.logout(); }
    }
    this.showLogin();
  },

  initTheme() {
    
    document.documentElement.setAttribute('data-theme', localStorage.getItem('theme') || 'light');
  },

  
  showLogin() {
    const boot = document.getElementById('bootView');
    if (boot) boot.hidden = true;
    this.stopSyncPoll();                                
    
    const oldBanner = document.querySelector('.staff-banner');
    if (oldBanner) oldBanner.remove();
    
    
    document.documentElement.setAttribute('data-boot', 'login');
    document.getElementById('loginView').hidden = false;
    document.getElementById('panelView').hidden = true;
    document.getElementById('logoutBtn').hidden = true;
    setTimeout(() => document.getElementById('passwordInput').focus(), 100);
  },

  showPanel(staffMode) {
    this.myPerms = staffMode ? this.myPerms : null;   

    
    
    
    if (!staffMode) {
      document.querySelectorAll('#adminPages .page-tab').forEach(t => { t.hidden = false; });
      document.querySelectorAll('#adminPages .rail-block').forEach(b => { b.hidden = false; });
    }

    
    
    var accTab = document.querySelector('#adminPages .page-tab[data-page="account"]');
    if (accTab) accTab.hidden = !staffMode;

    const boot = document.getElementById('bootView');
    if (boot) boot.hidden = true;
    document.documentElement.setAttribute('data-boot', 'panel');
    document.getElementById('loginView').hidden = true;
    document.getElementById('panelView').hidden = false;
    document.getElementById('logoutBtn').hidden = false;
    this.switchPage(this.page || 'dashboard', true);   
    this.refreshAll();
    if (!this.covers.builtin.length && this.can('resource')) this.loadGallery();  
    this.startSyncPoll();                               
    setTimeout(() => { if (this.page !== 'update') this.checkUpdate(false); }, 2500);
  },

  
  showStaffPanel(admin) {
    const perms = (admin && admin.perms) || {};
    
    const need = { resources: 'resource', categories: 'resource', netdisks: 'resource', reports: 'resource',
                   users: 'user', usersettings: 'user', notice: 'notice', footer: 'footer',
                   admins: '__owner__', audit: '__owner__', backup: '__owner__',
                   update: '__owner__' };   // 版本更新仅站长可见
    document.querySelectorAll('#adminPages .page-tab').forEach(tab => {
      const key = need[tab.dataset.page];
      if (key === '__owner__') { tab.hidden = true; return; }      
      tab.hidden = !!key && !perms[key];
    });
    
    document.querySelectorAll('#adminPages .rail-block').forEach(blk => {
      const vis = [...blk.querySelectorAll('.page-tab')].some(t => !t.hidden);
      blk.hidden = !vis;
    });
    
    if (!document.querySelector('.staff-banner')) {
      document.body.insertAdjacentHTML('afterbegin',
        '<div class="staff-banner">协助管理员：' + UI.esc(admin.username) +
        '（只有被勾选的权限）</div>');
    }
    this.showPanel(true);            
    const first = [...document.querySelectorAll('#adminPages .page-tab')].find(t => !t.hidden);
    this.switchPage(first ? first.dataset.page : 'dashboard', true);
    if (first && first.dataset.page !== 'dashboard') this.switchPage(first.dataset.page);
  },

  
  fillSelects() {
    const groups = (this.site && this.site.groups) || [];
    
    const gsel = document.getElementById('f-group');
    if (gsel) {
      gsel.innerHTML = groups.map(g =>
        `<option value="${UI.esc(g.id)}">${UI.esc(g.name)}</option>`).join('');
      this.fillFormCategories(gsel.value || (groups[0] && groups[0].id));
    }

    const nds = this.site.netdisks || [];
    document.getElementById('filterNetdisk').innerHTML =
      '<option value="all">全部网盘</option>' +
      nds.map(n => `<option value="${UI.esc(n.name)}">${UI.esc(n.name)}</option>`).join('');
    document.getElementById('filterNetdisk').value = this.state.netdisk;
    document.getElementById('filterSort').value = this.state.sort;
  },

  
  fillFormCategories(groupId) {
    const cats = ((this.site && this.site.categories) || []).filter(c => c.groupId === groupId);
    const box = document.getElementById('f-category');
    if (!box) return;
    box.innerHTML = cats.length
      ? cats.map(c => `<option value="${UI.esc(c.id)}">${UI.esc(c.name)}</option>`).join('')
      : '<option value="">这个分组下还没有分类</option>';
  },

  
  syncFormGroup(categoryId) {
    const groups = (this.site && this.site.groups) || [];
    const cats = (this.site && this.site.categories) || [];
    const gsel = document.getElementById('f-group');
    if (!gsel) return;
    let gid = '';
    if (categoryId) {
      const c = cats.find(x => x.id === categoryId);
      gid = c ? c.groupId : '';
    }
    if (!groups.some(g => g.id === gid)) gid = groups.length ? groups[0].id : '';
    gsel.value = gid || '';
    this.fillFormCategories(gid);
  },

  

  
  renderLinkRows(links) {
    const list = (Array.isArray(links) && links.length)
      ? links
      : [{ netdisk: '', link: '', code: '', size: '' }];
    document.getElementById('linkRows').innerHTML = list.map(l => this.linkRowHtml(l)).join('');
  },

  
  linkRowHtml(link = {}) {
    const nds = this.site.netdisks || [];
    const options = nds.map(n =>
      `<option value="${UI.esc(n.name)}" ${link.netdisk === n.name ? 'selected' : ''}>${UI.esc(n.name)}</option>`
    ).join('');

    return `
      <div class="link-edit">
        <select class="select link-edit-disk" title="网盘类型">${options}</select>
        <input class="input link-edit-link" maxlength="2000" placeholder="https://pan.baidu.com/s/xxxxxx"
               value="${UI.esc(link.link || '')}" />
        <input class="input link-edit-code" maxlength="20" placeholder="提取码" value="${UI.esc(link.code || '')}" />
        <input class="input link-edit-size" maxlength="20" placeholder="如 3.24 GB" value="${UI.esc(link.size || '')}" />
        <button class="icon-op danger" type="button" data-remove title="删除这行">${ICONS.trash}</button>
      </div>`;
  },

  
  collectLinks() {
    return [...document.querySelectorAll('#linkRows .link-edit')].map(row => ({
      netdisk: row.querySelector('.link-edit-disk').value.trim(),
      link: row.querySelector('.link-edit-link').value.trim(),
      code: row.querySelector('.link-edit-code').value.trim(),
      size: row.querySelector('.link-edit-size').value.trim()
    })).filter(item => item.link);
  },

  
  renderSide() {
    const cats = this.site.categories || [];
    const total = (this.site.stats && this.site.stats.total) || 0;
    const html = `
      <button class="side-item ${this.state.category === 'all' ? 'active' : ''}" type="button" data-cat="all">
        <span class="dot"></span> 全部资源 <span class="n">${total}</span>
      </button>` +
      cats.map(c => `
      <button class="side-item ${this.state.category === c.id ? 'active' : ''}" type="button" data-cat="${UI.esc(c.id)}">
        <span class="dot" style="background:${c.color}"></span> ${UI.esc(c.name)} <span class="n">${c.count || 0}</span>
      </button>`).join('');
    document.getElementById('sideCategories').innerHTML = html;
  },

  
  startSyncPoll() {
    this.stopSyncPoll();
    this.syncFingerprint = null;
    this._syncTimer = setInterval(async () => {
      try {
        const fp = await API.getSync();
        if (!fp) return;
        
        if (this.syncFingerprint && JSON.stringify(this.syncFingerprint) !== JSON.stringify(fp)) {
          
          if (!document.querySelector('.modal.open')) this.reloadCurrentPage();
        }
        this.syncFingerprint = fp;
      } catch (err) {
        
        
        
        if (err && err.status === 401) {
          this.stopSyncPoll();
          this.syncFingerprint = null;
          API.logout();
          this.showLogin();
          UI.toast('登录已过期，请重新登录');
        }
        
      }
    }, 10000);
  },

  stopSyncPoll() {
    if (this._syncTimer) { clearInterval(this._syncTimer); this._syncTimer = null; }
  },

  
  reloadCurrentPage() {
    const p = this.page;
    if (p === 'dashboard') this.refreshAll();
    else if (p === 'notice') this.loadNotices();
    else if (p === 'footer') this.loadFooter();
    else if (p === 'update') this.checkUpdate(true);
    else if (p === 'users') this.loadUsers();
    else if (p === 'usersettings') this.loadUserSettings();
    else if (p === 'admins') this.loadAdmins();
    else if (p === 'account') this.loadAccount();
    
    else if (p === 'categories') this.refreshAll().then(() => this.renderCatView());
    else if (p === 'netdisks') { this.refreshAll(); this.renderNdList(); }
    else if (p === 'reports') this.loadReports();
    else if (p === 'backup') this.loadBackupInfo();
    else if (p === 'audit') this.loadAudit();
    else this.loadList();
  },

  
  
  can(k) { return !this.myPerms || !!this.myPerms[k]; },

  async refreshAll() {
    try {
      const site = await API.getSite();
      this.site = site;
      this.netdisks = site.netdisks || [];   
      UI.setSiteInfo(site);
      this.fillSelects();
      this.renderSide();
      this.updateReportBadge();          

      const s = site.stats || { total: 0, views: 0, byCategory: {}, byNetdisk: {} };
      const statIcons = {
        res: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3.6" y="3.6" width="7" height="7" rx="1.5"/><rect x="13.4" y="3.6" width="7" height="7" rx="1.5"/><rect x="3.6" y="13.4" width="7" height="7" rx="1.5"/><rect x="13.4" y="13.4" width="7" height="7" rx="1.5"/></svg>',
        view: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M2.5 12S6 5.8 12 5.8 21.5 12 21.5 12 18 18.2 12 18.2 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="3"/></svg>',
        cat: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3.6 7.2a1.7 1.7 0 0 1 1.7-1.7h3.3l1.7 1.9h7.7a1.7 1.7 0 0 1 1.7 1.7v7.2a1.7 1.7 0 0 1-1.7 1.7H5.3a1.7 1.7 0 0 1-1.7-1.7z"/></svg>',
        disk: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 7.5 12 3.2l8 4.3-8 4.3z"/><path d="M4 12.6 12 16.9l8-4.3"/></svg>'
      };
      const cards = [
        ['资源总数', s.total, statIcons.res],
        ['累计浏览', UI.formatNum(s.views), statIcons.view],
        ['分类数量', Object.keys(s.byCategory || {}).length, statIcons.cat],
        ['网盘种类', Object.keys(s.byNetdisk || {}).length, statIcons.disk]
      ];
      document.getElementById('statRow').innerHTML = cards.map(([label, value, icon]) => `
        <div class="stat-card">
          <span class="stat-icon">${icon}</span>
          <span class="stat-label">${label}</span>
          <b>${value}</b>
        </div>`).join('');

      
      
      if (this.page === 'dashboard') this.renderDashboard();
    } catch (err) {  }

    this.loadList();
  },

  
  async loadList() {
    
    if (!this.can('resource')) return;
    const tbody = document.getElementById('tableBody');
    this.selected.clear();                       
    this.updateBatchBar();
    tbody.innerHTML = `<tr><td colspan="9" style="text-align:center;padding:38px" class="muted">正在加载…</td></tr>`;

    try {
      const data = await API.getResources({
        keyword: this.state.keyword,
        category: this.state.category,
        netdisk: this.state.netdisk,
        sort: this.state.sort,
        page: this.state.page,
        pageSize: this.state.pageSize
      });

      if (!data.list.length) {
        this.list = [];
        tbody.innerHTML = `<tr><td colspan="9" style="text-align:center;padding:44px" class="muted">
          这里还没有资源，点右上角「新增资源」添加第一条吧</td></tr>`;
        document.getElementById('adminPagination').innerHTML = '';
        document.getElementById('adminCount').textContent = '共 0 条';
        return;
      }

      this.list = data.list;     
      tbody.innerHTML = data.list.map(item => {
        const cat = UI.categoryInfo(item.category);
        const tags = (item.tags || []).slice(0, 3).map(t => '#' + UI.esc(t)).join(' ');
        const names = UI.netdiskNames(item);
        const diskCell = names.length
          ? `<span class="pill" style="background:${UI.netdiskColor(names[0])}">${UI.esc(names[0])}</span>` +
            (names.length > 1 ? ` <span class="pill pill-more">+${names.length - 1}</span>` : '')
          : '<span class="pill pill-more">未设置</span>';
        const firstLink = UI.primaryLink(item);
        return `
          <tr data-id="${UI.esc(item.id)}">
            <td class="cell-check">
              <input type="checkbox" data-check value="${UI.esc(item.id)}" title="选中这条资源" />
            </td>
            <td>
              <div class="cell-res">
                <img src="${UI.esc(UI.coverOf(item))}" alt="" loading="lazy" decoding="async"
                     onerror="this.onerror=null;this.src='/assets/covers/default.svg'" />
                <div>
                  <div class="t">${UI.esc(item.title)}</div>
                  <div class="s">${tags || '无标签'}${item.featured ? ' · 精选' : ''}</div>
                </div>
              </div>
            </td>
            <td><span class="pill" style="background:${cat.color}">${UI.esc(cat.name)}</span></td>
            <td>${diskCell}</td>
            <td>${UI.esc(firstLink.size || '—')}</td>
            <td>${item.views || 0}</td>
            <td>${item.likes || 0}</td>
            <td>${UI.formatDate(item.updatedAt)}</td>
            <td>
              <div class="row-actions">
                <button class="btn btn-ghost btn-sm" type="button" data-edit>编辑</button>
                <button class="btn btn-danger btn-sm" type="button" data-del>删除</button>
              </div>
            </td>
          </tr>`;
      }).join('');

      document.getElementById('adminCount').textContent =
        `共 ${data.total} 条 · 第 ${data.page}/${data.totalPages} 页`;
      UI.renderPagination(data.page, data.totalPages, 'adminPagination');
      this.updateBatchBar();
    } catch (err) {
      tbody.innerHTML = `<tr><td colspan="9" style="text-align:center;padding:38px" class="muted">
        ${UI.esc(err.message)}</td></tr>`;
    }
  },

  

  
  updateBatchBar() {
    const n = this.selected.size;
    document.getElementById('batchBar').hidden = n === 0;
    document.getElementById('batchCount').textContent = n;

    const boxes = [...document.querySelectorAll('#tableBody [data-check]')];
    const allBox = document.getElementById('checkAll');
    const checkedCount = boxes.filter(b => b.checked).length;
    allBox.checked = boxes.length > 0 && checkedCount === boxes.length;
    allBox.indeterminate = checkedCount > 0 && checkedCount < boxes.length;
  },

  clearSelection() {
    this.selected.clear();
    document.querySelectorAll('#tableBody [data-check]').forEach(box => { box.checked = false; });
    this.updateBatchBar();
  },

  
  async batchDelete() {
    const ids = [...this.selected];
    if (!ids.length) return;

    const titles = [...document.querySelectorAll('#tableBody tr')]
      .filter(row => ids.includes(row.dataset.id))
      .map(row => (row.querySelector('.t') || {}).textContent || row.dataset.id);

    const ok = await this.ask({
      title: `确定删除这 ${ids.length} 条资源？`,
      text: '删除后无法恢复，建议先点「导出数据」备份一下。',
      list: titles,
      okText: `删除 ${ids.length} 条`
    });
    if (!ok) return;

    try {
      const res = await API.batchDeleteResources(ids);
      UI.toast('已删除 ' + res.removed + ' 条资源');
      this.clearSelection();
      await this.refreshAll();
    } catch (err) {
      UI.toast(err.message);
    }
  },

  
  
  ask(opt = {}) {
    return new Promise(resolve => {
      
      if (this._askResolve) {
        const prev = this._askResolve;
        this._askResolve = null;
        prev(false);
      }
      this._askResolve = resolve;
      const danger = opt.danger !== false;

      document.getElementById('confirmTitle').textContent = opt.title || '确定要操作吗？';
      document.getElementById('confirmText').innerHTML = UI.esc(opt.text || '');
      document.getElementById('confirmIcon').classList.toggle('is-info', !danger);

      
      const listBox = document.getElementById('confirmList');
      const moreBox = document.getElementById('confirmMore');
      const list = opt.list || [];
      if (list.length) {
        const shown = list.slice(0, 20);
        listBox.innerHTML = shown.map(t => `<div>${UI.esc(t)}</div>`).join('');
        listBox.hidden = false;
        if (list.length > shown.length) {
          moreBox.textContent = `…以及另外 ${list.length - shown.length} 条`;
          moreBox.hidden = false;
        } else {
          moreBox.hidden = true;
        }
      } else {
        listBox.hidden = true;
        listBox.innerHTML = '';
        moreBox.hidden = true;
      }

      const okBtn = document.getElementById('confirmOk');
      okBtn.textContent = opt.okText || '确定';
      okBtn.className = 'btn ' + (danger ? 'btn-danger' : 'btn-primary');

      document.getElementById('confirmModal').classList.add('open');
      document.body.style.overflow = 'hidden';
      setTimeout(() => okBtn.focus(), 60);
    });
  },

  resolveAsk(value) {
    const fn = this._askResolve;
    this._askResolve = null;
    if (fn) fn(value);
  },

  
  async loadGallery() {
    try {
      const [builtin, uploaded] = await Promise.all([API.getCovers(), API.getUploads()]);
      this.covers.builtin = builtin || [];
      this.covers.uploaded = uploaded || [];
    } catch (err) {
      this.covers.builtin = [];
      this.covers.uploaded = [];
    }
  },

  renderGallery() {
    const box = document.getElementById('coverGallery');
    const list = this.galleryTab === 'builtin' ? this.covers.builtin : this.covers.uploaded;
    const current = document.getElementById('f-cover').value;

    if (!list.length) {
      box.innerHTML = `<div class="gallery-empty">${this.galleryTab === 'builtin'
        ? '暂无内置封面图' : '还没有上传过图片，把图片拖到上面就能上传'}</div>`;
      return;
    }
    box.innerHTML = list.map(f => `
      <div class="gallery-item ${f.url === current ? 'active' : ''}" data-url="${UI.esc(f.url)}" title="${UI.esc(f.name)}">
        <img src="${UI.esc(f.url)}" alt="" loading="lazy" />
      </div>`).join('');
  },

  
  setCover(url) {
    document.getElementById('f-cover').value = url || '';
    const preview = document.getElementById('uploadPreview');
    const img = document.getElementById('coverPreview');
    const removeBtn = document.getElementById('removeCover');
    const status = document.getElementById('uploadStatus');

    if (url) {
      img.src = url;
      preview.classList.remove('is-empty');
      removeBtn.hidden = false;
      status.textContent = url.indexOf('/uploads/') === 0 ? '已使用上传的图片' : '已选择封面图';
    } else {
      img.removeAttribute('src');
      preview.classList.add('is-empty');
      removeBtn.hidden = true;
      status.textContent = '还没有选择图片（留空则使用默认封面）';
    }
    this.renderGallery();
  },

  
  async compressImage(file) {
    if (!/^image\/(jpeg|png|webp)$/i.test(file.type)) return file;
    try {
      const bmp = await this.loadBitmap(file);
      const max = 1600;
      const scale = Math.min(1, max / Math.max(bmp.width, bmp.height));
      
      if (scale === 1 && file.size <= 600 * 1024) return file;

      const w = Math.round(bmp.width * scale);
      const h = Math.round(bmp.height * scale);
      const canvas = document.createElement('canvas');
      canvas.width = w;
      canvas.height = h;
      canvas.getContext('2d').drawImage(bmp, 0, 0, w, h);

      const blob = await new Promise(resolve => canvas.toBlob(resolve, 'image/webp', 0.82));
      if (!blob || blob.size >= file.size) return file;   
      const name = file.name.replace(/\.[^.]+$/, '') + '.webp';
      return new File([blob], name, { type: 'image/webp' });
    } catch (err) {
      return file;      
    }
  },

  loadBitmap(file) {
    if (window.createImageBitmap) return createImageBitmap(file);
    return new Promise((resolve, reject) => {
      const img = new Image();
      img.onload = () => resolve(img);
      img.onerror = reject;
      img.src = URL.createObjectURL(file);
    });
  },

  
  openImport() {
    const box = document.getElementById('importResult');
    box.hidden = true;
    box.innerHTML = '';
    document.getElementById('importText').value = '';
    this.openModal('importModal');
    setTimeout(() => document.getElementById('importText').focus(), 80);
  },

  async submitImport() {
    const text = document.getElementById('importText').value.trim();
    if (!text) return UI.toast('先粘贴要导入的内容');

    const btn = document.getElementById('importSubmit');
    btn.disabled = true;
    btn.textContent = '正在导入…';
    try {
      const r = await API.batchImportResources(text);
      const skipped = (r && r.skipped) || [];
      const box = document.getElementById('importResult');
      box.hidden = false;
      box.innerHTML =
        `<p class="import-ok">成功导入 ${r.imported} 条` +
        (skipped.length ? `，跳过 ${skipped.length} 条` : '') + '</p>' +
        (skipped.length
          ? '<ul>' + skipped.slice(0, 50).map(x =>
              `<li>第 ${x.line || '—'} 行：${UI.esc(x.reason)}</li>`).join('') + '</ul>'
            + (skipped.length > 50 ? '<p class="muted">只显示前 50 条…</p>' : '')
          : '');

      if (r.imported) {
        UI.toast('已导入 ' + r.imported + ' 条');
        await this.refreshAll();
      } else {
        UI.toast('没有可导入的行，请对照下面的原因修改');
      }
    } catch (err) {
      UI.toast(err.message);
    } finally {
      btn.disabled = false;
      btn.textContent = '开始导入';
    }
  },

  async uploadFile(file) {
    if (!file) return;
    if (!/^image\/(png|jpeg|jpg|gif|webp)$/i.test(file.type)) {
      return UI.toast('只支持 JPG / PNG / GIF / WEBP 格式的图片');
    }
    
    if (file.size > 20 * 1024 * 1024) {
      return UI.toast('图片超过 20MB，请先压缩再上传');
    }

    const box = document.getElementById('uploadBox');
    const status = document.getElementById('uploadStatus');
    box.classList.add('busy');
    status.textContent = '正在处理图片…';

    try {
      const upload = await this.compressImage(file);
      if (upload.size > 5 * 1024 * 1024) {
        status.textContent = '图片太大';
        return UI.toast('图片超过 5MB，请压缩后再上传');
      }
      status.textContent = upload.size < file.size
        ? '已压缩到 ' + Math.round(upload.size / 1024) + ' KB，正在上传…'
        : '正在上传…';

      const res = await API.uploadCover(upload);
      this.setCover(res.url);
      UI.toast('图片上传成功');
      await this.loadGallery();
      this.galleryTab = 'uploaded';
      document.querySelectorAll('.tab-btn').forEach(b => b.classList.toggle('active', b.dataset.tab === 'uploaded'));
      this.renderGallery();
    } catch (err) {
      status.textContent = '上传失败，请重试';
      UI.toast(err.message);
    } finally {
      box.classList.remove('busy');
    }
  },

  
  bindEvents() {
    
    const themeBtn = document.getElementById('themeBtn');
    if (themeBtn) {
      UI.syncThemeButton();
      themeBtn.addEventListener('click', () => UI.toggleTheme());
    }

    
    
    
    window.addEventListener('admin:conflict', () => {
      
      if (this.page) this.reloadCurrentPage();
    });

    
    document.addEventListener('click', e => {
      const eye = e.target.closest('[data-eye]');
      if (eye) {
        const input = document.getElementById(eye.dataset.eye);
        if (!input) return;
        const show = input.type === 'password';
        input.type = show ? 'text' : 'password';
        eye.classList.toggle('is-on', show);
        input.focus();
        return;
      }

      
      const gen = e.target.closest('[data-pw-gen]');
      if (gen) {
        const input = document.getElementById(gen.dataset.pwGen);
        if (!input) return;
        input.type = 'text';
        const eyeBtn = document.querySelector(`[data-eye="${gen.dataset.pwGen}"]`);
        if (eyeBtn) eyeBtn.classList.add('is-on');
        input.value = this.randomPassword(10);
        input.focus();
        UI.toast('已生成随机密码，保存后记得告诉用户');
        return;
      }

      
      const cp = e.target.closest('[data-pw-copy]');
      if (cp) {
        const input = document.getElementById(cp.dataset.pwCopy);
        if (input && input.value) UI.copy(input.value).then(() => UI.toast('已复制，可以直接发给用户'));
      }
    });

    
    
    const entry = window.__ADMIN_ENTRY__ || 'owner';
    (function applyEntry() {
      const tabs = document.querySelectorAll('#loginTabs .auth-tab');
      const staffTab = [...tabs].find(t => t.dataset.login === 'staff');
      const ownerTab = [...tabs].find(t => t.dataset.login === 'owner');
      const staffForm = document.getElementById('staffForm');
      const ownerForm = document.getElementById('loginForm');

      if (entry === 'staff') {
        tabs.forEach(t => { t.hidden = true; });          
        ownerForm.hidden = true;
        staffForm.hidden = false;
        // 专属地址里已经带上了这是谁，登录页直接告诉他
        const ctx = window.__STAFF__ || null;
        const whoEl = document.getElementById('staffWho');
        if (ctx && ctx.name && whoEl) {
          whoEl.hidden = false;
          whoEl.innerHTML = '你好，<b>' + UI.esc(ctx.name) + '</b>　请输入你的访问密钥';
        }
        document.getElementById('loginTitle').textContent = '协助管理';
        document.getElementById('loginDesc').innerHTML =
          '这是协助管理员入口<br />请用站长分配给你的账号登录';
      } else {
        if (staffTab) staffTab.hidden = true;             
        if (ownerTab) ownerTab.classList.add('active');
        ownerForm.hidden = false;
        staffForm.hidden = true;
      }
    })();

    var accountFormEl = document.getElementById('accountForm');
    if (accountFormEl) accountFormEl.addEventListener('submit', function (e) { e.preventDefault(); Admin.saveAccount(); });

    
    document.querySelectorAll('#loginTabs .auth-tab').forEach(tab => {
      tab.addEventListener('click', () => {
        const staff = tab.dataset.login === 'staff';
        document.querySelectorAll('#loginTabs .auth-tab').forEach(t => t.classList.toggle('active', t === tab));
        document.getElementById('loginForm').hidden = staff;
        document.getElementById('staffForm').hidden = !staff;
        document.getElementById('loginTitle').textContent = staff ? '管理员登录' : '后台管理';
        document.getElementById('loginDesc').innerHTML = staff
          ? '用站长给你的管理员账号登录<br />（用户名或邮箱 + 密码）'
          : '请输入管理密码后进入后台<br />（密码在 server/config.js 里修改）';
        setTimeout(() => {
          const el = document.getElementById(staff ? 'staffKey' : 'passwordInput');
          if (el) el.focus();
        }, 60);
      });
    });

    
    document.getElementById('staffForm').addEventListener('submit', async e => {
      e.preventDefault();
      const key = (document.getElementById('staffKey').value || '').trim();
      if (!key) return UI.toast('请粘贴站长发给你的密钥');
      const btn = document.getElementById('staffLoginBtn');
      btn.disabled = true;
      try {
        // 地址取当前页面的 path（一人一地址），密钥必须与它匹配
        const r = (await API.staffLogin(location.pathname, key)) || {};
        const who = (r.admin || {}).name || '';
        UI.toast('登录成功' + (who ? '，欢迎 ' + who : ''));
        this.showStaffPanel(r.admin);
      } catch (err) {
        UI.toast(err.message || '登录失败');
      } finally {
        btn.disabled = false;
      }
    });

    
    document.getElementById('loginForm').addEventListener('submit', async e => {
      e.preventDefault();
      const pwd = document.getElementById('passwordInput').value.trim();
      if (!pwd) return UI.toast('请输入密码');
      const btn = document.getElementById('loginBtn');
      btn.disabled = true;
      btn.textContent = '登录中…';
      try {
        await API.login(pwd);
        document.getElementById('passwordInput').value = '';
        UI.toast('登录成功');
        this.showPanel();
      } catch (err) {
        UI.toast(err.message);
      } finally {
        btn.disabled = false;
        btn.textContent = '登录后台';
      }
    });

    document.getElementById('logoutBtn').addEventListener('click', () => {
      
      if (API.staffToken) API.staffLogout();
      API.logout();
      UI.toast('已退出登录');
      this.showLogin();
    });

    
    document.getElementById('sideCategories').addEventListener('click', e => {
      const btn = e.target.closest('.side-item');
      if (!btn) return;
      this.state.category = btn.dataset.cat;
      this.state.page = 1;
      this.renderSide();
      this.loadList();
    });

    
    document.getElementById('adminPages').addEventListener('click', e => {
      const btn = e.target.closest('.page-tab');
      if (btn) this.switchPage(btn.dataset.page);
    });

    
    document.getElementById('addNoticeBtn').addEventListener('click', () => this.openNoticeForm(null));
    document.getElementById('reloadNoticeBtn').addEventListener('click', () => { this.loadNotices(); UI.toast('已刷新'); });
    document.getElementById('noticeForm').addEventListener('submit', e => {
      e.preventDefault();
      this.saveNotice();
    });
    document.getElementById('noticeList').addEventListener('click', async e => {
      const li = e.target.closest('.notice-item');
      if (!li) return;
      const id = li.dataset.id;
      const cur = (this.notices || []).find(x => x.id === id);

      if (e.target.closest('[data-edit]')) return this.openNoticeForm(id);

      if (e.target.closest('[data-toggle]')) {
        try {
          await API.updateNotice(id, { active: !(cur && cur.active) });
          UI.toast((cur && cur.active) ? '公告已停用' : '公告已启用');
          this.loadNotices();
        } catch (err) { UI.toast(err.message); }
        return;
      }
      if (e.target.closest('[data-del]')) {
        const ok = await this.ask({
          title: '确定删除这条公告？',
          text: '删除后前台弹窗里不会再出现。',
          list: [cur ? cur.title : id],
          okText: '删除公告'
        });
        if (!ok) return;
        try { await API.deleteNotice(id); UI.toast('公告已删除'); this.loadNotices(); }
        catch (err) { UI.toast(err.message); }
      }
    });

    
    document.getElementById('reloadUsersBtn').addEventListener('click', () => { this.loadUsers(); UI.toast('已刷新'); });

    // 用户设置页：登录 / 注册开关
    document.getElementById('saveUserSettingsBtn').addEventListener('click', () => this.saveUserSettings());
    document.getElementById('reloadUserSettingsBtn').addEventListener('click', () => this.loadUserSettings(true));
    document.getElementById('loginRequiredSwitch').addEventListener('change', () => this.renderUserSettings());
    document.getElementById('registerEnabledSwitch').addEventListener('change', () => this.renderUserSettings());
    
    document.getElementById('addUserBtn').addEventListener('click', () => this.openAddUser());
    document.getElementById('changeAdminPwBtn').addEventListener('click', () => this.openAdminPw());
    document.getElementById('addUserForm').addEventListener('submit', e => { e.preventDefault(); this.saveAddUser(); });
    document.getElementById('adminPwForm').addEventListener('submit', e => { e.preventDefault(); this.saveAdminPw(); });
    document.getElementById('addAdminForm').addEventListener('submit', e => { e.preventDefault(); this.addAdmin(); });
    
    
    document.getElementById('adminList').addEventListener('change', async e => {
      const sw = e.target.closest('.switch');
      if (!sw) return;
      const item = sw.closest('.adm-item');
      const body = { perms: {}, rev: Number(item.dataset.rev) || 0 };
      body.perms[sw.dataset.perm] = sw.checked;
      try {
        await API.updateAdmin(item.dataset.id, body);
        UI.toast('权限已' + (sw.checked ? '开启' : '关闭'));
      } catch (err) {
        UI.toast(err.message);
        sw.checked = !sw.checked;
        this.loadAdmins();                       
      }
    });
    document.getElementById('adminList').addEventListener('click', async e => {
      const item = e.target.closest('.adm-item');
      if (!item) return;
      
      if (e.target.closest('[data-peek]')) {
        const row = e.target.closest('.adm-key-row');
        const code = row && row.querySelector('.adm-key-val');
        const btn = e.target.closest('[data-peek]');
        if (!code || !btn) return;
        const showing = code.dataset.showing === '1';
        code.textContent = showing ? (code.dataset.mask || '') : (code.dataset.full || '');
        code.dataset.showing = showing ? '0' : '1';
        btn.textContent = showing ? '显示' : '隐藏';
        return;
      }
      if (e.target.closest('[data-copy]')) {
        const row = e.target.closest('.adm-key-row');
        const code = row && row.querySelector('.adm-key-val');
        const which = e.target.closest('[data-copy]').dataset.copy;
        // 复制永远用 data-full（完整地址 / 完整密钥），与实际显示是否打码无关
        const text = code ? (code.dataset.full || '') : '';
        if (!text) return;
        UI.copy(text);
        UI.toast(which === 'key' ? '完整密钥已复制' : '完整地址已复制');
        return;
      }
      if (e.target.closest('[data-regen]')) {
        const item = e.target.closest('.adm-item');
        const a = this.admins.find(x => x.id === (item || {}).dataset?.id);
        return this.regenerateAdmin(a);
      }
      if (!e.target.closest('[data-del]')) return;
      const name = item.querySelector('b').textContent;
      const ok = await this.ask({ title: '确定删除这个管理员？', text: '删掉后他就不能再登录后台了。', list: [name], okText: '删除管理员' });
      if (!ok) return;
      try {
        await API.deleteAdmin(item.dataset.id, Number(item.dataset.rev) || 0);
        UI.toast('已删除管理员「' + name + '」');
        this.loadAdmins();
      } catch (err) { UI.toast(err.message); }
    });
    document.getElementById('userForm').addEventListener('submit', e => {
      e.preventDefault();
      this.saveUser();
    });
    document.getElementById('userSearch').addEventListener('input', e => {
      clearTimeout(this._userTimer);
      this._userTimer = setTimeout(() => {
        this.userKeyword = e.target.value.trim();
        this.renderUsers();
      }, 300);
    });
    document.getElementById('userTableBody').addEventListener('click', async e => {
      const tr = e.target.closest('tr[data-id]');
      if (!tr) return;
      const id = tr.dataset.id;
      const u = (this.users || []).find(x => x.id === id);

      if (e.target.closest('[data-edit]')) return this.openUserForm(id);

      if (e.target.closest('[data-toggle]')) {
        try {
          await API.setUserActive(id, !(u && u.active));
          UI.toast((u && u.active) ? '已禁用该账号' : '已启用该账号');
          this.loadUsers();
        } catch (err) { UI.toast(err.message); }
        return;
      }
      if (e.target.closest('[data-del]')) {
        const ok = await this.ask({
          title: '确定删除这个用户？',
          text: '删除后该账号无法再登录，且不可恢复。',
          list: [u ? u.username : id],
          okText: '删除用户'
        });
        if (!ok) return;
        try { await API.deleteUser(id, Number(tr.dataset.rev) || 0); UI.toast('用户已删除'); this.loadUsers(); }
        catch (err) { UI.toast(err.message); }
      }
    });

    
    document.getElementById('adminSearch').addEventListener('input', e => {
      clearTimeout(this._timer);
      this._timer = setTimeout(() => {
        this.state.keyword = e.target.value.trim();
        this.state.page = 1;
        this.loadList();
      }, 400);
    });

    document.getElementById('filterNetdisk').addEventListener('change', e => {
      this.state.netdisk = e.target.value;
      this.state.page = 1;
      this.loadList();
    });
    document.getElementById('filterSort').addEventListener('change', e => {
      this.state.sort = e.target.value;
      this.state.page = 1;
      this.loadList();
    });

    document.getElementById('addBtn').addEventListener('click', () => this.openForm(null));
    document.getElementById('importBtn').addEventListener('click', () => this.openImport());
    document.getElementById('importSubmit').addEventListener('click', () => this.submitImport());
    document.getElementById('reloadBtn').addEventListener('click', () => {
      this.refreshAll();
      UI.toast('已刷新');
    });
    document.getElementById('exportBtn').addEventListener('click', () => this.exportData());

    
    document.getElementById('tableBody').addEventListener('click', async e => {
      const row = e.target.closest('tr');
      if (!row) return;
      const id = row.dataset.id;

      if (e.target.closest('[data-edit]')) {
        
        
        
        try {
          const item = await API.getResource(id);
          if (!item) return UI.toast('这条资源已经不在了，刷新一下看看');
          this.openForm(item);
        } catch (err) {
          UI.toast(err.message || '打不开这条资源，请刷新后重试');
        }
      }
      if (e.target.closest('[data-del]')) {
        const title = row.querySelector('.t').textContent;
        const ok = await this.ask({
          title: '确定删除这条资源？',
          text: '删除后无法恢复，建议先点「导出数据」备份一下。',
          list: [title],
          okText: '删除'
        });
        if (!ok) return;
        try {
          await API.deleteResource(id);
          UI.toast('已删除');
          await this.refreshAll();
        } catch (err) { UI.toast(err.message); }
      }
    });

    
    document.getElementById('checkAll').addEventListener('change', e => {
      const on = e.target.checked;
      document.querySelectorAll('#tableBody [data-check]').forEach(box => {
        box.checked = on;
        if (on) this.selected.add(box.value);
        else this.selected.delete(box.value);
      });
      this.updateBatchBar();
    });

    document.getElementById('tableBody').addEventListener('change', e => {
      const box = e.target.closest('[data-check]');
      if (!box) return;
      if (box.checked) this.selected.add(box.value);
      else this.selected.delete(box.value);
      this.updateBatchBar();
    });

    document.getElementById('batchClear').addEventListener('click', () => this.clearSelection());
    document.getElementById('batchDeleteBtn').addEventListener('click', () => this.batchDelete());

    
    document.getElementById('adminPagination').addEventListener('click', e => {
      const btn = e.target.closest('.page-btn');
      if (!btn || btn.disabled) return;
      this.state.page = Number(btn.dataset.page);
      this.loadList();
      UI.scrollTop();
    });

    
    const auditKeyword = document.getElementById('auditKeyword');
    if (auditKeyword) auditKeyword.addEventListener('input', e => {
      clearTimeout(this._auditTimer);
      this._auditTimer = setTimeout(() => {
        this.auditState.keyword = e.target.value.trim();
        this.auditState.page = 1;
        this.loadAudit();
      }, 400);
    });
    const auditActor = document.getElementById('auditActor');
    if (auditActor) auditActor.addEventListener('change', e => {
      this.auditState.actor = e.target.value; this.auditState.page = 1; this.loadAudit();
    });
    const auditAction = document.getElementById('auditAction');
    if (auditAction) auditAction.addEventListener('change', e => {
      this.auditState.action = e.target.value; this.auditState.page = 1; this.loadAudit();
    });
    const reloadAuditBtn = document.getElementById('reloadAuditBtn');
    if (reloadAuditBtn) reloadAuditBtn.addEventListener('click', () => { this.loadAudit(); UI.toast('已刷新'); });
    document.getElementById('auditPagination').addEventListener('click', e => {
      const btn = e.target.closest('.page-btn');
      if (!btn || btn.disabled) return;
      this.auditState.page = Number(btn.dataset.page);
      this.loadAudit();
      UI.scrollTop();
    });

    
    document.getElementById('reportStatus').addEventListener('change', () => this.loadReports());
    document.getElementById('reloadReportsBtn').addEventListener('click', () => this.loadReports());
    document.getElementById('reportList').addEventListener('click', e => {
      const li = e.target.closest('.report-item');
      if (!li) return;
      const id = li.dataset.id;
      
      if (e.target.closest('[data-edit-res]')) return this.editReportedResource(li.dataset.resource);
      if (e.target.closest('[data-done]')) return this.resolveReport(id, 'resolved');
      if (e.target.closest('[data-ignore]')) return this.resolveReport(id, 'ignored');
      if (e.target.closest('[data-reopen]')) return this.resolveReport(id, 'pending');
      if (e.target.closest('[data-remove]')) return this.removeReportedResource(li);
    });

    
    document.getElementById('backupDownloadBtn').addEventListener('click', () => this.downloadBackup());
    document.getElementById('backupPickBtn').addEventListener('click', () => {
      const input = document.getElementById('backupFile');
      input.value = '';                       
      input.click();
    });
    document.getElementById('backupFile').addEventListener('change', e => {
      this.handleBackupFile(e.target.files && e.target.files[0]);
    });

    this.bindNdForm();
    this.bindTrendChart();          
    this.bindNdList();

    
    
    document.getElementById('manageCatBtn').addEventListener('click', () => this.goCategories());
    document.getElementById('formManageCat').addEventListener('click', () => this.goCategories());
    
    document.getElementById('saveSiteInfoBtn').addEventListener('click', () => this.saveSiteInfo());
    document.getElementById('siteIconPick').addEventListener('click', () => {
      document.getElementById('siteIconFile').click();
    });
    document.getElementById('siteIconFile').addEventListener('change', e => {
      const f = e.target.files && e.target.files[0];
      e.target.value = '';
      if (f) this.uploadSiteIcon(f);
    });
    document.getElementById('siteIconReset').addEventListener('click', () => {
      this._siteIcon = '';
      this.renderSiteIcon();
      UI.toast('已切换为默认图标，点「保存站点信息」后生效');
    });
    const updCheck = document.getElementById('updCheckBtn');
    if (updCheck) updCheck.addEventListener('click', () => this.checkUpdate(false));
    const updApply = document.getElementById('updApplyBtn');
    if (updApply) updApply.addEventListener('click', () => this.applyUpdate());
    const updRestart = document.getElementById('updRestartBtn');
    if (updRestart) updRestart.addEventListener('click', () => this.restartService());
    const updRollback = document.getElementById('updRollbackBtn');
    if (updRollback) updRollback.addEventListener('click', () => this.rollbackUpdate());
    const saveGateBtn = document.getElementById('saveGateBtn');
    if (saveGateBtn) saveGateBtn.addEventListener('click', () => this.saveGate());
    document.getElementById('saveFooterBtn').addEventListener('click', () => this.saveFooter());
    document.getElementById('saveAboutBtn').addEventListener('click', () => this.saveAbout());
    document.getElementById('resetAboutBtn').addEventListener('click', () => {
      ['homeBadgeInput', 'homeSubInput', 'homeIntroInput', 'homeChipsInput', 'homeAboutInput']
        .forEach((id) => { const el = document.getElementById(id); if (el) el.value = ''; });
      UI.toast('已恢复成默认文案，点「保存首页文案」后生效');
    });

    document.getElementById('resetFooterBtn').addEventListener('click', () => {
      document.getElementById('footerContent').value = '';
      this.saveFooter();
    });
    this.bindCatOrder();

    
    const dashPage = document.getElementById('pageDashboard');
    dashPage.addEventListener('click', e => {
      const b = e.target.closest('[data-goto]');
      if (!b) return;
      const to = b.dataset.goto;
      if (to === 'newResource') {
        this.switchPage('resources');
        setTimeout(() => document.getElementById('addBtn').click(), 150);
      } else {
        this.switchPage(to);
      }
    });
    
    dashPage.addEventListener('keydown', e => {
      if (e.key !== 'Enter' && e.key !== ' ') return;
      const card = e.target.closest('[data-goto]');
      if (!card) return;
      e.preventDefault();
      card.click();
    });
    
    const rangeSel = document.getElementById('dashRangeSel');
    if (rangeSel) {
      rangeSel.value = String(this.dashDays || 14);
      rangeSel.addEventListener('change', () => {
        const days = Number(rangeSel.value) || 14;
        if (days === (this.dashDays || 14)) return;
        this.dashDays = days;
        this.renderDashboard();
      });
    }
    
    document.getElementById('groupList').addEventListener('click', e => {
      const btn = e.target.closest('[data-gid]');
      if (!btn) return;
      this.currentGroupId = btn.dataset.gid;
      this.renderGroupList();
      this.renderCatList();
    });

    document.getElementById('addGroupBtn').addEventListener('click', () => this.openCatEditor('group', 'create'));
    document.getElementById('editGroupBtn').addEventListener('click', () => this.openCatEditor('group', 'edit'));
    document.getElementById('delGroupBtn').addEventListener('click', () => this.deleteGroup());
    document.getElementById('moveGroupUp').addEventListener('click', () => this.moveGroup('up'));
    document.getElementById('moveGroupDown').addEventListener('click', () => this.moveGroup('down'));
    document.getElementById('addCatBtn').addEventListener('click', () => this.openCatEditor('category', 'create'));
    document.getElementById('catModalOk').addEventListener('click', () => this.saveCatEditor());
    document.getElementById('catModalName').addEventListener('keydown', e => {
      if (e.key === 'Enter') { e.preventDefault(); this.saveCatEditor(); }
    });

    document.getElementById('catList').addEventListener('click', async e => {
      const li = e.target.closest('.cat-item');
      if (!li) return;
      const id = li.dataset.id;

      if (e.target.closest('[data-move]')) {
        const direction = e.target.closest('[data-move]').dataset.move;
        try {
          await API.moveCategory(id, direction);
          await this.refreshAll();
          this.renderCatList();
        } catch (err) { UI.toast(err.message); }
        return;
      }
      if (e.target.closest('[data-edit]')) {
        this.editorCatId = id;
        this.openCatEditor('category', 'edit');
        return;
      }
      if (e.target.closest('[data-del]')) {
        const name = li.querySelector('.name').textContent;
        const rev = li.dataset.rev || 0;
        const ok = await this.ask({
          title: '确定删除这个分类？',
          text: '分类下面还有资源时是删不掉的，需要先把资源改到别的分类。',
          list: [name],
          okText: '删除分类'
        });
        if (!ok) return;
        try {
          await API.deleteCategory(id, Number(rev) || 0);
          UI.toast('分类已删除');
          await this.refreshAll();
          this.renderCatList();
        } catch (err) { UI.toast(err.message); }
      }
    });

    
    document.getElementById('f-group').addEventListener('change', e => {
      this.fillFormCategories(e.target.value);
    });

    
    ['formModal', 'noticeModal', 'userModal', 'addUserModal', 'adminPwModal', 'adminResetPwModal', 'adminViewPwModal', 'importModal', 'catModal', 'netdiskModal'].forEach(id => {
      document.getElementById(id).addEventListener('click', e => {
        if (e.target.closest('[data-close]')) {
          this.state.editingId = null;
          this.editingCatId = null;
          this.closeModal(id);
        }
      });
    });

    
    document.getElementById('confirmModal').addEventListener('click', e => {
      if (e.target.closest('#confirmOk')) {
        this.closeModal('confirmModal');
        this.resolveAsk(true);
        return;
      }
      if (e.target.closest('[data-close]')) {
        this.closeModal('confirmModal');
        this.resolveAsk(false);
      }
    });

    document.addEventListener('keydown', e => {
      if (e.key !== 'Escape') return;
      
      if (document.getElementById('confirmModal').classList.contains('open')) {
        this.closeModal('confirmModal');
        this.resolveAsk(false);
        return;
      }
      this.state.editingId = null;
      this.editingCatId = null;
      this.closeModal('formModal');
      this.closeModal('noticeModal');
      this.closeModal('userModal');
      this.closeModal('addUserModal');
      this.closeModal('adminPwModal');
      
      this.closeModal('adminResetPwModal');
      this.closeModal('adminViewPwModal');
      this.closeModal('importModal');
    });

    
    const uploadBox = document.getElementById('uploadBox');
    const fileInput = document.getElementById('coverFile');
    document.getElementById('uploadPreview').addEventListener('click', () => fileInput.click());
    fileInput.addEventListener('change', () => {
      if (fileInput.files[0]) this.uploadFile(fileInput.files[0]);
      fileInput.value = '';   
    });

    ['dragenter', 'dragover'].forEach(ev => uploadBox.addEventListener(ev, e => {
      e.preventDefault();
      uploadBox.classList.add('drag');
    }));
    ['dragleave', 'dragend', 'drop'].forEach(ev => uploadBox.addEventListener(ev, e => {
      e.preventDefault();
      if (ev !== 'drop' || !e.relatedTarget || !uploadBox.contains(e.relatedTarget)) uploadBox.classList.remove('drag');
    }));
    uploadBox.addEventListener('drop', e => {
      uploadBox.classList.remove('drag');
      const file = e.dataTransfer.files && e.dataTransfer.files[0];
      if (file) this.uploadFile(file);
    });

    
    document.addEventListener('paste', e => {
      if (!document.getElementById('formModal').classList.contains('open')) return;
      const items = (e.clipboardData && e.clipboardData.files) || [];
      if (items[0]) this.uploadFile(items[0]);
    });

    document.getElementById('removeCover').addEventListener('click', e => {
      e.stopPropagation();
      this.setCover('');
    });

    
    document.querySelectorAll('.tab-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        this.galleryTab = btn.dataset.tab;
        document.querySelectorAll('.tab-btn').forEach(b => b.classList.toggle('active', b === btn));
        this.renderGallery();
      });
    });
    document.getElementById('coverGallery').addEventListener('click', e => {
      const item = e.target.closest('.gallery-item');
      if (item) this.setCover(item.dataset.url);
    });

    
    document.getElementById('addLinkBtn').addEventListener('click', () => {
      document.getElementById('linkRows').insertAdjacentHTML('beforeend', this.linkRowHtml({}));
      const rows = document.querySelectorAll('#linkRows .link-edit');
      const last = rows[rows.length - 1];
      if (last) last.querySelector('.link-edit-link').focus();
    });

    document.getElementById('linkRows').addEventListener('click', e => {
      const btn = e.target.closest('[data-remove]');
      if (!btn) return;
      const rows = [...document.querySelectorAll('#linkRows .link-edit')];
      if (rows.length <= 1) {
        
        rows[0].querySelectorAll('input').forEach(input => { input.value = ''; });
        UI.toast('至少要保留一行');
        return;
      }
      btn.closest('.link-edit').remove();
    });

    
    document.getElementById('resourceForm').addEventListener('submit', e => {
      e.preventDefault();
      this.save(false);
    });
    document.getElementById('saveNextBtn').addEventListener('click', () => this.save(true));
  },

  openModal(id) {
    const el = document.getElementById(id);
    if (!el) return;
    
    this._modalReturnFocus = document.activeElement;
    el.classList.add('open');
    
    if (!el.getAttribute('aria-label')) {
      const title = el.querySelector('h2, .modal-title, .pane-title');
      const text = title ? title.textContent.trim() : '';
      if (text) el.setAttribute('aria-label', text);
    }
    
    UI.lockScroll();
    setTimeout(() => { try { el.focus({ preventScroll: true }); } catch (e) {  } }, 40);
  },

  closeModal(id) {
    const el = document.getElementById(id);
    if (el) el.classList.remove('open');
    
    const stillOpen = ['formModal', 'noticeModal', 'userModal', 'addUserModal', 'adminPwModal', 'adminResetPwModal', 'adminViewPwModal', 'confirmModal', 'importModal', 'catModal', 'netdiskModal']
      .some(x => {
        const n = document.getElementById(x);
        return n && n.classList.contains('open');
      });
    if (!stillOpen) {
      UI.unlockScroll();
      
      const back = this._modalReturnFocus;
      this._modalReturnFocus = null;
      if (back && back.focus && document.contains(back)) back.focus();
    }
  },

  
  switchPage(page, skipLoad = false) {
    // 版本更新只给站长：即使被手动调到也直接挡回去（后端 /api/update/* 也会再校验一次）
    if (page === 'update' && window.__ADMIN_ENTRY__ === 'staff') {
      UI.toast('版本更新只有站长可以使用');
      return;
    }
    const pages = ['dashboard', 'notice', 'resources', 'users', 'usersettings', 'admins', 'account', 'categories', 'netdisks', 'reports', 'footer', 'audit', 'backup', 'update'];
    const target = pages.includes(page) ? page : 'resources';
    this.page = target;

    document.querySelectorAll('#adminPages .page-tab').forEach(btn => {
      btn.classList.toggle('active', btn.dataset.page === target);
    });
    // 手机端后台导航是横向滚动条：切页后把当前项滚到可视区中间
    try {
      const rail = document.getElementById('adminPages');
      const active = rail && rail.querySelector('.page-tab.active');
      if (rail && active && rail.scrollWidth > rail.clientWidth + 4) {
        const left = active.offsetLeft - (rail.clientWidth - active.offsetWidth) / 2;
        rail.scrollTo({ left: Math.max(0, left), behavior: 'smooth' });
      }
    } catch (e) { /* 忽略 */ }
    pages.forEach(p => {
      document.getElementById('page' + p.charAt(0).toUpperCase() + p.slice(1)).hidden = p !== target;
    });
    
    const isResources = target === 'resources';
    document.getElementById('catSideBox').hidden = !isResources;
    document.getElementById('adminWork').classList.toggle('is-wide', !isResources);

    if (skipLoad) return;
    if (target === 'notice') this.loadNotices();
    else if (target === 'footer') this.loadFooter();
    else if (target === 'update') this.checkUpdate(true);
    else if (target === 'users') this.loadUsers();
    else if (target === 'usersettings') this.loadUserSettings();
    else if (target === 'admins') this.loadAdmins();
    else if (target === 'account') this.loadAccount();
    else if (target === 'categories') this.renderCatView();
    else if (target === 'netdisks') this.renderNdList();
    else if (target === 'reports') this.loadReports();
    else if (target === 'backup') this.loadBackupInfo();
    else if (target === 'audit') this.loadAudit();
    else if (target === 'dashboard') this.renderDashboard();
    else this.loadList();
  },

  
  async loadNotices() {
    const box = document.getElementById('noticeList');
    box.innerHTML = '<li class="notice-empty muted">正在加载…</li>';
    try {
      this.notices = await API.getNotices(true);   
      this.renderNotices();
    } catch (err) {
      box.innerHTML = `<li class="notice-empty muted">${UI.esc(err.message)}</li>`;
    }
  },

  renderNotices() {
    const list = this.notices || [];
    const box = document.getElementById('noticeList');
    document.getElementById('noticeCount').textContent = `共 ${list.length} 条公告`;

    if (!list.length) {
      box.innerHTML = '<li class="notice-empty muted">还没有公告，点右上角「发布公告」写一条吧</li>';
      return;
    }
    box.innerHTML = list.map(n => {
      
      const pending = n.publishAt && new Date(n.publishAt).getTime() > Date.now();
      const repeat = Number(n.repeatDays) || 0;
      const flags = [];
      if (pending) flags.push('<span class="pill pill-more">定时 ' +
        UI.esc(this.toLocalInput(n.publishAt).replace('T', ' ')) + '</span>');
      if (repeat > 0) flags.push('<span class="pill pill-more">每 ' + repeat + ' 天弹一次</span>');
      return `
      <li class="notice-item ${n.active ? '' : 'is-off'} ${n.pinned ? 'is-pinned' : ''}" data-id="${UI.esc(n.id)}">
        <div class="notice-main">
          <div class="notice-title">
            ${n.pinned ? '<span class="pill" style="background:var(--primary)">置顶</span>' : ''}
            ${n.active ? '' : '<span class="pill pill-more">已停用</span>'}
            ${flags.join('')}
            ${String(n.title || '').trim() ? UI.esc(n.title) : '<span class="muted">（未填标题）</span>'}
          </div>
          <div class="notice-text">${String(n.content || '').trim()
            ? UI.esc(n.content)
            : '<span class="muted">（无正文）</span>'}</div>
          <div class="notice-meta">${UI.formatDate(n.updatedAt || n.createdAt)}</div>
        </div>
        <div class="row-actions">
          <button class="btn btn-ghost btn-sm" type="button" data-toggle>${n.active ? '停用' : '启用'}</button>
          <button class="btn btn-ghost btn-sm" type="button" data-edit>编辑</button>
          <button class="btn btn-danger btn-sm" type="button" data-del>删除</button>
        </div>
      </li>`;
    }).join('');
  },

  
  toLocalInput(iso) {
    if (!iso) return '';
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return '';
    const p = n => String(n).padStart(2, '0');
    return d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate()) +
      'T' + p(d.getHours()) + ':' + p(d.getMinutes());
  },

  openNoticeForm(id) {
    const n = id ? (this.notices || []).find(x => x.id === id) : null;
    document.getElementById('noticeFormTitle').textContent = n ? '编辑公告' : '发布公告';
    document.getElementById('n-id').value = n ? n.id : '';
    document.getElementById('n-title').value = n ? n.title : '';
    document.getElementById('n-content').value = n ? n.content : '';
    document.getElementById('n-active').checked = n ? n.active !== false : true;
    document.getElementById('n-pinned').checked = n ? !!n.pinned : false;
    document.getElementById('n-publishAt').value = n ? this.toLocalInput(n.publishAt) : '';
    document.getElementById('n-repeatDays').value = String(n ? (Number(n.repeatDays) || 0) : 0);
    this.openModal('noticeModal');
    setTimeout(() => document.getElementById('n-title').focus(), 80);
  },

  async saveNotice() {
    const id = document.getElementById('n-id').value;
    const publishRaw = document.getElementById('n-publishAt').value;
    const repeatRaw = document.getElementById('n-repeatDays').value;
    const payload = {
      title: document.getElementById('n-title').value.trim(),
      content: document.getElementById('n-content').value.trim(),
      active: document.getElementById('n-active').checked,
      pinned: document.getElementById('n-pinned').checked,
      
      publishAt: publishRaw ? new Date(publishRaw).toISOString() : '',
      repeatDays: Math.max(0, Math.min(365, Math.floor(Number(repeatRaw) || 0)))
    };
    
    if (!payload.content) return UI.toast('公告内容不能为空');
    if (publishRaw && Number.isNaN(new Date(publishRaw).getTime())) {
      return UI.toast('发布时间格式不对');
    }

    const btn = document.getElementById('saveNoticeBtn');
    btn.disabled = true;
    try {
      if (id) await API.updateNotice(id, payload);
      else await API.createNotice(payload);
      UI.toast(id ? '公告已保存' : '公告已发布');
      this.closeModal('noticeModal');
      this.loadNotices();
    } catch (err) {
      UI.toast(err.message);
    } finally {
      btn.disabled = false;
    }
  },

  
  async loadUsers() {
    const tbody = document.getElementById('userTableBody');
    tbody.innerHTML = '<tr><td colspan="5" style="text-align:center;padding:38px" class="muted">正在加载…</td></tr>';
    try {
      this.users = await API.getUsers();
      this.renderUsers();
    } catch (err) {
      tbody.innerHTML = `<tr><td colspan="5" style="text-align:center;padding:38px" class="muted">${UI.esc(err.message)}</td></tr>`;
    }
  },

  renderUsers() {
    const raw = (this.userKeyword || '').trim();
    const kw = raw.toLowerCase();
    const all = this.users || [];
    
    const isNumeric = /^\d+$/.test(raw);
    const list = all.filter(u => {
      if (!kw) return true;
      const uid = String(u.uid || '');
      const id = String(u.id || '');
      if (isNumeric) {
        return uid.startsWith(raw) || id.toLowerCase().startsWith(kw);
      }
      return String(u.username || '').toLowerCase().includes(kw)
        || String(u.email || '').toLowerCase().includes(kw)
        || uid === raw
        || id === raw;
    });

    const tbody = document.getElementById('userTableBody');
    
    document.getElementById('userCount').textContent = kw
      ? `找到 ${list.length} 个（共 ${all.length}）`
      : `共 ${all.length} 个用户`;

    if (!list.length) {
      let msg;
      if (!all.length) {
        msg = '还没有用户注册，前台右上角「登录 / 注册」可以注册';
      } else if (isNumeric) {
        msg = '没有 UID 以「' + UI.esc(raw) + '」开头的用户，检查一下数字是否正确（UID 是注册时分配的一串数字）';
      } else {
        msg = '没有匹配「' + UI.esc(raw) + '」的用户，可以试试用户名 / 邮箱 / 用户 ID';
      }
      tbody.innerHTML = `<tr><td colspan="6" style="text-align:center;padding:44px" class="muted">
        ${msg}</td></tr>`;
      return;
    }
    tbody.innerHTML = list.map(u => `
      <tr data-id="${UI.esc(u.id)}" data-rev="${u.rev || 0}">
        <td class="cell-regno">${u.uid || '-'}</td>
        <td>
          <div class="cell-res">
            <div>
              <div class="t">${UI.esc(u.username)}</div>
              <div class="s">${u.lastLoginAt ? '最近登录 ' + UI.formatDate(u.lastLoginAt) : '从未登录'}</div>
            </div>
          </div>
        </td>
        <td>${UI.esc(u.email || '—')}</td>
        <td>${UI.formatDate(u.createdAt)}</td>
        <td>${u.active
          ? '<span class="pill" style="background:var(--success)">正常</span>'
          : '<span class="pill pill-more">已禁用</span>'}</td>
        <td>
          <div class="row-actions">
            <button class="btn btn-ghost btn-sm" type="button" data-edit>编辑</button>
            <button class="btn btn-ghost btn-sm" type="button" data-toggle>${u.active ? '禁用' : '启用'}</button>
            <button class="btn btn-danger btn-sm" type="button" data-del>删除</button>
          </div>
        </td>
      </tr>`).join('');
  },

  /* ---------- 用户设置（登录 / 注册开关） ---------- */
  async loadUserSettings(showToast) {
    try {
      const d = (await API.getUserSettings()) || {};
      this.userSettings = d;
      const login = document.getElementById('loginRequiredSwitch');
      const reg = document.getElementById('registerEnabledSwitch');
      if (login) login.checked = d.loginRequired !== false;
      if (reg) reg.checked = d.registerEnabled !== false;
      this.renderUserSettings();
      if (showToast) UI.toast('已重新读取用户设置');
    } catch (err) {
      UI.toast(err.message || '读取用户设置失败');
    }
  },

  renderUserSettings() {
    const login = document.getElementById('loginRequiredSwitch');
    const reg = document.getElementById('registerEnabledSwitch');
    const loginOn = !!(login && login.checked);
    const regOn = !!(reg && reg.checked);

    const loginState = document.getElementById('loginSwitchState');
    if (loginState) {
      loginState.textContent = loginOn ? '已开启 · 必须登录' : '已关闭 · 免登录浏览';
      loginState.classList.toggle('is-on', loginOn);
      loginState.classList.toggle('is-off', !loginOn);
    }
    const loginDesc = document.getElementById('loginSwitchDesc');
    if (loginDesc) {
      loginDesc.textContent = loginOn
        ? '访客必须先登录或注册，才能进入中心与浏览资源'
        : '访客无需登录即可浏览资源；登录仅用于点赞、收藏与我的中心';
    }
    const regState = document.getElementById('registerSwitchState');
    if (regState) {
      regState.textContent = regOn ? '已开放' : '已关闭';
      regState.classList.toggle('is-on', regOn);
      regState.classList.toggle('is-off', !regOn);
    }
  },

  async saveUserSettings() {
    const btn = document.getElementById('saveUserSettingsBtn');
    const login = document.getElementById('loginRequiredSwitch');
    const reg = document.getElementById('registerEnabledSwitch');
    if (!btn || !login || !reg) return;
    const payload = {
      loginRequired: !!login.checked,
      registerEnabled: !!reg.checked
    };
    if (this.userSettings && this.userSettings.rev !== undefined) payload.rev = this.userSettings.rev;
    btn.disabled = true;
    const oldText = btn.textContent;
    btn.textContent = '保存中…';
    try {
      const d = (await API.saveUserSettings(payload)) || {};
      this.userSettings = d;
      UI.toast('用户设置已保存');
      this.loadUserSettings();
    } catch (err) {
      UI.toast(err.message || '保存失败');
      if (err && err.status === 409) this.loadUserSettings();
    } finally {
      btn.disabled = false;
      btn.textContent = oldText;
    }
  },

  
  openUserForm(id) {
    const u = (this.users || []).find(x => x.id === id);
    if (!u) return;
    document.getElementById('userFormTitle').textContent = '编辑用户：' + u.username;
    document.getElementById('u-id').value = u.id;
    document.getElementById('u-regno').value = u.uid || '—';
    document.getElementById('u-username').value = u.username || '';
    document.getElementById('u-email').value = u.email || '';
    document.getElementById('u-password').value = '';      
    document.getElementById('u-active').checked = u.active !== false;
    this.openModal('userModal');
    setTimeout(() => document.getElementById('u-username').focus(), 80);
  },

  async saveUser() {
    const id = document.getElementById('u-id').value;
    const payload = {
      username: document.getElementById('u-username').value.trim(),
      email: document.getElementById('u-email').value.trim(),
      active: document.getElementById('u-active').checked
    };
    const pwd = document.getElementById('u-password').value.trim();
    if (pwd) payload.password = pwd;
    if (!payload.username) return UI.toast('用户名不能为空');
    
    const tr = document.querySelector('#userTableBody tr[data-id="' + CSS.escape(id) + '"]');
    if (tr) payload.rev = Number(tr.dataset.rev) || 0;

    const btn = document.getElementById('saveUserBtn');
    btn.disabled = true;
    try {
      await API.updateUser(id, payload);
      UI.toast(pwd ? '已保存，并帮该用户重置了密码' : '用户资料已保存');
      this.closeModal('userModal');
      this.loadUsers();
    } catch (err) {
      UI.toast(err.message);
      this.loadUsers();
    } finally {
      btn.disabled = false;
    }
  },

  
  
  renderNdList() {
    const box = document.getElementById('ndList');
    if (!box) return;
    const list = this.netdisks || [];
    if (!list.length) {
      box.innerHTML = '<li class="cat-empty">还没有网盘类型，先在上面添加一个</li>';
      return;
    }
    box.innerHTML = list.map((n, i) => `
      <li class="cat-item nd-item" data-name="${UI.esc(n.name)}">
        <span class="cat-dot" style="background:${UI.esc(n.color)}"></span>
        <input class="input nd-name" value="${UI.esc(n.name)}" maxlength="12" data-name-input
               title="改名字会同步更新用到它的资源" />
        <span class="nd-usage" title="该网盘下共有多少条链接（一个资源可以挂多个网盘）">
          <b>${n.count || 0}</b> 条链接
        </span>
        <input class="color-input" type="color" value="${UI.esc(n.color)}" data-color title="换个颜色" />
        <button class="btn btn-sm" type="button" data-save>保存</button>
        <span class="ops">
          <button class="icon-op" type="button" data-move="up" title="上移" ${i === 0 ? 'disabled' : ''}>${ICONS.up}</button>
          <button class="icon-op" type="button" data-move="down" title="下移" ${i === list.length - 1 ? 'disabled' : ''}>${ICONS.down}</button>
          <button class="icon-op danger" type="button" data-del title="删除">${ICONS.trash}</button>
        </span>
      </li>`).join('');
  },

  
  bindNdList() {
    const box = document.getElementById('ndList');
    if (!box) return;
    const findItem = el => el.closest('.cat-item');
    box.addEventListener('click', async e => {
      const li = findItem(e.target);
      if (!li) return;
      const name = li.dataset.name;
      const input = li.querySelector('[data-name-input]');
      const color = li.querySelector('[data-color]');

      if (e.target.closest('[data-move]')) {
        const direction = e.target.closest('[data-move]').dataset.move;
        try {
          await API.moveNetdisk(name, direction);
          await this.refreshAll();
          this.renderNdList();
        } catch (err) { UI.toast(err.message); }
        return;
      }
      if (e.target.closest('[data-save]')) {
        try {
          const item = await API.updateNetdisk(name, { name: input.value.trim(), color: color.value });
          UI.toast('已保存');
          await this.refreshAll();
          this.renderNdList();
        } catch (err) { UI.toast(err.message); }
        return;
      }
      if (e.target.closest('[data-del]')) {
        
        const item = (this.netdisks || []).find(n => n.name === name) || {};
        const used = Number(item.count) || 0;
        const ok = await this.ask({
          title: '确定删除这个网盘类型？',
          text: used
            ? '「' + name + '」下面还有 ' + used + ' 条链接，系统会拒绝删除 —— 请先把那些资源改成别的网盘。'
            : '删除后，前台「网盘」筛选和资源表单里都不再出现它。',
          list: [name],
          okText: '删除网盘',
          danger: true
        });
        if (!ok) return;
        try {
          await API.deleteNetdisk(name);
          UI.toast('已删除「' + name + '」');
          await this.refreshAll();
          this.renderNdList();
        } catch (err) { UI.toast(err.message); }
      }
    });
  },

  
  bindNdForm() {
    const btn = document.getElementById('addNetdiskBtn');
    if (btn) btn.addEventListener('click', () => this.openNetdiskModal());

    const ok = document.getElementById('ndModalOk');
    if (ok) ok.addEventListener('click', () => this.saveNetdisk());

    const name = document.getElementById('ndName');
    if (name) {
      name.addEventListener('input', () => {
        const cnt = document.getElementById('ndNameCount');
        if (cnt) cnt.textContent = name.value.trim().length + '/10';
        name.removeAttribute('aria-invalid');
        const err = document.getElementById('ndNameErr');
        if (err) err.hidden = true;       
      });
      
      name.addEventListener('keydown', e => {
        if (e.key === 'Enter') { e.preventDefault(); this.saveNetdisk(); }
      });
    }

    const modal = document.getElementById('netdiskModal');
    if (modal) {
      modal.addEventListener('click', e => {
        if (e.target.closest('[data-close]')) this.closeNetdiskModal();
      });
    }
  },

  openNetdiskModal() {
    const modal = document.getElementById('netdiskModal');
    if (!modal) return;
    document.getElementById('ndName').value = '';
    document.getElementById('ndNameCount').textContent = '0/10';
    document.getElementById('ndColor').value = '#2b6cff';
    const err = document.getElementById('ndNameErr');
    if (err) { err.hidden = true; err.textContent = ''; }
    this.openModal('netdiskModal');       
    setTimeout(() => document.getElementById('ndName').focus(), 60);
  },

  closeNetdiskModal() {
    this.closeModal('netdiskModal');
  },

  async saveNetdisk() {
    const input = document.getElementById('ndName');
    const err = document.getElementById('ndNameErr');
    const okBtn = document.getElementById('ndModalOk');
    const name = (input.value || '').trim();

    
    const fail = msg => {
      if (err) { err.hidden = false; err.textContent = msg; }
      input.setAttribute('aria-invalid', 'true');
      input.focus();
    };
    if (!name) return fail('请填写网盘名称');
    if (name.length > 10) return fail('名称最多 10 个字');
    const exists = ((this.site && this.site.netdisks) || [])
      .some(n => String(n.name || '') === name);
    if (exists) return fail('「' + name + '」已经存在了');

    if (okBtn) { okBtn.disabled = true; okBtn.textContent = '添加中…'; }
    try {
      await API.addNetdisk({ name, color: document.getElementById('ndColor').value });
      this.closeNetdiskModal();
      UI.toast('已添加「' + name + '」');
      await this.refreshAll();
      this.renderNdList();
    } catch (e) {
      fail(e.message || '添加失败，请稍后再试');
    } finally {
      if (okBtn) { okBtn.disabled = false; okBtn.textContent = '添加'; }
    }
  },

  
  
  bindCatOrder() {
    const box = document.getElementById('catList');
    if (!box) return;
    box.addEventListener('change', async e => {
      const input = e.target.closest('[data-order]');
      if (!input) return;
      const li = input.closest('.cat-item');
      if (!li) return;
      try {
        await API.updateCategory(li.dataset.id, { order: input.value });
        UI.toast('排序序号已保存');
        await this.refreshAll();
        this.renderCatList();
      } catch (err) {
        UI.toast(err.message);
        this.renderCatList();
      }
    });
  },

  
  async loadFooter() {
    try {
      const f = (await API.getSettings()) || {};
      document.getElementById('siteNameInput').value = f.siteName || '';
      document.getElementById('siteTitleInput').value = f.siteTitle || '';
      this._siteIcon = f.siteIcon || '';
      this.renderSiteIcon();
      document.getElementById('footerContent').value = f.footerContent || '';
      document.getElementById('homeBadgeInput').value = f.homeBadge || '';
      document.getElementById('homeSubInput').value = f.homeSub || '';
      document.getElementById('homeIntroInput').value = f.homeIntro || '';
      document.getElementById('homeChipsInput').value = f.homeChips || '';
      document.getElementById('homeAboutInput').value = f.homeAbout || '';
      
      const gateOn = document.getElementById('gateEnabled');
      const gatePwd = document.getElementById('gatePwd');
      const gateState = document.getElementById('gateState');
      const gateHint = document.getElementById('gatePwdHint');
      this._gateHasPwd = !!f.hasGatePassword;
      if (gateOn) gateOn.checked = !!f.gateEnabled;
      if (gatePwd) gatePwd.value = '';
      if (gateState) {
        gateState.textContent = f.gateEnabled ? '已启用' : (f.hasGatePassword ? '已设置，未启用' : '未启用');
      }
      if (gateHint) {
        gateHint.textContent = f.hasGatePassword ? '已设置（留空则不修改）' : '至少 4 位';
      }
    } catch (err) {  }
  },

  
  /* ============ 版本更新 ============ */

  /** 检查更新。silent=true 时不弹提示（页面加载用） */
  async checkUpdate(silent) {
    const btn = document.getElementById('updCheckBtn');
    if (btn) { btn.disabled = true; btn.textContent = '检查中…'; }
    const set = (id, v) => { const el = document.getElementById(id); if (el) el.textContent = v; };
    try {
      const d = (await API.checkUpdate()) || {};
      set('updCurrent', d.current || '—');
      set('updLatest', d.latest || '—');
      set('updRepo', (d.repo || '—') + (d.branch ? ' · ' + d.branch : ''));
      set('updDate', d.latestDate ? new Date(d.latestDate).toLocaleString() : '');
      set('updCommitMsg', d.latestMessage || '—');
      set('updCommitMeta', d.latestSha ? '提交 ' + String(d.latestSha).slice(0, 7) : '');

      const env = [];
      env.push(d.isGit ? 'git 仓库' : '非 git 仓库');
      env.push(d.supervised ? 'PM2/systemd 托管' : '未托管');
      if (d.dirty) env.push('有本地改动');
      set('updEnv', env.join(' · '));

      const applyBtn = document.getElementById('updApplyBtn');
      const restartBtn = document.getElementById('updRestartBtn');
      const rollBtn = document.getElementById('updRollbackBtn');
      const state = document.getElementById('updState');
      const msg = document.getElementById('updMsg');

      if (!d.ok) {
        if (state) state.textContent = '无法检查';
        if (msg) msg.textContent = (d.message || '无法连接更新源') + (d.hint ? '　' + d.hint : '');
        if (applyBtn) applyBtn.disabled = true;
        if (restartBtn) restartBtn.disabled = true;
        return;
      }

      const hadBefore = !!(d.state && d.state.before);
      if (d.hasUpdate) {
        if (state) state.textContent = '有新版本';
        if (msg) msg.textContent = '发现新版本 ' + d.latest + '，当前是 ' + d.current + '。更新会保留全部数据。';
        if (applyBtn) applyBtn.disabled = !d.canApply;
        if (restartBtn) restartBtn.disabled = false;
        if (rollBtn) rollBtn.disabled = !hadBefore;

        if (!silent && !this._updateAsked) {
          this._updateAsked = true;
          const go = await this.ask({
            title: '发现新版本',
            text: '仓库里有一个新版本（' + d.latest + '）。\n' +
                  '更新只替换网站代码，data/ 里的资源、用户、设置都不会动，而且更新前会自动备份。\n\n' +
                  '现在就更新吗？更新完需要重启服务才生效。',
            okText: '立即更新',
            cancelText: '稍后再说',
            danger: false
          });
          if (go) return this.applyUpdate();
        }
      } else {
        if (state) state.textContent = '已是最新';
        if (msg) msg.textContent = '当前已是最新版本（' + d.current + '）。';
        if (applyBtn) applyBtn.disabled = true;
        if (restartBtn) restartBtn.disabled = !d.supervised;
        if (rollBtn) rollBtn.disabled = !hadBefore;
      }
    } catch (err) {
      const state = document.getElementById('updState');
      const msg = document.getElementById('updMsg');
      if (state) state.textContent = '检查失败';
      if (msg) msg.textContent = err.message || '检查失败';
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = '检查更新'; }
    }
  },

  /** 执行更新（更新前会备份 data/） */
  async applyUpdate() {
    const go = await this.ask({
      title: '确认更新代码',
      text: '整个过程：备份 data/ → 拉取代码 → 校验数据仍在。\n' +
            '更新期间站点仍可访问，完成后需要重启服务才生效。',
      okText: '开始更新',
      cancelText: '取消',
      danger: false
    });
    if (!go) return;

    const btn = document.getElementById('updApplyBtn');
    if (btn) { btn.disabled = true; btn.textContent = '更新中…'; }
    try {
      const r = (await API.applyUpdate(false)) || {};
      if (!r.ok) { UI.toast(r.message || '更新失败'); return; }
      UI.toast(r.changed ? '代码已更新到 ' + r.after + '，请重启服务' : '已是最新版本');
      if (r.changed) {
        const restart = await this.ask({
          title: '更新完成，需要重启',
          text: r.supervised
            ? '代码已更新。现在重启服务让它生效吗？重启约 2 秒，期间访问会短暂中断。'
            : '代码已更新。但当前进程不由 PM2/systemd 托管，网页重启会让站点停掉，' +
              '请在服务器上手动重启（systemctl restart shiguangwu 或 pm2 restart shiguangwu）。',
          okText: r.supervised ? '立即重启' : '知道了',
          cancelText: '稍后',
          danger: false
        });
        if (restart && r.supervised) return this.restartService();
      }
      this.checkUpdate(true);
    } catch (err) {
      UI.toast(err.message || '更新失败');
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = '立即更新'; }
    }
  },

  async restartService() {
    try {
      await API.restartService();
      UI.toast('服务正在重启…');
      setTimeout(() => location.reload(), 3000);
    } catch (err) {
      UI.toast(err.message || '重启失败');
    }
  },

  async rollbackUpdate() {
    const go = await this.ask({
      title: '回滚到上一版',
      text: '会把代码退回更新前的版本（数据同样不受影响）。确认回滚吗？',
      okText: '回滚',
      cancelText: '取消'
    });
    if (!go) return;
    try {
      const r = (await API.rollbackUpdate()) || {};
      UI.toast(r.message || '已回滚');
      setTimeout(() => location.reload(), 1500);
    } catch (err) {
      UI.toast(err.message || '回滚失败');
    }
  },


  async saveGate() {
    const btn = document.getElementById('saveGateBtn');
    const pwdInput = document.getElementById('gatePwd');
    const pwd = pwdInput.value.trim();
    const enabled = document.getElementById('gateEnabled').checked;

    if (pwd && pwd.length < 4) return UI.toast('访问密码至少 4 位');
    if (pwd.length > 64) return UI.toast('访问密码太长了（最多 64 位）');
    if (enabled && !pwd && !this._gateHasPwd) {
      pwdInput.focus();
      return UI.toast('请先设置一个访问密码，再启用');
    }

    const body = { gateEnabled: enabled };
    if (pwd) body.gatePassword = pwd;

    btn.disabled = true;
    try {
      await API.saveSettings(body);
      pwdInput.value = '';
      if (pwd) this._gateHasPwd = true;
      UI.toast(enabled
        ? (pwd ? '已启用访问密码，请把口令告诉需要访问的人' : '访问密码已启用')
        : '已关闭访问密码，访客可以直接浏览');
      this.loadFooter();
    } catch (err) {
      UI.toast(err.message);
    } finally {
      btn.disabled = false;
    }
  },

  
  renderSiteIcon(pending) {
    const img = document.getElementById('siteIconPreview');
    const state = document.getElementById('siteIconState');
    if (img) img.src = this._siteIcon || '/favicon.svg?v=20261023';
    if (state) state.textContent = pending ? '已上传，点保存后生效' : (this._siteIcon ? '当前：自定义' : '当前：默认');
  },

  async saveSiteInfo() {
    const btn = document.getElementById('saveSiteInfoBtn');
    const siteName = document.getElementById('siteNameInput').value.trim();
    const siteTitle = document.getElementById('siteTitleInput').value.trim();
    btn.disabled = true;
    try {
      await API.saveSettings({ siteName, siteTitle, siteIcon: this._siteIcon || '' });
      const name = siteName || (this.site && this.site.siteName) || '拾光坞';
      document.querySelectorAll('[data-site-name]').forEach(el => { el.textContent = name; });
      UI.toast('站点信息已保存，前台刷新后生效');
    } catch (err) {
      UI.toast(err.message);
    } finally {
      btn.disabled = false;
    }
  },

  async uploadSiteIcon(file) {
    if (!file) return;
    if (file.size > 5 * 1024 * 1024) return UI.toast('图标请压缩到 5MB 以内');
    try {
      const r = await API.uploadSiteIcon(file);
      this._siteIcon = (r && r.url) || '';
      this.renderSiteIcon(true);
      UI.toast('图标已上传，点「保存站点信息」后生效');
    } catch (err) {
      UI.toast(err.message);
    }
  },

  /** 保存首页「关于本站」文字（含 text / html 两种形式） */
  async saveAbout() {
    const btn = document.getElementById('saveAboutBtn');
    const val = (id) => { const el = document.getElementById(id); return el ? el.value : ''; };
    if (btn) { btn.disabled = true; btn.textContent = '保存中…'; }
    try {
      await API.saveSettings({
        homeBadge: val('homeBadgeInput'),
        homeSub: val('homeSubInput'),
        homeIntro: val('homeIntroInput'),
        homeChips: val('homeChipsInput'),
        homeAbout: val('homeAboutInput')
      });
      UI.toast('首页文案已保存');
    } catch (err) {
      UI.toast(err.message || '保存失败');
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = '保存首页文案'; }
    }
  },

  async saveFooter() {
    const btn = document.getElementById('saveFooterBtn');
    const content = document.getElementById('footerContent').value;
    btn.disabled = true;
    try {
      await API.saveSettings({ footerContent: content });
      UI.toast(content.trim() ? '页脚已保存，前台刷新就能看到' : '已恢复默认页脚');
    } catch (err) {
      UI.toast(err.message);
    } finally {
      btn.disabled = false;
    }
  },

  
  async loadAccount() {
    try {
      const me = await API.staffMe();
      if (!me) { UI.toast('请先登录'); return; }
      document.getElementById('acc-name').value = me.username || '';
      document.getElementById('acc-email').value = me.email || '';
      ['acc-old', 'acc-new', 'acc-new2'].forEach(function (id) { document.getElementById(id).value = ''; });
      ['err-name', 'err-email', 'err-pwd'].forEach(function (id) {
        var e = document.getElementById(id); if (e) { e.textContent = ''; e.hidden = true; }
      });
    } catch (err) { UI.toast(err.message); }
  },

  
  fieldErr(id, msg) {
    var e = document.getElementById(id);
    if (e) { e.textContent = msg || ''; e.hidden = !msg; }
    return !msg;
  },

  async saveAccount() {
    var name = document.getElementById('acc-name').value.trim();
    var email = document.getElementById('acc-email').value.trim();
    var oldP = document.getElementById('acc-old').value;
    var newP = document.getElementById('acc-new').value;
    var newP2 = document.getElementById('acc-new2').value;

    
    var ok = true;
    if (name.length < 2) { ok = false; this.fieldErr('err-name', '用户名至少 2 个字'); }
    else { this.fieldErr('err-name', ''); }
    if (email && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) { ok = false; this.fieldErr('err-email', '邮箱格式不对'); }
    else { this.fieldErr('err-email', ''); }

    var pwdMsg = '';
    if (newP || newP2 || oldP) {
      if (!oldP) pwdMsg = '请输入当前密码';
      else if (newP.length < 6) pwdMsg = '新密码至少 6 位';
      else if (newP !== newP2) pwdMsg = '两次输入的新密码不一样';
    }
    if (pwdMsg) { ok = false; this.fieldErr('err-pwd', pwdMsg); }
    else { this.fieldErr('err-pwd', ''); }
    if (!ok) return;

    var btn = document.getElementById('saveAccountBtn');
    btn.disabled = true;
    try {
      await API.saveAccount({ username: name, email: email, oldPassword: oldP, newPassword: newP || '' });
      UI.toast('已保存');
      this.loadAccount();
    } catch (err) {
      this.fieldErr('err-pwd', err.message);
      UI.toast(err.message);
    } finally { btn.disabled = false; }
  },

  

  async loadAdmins() {
    try {
      const d = (await API.getAdmins()) || {};
      this.admins = d.list || [];
      this.permDefs = d.perms || [];
      this.renderAdmins();
    } catch (err) { UI.toast(err.message); }
  },

  /** 地址打码：保留协议与域名，只遮掉末尾的随机串 */
  maskUrl(url) {
    const s = String(url || '');
    const i = s.lastIndexOf('/staff-');
    if (i < 0) return s;
    return s.slice(0, i) + '/staff-' + '•'.repeat(12);
  },

  /** 密钥打码：只留前 4 位，便于确认是哪一把 */
  maskKey(key) {
    const s = String(key || '');
    if (!s) return '';
    return s.slice(0, 4) + '•'.repeat(Math.max(0, s.length - 4));
  },

  renderAdmins() {
    const box = document.getElementById('adminList');
    if (!box) return;
    const defs = this.permDefs || [];
    const list = this.admins || [];
    if (!list.length) {
      box.innerHTML = '<p class="cat-tip">还没有招募管理员。上面填个名字就行，系统会自动生成专属地址和密钥。</p>';
      return;
    }
    box.innerHTML = list.map(a => `
      <div class="adm-item" data-id="${UI.esc(a.id)}" data-rev="${a.rev || 0}">
        <div class="adm-item-head">
          <b>${UI.esc(a.name || '')}</b>
          <span class="adm-item-meta">${a.email ? UI.esc(a.email) + ' · ' : ''}${a.lastLoginAt ? '最近登录 ' + UI.formatDate(a.lastLoginAt) : '从未登录'}</span>
          <span class="grow"></span>
          <button class="btn btn-ghost btn-sm" type="button" data-regen>重置密钥</button>
          <button class="btn btn-danger btn-sm" type="button" data-del>删除</button>
        </div>
        <div class="adm-keys">
          <div class="adm-key-row">
            <span class="adm-key-label">专属地址</span>
            <code class="adm-key-val" data-full="${UI.esc(location.origin + (a.path || ''))}"
                  data-mask="${UI.esc(this.maskUrl(location.origin + (a.path || '')))}">${UI.esc(this.maskUrl(location.origin + (a.path || '')))}</code>
            <button class="btn btn-ghost btn-sm" type="button" data-peek>显示</button>
            <button class="btn btn-ghost btn-sm" type="button" data-copy="path">复制完整地址</button>
          </div>
          <div class="adm-key-row">
            <span class="adm-key-label">访问密钥</span>
            <code class="adm-key-val" data-full="${UI.esc(a.key || '')}"
                  data-mask="${UI.esc(this.maskKey(a.key || ''))}">${UI.esc(this.maskKey(a.key || ''))}</code>
            <button class="btn btn-ghost btn-sm" type="button" data-peek>显示</button>
            <button class="btn btn-ghost btn-sm" type="button" data-copy="key">复制密钥</button>
          </div>
          <p class="adm-key-tip">两者一一绑定：把完整地址和密钥发给本人，只有在这条地址下输入这把密钥才能进入。
            默认打码，点「显示」查看，复制始终给完整内容。地址会跟着当前域名走 ——
            绑好域名后用域名打开后台再复制，得到的就是正式地址。
</p>
        </div>
        <div class="perm-grid">
          ${defs.map(p => `
            <label class="perm-row">
              <span class="perm-text"><b>${UI.esc(p.label)}</b><i>${UI.esc(p.desc)}</i></span>
              <input type="checkbox" class="switch" data-perm="${UI.esc(p.key)}"
                     ${a.perms && a.perms[p.key] ? 'checked' : ''} />
            </label>`).join('')}
        </div>
      </div>`).join('');
  },

  async regenerateAdmin(a) {
    if (!a) return;
    const go = await this.ask({
      title: '重置「' + (a.name || '') + '」的密钥',
      text: '会生成一把新密钥和一条新地址，旧地址立即失效、本人当前的登录也会被踢出。\n确认重置吗？',
      okText: '重置',
      cancelText: '取消'
    });
    if (!go) return;
    try {
      await API.regenerateAdmin(a.id);
      UI.toast('已生成新地址与密钥，请复制后发给本人');
      this.loadAdmins();
    } catch (err) {
      UI.toast(err.message || '重置失败');
    }
  },

  async addAdmin() {
    const name = document.getElementById('adm-name').value.trim();
    if (!name) return UI.toast('请填管理员名字');
    try {
      const r = (await API.addAdmin({ name })) || {};
      document.getElementById('adm-name').value = '';
      this.loadAdmins();
      // 密钥只在这一刻最方便拿到 —— 直接展示出来，让站长复制给本人
      const item = r.data || r;
      if (item && item.key) {
        await this.ask({
          title: '「' + name + '」已创建',
          text: '专属地址：' + (item.path || '') + '\n\n访问密钥：' + item.key +
                '\n\n把这两样一起发给本人。密钥只在对应地址下有效，也随时可以在列表里查看。',
          okText: '知道了',
          cancelText: '',
          danger: false
        });
      } else {
        UI.toast('已添加管理员「' + name + '」');
      }
    } catch (err) { UI.toast(err.message); }
  },

  
  async loadAudit() {
    if (!this.auditState) this.auditState = { page: 1, actor: 'all', action: 'all', keyword: '' };
    const tbody = document.getElementById('auditBody');
    if (tbody) tbody.innerHTML = '<tr><td colspan="5" style="text-align:center;padding:38px" class="muted">正在加载…</td></tr>';
    try {
      const d = (await API.getAudit({
        page: this.auditState.page,
        pageSize: 20,
        actor: this.auditState.actor,
        action: this.auditState.action,
        keyword: this.auditState.keyword
      })) || {};
      const list = d.list || [];
      this.fillAuditFilters(d.actors || [], d.actions || []);
      const pg = document.getElementById('auditPagination');
      document.getElementById('auditCount').textContent =
        `共 ${d.total || 0} 条 · 第 ${(d.page || 1)}/${(d.totalPages || 1)} 页`;
      if (!list.length) {
        if (tbody) tbody.innerHTML = '<tr><td colspan="5" style="text-align:center;padding:44px" class="muted">还没有操作记录</td></tr>';
        if (pg) pg.innerHTML = '';
        return;
      }
      if (tbody) tbody.innerHTML = list.map(it => {
        const t = (it.target && it.target.name) ? (it.target.type + '：' + it.target.name) : '—';
        return `
          <tr>
            <td>${UI.formatDate(it.createdAt)}</td>
            <td><b>${UI.esc(it.actor || '系统')}</b>${it.role === 'staff' ? ' <span class="pill pill-more">协助</span>' : ''}</td>
            <td>${UI.esc(it.action || '—')}</td>
            <td>${UI.esc(t)}</td>
            <td class="audit-change">${this.auditChange(it.before, it.after)}</td>
          </tr>`;
      }).join('');
      if (pg) UI.renderPagination(d.page || 1, d.totalPages || 1, 'auditPagination');
    } catch (err) {
      if (tbody) tbody.innerHTML = `<tr><td colspan="5" style="text-align:center;padding:38px" class="muted">${UI.esc(err.message)}</td></tr>`;
    }
  },

  
  auditChange(before, after) {
    const PERM_LABEL = { resource: '管理资源', user: '管理用户', notice: '管理公告', footer: '站点设置' };
    const esc = s => UI.esc(String(s));
    
    const permBits = (obj, other) => {
      if (!obj || typeof obj !== 'object' || !('perms' in obj)) return null;
      const p = obj.perms || {};
      return Object.keys(PERM_LABEL).filter(k => k in p).map(k => {
        const on = !!p[k];
        const changed = other && ('perms' in other) && (!!other.perms[k] !== on);
        return PERM_LABEL[k] + (on ? '✓' : '✗') + (changed ? '(改)' : '');
      }).join('、');
    };
    const fmtVal = v => {
      if (typeof v === 'boolean') return v ? '✓' : '✗';
      if (v === null || v === undefined || v === '') return '—';
      if (Array.isArray(v)) return '[' + v.length + ' 项]';
      if (typeof v === 'object') return esc(JSON.stringify(v).slice(0, 60));
      return esc(v);
    };
    
    const fmtPlain = obj => {
      if (!obj || typeof obj !== 'object') return '—';
      const keys = Object.keys(obj).filter(k => k !== 'perms' && k !== 'username' && obj[k] !== undefined && obj[k] !== '');
      if (!keys.length) return '—';
      return keys.map(k => esc(k) + '：' + fmtVal(obj[k])).join('；');
    };

    const havePerms = (before && before.perms) || (after && after.perms);
    const aPerm = havePerms ? permBits(after, before) : null;   
    const bPlain = fmtPlain(before), aPlain = fmtPlain(after);

    if (havePerms) {
      const segs = ['权限：' + (aPerm || '')];
      if (aPlain !== '—') segs.push(aPlain);
      return segs.join('　');
    }
    if (bPlain === '—' && aPlain === '—') return '—';
    if (bPlain === '—') return '<span class="audit-add">新增：' + aPlain + '</span>';
    if (aPlain === '—') return '<span class="audit-del">删除：' + bPlain + '</span>';
    return '<span class="audit-before">' + bPlain + '</span> → <span class="audit-after">' + aPlain + '</span>';
  },

  
  fillAuditFilters(actors, actions) {
    const aSel = document.getElementById('auditActor');
    const actSel = document.getElementById('auditAction');
    if (aSel && actors.length && aSel.options.length <= 1) {
      actors.forEach(a => { const o = document.createElement('option'); o.value = a; o.textContent = a; aSel.appendChild(o); });
    }
    if (actSel && actions.length && actSel.options.length <= 1) {
      actions.forEach(a => { const o = document.createElement('option'); o.value = a; o.textContent = a; actSel.appendChild(o); });
    }
  },

  
  openAddUser() {
    ['a-username', 'a-email', 'a-password'].forEach(id => { document.getElementById(id).value = ''; });
    this.openModal('addUserModal');
    setTimeout(() => document.getElementById('a-username').focus(), 80);
  },

  async saveAddUser() {
    const payload = {
      username: document.getElementById('a-username').value.trim(),
      email: document.getElementById('a-email').value.trim(),
      password: document.getElementById('a-password').value
    };
    if (!payload.username) return UI.toast('用户名不能为空');
    if (!payload.password || payload.password.length < 6) return UI.toast('初始密码至少 6 位');
    const btn = document.getElementById('saveAddUserBtn');
    btn.disabled = true;
    try {
      const u = await API.addUser(payload);
      UI.toast('已创建用户「' + u.username + '」，用户 ID ' + u.uid);
      this.closeModal('addUserModal');
      this.loadUsers();
    } catch (err) {
      UI.toast(err.message);
    } finally {
      btn.disabled = false;
    }
  },

  openAdminPw() {
    ['ap-old', 'ap-new', 'ap-confirm'].forEach(id => { document.getElementById(id).value = ''; });
    this.openModal('adminPwModal');
    setTimeout(() => document.getElementById('ap-old').focus(), 80);
  },

  async saveAdminPw() {
    const oldP = document.getElementById('ap-old').value;
    const newP = document.getElementById('ap-new').value;
    const confirmP = document.getElementById('ap-confirm').value;
    if (!oldP) return UI.toast('请输入当前密码');
    if (newP.length < 8) return UI.toast('新密码至少 8 位');
    if (newP !== confirmP) return UI.toast('两次输入的新密码不一样');
    const btn = document.getElementById('saveAdminPwBtn');
    btn.disabled = true;
    try {
      const r = await API.changeAdminPassword(oldP, newP);
      
      
      API.setToken((r && r.token) || '');
      UI.toast('后台密码已修改，当前会话已用新令牌继续');
      this.closeModal('adminPwModal');
    } catch (err) {
      UI.toast(err.message);
    } finally {
      btn.disabled = false;
    }
  },

  

  
  setReportBadge(n) {
    const badge = document.getElementById('reportBadge');
    if (!badge) return;
    const num = Number(n) || 0;
    badge.textContent = num > 99 ? '99+' : String(num);
    badge.hidden = num === 0;
  },

  async updateReportBadge() {
    if (!this.can('resource')) { this.setReportBadge(0); return; }
    try {
      const data = await API.getReports('pending');
      this.setReportBadge((data && data.pending) || 0);
    } catch (err) {
      this.setReportBadge(0);
    }
  },

  async loadReports() {
    const box = document.getElementById('reportList');
    const sel = document.getElementById('reportStatus');
    const status = (sel && sel.value) || 'pending';
    box.innerHTML = '<li class="report-empty muted">正在加载…</li>';
    try {
      const data = await API.getReports(status);
      this.reports = (data && data.list) || [];
      this.renderReports();
      document.getElementById('reportCount').textContent =
        '本页 ' + this.reports.length + ' 条 · 全站待处理 ' + ((data && data.pending) || 0) + ' 条';
      this.setReportBadge((data && data.pending) || 0);
    } catch (err) {
      box.innerHTML = '<li class="report-empty muted">' + UI.esc(err.message) + '</li>';
      document.getElementById('reportCount').textContent = '加载失败';
    }
  },

  renderReports() {
    const box = document.getElementById('reportList');
    const list = this.reports || [];
    if (!list.length) {
      box.innerHTML = '<li class="report-empty muted">这里没有反馈。前台用户在资源里点「链接失效？告诉站长」就会出现在这里。</li>';
      return;
    }

    const statusText = { pending: '待处理', resolved: '已处理', ignored: '已忽略' };

    box.innerHTML = list.map(r => {
      
      const title = r.currentTitle || r.resourceTitle || '（资源标题已丢失）';
      return `
      <li class="report-item ${r.status === 'pending' ? '' : 'is-done'}"
          data-id="${UI.esc(r.id)}" data-resource="${UI.esc(r.resourceId)}">
        <div class="report-main">
          <div class="report-title">
            <span>${UI.esc(title)}</span>
            ${r.netdisk
              ? `<span class="pill pill-netdisk" title="用户反馈失效的网盘">${UI.esc(r.netdisk)}</span>`
              : '<span class="pill pill-more">未指定网盘</span>'}
            ${r.status === 'pending' ? '' : `<span class="pill pill-more">${statusText[r.status] || r.status}</span>`}
            ${r.resourceExists === false ? '<span class="pill pill-more">资源已不存在</span>' : ''}
          </div>
          <div class="report-meta">
            <span>${UI.formatDate(r.createdAt)}</span>
            ${r.linkTail ? `<span class="report-linktail">${UI.esc(r.linkTail)}</span>` : ''}
            <span>${UI.esc(r.reason || '链接打不开')}</span>
            ${r.handledBy ? `<span>处理人：${UI.esc(r.handledBy)}</span>` : ''}
          </div>
          <div class="report-actions">
            ${r.resourceExists !== false
              ? '<button class="btn btn-primary btn-sm" type="button" data-edit-res>编辑资源</button>'
                + `<a class="btn btn-ghost btn-sm" href="/list?open=${encodeURIComponent(r.resourceId)}"
                    target="_blank" rel="noopener">打开资源</a>` : ''}
            ${r.status === 'pending'
              ? '<button class="btn btn-ghost btn-sm" type="button" data-done>标记已处理</button>'
                + '<button class="btn btn-ghost btn-sm" type="button" data-ignore>忽略</button>'
              : '<button class="btn btn-ghost btn-sm" type="button" data-reopen>退回待处理</button>'}
            ${r.resourceExists !== false
              ? '<button class="btn btn-danger btn-sm" type="button" data-remove>下架资源</button>' : ''}
          </div>
        </div>
      </li>`;
    }).join('');
  },

  
  async resolveReport(id, status) {
    const sel = document.getElementById('reportStatus');
    try {
      const data = await API.resolveReport(id, status, (sel && sel.value) || 'pending');
      this.reports = (data && data.list) || [];
      this.renderReports();
      document.getElementById('reportCount').textContent =
        '本页 ' + this.reports.length + ' 条 · 全站待处理 ' + ((data && data.pending) || 0) + ' 条';
      this.setReportBadge((data && data.pending) || 0);
      UI.toast(status === 'resolved' ? '已标记为处理完成'
        : status === 'ignored' ? '已忽略这条反馈' : '已退回待处理');
    } catch (err) {
      UI.toast(err.message);
    }
  },

  
  async editReportedResource(resourceId) {
    if (!resourceId) return;
    try {
      const item = await API.getResource(resourceId);
      if (!item) return UI.toast('这条资源已经不存在了');
      this.openForm(item);
    } catch (err) {
      UI.toast(err.status === 404 ? '这条资源已经不存在了' : err.message);
    }
  },

  
  async removeReportedResource(li) {
    const id = li.dataset.resource;
    const item = (this.list || []).find(x => x.id === id);
    const title = (li.querySelector('.report-title span') || {}).textContent || (item && item.title) || id;

    const ok = await this.ask({
      title: '确定下架这条资源吗？',
      text: '删除后这条资源会从前台消失，它名下的反馈记录也会一起清掉。',
      list: [title],
      okText: '确认下架',
      danger: true
    });
    if (!ok) return;

    try {
      await API.deleteResource(id);
      UI.toast('资源已下架');
      this.loadReports();
      this.updateReportBadge();
      if (this.page === 'resources') this.loadList();
    } catch (err) {
      UI.toast(err.message);
    }
  },

  

  loadBackupInfo() {
    
    
    const nameEl = document.getElementById('backupFileName');
    if (nameEl && !nameEl.dataset.touched) nameEl.textContent = '还没有选择文件';
  },

  
  async downloadBackup() {
    const btn = document.getElementById('backupDownloadBtn');
    btn.disabled = true;
    try {
      
      const res = await fetch(API.base + '/backup', { credentials: 'same-origin' });
      if (!res.ok) {
        let msg = '下载失败（' + res.status + '）';
        try { const j = await res.json(); if (j && j.message) msg = j.message; } catch (e) {  }
        throw new Error(msg);
      }
      const blob = await res.blob();
      const cd = res.headers.get('Content-Disposition') || '';
      const m = cd.match(/filename="([^"]+)"/);
      const name = m ? m[1] : 'resource-site-backup.json';

      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = name;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(a.href), 1000);
      UI.toast('备份已开始下载');
    } catch (err) {
      UI.toast(err.message);
    } finally {
      btn.disabled = false;
    }
  },

  
  async handleBackupFile(file) {
    if (!file) return;
    const nameEl = document.getElementById('backupFileName');
    nameEl.dataset.touched = '1';
    nameEl.textContent = file.name;

    let bundle;
    try {
      bundle = JSON.parse(await file.text());
    } catch (e) {
      UI.toast('这个文件不是合法的 JSON');
      return;
    }
    if (!bundle || bundle.app !== 'resource-share-site' || !bundle.data) {
      UI.toast('这不是本站的备份文件');
      return;
    }

    const c = bundle.counts || {};
    const n = (key, fallback) => (c[key] != null ? c[key] : (Array.isArray(fallback) ? fallback.length : 0));
    const ok = await this.ask({
      title: '用这份备份恢复数据？',
      text: '恢复会覆盖当前的资源、分类、用户等数据（不动 uploads 里的图片）。恢复前的数据会自动留档到 data 目录。',
      list: [
        '导出时间：' + (bundle.exportedAt ? new Date(bundle.exportedAt).toLocaleString() : '未知'),
        '资源：' + n('resources', bundle.data.resources) + ' 条',
        '用户：' + n('users', bundle.data.users) + ' 个',
        '公告：' + n('announcements', bundle.data.announcements) + ' 条'
      ],
      okText: '确认覆盖并恢复',
      danger: true
    });
    if (!ok) return;

    try {
      const r = await API.restoreBackup(bundle);
      UI.toast((r && r.message) || '数据已恢复');
      await this.refreshAll();
      this.reloadCurrentPage();
    } catch (err) {
      UI.toast(err.message);
    }
  },

  
  
  async renderDashboard() {
    const days = this.dashDays || 14;
    const box = document.getElementById('dashStats');
    let m = null;
    try {
      m = await API.getMetrics(days);
    } catch (err) {
      
      if (box) box.innerHTML = '<div class="dash-empty">指标加载失败：' + UI.esc(err.message) + '</div>';
      const chart = document.getElementById('dashChart');
      if (chart) chart.innerHTML = '<div class="dash-chart-empty">指标加载失败</div>';
      return;
    }
    if (!m) return;
    this.metrics = m;
    this.renderKpis(m);
    this.renderTrend(m);
    this.renderDayTable(m);
    this.renderRecentUsers();
  },

  
  renderKpis(m) {
    const box = document.getElementById('dashStats');
    if (!box) return;
    const ic = {
      view: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M2.5 12S6 5.8 12 5.8 21.5 12 21.5 12 18 18.2 12 18.2 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="3"/></svg>',
      trend: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 17l5.5-5.5 3.5 3.5L21 6"/><path d="M15.5 6H21v5.5"/></svg>',
      total: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3.5" y="4.5" width="17" height="15" rx="2.2"/><path d="M7.5 9.5h9M7.5 13h5.5"/></svg>',
      user: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="8" r="3.6"/><path d="M4.8 20c0-3.6 3.2-5.6 7.2-5.6s7.2 2 7.2 5.6"/></svg>',
      box: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3.6 20 8v8l-8 4.4L4 16V8z"/><path d="M4 8l8 4.4L20 8M12 12.4v8"/></svg>',
      alert: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 4.2 3.4 19h17.2z"/><path d="M12 9.6v4.2M12 16.6v.2"/></svg>'
    };
    const last7 = (m.series || []).slice(-7);

    const cards = [
      {
        label: '今日访问', icon: ic.view, value: m.today.views,
        foot: this.pctDelta(m.today.views, m.yesterday.views, '较昨日'),
        spark: this.sparkline(last7.map(d => d.views))
      },
      {
        label: '近 7 天访问', icon: ic.trend, value: m.week.views,
        foot: this.pctDelta(m.week.views, m.prevWeek.views, '较上周')
      },
      {
        label: '累计访问', icon: ic.total, value: m.total.views,
        foot: `<span class="kpi-note">累计点赞 ${UI.formatNum(m.total.likes)}</span>`
      },
      {
        label: '注册用户', icon: ic.user, value: m.total.users,
        foot: `<span class="kpi-note">近 7 天 +${UI.formatNum(m.week.users)}</span>`
      },
      {
        label: '资源总数', icon: ic.box, value: m.total.resources,
        foot: `<span class="kpi-note">近 7 天 +${UI.formatNum(m.week.resources)}</span>`
      },
      {
        label: '待处理反馈', icon: ic.alert, value: m.total.reportsPending,
        foot: `<span class="kpi-note">${m.total.reportsPending ? '点击去处理' : '暂无待处理'}</span>`,
        href: 'reports'
      }
    ];

    box.innerHTML = cards.map(c => `
      <div class="kpi-card${c.href ? ' is-link' : ''}"${c.href
        ? ` data-goto="${c.href}" tabindex="0" role="link"`
        : ''}>
        <div class="kpi-top"><span class="kpi-icon">${c.icon}</span><span class="kpi-label">${c.label}</span></div>
        <b class="kpi-value">${UI.formatNum(c.value)}</b>
        <div class="kpi-foot">${c.foot || ''}</div>
        ${c.spark || ''}
      </div>`).join('');
  },

  
  pctDelta(cur, prev, label) {
    const c = Number(cur || 0);
    const p = Number(prev || 0);
    if (!p) return `<span class="kpi-delta is-flat">${label} —</span>`;
    const diff = ((c - p) / p) * 100;
    if (Math.abs(diff) < 0.5) return `<span class="kpi-delta is-flat">${label} 持平</span>`;
    const up = diff > 0;
    return `<span class="kpi-delta ${up ? 'is-up' : 'is-down'}">${up ? '↑' : '↓'} ${Math.abs(diff).toFixed(0)}% ${label}</span>`;
  },

  
  sparkline(values) {
    const v = (values || []).map(n => Number(n) || 0);
    if (v.length < 2) return '';
    const W = 100, H = 24, max = Math.max(1, ...v);
    const step = W / (v.length - 1);
    const pts = v.map((n, i) =>
      (i * step).toFixed(1) + ',' + (H - 2 - (n / max) * (H - 6)).toFixed(1)).join(' ');
    return `<svg class="kpi-spark" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none"
      aria-hidden="true"><polyline points="${pts}" /></svg>`;
  },

  
  renderTrend(m) {
    const box = document.getElementById('dashChart');
    const sub = document.getElementById('dashChartSub');
    if (!box) return;
    const s = m.series || [];
    const sum = s.reduce((a, d) => a + d.views, 0);
    const avg = s.length ? Math.round(sum / s.length) : 0;
    const peak = s.reduce((a, d) => (d.views > (a.views || 0) ? d : a), { views: 0, date: '' });
    if (sub) {
      sub.textContent = s.length
        ? `合计 ${UI.formatNum(sum)} 次 · 日均 ${UI.formatNum(avg)}`
          + (peak.views ? ` · 峰值 ${peak.date.slice(5)}（${UI.formatNum(peak.views)}）` : '')
        : '';
    }
    this._trend = null;              
    box.innerHTML = this.buildTrendSvg(s);
    
    if (box.querySelector('svg')) {
      const tip = document.createElement('div');
      tip.className = 'trend-tip';
      tip.id = 'dashTip';
      tip.setAttribute('aria-hidden', 'true');
      box.appendChild(tip);
    }
  },

  
  bindTrendChart() {
    const box = document.getElementById('dashChart');
    if (!box || box.dataset.bound) return;
    box.dataset.bound = '1';

    let raf = 0;
    const follow = e => {
      const point = e.touches ? e.touches[0] : e;
      if (!point) return;
      if (raf) return;                       
      raf = requestAnimationFrame(() => {
        raf = 0;
        this.showTrendTip(point.clientX);
      });
    };
    box.addEventListener('mousemove', follow);
    box.addEventListener('touchstart', follow, { passive: true });
    box.addEventListener('touchmove', follow, { passive: true });
    box.addEventListener('mouseleave', () => this.hideTrendTip());
    box.addEventListener('touchend', () => this.hideTrendTip());
    box.addEventListener('touchcancel', () => this.hideTrendTip());
    box.addEventListener('keydown', e => {
      const st = this._trend;
      if (!st) return;
      if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
        e.preventDefault();
        const dir = e.key === 'ArrowRight' ? 1 : -1;
        const from = st.active < 0 ? (dir > 0 ? -1 : st.n) : st.active;
        this.showTrendTipAt(Math.max(0, Math.min(st.n - 1, from + dir)));
      } else if (e.key === 'Escape') {
        this.hideTrendTip();
      }
    });

    let rt = 0;
    window.addEventListener('resize', () => {
      clearTimeout(rt);
      rt = setTimeout(() => {
        if (this.page === 'dashboard' && this.metrics) this.renderTrend(this.metrics);
      }, 220);
    });
  },

  
  showTrendTip(clientX) {
    const st = this._trend;
    const box = document.getElementById('dashChart');
    const svg = box && box.querySelector('svg');
    if (!st || !svg) return;
    const rect = svg.getBoundingClientRect();
    if (!rect.width) return;
    const ux = ((clientX - rect.left) / rect.width) * st.W;   
    let best = 0;
    let dist = Infinity;
    st.pts.forEach((p, i) => {
      const d = Math.abs(p[0] - ux);
      if (d < dist) { dist = d; best = i; }
    });
    this.showTrendTipAt(best);
  },

  
  showTrendTipAt(i) {
    const st = this._trend;
    const box = document.getElementById('dashChart');
    const tip = document.getElementById('dashTip');
    const svg = box && box.querySelector('svg');
    if (!st || !tip || !svg) return;
    const row = st.series[i];
    const p = st.pts[i];
    if (!row || !p) return;
    st.active = i;

    const cursor = svg.querySelector('.trend-cursor');
    const dot = svg.querySelector('.trend-dot');
    if (cursor) {
      cursor.setAttribute('x1', p[0].toFixed(1));
      cursor.setAttribute('x2', p[0].toFixed(1));
      cursor.setAttribute('opacity', '1');
    }
    if (dot) {
      dot.setAttribute('cx', p[0].toFixed(1));
      dot.setAttribute('cy', p[1].toFixed(1));
      dot.setAttribute('opacity', '1');
    }

    
    const wd = '日一二三四五六'[new Date(row.date + 'T00:00:00').getDay()];
    const extras = [];
    if (row.users) extras.push('新用户 +' + row.users);
    if (row.resources) extras.push('新资源 +' + row.resources);
    if (row.reports) extras.push('反馈 ' + row.reports);
    tip.innerHTML = `<b>${row.date.slice(5)} 周${wd}</b>
      <span class="trend-tip-main">${UI.formatNum(row.views)}<i> 次访问</i></span>
      ${extras.length ? `<span class="trend-tip-sub">${extras.join(' · ')}</span>` : ''}`;

    
    const rect = svg.getBoundingClientRect();
    const px = (p[0] / st.W) * rect.width;
    tip.classList.add('show');
    tip.classList.remove('is-left', 'is-right');
    const tw = tip.offsetWidth;
    let left = px;
    if (px - tw / 2 < 2) { tip.classList.add('is-left'); left = Math.max(2, px); }
    else if (px + tw / 2 > rect.width - 2) { tip.classList.add('is-right'); left = Math.min(rect.width - 2, px); }
    tip.style.left = left + 'px';
    
    tip.style.top = Math.max(0, (p[1] / st.H) * rect.height - tip.offsetHeight - 12) + 'px';
  },

  hideTrendTip() {
    const tip = document.getElementById('dashTip');
    const box = document.getElementById('dashChart');
    const svg = box && box.querySelector('svg');
    if (tip) tip.classList.remove('show');
    if (svg) {
      const c = svg.querySelector('.trend-cursor');
      const d = svg.querySelector('.trend-dot');
      if (c) c.setAttribute('opacity', '0');
      if (d) d.setAttribute('opacity', '0');
    }
    if (this._trend) this._trend.active = -1;
  },

  
  buildTrendSvg(series) {
    const n = series.length;
    
    const allZero = !n || series.every(d => !d.views && !d.users && !d.resources && !d.reports);
    if (allZero) {
      return '<div class="dash-chart-empty">还没有数据 —— 等有人浏览资源、注册或提交反馈后，这里就会出现趋势</div>';
    }

    const host = document.getElementById('dashChart');
    const hostW = (host && host.clientWidth) || 900;
    const compact = hostW < 560;
    const W = compact ? 420 : 900;
    const H = compact ? 190 : 140;
    const PL = compact ? 32 : 38;
    const PR = compact ? 10 : 12;
    const PT = compact ? 12 : 10;
    const PB = compact ? 24 : 22;
    const iw = W - PL - PR;
    const ih = H - PT - PB;
    const base = PT + ih;

    const max = Math.max(1, ...series.map(d => d.views));
    const top = this.niceMax(max);
    const x = i => PL + (n === 1 ? iw / 2 : (i * iw) / (n - 1));
    const y = v => PT + ih - (v / top) * ih;

    
    let grid = '';
    for (let i = 0; i <= 2; i += 1) {
      const val = Math.round((top / 2) * i);
      const yy = y(val);
      grid += `<line x1="${PL}" y1="${yy.toFixed(1)}" x2="${W - PR}" y2="${yy.toFixed(1)}"
        stroke="var(--border)" stroke-width="1"${i === 0 ? '' : ' stroke-dasharray="3 4"'} />`;
      grid += `<text x="${PL - 6}" y="${(yy + 3.4).toFixed(1)}" text-anchor="end"
        font-size="${compact ? 9 : 10}" fill="var(--text-3)">${this.fmtShort(val)}</text>`;
    }

    const pts = series.map((d, i) => [x(i), y(d.views)]);
    const lineD = pts.map(p => p[0].toFixed(1) + ',' + p[1].toFixed(1)).join(' ');
    const areaD = 'M' + pts[0][0].toFixed(1) + ',' + base
      + ' L' + lineD.replace(/ /g, ' L')
      + ' L' + pts[n - 1][0].toFixed(1) + ',' + base + ' Z';

    
    const maxTicks = compact ? 3 : 6;
    const stepX = Math.max(1, Math.ceil(n / maxTicks));
    let labels = '';
    series.forEach((d, i) => {
      if (i % stepX !== 0 && i !== n - 1) return;
      const anchor = i === 0 ? 'start' : (i === n - 1 ? 'end' : 'middle');
      labels += `<text x="${x(i).toFixed(1)}" y="${H - 6}" text-anchor="${anchor}"
        font-size="${compact ? 9 : 10}" fill="var(--text-3)">${d.date.slice(5)}</text>`;
    });

    
    this._trend = { series, W, H, PL, PR, PT, base, n, pts, active: -1 };

    return `<svg viewBox="0 0 ${W} ${H}" role="img"
        aria-label="Traffic trend for the last ${n} days. Use left/right arrow keys to inspect each day" tabindex="-1">
      <defs>
        <linearGradient id="dashAreaGrad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="var(--primary)" stop-opacity="0.20" />
          <stop offset="100%" stop-color="var(--primary)" stop-opacity="0" />
        </linearGradient>
      </defs>
      ${grid}
      <path d="${areaD}" fill="url(#dashAreaGrad)" />
      <polyline points="${lineD}" fill="none" stroke="var(--primary)" stroke-width="1.8"
        stroke-linecap="round" stroke-linejoin="round" />
      <line class="trend-cursor" x1="0" y1="${PT}" x2="0" y2="${base}"
        stroke="var(--primary)" stroke-width="1" stroke-dasharray="3 3" opacity="0" />
      <circle class="trend-dot" cx="0" cy="0" r="${compact ? 3.4 : 3.8}"
        fill="var(--primary)" stroke="var(--surface)" stroke-width="2" opacity="0" />
      ${labels}
    </svg>`;
  },

  
  niceMax(v) {
    const n = Math.max(4, Number(v) || 4);
    const steps = [4, 8, 12, 16, 20, 40, 60, 80, 100, 200, 400, 600, 800,
      1000, 2000, 4000, 6000, 8000, 10000, 20000, 40000, 60000, 80000, 100000];
    for (let i = 0; i < steps.length; i += 1) if (steps[i] >= n) return steps[i];
    return Math.ceil(n / 10000) * 10000;
  },

  fmtShort(v) {
    const n = Number(v) || 0;
    if (n >= 10000) return (n / 10000).toFixed(1).replace(/\.0$/, '') + 'w';
    if (n >= 1000) return (n / 1000).toFixed(1).replace(/\.0$/, '') + 'k';
    return String(Math.round(n));
  },

  
  renderDayTable(m) {
    const tbl = document.getElementById('dashTable');
    const hint = document.getElementById('dashTableHint');
    if (!tbl) return;
    const rows = (m.series || []).slice().reverse();
    const todayKey = (m.today && m.today.date) || '';
    if (hint) hint.textContent = rows.length ? `共 ${rows.length} 天` : '';
    if (!rows.length) {
      tbl.innerHTML = '';
      return;
    }
    tbl.innerHTML = `<caption>最近 ${rows.length} 天的访问与新增明细</caption>
      <thead><tr>
        <th scope="col">日期</th>
        <th scope="col">访问</th>
        <th scope="col">新用户</th>
        <th scope="col">新资源</th>
        <th scope="col">反馈</th>
      </tr></thead>
      <tbody>${rows.map(d => `
        <tr class="${d.date === todayKey ? 'is-today' : ''}">
          <td>${d.date.slice(5)}${d.date === todayKey ? ' <span class="muted">今天</span>' : ''}</td>
          <td class="num">${UI.formatNum(d.views)}</td>
          <td class="num">${d.users || '—'}</td>
          <td class="num">${d.resources || '—'}</td>
          <td class="num">${d.reports || '—'}</td>
        </tr>`).join('')}</tbody>`;
  },

  async renderRecentUsers() {
    let users = [];
    try { users = (await API.getUsers()) || []; } catch (err) { users = []; }
    const list = document.getElementById('dashUsers');
    if (!list) return;
    const latest = users.slice(0, 6);
    list.innerHTML = latest.length ? latest.map(u => `
      <li class="dash-item">
        <span class="dash-avatar"><img src="${UI.esc(u.avatar || '/assets/avatars/av-01.svg')}" alt="" /></span>
        <span class="dash-item-main">
          <b>${UI.esc(u.username)}</b>
          <i>${UI.esc(u.email || '未填邮箱')} · 注册于 ${UI.formatDate(u.createdAt)}</i>
        </span>
        <span class="dash-item-num">${u.active === false ? '已禁用' : '正常'}</span>
      </li>`).join('')         : '<li class="dash-empty">还没有用户注册</li>';
  },

  goCategories() {
    this.switchPage('categories');
  },

  openCatModal() { this.goCategories(); },   // 旧名字，保留兼容（资源表单的「管理 / 新建分类」也走它）

  renderCatView() {
    const groups = (this.site && this.site.groups) || [];
    if (!groups.length) this.currentGroupId = null;
    else if (!groups.some(g => g.id === this.currentGroupId)) this.currentGroupId = groups[0].id;
    this.renderGroupList();
    this.renderCatList();
  },

  renderGroupList() {
    const box = document.getElementById('groupList');
    if (!box) return;
    const groups = (this.site && this.site.groups) || [];
    if (!groups.length) {
      box.innerHTML = '<li class="group-empty">还没有分组，点右上角「＋ 添加」</li>';
      return;
    }
    box.innerHTML = groups.map(g => {
      const on = g.id === this.currentGroupId;
      return `
        <li>
          <button class="group-item ${on ? 'active' : ''}" type="button" data-gid="${UI.esc(g.id)}"
            aria-pressed="${on}" title="${UI.esc(g.name)} · ${g.categoryCount || 0} 个分类">
            <span class="g-dot" style="background:${g.color}"></span>
            <span class="g-name">${UI.esc(g.name)}</span>
            <span class="g-cnt">${g.categoryCount || 0}</span>
          </button>
        </li>`;
    }).join('');
  },

  
  currentGroup() {
    const groups = (this.site && this.site.groups) || [];
    return groups.find(g => g.id === this.currentGroupId) || null;
  },

  
  currentCat() {
    const cats = (this.site && this.site.categories) || [];
    return cats.find(c => c.id === this.editorCatId) || null;
  },

  
  openCatEditor(kind, mode) {
    const isGroup = kind === 'group';
    const editing = mode === 'edit';
    const g = this.currentGroup();
    if (!isGroup && !g) return UI.toast('先在左边选一个分组');

    const target = editing ? (isGroup ? g : this.currentCat()) : null;
    if (editing && !target) return;

    this.editor = { kind, mode };
    document.getElementById('catModalTitle').textContent =
      (editing ? '编辑' : '添加') + (isGroup ? '分组' : '分类');
    document.getElementById('catModalDesc').textContent = isGroup
      ? '分组是分类的上一层，例如「游戏区域」下面可以放「我的世界」「和平精英」'
      : '这个分类会放到「' + (g ? g.name : '') + '」分组下';
    document.getElementById('catModalName').value = target ? target.name : '';
    document.getElementById('catModalColor').value = target ? (target.color || '#2563eb') : '#2563eb';
    document.getElementById('catModal').classList.add('open');
    document.body.style.overflow = 'hidden';
    setTimeout(() => document.getElementById('catModalName').focus(), 60);
  },

  
  async saveCatEditor() {
    const ed = this.editor || {};
    const isGroup = ed.kind === 'group';
    const editing = ed.mode === 'edit';
    const name = document.getElementById('catModalName').value.trim();
    const color = document.getElementById('catModalColor').value;
    if (!name) return UI.toast('名称不能为空');

    try {
      if (isGroup) {
        if (editing) {
          const g = this.currentGroup();
          if (!g) return;
          await API.updateGroup(g.id, { name, color, rev: g.rev || 0 });
        } else {
          await API.createGroup({ name, color });
        }
      } else if (editing) {
        const c = this.currentCat();
        if (!c) return;
        await API.updateCategory(c.id, { name, color, rev: c.rev || 0 });
      } else {
        await API.createCategory({ name, color, groupId: this.currentGroupId });
      }

      document.getElementById('catModal').classList.remove('open');
      document.body.style.overflow = '';
      await this.refreshAll();
      
      if (isGroup && !editing) {
        const created = (this.site.groups || []).find(x => x.name === name);
        if (created) this.currentGroupId = created.id;
      }
      UI.toast((editing ? '已保存' : '已添加') + '：' + name);
      this.renderCatView();
    } catch (err) { UI.toast(err.message); }
  },

  
  async deleteGroup() {
    const g = this.currentGroup();
    if (!g) return;
    const ok = await this.ask({
      title: '确定删除这个分组？',
      text: '分组下面还有分类时是删不掉的，需要先把分类删掉或挪到别的分组。',
      list: [g.name + (g.categoryCount ? '（' + g.categoryCount + ' 个分类）' : '')],
      okText: '删除分组'
    });
    if (!ok) return;
    try {
      await API.deleteGroup(g.id, g.rev || 0);
      UI.toast('分组已删除');
      this.currentGroupId = null;
      await this.refreshAll();
      this.renderCatView();
    } catch (err) { UI.toast(err.message); }
  },

  
  async moveGroup(direction) {
    const g = this.currentGroup();
    if (!g) return;
    try {
      await API.moveGroup(g.id, direction);
      await this.refreshAll();
      this.renderGroupList();
      this.renderCatList();
    } catch (err) { UI.toast(err.message); }
  },

  
  renderCatList() {
    const all = (this.site && this.site.categories) || [];
    const g = this.currentGroup();
    const box = document.getElementById('catList');
    if (!box) return;

    
    const title = document.getElementById('groupPaneTitle');
    if (title) title.textContent = g ? g.name + ' · 分类' : '分类';
    const addBtn = document.getElementById('addCatBtn');
    if (addBtn) addBtn.disabled = !g;

    if (!g) {
      box.innerHTML = '<li class="gallery-empty">先在左边选一个分组</li>';
      return;
    }
    const cats = all.filter(c => c.groupId === g.id);
    if (!cats.length) {
      box.innerHTML = '<li class="gallery-empty">这个分组下还没有分类，点右上角「＋ 添加分类」</li>';
      return;
    }

    box.innerHTML = cats.map((c, i) => `
      <li class="cat-item" data-id="${UI.esc(c.id)}" data-rev="${c.rev || 0}">
        <span class="swatch" style="background:${c.color}"></span>
        <span class="name">${UI.esc(c.name)}</span>
        <span class="cnt">${c.count || 0} 个资源</span>
        <label class="cat-order-wrap" title="排序序号：数字越小越靠前；改完按回车或点别处就保存">
          序号
          <input class="cat-order" type="number" value="${c.order != null ? c.order : (i + 1) * 10}" data-order />
        </label>
        <span class="ops">
          <button class="icon-op" type="button" data-move="up" title="上移" ${i === 0 ? 'disabled' : ''}>${ICONS.up}</button>
          <button class="icon-op" type="button" data-move="down" title="下移" ${i === cats.length - 1 ? 'disabled' : ''}>${ICONS.down}</button>
          <button class="icon-op" type="button" data-edit title="改名 / 换色">${ICONS.edit}</button>
          <button class="icon-op danger" type="button" data-del title="删除">${ICONS.trash}</button>
        </span>
      </li>`).join('');
  },

  
  openForm(item) {
    const form = document.getElementById('resourceForm');
    form.reset();
    this.state.editingId = item ? item.id : null;
    document.getElementById('formTitle').textContent = item ? '编辑资源' : '新增资源';
    document.getElementById('saveBtn').textContent = item ? '保存修改' : '保存资源';
    document.getElementById('saveNextBtn').hidden = !!item;   

    if (item) {
      document.getElementById('f-id').value = item.id;
      document.getElementById('f-title').value = item.title || '';
      
      this.syncFormGroup(item.category || '');
      document.getElementById('f-category').value = item.category || '';
      document.getElementById('f-version').value = item.version || '';
      document.getElementById('f-tags').value = (item.tags || []).join(',');
      document.getElementById('f-description').value = item.description || '';
      document.getElementById('f-featured').checked = !!item.featured;
    } else {
      
      this.syncFormGroup(this.state.category !== 'all' ? this.state.category : '');
      if (this.state.category !== 'all') document.getElementById('f-category').value = this.state.category;
    }

    
    this.renderLinkRows(item ? item.links : null);

    this.setCover(item ? (item.cover || '') : '');
    document.getElementById('formModal').classList.add('open');
    document.body.style.overflow = 'hidden';
    setTimeout(() => document.getElementById('f-title').focus(), 80);
  },

  
  async save(keepOpen) {
    const val = id => document.getElementById(id).value.trim();
    const links = this.collectLinks();

    const payload = {
      title: val('f-title'),
      category: val('f-category'),
      links,
      version: val('f-version'),
      tags: val('f-tags'),
      cover: val('f-cover'),
      description: val('f-description'),
      featured: document.getElementById('f-featured').checked
    };

    if (!payload.title || !payload.category) {
      return UI.toast('资源标题和分类是必填的');
    }
    if (!links.length) {
      return UI.toast('至少要填一条网盘链接');
    }
    const bad = links.find(l => !/^https?:\/\//i.test(l.link));
    if (bad) {
      return UI.toast('网盘链接要以 http:// 或 https:// 开头');
    }

    const btn = document.getElementById('saveBtn');
    btn.disabled = true;
    try {
      if (this.state.editingId) {
        await API.updateResource(this.state.editingId, payload);
        UI.toast('修改已保存');
        this.state.editingId = null;
        this.closeModal('formModal');
      } else {
        await API.createResource(payload);
        if (keepOpen) {
          UI.toast('已保存，可以继续添加下一条');
          const keepCategory = payload.category;
          document.getElementById('resourceForm').reset();
          document.getElementById('f-category').value = keepCategory;
          this.renderLinkRows(null);      
          this.setCover('');
          document.getElementById('f-title').focus();
        } else {
          UI.toast('添加成功');
          this.closeModal('formModal');
        }
      }
      await this.refreshAll();
      
      
      if (this.page === 'reports') this.loadReports();
    } catch (err) {
      UI.toast(err.message);
    } finally {
      btn.disabled = false;
    }
  },

  
  async exportData() {
    try {
      
      
      const all = [];
      let page = 1;
      let totalPages = 1;
      do {
        const data = await API.getResources({ page, pageSize: 100, sort: 'new' });
        all.push(...data.list);
        totalPages = data.totalPages;
        page += 1;
      } while (page <= totalPages && page <= 500);   

      const json = JSON.stringify(all, null, 2);
      const blob = new Blob([json], { type: 'application/json' });
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = 'resources-' + UI.formatDate(new Date().toISOString()) + '.json';
      
      
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(a.href), 1000);
      UI.toast('已导出 ' + all.length + ' 条资源');
    } catch (err) {
      UI.toast(err.message);
    }
  }
};

document.addEventListener('DOMContentLoaded', () => Admin.init());
