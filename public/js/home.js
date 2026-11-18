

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
    this.renderHomeTexts(this.site);

    this.splitTitle();          
    Search.init();
    this.bindEvents();
    
    const leafMode = /[?&]leaf=1/.test(location.search);
    this.buildLeaves(leafMode);
  },

  
  buildLeaves(boost) {
    const box = document.getElementById('leaves');
    if (!box) return;
    const colors = ['#8fcaa2', '#a9d9b6', '#7cbd92', '#b6dfc0', '#6fb98a'];
    const shapes = ['lf-a', 'lf-b', 'lf-c'];
    const rnd = (a, b) => a + Math.random() * (b - a);
    const base = 14 + Math.floor(Math.random() * 9);           
    const count = boost ? Math.round(base * 1.8) : base;       
    let html = '';
    for (let i = 0; i < count; i++) {
      const x = rnd(1, 97).toFixed(1);                        
      const dur = rnd(10, 30).toFixed(1);                     
      const delay = (-Math.random() * dur).toFixed(1);         
      const size = rnd(9, 18).toFixed(0);                      
      const dx = rnd(-9, 9).toFixed(1);                        
      const rot = Math.round(rnd(240, 1080)) * (Math.random() < 0.5 ? -1 : 1);  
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

  
  splitTitle() {
    const h1 = document.getElementById('homeTitle');
    if (!h1) return;
    const text = String(h1.textContent || '').trim();
    if (!text) return;
    h1.innerHTML = Array.from(text)
      .map(ch => '<span class="ttl-ch">' + UI.esc(ch) + '</span>')
      .join('');
  },

  /**
   * 渲染首页各处的自定义文案（徽章 / 副标题 / 正文 / 标签 / 关于本站）。
   *
   * 全部遵循「自动识别」：内容里出现 HTML 标签就按代码渲染（走白名单净化），
   * 否则按纯文字渲染并保留换行。留空则保留 index.html 里的原生文案。
   */
  renderHomeTexts(site) {
    const f = (site && site.footer) || site || {};

    const badge = String(f.homeBadge || '');
    if (badge.trim()) {
      const el = document.querySelector('.home-badge');
      if (el) el.innerHTML = UI.renderRichText(badge);
    }

    const sub = String(f.homeSub || '');
    if (sub.trim()) {
      const el = document.querySelector('.home-sub');
      if (el) el.innerHTML = UI.renderRichText(sub);
    }

    const intro = String(f.homeIntro || '');
    if (intro.trim()) {
      const el = document.querySelector('.home-intro');
      if (el) el.innerHTML = UI.renderRichText(intro);
    }

    // 标签：逗号（中英文）或换行分隔，最多 6 个
    const chips = String(f.homeChips || '')
      .split(/[,，\n]/).map(s => s.trim()).filter(Boolean).slice(0, 6);
    if (chips.length) {
      const ul = document.querySelector('.home-chips');
      if (ul) ul.innerHTML = chips.map(c => '<li>' + UI.esc(c) + '</li>').join('');
    }

    this.renderAbout(f);
  },

  /** 「关于本站」正文：只替换 <h2> 之外的段落，标题与样式类保持不变 */
  renderAbout(f) {
    const box = document.querySelector('.home-about');
    if (!box) return;

    const about = String(f.homeAbout || '');
    if (!about.trim()) return;                 // 没自定义就保留原生段落

    Array.from(box.children).forEach((el) => {
      if (el.tagName !== 'H2') el.remove();
    });

    const body = document.createElement('div');
    body.className = 'home-about-body';
    body.innerHTML = UI.renderRichText(about);
    box.appendChild(body);
  },

  initTheme() {
    const saved = localStorage.getItem('theme');
    const systemDark = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
    
    
    this.applyTheme(saved || (systemDark ? 'dark' : 'light'), { persist: !!saved });
  },

  applyTheme(theme, opts) {
    
    return UI.applyTheme(theme, opts);
  },

  bindEvents() {
    if (this._docBound) return;
    this._docBound = true;
    document.addEventListener('keydown', e => { if (e.key === 'Escape') Search.close(); });
  },

  renderAll() {
    
    
  },

  showFatal(err) {
    
    UI.toast('连不上后端服务：' + err.message);
  }
};

window.Pages = window.Pages || {};
window.Pages.home = HomeApp;

document.addEventListener('DOMContentLoaded', () => HomeApp.init());
