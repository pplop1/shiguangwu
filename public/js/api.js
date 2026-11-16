/* ============================================================
   api.js —— 所有「和后端说话」的代码都放这里
   页面里想请求数据，统一用 API.xxx()，不要自己写 fetch
   ============================================================ */

const API = {
  // 后端接口前缀
  base: '/api',

  /**
   * ⚠️ 会话令牌**只放内存，不放 localStorage**。
   *
   * 以前 adminToken 就明文躺在 localStorage 里：页面只要被注入一段脚本，
   * 一行 localStorage.getItem('adminToken') 就能把后台令牌读走。
   * 现在令牌由服务端下发 **httpOnly Cookie**（JS 读不到），刷新后靠它恢复身份；
   * 内存里这份只在"本次页面会话"内用于请求头，随页面关闭消失。
   */
  _tok: { admin: '', staff: '', user: '' },

  /** 会话标记（不含令牌，可以读）：只用来判断"看起来登录了没"，用于页面初始跳转 */
  _flag(kind) {
    try { return localStorage.getItem('sg_' + kind + '_on') ? '1' : ''; } catch (e) { return ''; }
  },
  _setFlag(kind, on) {
    try {
      if (on) localStorage.setItem('sg_' + kind + '_on', '1');
      else localStorage.removeItem('sg_' + kind + '_on');
    } catch (e) { /* 隐私模式写不进去就算了 */ }
  },

  // 这三个 getter 保持原有语义：有会话返回真值、没有返回空串（调用方全是 if 判断）
  get token() { return this._tok.admin || this._flag('admin'); },
  get userToken() { return this._tok.user || this._flag('user'); },
  get staffToken() { return this._tok.staff || this._flag('staff'); },

  /** 保存 / 清除登录状态（令牌只进内存，localStorage 只留一个不含令牌的标记） */
  setToken(token) {
    this._tok.admin = token || '';
    this._setFlag('admin', !!token);
  },

  /** 保存 / 清除普通用户的登录状态 */
  setUserToken(token) {
    this._tok.user = token || '';
    this._setFlag('user', !!token);
  },

  /**
   * 统一的请求方法
   * @param {string} path   如 '/resources'
   * @param {object} opt    { method, params, body, admin }
   */
  async request(path, opt = {}) {
    const { method = 'GET', params, body, formData, admin = false, user = false } = opt;

    // 1) 拼参数：?keyword=xx&page=1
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

    // 2) 拼请求头 + 请求体
    const headers = {};
    let payload;
    if (formData) {
      payload = formData;                     // 上传文件：Content-Type 交给浏览器自动生成
    } else if (body) {
      headers['Content-Type'] = 'application/json';
      payload = JSON.stringify(body);
    }
    // 请求头只在内存里有令牌时才带（刷新后为空，靠 httpOnly Cookie 认证）
    if (admin && this._tok.admin) headers['X-Admin-Token'] = this._tok.admin;
    if (user && this._tok.user) headers['X-User-Token'] = this._tok.user;
    if (this._tok.staff) headers['X-Staff-Token'] = this._tok.staff;

    // 3) 发请求（same-origin 默认携带 Cookie）
    const res = await fetch(url, { method, headers, body: payload, credentials: 'same-origin' });

    let json = null;
    try { json = await res.json(); } catch (e) { /* 极少数情况没有返回体 */ }

    if (!res.ok || (json && json.ok === false)) {
      const err = new Error((json && json.message) || ('请求失败（' + res.status + '）'));
      err.status = res.status;                    // 方便调用方区分错误类型（如 409 冲突）
      // 401 = 会话真的没了（Cookie 过期 / 在别处退出）：把内存标记一起清掉，
      // 否则页面会一直以为自己还登录着，点了才发现要重新登录
      if (res.status === 401) {
        if (admin) this.setToken('');
        if (user) this.setUserToken('');
        if (this._tok.staff) this.setStaffToken('');
      }
      // ⚠️ 并发冲突（409）：不弹提示，广播一个事件让后台页面静默拉回最新数据
      //    （用户要求：冲突提示条完全不显示；这里只负责通知，提示在 ui.js 的 toast 里被拦下）
      if (res.status === 409 && typeof window !== 'undefined') {
        setTimeout(() => window.dispatchEvent(new CustomEvent('admin:conflict')), 0);
      }
      throw err;
    }
    return json ? json.data : null;
  },

  /* -------------------- 前台接口 -------------------- */

  /** 站点信息：网站名、分类列表、网盘列表、统计 */
  getSite() {
    return this.request('/site');
  },

  /** 资源列表：支持关键词、分类、网盘、排序、分页
   *  ⚠️ 必须带 user: true —— 服务端要靠 X-User-Token 才能算出「我赞过 / 我收藏过没」。
   *     少了这个头，返回里的 liked / favorited 永远是 false（点过的赞也不会亮）。 */
  getResources(params) {
    // admin: true 让后台页面也能读（它没有前台用户的 userToken）；
    // 普通用户 this.token 为空，不会带上多余的请求头。
    return this.request('/resources', { params, user: true, admin: true });
  },

  /** 资源详情（同样要带令牌，否则弹窗里的点赞/收藏按钮不显示选中态） */
  getResource(id) {
    return this.request('/resources/' + id, { user: true, admin: true });
  },

  /** 浏览量 +1（打开详情时调用） */
  addView(id) {
    return this.request('/resources/' + id + '/view', { method: 'POST', user: true, admin: true });
  },

  /** 点赞 / 取消点赞（需要登录；服务端保证每个账号对同一条只记一次） */
  addLike(id) {
    return this.request('/resources/' + id + '/like', { method: 'POST', user: true });
  },

  /** 收藏 / 取消收藏（需要登录） */
  addFavorite(id) {
    return this.request('/resources/' + id + '/favorite', { method: 'POST', user: true });
  },

  /** 报告「链接打不开」（免登录；服务端按 IP 限频 + 同一条资源 10 分钟去重） */
  /**
   * 反馈链接失效
   * @param {string} resourceId
   * @param {Object} payload { linkIndex, netdisk } —— 指出具体是哪个网盘的链接
   */
  reportBroken(resourceId, payload) {
    const body = Object.assign({ resourceId }, payload || {});
    return this.request('/reports', { method: 'POST', body, user: true, admin: true });
  },

  /* -------------------- 失效反馈（后台） -------------------- */

  /** 反馈列表：status = pending | resolved | ignored | all */
  getReports(status = 'pending') {
    return this.request('/reports', { params: { status }, admin: true });
  },

  /** 处理一条反馈：status = resolved（已处理）/ ignored（忽略）/ pending（退回待处理） */
  resolveReport(id, status, scope) {
    return this.request('/reports/' + id, { method: 'PUT', body: { status, scope }, admin: true });
  },

  /* -------------------- 备份与恢复（仅站长） -------------------- */

  /** 从备份文件恢复整站数据（bundle 就是下载下来的那个 JSON 对象） */
  restoreBackup(bundle) {
    return this.request('/backup/restore', { method: 'POST', body: bundle, admin: true });
  },

  /* -------------------- 后台接口（需要密码） -------------------- */

  /** 校验管理员密码（成功后服务端发一个随机令牌，不再把密码本身当令牌用） */
  async login(password) {
    const data = await this.request('/login', { method: 'POST', body: { password } });
    this.setToken((data && data.token) || '');
    return data;
  },

  logout() {
    this.setToken('');
  },

  /** 新增资源 */
  createResource(data) {
    return this.request('/resources', { method: 'POST', body: data, admin: true });
  },

  /** 修改资源 */
  updateResource(id, data) {
    return this.request('/resources/' + id, { method: 'PUT', body: data, admin: true });
  },

  /** 删除资源 */
  deleteResource(id) {
    return this.request('/resources/' + id, { method: 'DELETE', admin: true });
  },

  /** 批量导入资源：text 是粘贴的多行文本 */
  batchImportResources(text) {
    return this.request('/resources/batch-import', { method: 'POST', body: { text }, admin: true });
  },

  /** 批量删除资源：ids 是 id 数组 */
  batchDeleteResources(ids) {
    return this.request('/resources/batch-delete', { method: 'POST', body: { ids }, admin: true });
  },

  /* -------------------- 分类管理 -------------------- */

  /* ---------------- 分组（分类的上一层：分组 → 分类） ---------------- */
  /** 分组列表（带每个分组下的分类数与资源数） */
  getGroups() {
    return this.request('/groups');
  },

  /** 新增分组：{ name, color?, id? } */
  createGroup(data) {
    return this.request('/groups', { method: 'POST', body: data, admin: true });
  },

  /** 修改分组：{ name?, color?, order?, rev? } */
  updateGroup(id, data) {
    return this.request('/groups/' + id, { method: 'PUT', body: data, admin: true });
  },

  /** 删除分组（组里还有分类时会被拒绝） */
  deleteGroup(id, rev) {
    return this.request('/groups/' + id, { method: 'DELETE', params: rev ? { rev } : undefined, admin: true });
  },

  /** 分组排序：direction = 'up' | 'down' */
  moveGroup(id, direction) {
    return this.request('/groups/' + id + '/move', {
      method: 'POST', body: { direction }, admin: true
    });
  },

  /** 分类列表（带每个分类下的资源数量） */
  getCategories() {
    return this.request('/categories');
  },

  /** 新增分类：{ name, color, groupId?, id? }   id 留空会自动生成 */
  createCategory(data) {
    return this.request('/categories', { method: 'POST', body: data, admin: true });
  },

  /** 修改分类：{ name?, color?, groupId?, order?, rev? } */
  updateCategory(id, data) {
    return this.request('/categories/' + id, { method: 'PUT', body: data, admin: true });
  },

  /** 删除分类（分类下还有资源时会被拒绝） */
  deleteCategory(id, rev) {
    return this.request('/categories/' + id, { method: 'DELETE', params: rev ? { rev } : undefined, admin: true });
  },

  /** 分类排序：direction = 'up' | 'down' */
  moveCategory(id, direction) {
    return this.request('/categories/' + id + '/move', {
      method: 'POST', body: { direction }, admin: true
    });
  },

  /* ---------------- 网盘类型（后台可增删改） ---------------- */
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
  /** 网盘排序：direction = 'up' | 'down' */
  moveNetdisk(name, direction) {
    return this.request('/netdisks/' + encodeURIComponent(name) + '/move',
      { method: 'POST', body: { direction }, admin: true });
  },

  /* -------------------- 图片 -------------------- */

  /** 内置封面图列表 */
  getCovers() {
    return this.request('/covers');
  },

  /** 已上传的图片列表（后台才有权限，必须带令牌） */
  getUploads() {
    return this.request('/uploads', { admin: true });
  },

  /** 上传封面图：直接传浏览器里的 File 对象 */
  /** 上传站点图标（只上传，保存由 saveSettings 负责） */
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

  /* -------------------- 公告 -------------------- */

  /** 公告列表：all=true 时（管理员）连「已停用」的一起拿 */
  getNotices(all = false) {
    return this.request('/announcements', { params: all ? { scope: 'all' } : null, admin: all });
  },

  /** 发布公告 */
  createNotice(data) {
    return this.request('/announcements', { method: 'POST', body: data, admin: true });
  },

  /** 修改公告 */
  updateNotice(id, data) {
    return this.request('/announcements/' + id, { method: 'PUT', body: data, admin: true });
  },

  /** 删除公告 */
  deleteNotice(id) {
    return this.request('/announcements/' + id, { method: 'DELETE', admin: true });
  },

  /* -------------------- 普通用户：注册 / 登录 -------------------- */

  /** 注册（成功后自动登录，token 存起来） */
  register(data) {
    return this.request('/auth/register', { method: 'POST', body: data })
      .then(res => { if (res && res.token) this.setUserToken(res.token); return res; });
  },

  /** 用户登录 */
  userLogin(data) {
    return this.request('/auth/login', { method: 'POST', body: data })
      .then(res => { if (res && res.token) this.setUserToken(res.token); return res; });
  },

  /** 退出登录 */
  async userLogout() {
    try { await this.request('/auth/logout', { method: 'POST', user: true }); }
    catch (e) { /* 网络不通也照样清掉本地状态 */ }
    this.setUserToken('');
  },

  /** 取当前登录用户（没登录会返回 null） */
  currentUser() {
    return this.request('/auth/me', { user: true });
  },

  /** 用户自己更换头像：传内置头像 URL，空字符串 = 恢复文字头像 */
  setAvatar(avatar) {
    return this.request('/me/avatar', { method: 'PUT', body: { avatar }, user: true });
  },

  /** 用户自己修改密码：要带上当前的密码 */
  changePassword(oldPassword, newPassword) {
    return this.request('/auth/password', {
      method: 'POST', body: { oldPassword, newPassword }, user: true
    });
  },

  /** 保存个人资料（昵称 / 邮箱；只能改这两项） */
  updateProfile(data) {
    return this.request('/auth/profile', { method: 'PUT', body: data, user: true });
  },

  /** 退出所有设备：清掉这个账号的全部登录会话（含当前这条） */
  logoutAll() {
    return this.request('/auth/logout-all', { method: 'POST', user: true });
  },

  /** 我提交过的失效反馈（只返回自己的） */
  getMyReports() {
    return this.request('/my/reports', { user: true });
  },

  /** 数据看板：概览 + 环比 + 逐日趋势（days = 7 / 14 / 30） */
  getMetrics(days = 14) {
    return this.request('/metrics', { params: { days }, admin: true });
  },

  /** 我的中心：我点赞过的资源 */
  getMyLikes(params) {
    return this.request('/me/likes', { params, user: true });
  },

  /** 我的中心：我收藏过的资源 */
  getMyFavorites(params) {
    return this.request('/me/favorites', { params, user: true });
  },

  /* -------------------- 用户管理（后台） -------------------- */

  getUsers() {
    return this.request('/users', { admin: true });
  },

  /** 读站点设置（页脚） */
  getSettings() {
    return this.request('/settings');
  },

  /** 保存站点设置（管理员） */
  saveSettings(data) {
    return this.request('/settings', { method: 'PUT', body: data, admin: true });
  },

  /** 启用 / 禁用某个账号 */
  setUserActive(id, active) {
    return this.request('/users/' + id, { method: 'PUT', body: { active }, admin: true });
  },

  /** 管理员直接创建一个用户 */
  addUser(data) {
    return this.request('/users', { method: 'POST', body: data, admin: true });
  },

  /* ---------- 协助管理员（用户名或邮箱 + 密码登录） ---------- */
  staffLogin(account, password) {
    return this.request('/staff/login', { method: 'POST', body: { account, password } })
      .then(d => {
        // request 返回的是 {ok, data, message}，兼容两种取法，避免取错层级
        const payload = (d && d.data) ? d.data : (d || {});
        this.setStaffToken((payload && payload.token) || '');
        return payload || {};
      });
  },
  staffMe() { return this.request('/staff/me', { staff: true }); },

  /** 保存自己的账户信息（用户名 / 邮箱 / 密码） */
  saveAccount(data) {
    return this.request('/staff/account', { method: 'PUT', body: data, staff: true });
  },

  /** 操作日志（仅站长） */
  getAudit(params) { return this.request('/audit', { params, admin: true }); },

  /** 多端同步：取当前数据变更指纹（站长 / 协助管理员都可调用） */
  // ⚠️ 必须显式带上站长令牌：/api/sync 要求后台身份，以前这个请求不带任何令牌，
  //    站长端每 10 秒一个 401、被 catch 静默吞掉 —— "另一端改了自动刷新"对站长完全失效。
  //    （协助端之所以看起来正常，是因为 api.js 会无条件附带协助令牌。）
  getSync() { return this.request('/sync', { admin: true }); },
  // ⚠️ 顺序很重要：必须**先带着令牌**请求服务端注销，再清本地。
  //    以前是反过来——先清 localStorage，请求里就没有令牌了，
  //    服务端那条长期有效的令牌一直留着，于是"退出登录"后刷新又是登录状态（假登出）。
  staffLogout() {
    return this.request('/staff/logout', { method: 'POST', staff: true })
      .catch(() => {})
      .then(() => { this.setStaffToken(''); });
  },
  setStaffToken(t) {
    this._tok.staff = t || '';
    this._setFlag('staff', !!t);
  },

  /** 管理员列表 + 可勾选的权限项 */
  getAdmins() {
    return this.request('/admins', { admin: true });
  },
  addAdmin(data) {
    return this.request('/admins', { method: 'POST', body: data, admin: true });
  },
  updateAdmin(id, data) {
    return this.request('/admins/' + id, { method: 'PUT', body: data, admin: true });
  },
  deleteAdmin(id, rev) {
    return this.request('/admins/' + id, { method: 'DELETE', params: rev ? { rev } : undefined, admin: true });
  },
  /** 查看某个管理员的登录密码（仅站长；后端会记操作日志） */
  getAdminPassword(id) {
    return this.request('/admins/' + id + '/password', { admin: true });
  },

  /** 修改后台密码（要验当前密码） */
  changeAdminPassword(oldPassword, newPassword) {
    return this.request('/admin/password', { method: 'POST', body: { oldPassword, newPassword }, admin: true });
  },

  /** 管理员编辑用户：可改用户名 / 邮箱 / 状态；带上 password 就是帮他重置密码 */
  updateUser(id, data) {
    return this.request('/users/' + id, { method: 'PUT', body: data, admin: true });
  },

  deleteUser(id, rev) {
    return this.request('/users/' + id, { method: 'DELETE', params: rev ? { rev } : undefined, admin: true });
  }
};

/* ---------------------------------------------------------------------------
   一次性迁移：把老版本残留在 localStorage 里的**真实令牌**搬进内存并删掉磁盘副本。
   为什么要搬：直接删会让当前登录瞬间失效；搬进内存后当前页面还能用一次，
   刷新时靠服务端下发的 httpOnly Cookie 恢复（旧会话没有 Cookie，会要求重新登录一次）。
   之后 localStorage 里只剩 "sg_<kind>_on" 这种**不含令牌**的标记。
   --------------------------------------------------------------------------- */
(function migrateLegacyTokens() {
  try {
    const legacy = { adminToken: 'admin', staffToken: 'staff', userToken: 'user' };
    Object.keys(legacy).forEach(key => {
      const val = localStorage.getItem(key);
      if (!val) return;
      const kind = legacy[key];
      API._tok[kind] = val;
      API._setFlag(kind, true);
      localStorage.removeItem(key);      // 立刻从磁盘删除
    });
  } catch (e) { /* 隐私模式 / localStorage 被禁用：忽略 */ }
})();
