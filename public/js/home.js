/* ============================================================
   home.js —— 「首页」的逻辑
   首页现在只剩一个首屏（眉标 / 站名 / 一句主张 / 正中央的主按钮）：
   数字栏、三张入口卡、分类胶囊都按用户要求移除了，所以这里不再渲染任何列表。
   ============================================================ */

const HomeApp = {
  site: null,

  async init() {
    this.initTheme();
    Layout.render('home');
    Layout.bindCommon();

    try {
      this.site = await API.getSite();
    } catch (err) {
      this.showFatal(err);
      return;
    }

    UI.setSiteInfo(this.site);

    this.splitTitle();          // ⚠️ 必须在 setSiteInfo 之后：那一步会用 textContent 覆盖站名
    Search.init();
    this.bindEvents();
    // 地址栏带 ?leaf=1 时进入「垂叶观赏模式」：垂叶与落叶都加密，看得更尽兴
    const leafMode = /[?&]leaf=1/.test(location.search);
    this.buildLeaves(leafMode);
  },

  /**
   * 绿叶飘落层：**每次加载都重新随机生成**
   * 数量 / 起始位置 / 下落速度 / 飘落轨迹 / 旋转角度 / 尺寸 / 颜色 —— 全部随机，
   * 所以刷新几次看到的画面都不一样，不会像固定贴图那样重复。
   * ⚠️ "连续飘落"的三个要点：数量够多（14~22 片）+ 时长跨度大（10~30s）+
   *    每片用**负延迟**错开相位 → 任何时刻空中都同时有好几片在不同高度飘着，
   *    不会出现"一批落完、等下一批"的一轮一轮感。
   * ⚠️ 生成的只是很轻的 <i>，动画由 CSS 完成（只动 transform），
   *    这一层是 fixed + pointer-events:none，绝不遮挡或干扰文字。
   */
  buildLeaves(boost) {
    const box = document.getElementById('leaves');
    if (!box) return;
    const colors = ['#8fcaa2', '#a9d9b6', '#7cbd92', '#b6dfc0', '#6fb98a'];
    const shapes = ['lf-a', 'lf-b', 'lf-c'];
    const rnd = (a, b) => a + Math.random() * (b - a);
    const base = 14 + Math.floor(Math.random() * 9);           // 14~22 片（足够密，任何时刻空中都有叶子）
    const count = boost ? Math.round(base * 1.8) : base;       // 观赏模式：数量 ×1.8
    let html = '';
    for (let i = 0; i < count; i++) {
      const x = rnd(1, 97).toFixed(1);                        // 起始横向位置
      const dur = rnd(10, 30).toFixed(1);                     // 下落时长拉得更散 → 节奏不齐、无空窗
      const delay = (-Math.random() * dur).toFixed(1);         // 负延迟：一进页面叶子已散布在空中
      const size = rnd(9, 18).toFixed(0);                      // 叶片尺寸
      const dx = rnd(-9, 9).toFixed(1);                        // 横向漂移 → 轨迹随机（可能左飘或右飘）
      const rot = Math.round(rnd(240, 1080)) * (Math.random() < 0.5 ? -1 : 1);  // 旋转角度与方向随机
      const color = colors[Math.floor(Math.random() * colors.length)];
      const shape = shapes[Math.floor(Math.random() * shapes.length)];
      const flip = Math.random() < 0.5 ? -1 : 1;
      html += '<i class="leaf" style="--x:' + x + '%;--d:' + dur + 's;--dl:' + delay +
              's;--s:' + size + 'px;--dx:' + dx + 'vw;--rot:' + rot + 'deg;--c:' + color +
              ';--flip:' + flip + '"><svg viewBox="0 0 100 120" aria-hidden="true">' +
              '<use href="#' + shape + '"></use></svg></i>';
    }
    box.innerHTML = html;
  },

  /**
   * 把站名拆成单字 span —— 这样每个字能拿到**各自独立**的渐变（见 layout.css 的 .ttl-ch）。
   * 拆完 h1 的文本内容不变，SEO / 读屏都照常。
   */
  splitTitle() {
    const h1 = document.getElementById('homeTitle');
    if (!h1) return;
    const text = String(h1.textContent || '').trim();
    if (!text) return;
    h1.innerHTML = Array.from(text)
      .map(ch => '<span class="ttl-ch">' + UI.esc(ch) + '</span>')
      .join('');
  },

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

  bindEvents() {
    if (this._docBound) return;
    this._docBound = true;
    document.addEventListener('keydown', e => { if (e.key === 'Escape') Search.close(); });
  },

  renderAll() {
    // 首页已精简为「首屏 + 按钮」，不再有需要 JS 渲染的区块。
    // 保留这个空方法是为了在别处误调时也不报错。
  },

  showFatal(err) {
    // 连不上后端时给一条轻提示（首页没有列表区可以塞错误文案了）
    UI.toast('连不上后端服务：' + err.message);
  }
};

window.Pages = window.Pages || {};
window.Pages.home = HomeApp;

document.addEventListener('DOMContentLoaded', () => HomeApp.init());
