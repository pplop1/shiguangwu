/**
 * ============================================================
 *  站点配置文件  server/config.js
 *  想改端口、管理员密码、分类、网盘类型，只改这一个文件就行
 * ============================================================
 */

module.exports = {
  // 网站访问端口，浏览器打开 http://localhost:4000 就是这个
  // （如果 4000 端口被占用，直接改这里的数字，如 8080）
  port: Number(process.env.PORT) || 4000,

  /**
   * 后台管理密码（打开下面 adminPath 那个地址时需要输入）
   *
   * ⚠️ 只作为「首次安装的初始密码」：在后台改过密码后，校验只认 settings.json 里的哈希，
   *    这个值就不再参与了。
   * 建议上线时用环境变量注入，别把密码留在代码里：
   *    Windows：set ADMIN_PASSWORD=你的密码 && node server/server.js
   *    Linux  ：ADMIN_PASSWORD=你的密码 node server/server.js
   */
  adminPassword: process.env.ADMIN_PASSWORD || 'admin123',
  // 是否还在用出厂默认密码（启动时用来提醒，不参与校验）
  usedDefaultPassword: !process.env.ADMIN_PASSWORD,

  /**
   * 后台管理地址（⭐ 想换后台网址就只改这一行）
   *
   * 不再使用容易被猜到的 /admin —— 别人猜不到这个地址，就没法打开后台登录页。
   * 建议用「常见词 + 一串随机字符」的形式，例如 /mgr-9f2c7e、/panel-x82k1d。
   *
   * ⚠️ 三条注意：
   *   1. 必须以 / 开头，不要带 .html 后缀；
   *   2. 改完【必须重启服务】才生效；
   *   3. 改了之后老地址 /admin、/admin.html 会直接 404（不会跳转，避免把新地址暴露出去）。
   */
  // ⚠️ 后台地址本身就是一道防线（"猜不到"比"密码复杂"更难被撞）。
  //    部署到公网时**强烈建议**用环境变量换成自己随机的一串，代码里就不用出现真实地址：
  //      Windows:  set ADMIN_PATH=/mg-7f3a91 && node server/server.js
  //      Linux:    ADMIN_PATH=/mg-7f3a91 node server/server.js
  adminPath: process.env.ADMIN_PATH || '/mgr-9f2c7e',

  /**
   * 更新源：后台「更新检查」页会读这里，比对 GitHub 上最新提交。
   * 换成你自己的仓库时改这两行即可（格式：用户名/仓库名）。
   * 服务器需能访问 api.github.com；离线环境可不管这个页面，手动 git pull 更新。
   */
  updateRepo: process.env.UPDATE_REPO || 'pplop1/shiguangwu',
  updateBranch: process.env.UPDATE_BRANCH || 'main',

  /**
   * 协助管理员专用地址（⭐ 和上面的站长地址是两个完全独立的入口）
   *
   * - 站长地址：只用「后台密码」登录，拥有全部权限；
   * - 这个地址：只用「管理员用户名/邮箱 + 密码」登录，能做什么取决于站长在
   *   「用户 → 管理员」里给他开的权限开关。
   * 两个入口的登录方式**互不通用**：拿着协助账号进不去站长入口，反之也一样。
   *
   * 改法同上：以 / 开头、不带 .html，改完重启。
   */
  staffPath: process.env.STAFF_PATH || '/staff-x3k9d2',

  // 网站名称（会显示在浏览器标签和页面左上角）
  // 这里是「首次安装的兜底值」：后台「站点设置」里填了站名就以后台为准。
  siteName: '拾光坞',

  // 列表每页显示多少条资源
  // ⚠️ 保持「每行列数」的整数倍：前台资源网格一行 5 个，15 = 正好三行（用户要求每页三行）。
  pageSize: 15,

  /**
   * 默认资源分类
   * 注意：分类已经可以在后台「分类管理」里自由增删改，
   *       这里的列表只在【第一次运行】时用来初始化 data/categories.json。
   *       想恢复成初始分类：把 data/categories.json 删掉再重启即可。
   * id    —— 分类标识，英文，不要重复（前台筛选靠它，建好之后一般不用改）
   * name  —— 中文名称
   * color —— 分类颜色，后台表格里的小色块用它
   */
  categories: [
    { id: 'software',  name: '软件工具', color: '#2563eb' },
    { id: 'movie',     name: '影视资源', color: '#ef4444' },
    { id: 'music',     name: '音乐音频', color: '#8b5cf6' },
    { id: 'ebook',     name: '电子书刊', color: '#0ea5e9' },
    { id: 'design',    name: '设计素材', color: '#ec4899' },
    { id: 'study',     name: '学习教程', color: '#14b8a6' },
    { id: 'game',      name: '游戏资源', color: '#f59e0b' },
    { id: 'wallpaper', name: '图片壁纸', color: '#22c55e' },
    { id: 'office',    name: '办公模板', color: '#3b82f6' },
    { id: 'system',    name: '系统镜像', color: '#64748b' }
  ],

  /**
   * 网盘类型
   * 新增网盘的资源时，netdisk 字段就填下面的 name
   */
  netdisks: [
    { name: '百度网盘', color: '#2b6cff' },
    { name: '阿里云盘', color: '#8b5cf6' },
    { name: '夸克网盘', color: '#ff6b00' },
    { name: '天翼云盘', color: '#0086d1' },
    { name: '迅雷云盘', color: '#16a3f0' },
    { name: '123云盘',  color: '#3c9ae8' },
    { name: '蓝奏云',   color: '#00a0e9' },
    { name: '其他网盘', color: '#6b7280' }
  ]
};
