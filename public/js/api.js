

const API = {
  
  base: '/api',

  
  _tok: { admin: '', staff: '', user: '' },

  
  _flag(kind) {
    try { return localStorage.getItem('sg_' + kind + '_on') ? '1' : ''; } catch (e) { return ''; }
  },
  _setFlag(kind, on) {
    try {
      if (on) localStorage.setItem('sg_' + kind + '_on', '1');
      else localStorage.removeItem('sg_' + kind + '_on');
    } catch (e) {  }
  },

  
  get token() { return this._tok.admin || this._flag('admin'); },
  get userToken() { return this._tok.user || this._flag('user'); },
  get staffToken() { return this._tok.staff || this._flag('staff'); },

  
  setToken(token) {
    this._tok.admin = token || '';
    this._setFlag('admin', !!token);
  },

  
  setUserToken(token) {
    this._tok.user = token || '';
    this._setFlag('user', !!token);
  },

  /* ---------- 用户登录 / 注册开关（后台用户设置） ---------- */
  _authFlags: null,
  setAuthFlags(flags) {
    if (!flags) return;
    const next = {
      loginRequired: flags.loginRequired !== false,
      registerEnabled: flags.registerEnabled !== false
    };
    this._authFlags = next;
    try { window.__AUTH_FLAGS__ = next; } catch (e) { /* 忽略 */ }
  },
  getAuthFlags() {
    const src = this._authFlags || (typeof window !== 'undefined' && window.__AUTH_FLAGS__) || {};
    return {
      loginRequired: src.loginRequired !== false,
      registerEnabled: src.registerEnabled !== false
    };
  },
  loginRequired() { return this.getAuthFlags().loginRequired; },
  registerEnabled() { return this.getAuthFlags().registerEnabled; },

  
  async request(path, opt = {}) {
    const { method = 'GET', params, body, formData, admin = false, user = false } = opt;

    
    let url = this.base + path;
    if (params) {
      const qs = new URLSearchParams();
      Object.keys(params).forEach(key => {
        const value = params[key];
        if (value !== undefined && value !== null && value !== '') qs.append(key, value);
      });
      const s = qs.toString();
      if (s) url += '?' + s;
    }

    
    const headers = {};
    let payload;
    if (formData) {
      payload = formData;                     
    } else if (body) {
      headers['Content-Type'] = 'application/json';
      payload = JSON.stringify(body);
    }
    
    if (admin && this._tok.admin) headers['X-Admin-Token'] = this._tok.admin;
    if (user && this._tok.user) headers['X-User-Token'] = this._tok.user;
    if (this._tok.staff) headers['X-Staff-Token'] = this._tok.staff;

    
    const res = await fetch(url, { method, headers, body: payload, credentials: 'same-origin' });

    let json = null;
    try { json = await res.json(); } catch (e) {  }

    if (!res.ok || (json && json.ok === false)) {
      const err = new Error((json && json.message) || ('请求失败（' + res.status + '）'));
      err.status = res.status;                    
      
      
      if (res.status === 401) {
        if (admin) this.setToken('');
        if (user) this.setUserToken('');
        if (this._tok.staff) this.setStaffToken('');
      }
      
      
      if (res.status === 409 && typeof window !== 'undefined') {
        setTimeout(() => window.dispatchEvent(new CustomEvent('admin:conflict')), 0);
      }
      throw err;
    }
    return json ? json.data : null;
  },

  

  
  getSite() {
    return this.request('/site');
  },

  
  getResources(params) {
    
    
    return this.request('/resources', { params, user: true, admin: true });
  },

  
  getResource(id) {
    return this.request('/resources/' + id, { user: true, admin: true });
  },

  
  addView(id) {
    return this.request('/resources/' + id + '/view', { method: 'POST', user: true, admin: true });
  },

  
  addLike(id) {
    return this.request('/resources/' + id + '/like', { method: 'POST', user: true });
  },

  
  addFavorite(id) {
    return this.request('/resources/' + id + '/favorite', { method: 'POST', user: true });
  },

  
  
  reportBroken(resourceId, payload) {
    const body = Object.assign({ resourceId }, payload || {});
    return this.request('/reports', { method: 'POST', body, user: true, admin: true });
  },

  

  
  getReports(status = 'pending') {
    return this.request('/reports', { params: { status }, admin: true });
  },

  
  resolveReport(id, status, scope) {
    return this.request('/reports/' + id, { method: 'PUT', body: { status, scope }, admin: true });
  },

  

  
  restoreBackup(bundle) {
    return this.request('/backup/restore', { method: 'POST', body: bundle, admin: true });
  },

  

  
  async login(password) {
    const data = await this.request('/login', { method: 'POST', body: { password } });
    this.setToken((data && data.token) || '');
    return data;
  },

  logout() {
    this.setToken('');
  },

  
  createResource(data) {
    return this.request('/resources', { method: 'POST', body: data, admin: true });
  },

  
  updateResource(id, data) {
    return this.request('/resources/' + id, { method: 'PUT', body: data, admin: true });
  },

  
  deleteResource(id) {
    return this.request('/resources/' + id, { method: 'DELETE', admin: true });
  },

  
  batchImportResources(text) {
    return this.request('/resources/batch-import', { method: 'POST', body: { text }, admin: true });
  },

  
  batchDeleteResources(ids) {
    return this.request('/resources/batch-delete', { method: 'POST', body: { ids }, admin: true });
  },

  

  
  
  getGroups() {
    return this.request('/groups');
  },

  
  createGroup(data) {
    return this.request('/groups', { method: 'POST', body: data, admin: true });
  },

  
  updateGroup(id, data) {
    return this.request('/groups/' + id, { method: 'PUT', body: data, admin: true });
  },

  
  deleteGroup(id, rev) {
    return this.request('/groups/' + id, { method: 'DELETE', params: rev ? { rev } : undefined, admin: true });
  },

  
  moveGroup(id, direction) {
    return this.request('/groups/' + id + '/move', {
      method: 'POST', body: { direction }, admin: true
    });
  },

  
  getCategories() {
    return this.request('/categories');
  },

  
  createCategory(data) {
    return this.request('/categories', { method: 'POST', body: data, admin: true });
  },

  
  updateCategory(id, data) {
    return this.request('/categories/' + id, { method: 'PUT', body: data, admin: true });
  },

  
  deleteCategory(id, rev) {
    return this.request('/categories/' + id, { method: 'DELETE', params: rev ? { rev } : undefined, admin: true });
  },

  
  moveCategory(id, direction) {
    return this.request('/categories/' + id + '/move', {
      method: 'POST', body: { direction }, admin: true
    });
  },

  
  getNetdisks() {
    return this.request('/netdisks');
  },
  addNetdisk(data) {
    return this.request('/netdisks', { method: 'POST', body: data, admin: true });
  },
  updateNetdisk(name, data) {
    return this.request('/netdisks/' + encodeURIComponent(name), { method: 'PUT', body: data, admin: true });
  },
  deleteNetdisk(name, rev) {
    return this.request('/netdisks/' + encodeURIComponent(name),
      { method: 'DELETE', params: rev ? { rev } : undefined, admin: true });
  },
  
  moveNetdisk(name, direction) {
    return this.request('/netdisks/' + encodeURIComponent(name) + '/move',
      { method: 'POST', body: { direction }, admin: true });
  },

  

  
  getCovers() {
    return this.request('/covers');
  },

  
  getUploads() {
    return this.request('/uploads', { admin: true });
  },

  
  
  uploadSiteIcon(file) {
    const formData = new FormData();
    formData.append('file', file);
    return this.request('/settings/site-icon', { method: 'POST', formData, admin: true });
  },

  uploadCover(file) {
    const formData = new FormData();
    formData.append('file', file);
    return this.request('/upload', { method: 'POST', formData, admin: true });
  },

  

  
  getNotices(all = false) {
    return this.request('/announcements', { params: all ? { scope: 'all' } : null, admin: all });
  },

  
  createNotice(data) {
    return this.request('/announcements', { method: 'POST', body: data, admin: true });
  },

  
  updateNotice(id, data) {
    return this.request('/announcements/' + id, { method: 'PUT', body: data, admin: true });
  },

  
  deleteNotice(id) {
    return this.request('/announcements/' + id, { method: 'DELETE', admin: true });
  },

  

  
  register(data) {
    return this.request('/auth/register', { method: 'POST', body: data })
      .then(res => { if (res && res.token) this.setUserToken(res.token); return res; });
  },

  
  userLogin(data) {
    return this.request('/auth/login', { method: 'POST', body: data })
      .then(res => { if (res && res.token) this.setUserToken(res.token); return res; });
  },

  
  async userLogout() {
    try { await this.request('/auth/logout', { method: 'POST', user: true }); }
    catch (e) {  }
    this.setUserToken('');
  },

  
  currentUser() {
    return this.request('/auth/me', { user: true });
  },

  
  setAvatar(avatar) {
    return this.request('/me/avatar', { method: 'PUT', body: { avatar }, user: true });
  },

  
  changePassword(oldPassword, newPassword) {
    return this.request('/auth/password', {
      method: 'POST', body: { oldPassword, newPassword }, user: true
    });
  },

  
  updateProfile(data) {
    return this.request('/auth/profile', { method: 'PUT', body: data, user: true });
  },

  
  logoutAll() {
    return this.request('/auth/logout-all', { method: 'POST', user: true });
  },

  
  getMyReports() {
    return this.request('/my/reports', { user: true });
  },

  
  getMetrics(days = 14) {
    return this.request('/metrics', { params: { days }, admin: true });
  },

  
  getMyLikes(params) {
    return this.request('/me/likes', { params, user: true });
  },

  
  getMyFavorites(params) {
    return this.request('/me/favorites', { params, user: true });
  },

  

  getUsers() {
    return this.request('/users', { admin: true });
  },

  
  getSettings() {
    return this.request('/settings');
  },

  
  saveSettings(data) {
    return this.request('/settings', { method: 'PUT', body: data, admin: true });
  },

  /* ---------- 用户设置（后台用户管理模块） ---------- */
  getUserSettings() {
    return this.request('/user-settings', { admin: true });
  },
  saveUserSettings(data) {
    return this.request('/user-settings', { method: 'PUT', body: data, admin: true });
  },

  
  setUserActive(id, active) {
    return this.request('/users/' + id, { method: 'PUT', body: { active }, admin: true });
  },

  
  addUser(data) {
    return this.request('/users', { method: 'POST', body: data, admin: true });
  },

  
  staffLogin(pathName, key) {
    return this.request('/staff/login', {
      method: 'POST',
      body: { path: pathName || location.pathname, key }
    })
      .then(d => {
        
        const payload = (d && d.data) ? d.data : (d || {});
        this.setStaffToken((payload && payload.token) || '');
        return payload || {};
      });
  },
  staffMe() { return this.request('/staff/me', { staff: true }); },

  
  saveAccount(data) {
    return this.request('/staff/account', { method: 'PUT', body: data, staff: true });
  },

  
  getAudit(params) { return this.request('/audit', { params, admin: true }); },

  
  
  
  
  getSync() { return this.request('/sync', { admin: true }); },

  /* ---------- 版本更新（仅站长） ---------- */
  checkUpdate() { return this.request('/update/check', { admin: true }); },
  applyUpdate(dryRun) {
    return this.request('/update/apply', { method: 'POST', body: { dryRun: !!dryRun }, admin: true });
  },
  rollbackUpdate(sha) {
    return this.request('/update/rollback', { method: 'POST', body: sha ? { sha } : {}, admin: true });
  },
  restartService() { return this.request('/update/restart', { method: 'POST', admin: true }); },
  
  
  
  staffLogout() {
    return this.request('/staff/logout', { method: 'POST', staff: true })
      .catch(() => {})
      .then(() => { this.setStaffToken(''); });
  },
  setStaffToken(t) {
    this._tok.staff = t || '';
    this._setFlag('staff', !!t);
  },

  
  getAdmins() {
    return this.request('/admins', { admin: true });
  },
  addAdmin(data) {
    return this.request('/admins', { method: 'POST', body: data, admin: true });
  },
  /* ---------- 批量删除 ---------- */
  batchDeleteAdmins(ids) {
    return this.request('/admins/batch-delete', { method: 'POST', body: { ids }, admin: true });
  },
  batchDeleteNetdisks(names) {
    return this.request('/netdisks/batch-delete', { method: 'POST', body: { names }, admin: true });
  },
  batchDeleteGroups(ids) {
    return this.request('/groups/batch-delete', { method: 'POST', body: { ids }, admin: true });
  },

  regenerateAdmin(id) {
    return this.request('/admins/' + encodeURIComponent(id) + '/regenerate', {
      method: 'POST', admin: true
    });
  },
  updateAdmin(id, data) {
    return this.request('/admins/' + id, { method: 'PUT', body: data, admin: true });
  },
  deleteAdmin(id, rev) {
    return this.request('/admins/' + id, { method: 'DELETE', params: rev ? { rev } : undefined, admin: true });
  },
  

  
  changeAdminPassword(oldPassword, newPassword) {
    return this.request('/admin/password', { method: 'POST', body: { oldPassword, newPassword }, admin: true });
  },

  
  updateUser(id, data) {
    return this.request('/users/' + id, { method: 'PUT', body: data, admin: true });
  },

  deleteUser(id, rev) {
    return this.request('/users/' + id, { method: 'DELETE', params: rev ? { rev } : undefined, admin: true });
  }
};


(function migrateLegacyTokens() {
  try {
    const legacy = { adminToken: 'admin', staffToken: 'staff', userToken: 'user' };
    Object.keys(legacy).forEach(key => {
      const val = localStorage.getItem(key);
      if (!val) return;
      const kind = legacy[key];
      API._tok[kind] = val;
      API._setFlag(kind, true);
      localStorage.removeItem(key);      
    });
  } catch (e) {  }
})();
