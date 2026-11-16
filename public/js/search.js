


const LIST_PAGES = ['/list', '/featured'];


function isListPage() {
  if (LIST_PAGES.indexOf(location.pathname) !== -1) return true;
  return /^\/group\/[^/]+$/.test(location.pathname);
}


const SHOW_SUGGEST = false;

const Search = {
  
  suggest: { items: [], active: -1, timer: null, keyword: '' },
  
  recent: [],

  
  input() { return document.getElementById('searchInput'); },

  
  currentPage() {
    const key = (document.body && document.body.dataset.page) || '';
    if (window.Pages && window.Pages[key]) return window.Pages[key];
    return window.ListApp || null;
  },

  init() {
    
    if (this._inited) return;
    this._inited = true;

    const input = this.input();
    const clearBtn = document.getElementById('searchClear');
    const box = document.getElementById('suggestBox');
    if (!input || !box) return;

    this.recent = this.readRecent();
    input.value = this.initialKeyword();
    clearBtn.hidden = !input.value;

    
    document.getElementById('searchForm').addEventListener('submit', e => {
      e.preventDefault();
      this.submit(input.value.trim());
    });

    
    let composing = false;
    input.addEventListener('compositionstart', () => { composing = true; });
    input.addEventListener('compositionend', () => { composing = false; });
    input.addEventListener('input', () => {
      clearBtn.hidden = !input.value;
      if (composing) return;
      clearTimeout(this.suggest.timer);
      this.suggest.timer = setTimeout(() => this.updateSuggest(input.value.trim()), 220);
      
      const app = this.currentPage();
      if (isListPage() && app && app.onKeywordTyping) {
        clearTimeout(this._listTimer);
        this._listTimer = setTimeout(() => {
          
          if (!isListPage()) return;
          app.onKeywordTyping(input.value.trim());
        }, 450);
      }
    });

    
    input.addEventListener('keydown', e => {
      const open = !box.hidden;
      if (open && (e.key === 'ArrowDown' || e.key === 'ArrowUp')) {
        const total = box.querySelectorAll('.suggest-item').length;
        if (!total) return;
        e.preventDefault();
        this.suggest.active = e.key === 'ArrowDown'
          ? (this.suggest.active + 1) % total
          : (this.suggest.active - 1 + total) % total;
        this.renderSuggest();
        return;
      }
      if (open && e.key === 'Enter' && this.suggest.active >= 0) {
        const item = box.querySelectorAll('.suggest-item')[this.suggest.active];
        if (item) { e.preventDefault(); item.click(); }
        return;
      }
      if (e.key === 'Escape') this.close();
    });

    
    input.addEventListener('focus', () => this.updateSuggest(input.value.trim()));

    
    box.addEventListener('click', e => {
      if (e.target.closest('[data-clear-recent]')) {
        this.recent = [];
        this.saveRecent();
        this.renderSuggest();
        return;
      }
      const wordBtn = e.target.closest('[data-word]');
      if (wordBtn) return this.submit(wordBtn.dataset.word);

      const item = e.target.closest('[data-id]');
      if (item) {
        this.close();
        const app = this.currentPage();
        if (app && app.openDetail) app.openDetail(item.dataset.id);
      }
    });

    
    clearBtn.addEventListener('click', () => {
      input.value = '';
      clearBtn.hidden = true;
      this.close();
      input.focus();
      
      
      
      const app = this.currentPage();
      if (app && app.onClearKeyword) app.onClearKeyword();
    });

    
    document.addEventListener('click', e => {
      if (!e.target.closest('#searchWrap')) this.close();
    });

    
    document.addEventListener('keydown', e => {
      const tag = (document.activeElement && document.activeElement.tagName) || '';
      const typing = tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT';
      if (e.key === '/' && !typing) {
        e.preventDefault();
        input.focus();
      }
    });
  },

  
  initialKeyword() {
    return new URLSearchParams(location.search).get('keyword') || '';
  },

  
  submit(keyword) {
    const kw = String(keyword || '').trim();
    this.addRecent(kw);
    this.close();

    
    const app = this.currentPage();
    if (isListPage() && app && app.onSubmitSearch) {
      app.onSubmitSearch(kw);
      this.syncUrl(kw);
      return;
    }
    const url = '/list' + (kw ? '?keyword=' + encodeURIComponent(kw) : '');
    if (window.SoftRouter) window.SoftRouter.go(url);
    else location.href = url;
  },

  
  syncUrl(kw) {
    if (LIST_PAGES.indexOf(location.pathname) === -1) return;
    try {
      const params = new URLSearchParams(location.search);
      if (kw) params.set('keyword', kw); else params.delete('keyword');
      params.delete('page');           
      const qs = params.toString();
      history.replaceState(null, '', qs ? location.pathname + '?' + qs : location.pathname);
    } catch (e) {  }
  },

  
  async updateSuggest(keyword) {
    const box = document.getElementById('suggestBox');
    if (!box) return;
    if (!SHOW_SUGGEST) { this.close(); return; }   

    if (!keyword) {
      this.suggest.keyword = '';
      this.suggest.items = [];
      if (this.recent.length) {
        box.innerHTML = UI.renderRecent(this.recent);
        this.open();
      } else {
        this.close();
      }
      return;
    }

    this.suggest.keyword = keyword;
    try {
      const data = await API.getResources({ keyword, pageSize: 6, sort: 'hot' });
      
      if (this.input().value.trim() !== keyword) return;
      this.suggest.items = data.list || [];
      this.suggest.active = -1;
      box.innerHTML = UI.renderSuggestItems(this.suggest.items, keyword, -1);
      this.open();
    } catch (err) {
      this.close();
    }
  },

  renderSuggest() {
    const box = document.getElementById('suggestBox');
    box.innerHTML = this.suggest.keyword
      ? UI.renderSuggestItems(this.suggest.items, this.suggest.keyword, this.suggest.active)
      : UI.renderRecent(this.recent);
  },

  open() {
    if (!SHOW_SUGGEST) return;   
    document.getElementById('suggestBox').hidden = false;
  },

  close() {
    this.suggest.active = -1;
    const box = document.getElementById('suggestBox');
    if (box) box.hidden = true;
    const input = this.input();
  },

  
  readRecent() {
    try {
      const list = JSON.parse(localStorage.getItem('recentSearch') || '[]');
      return Array.isArray(list) ? list : [];
    } catch (e) {
      return [];
    }
  },

  addRecent(word) {
    if (!word) return;
    this.recent = [word].concat(this.recent.filter(w => w !== word)).slice(0, 6);
    this.saveRecent();
  },

  saveRecent() {
    localStorage.setItem('recentSearch', JSON.stringify(this.recent));
  }
};
