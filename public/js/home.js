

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
