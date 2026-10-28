/* ============================================================
   search.js —— 顶栏搜索框的逻辑（各页面共用）
   输入联想、最近搜索、键盘操作、按 / 聚焦、回车搜索都在这儿。
   在列表页（全部资源 / 精选）原地筛选；在别的页面提交则跳到「全部资源」。
   注意：页面地址用的是干净网址（/list、/featured，不带 .html），改地址时别忘了这里。
   ============================================================ */

/* 哪几个页面是「列表页」—— 这些页面里搜索是原地筛选，不跳转 */
const LIST_PAGES = ['/list', '/featured'];

/** 当前页是不是「列表型页面」。分组页 /group/<id> 也是（它有自己的筛选器） */
function isListPage() {
  if (LIST_PAGES.indexOf(location.pathname) !== -1) return true;
  return /^\/group\/[^/]+$/.test(location.pathname);
}

/* ⚠️ 点击搜索框要不要弹出「联想 / 最近搜索」那个框。
   用户明确要求把这个框隐藏掉，所以设为 false：聚焦 / 输入都不再弹面板。
   以后想恢复这个功能，把这里改回 true 就行（下面的逻辑都还在，没删）。 */
const SHOW_SUGGEST = false;

const Search = {
  // 联想的状态
  suggest: { items: [], active: -1, timer: null, keyword: '' },
  // 最近搜索（存在浏览器本地，不上传服务器）
  recent: [],

  /** 搜索框里当前有没有内容 */
  input() { return document.getElementById('searchInput'); },

  /**
   * 当前页面对应的页面对象（ListApp / GroupApp / My ...）。
   * ⚠️ 以前这里写的是全局 App，而全站根本没有这个对象，
   *    导致「清空」按钮和联想点击的回调永远不会执行。
   */
  currentPage() {
    const key = (document.body && document.body.dataset.page) || '';
    if (window.Pages && window.Pages[key]) return window.Pages[key];
    return window.ListApp || null;
  },

  init() {
    // 顶栏搜索框是常驻 DOM：软导航时只初始化一次，避免重复绑定
    if (this._inited) return;
    this._inited = true;

    const input = this.input();
    const clearBtn = document.getElementById('searchClear');
    const box = document.getElementById('suggestBox');
    if (!input || !box) return;

    this.recent = this.readRecent();
    input.value = this.initialKeyword();
    clearBtn.hidden = !input.value;

    // 点「搜索」按钮 / 按回车 → 跳到全部资源页
    document.getElementById('searchForm').addEventListener('submit', e => {
      e.preventDefault();
      this.submit(input.value.trim());
    });

    // 输入时请求联想（中文输入法打字过程中不触发）
    let composing = false;
    input.addEventListener('compositionstart', () => { composing = true; });
    input.addEventListener('compositionend', () => { composing = false; });
    input.addEventListener('input', () => {
      clearBtn.hidden = !input.value;
      if (composing) return;
      clearTimeout(this.suggest.timer);
      this.suggest.timer = setTimeout(() => this.updateSuggest(input.value.trim()), 220);
      // 在「全部资源 / 精选 / 某个分组页」里，打字停顿后顺便把列表也筛了
      const app = this.currentPage();
      if (isListPage() && app && app.onKeywordTyping) {
        clearTimeout(this._listTimer);
        this._listTimer = setTimeout(() => {
          // 定时器回调时可能已经切到别的页面了 → 别再动新页面
          if (!isListPage()) return;
          app.onKeywordTyping(input.value.trim());
        }, 450);
      }
    });

    // 键盘：↑↓ 选择、回车打开、Esc 收起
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

    // 聚焦时：有输入显示联想，没输入显示最近搜索
    input.addEventListener('focus', () => this.updateSuggest(input.value.trim()));

    // 点联想面板里的东西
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

    // 清空按钮
    clearBtn.addEventListener('click', () => {
      input.value = '';
      clearBtn.hidden = true;
      this.close();
      input.focus();
      // ⚠️ 以前这里写的是 typeof App !== 'undefined' && App.onClearKeyword，
      //    但全站从来没有一个叫 App 的对象 —— 条件永远为假，于是
      //    「清空」只是清空了输入框，列表和 ?keyword= 都还留在旧结果上。
      const app = this.currentPage();
      if (app && app.onClearKeyword) app.onClearKeyword();
    });

    // 点页面别处收起联想面板
    document.addEventListener('click', e => {
      if (!e.target.closest('#searchWrap')) this.close();
    });

    // 按「/」快速定位到搜索框
    document.addEventListener('keydown', e => {
      const tag = (document.activeElement && document.activeElement.tagName) || '';
      const typing = tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT';
      if (e.key === '/' && !typing) {
        e.preventDefault();
        input.focus();
      }
    });
  },

  /** 页面若是被 ?keyword=xxx 打开的，搜索框要回显这个词 */
  initialKeyword() {
    return new URLSearchParams(location.search).get('keyword') || '';
  },

  /** 执行搜索：在列表页（含分组页）原地筛，其它页跳到「全部资源」 */
  submit(keyword) {
    const kw = String(keyword || '').trim();
    this.addRecent(kw);
    this.close();

    // 已经在列表型页面了，就不跳转，直接原地筛（体验更顺，也不丢当前分组）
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

  /**
   * 原地搜索时把关键词同步进网址（列表页 writeUrlToAddress 只写了筛选条件，
   * 不含 keyword，所以这里补上；search 是页面自己的 state 里没有的字段）。
   * 只在列表页（/list、/featured）时才做，避免污染别的页面。
   */
  syncUrl(kw) {
    if (LIST_PAGES.indexOf(location.pathname) === -1) return;
    try {
      const params = new URLSearchParams(location.search);
      if (kw) params.set('keyword', kw); else params.delete('keyword');
      params.delete('page');           // 换关键词就回到第一页
      const qs = params.toString();
      history.replaceState(null, '', qs ? location.pathname + '?' + qs : location.pathname);
    } catch (e) { /* 老浏览器不支持就算了，不影响功能 */ }
  },

  /** 请求联想结果；输入框为空时改为显示最近搜索 */
  async updateSuggest(keyword) {
    const box = document.getElementById('suggestBox');
    if (!box) return;
    if (!SHOW_SUGGEST) { this.close(); return; }   // 面板已按要求隐藏：任何情况都不弹出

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
      // 结果回来时用户可能又改了输入，过期结果直接丢掉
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
    if (!SHOW_SUGGEST) return;   // 双保险：面板已按要求隐藏
    document.getElementById('suggestBox').hidden = false;
  },

  close() {
    this.suggest.active = -1;
    const box = document.getElementById('suggestBox');
    if (box) box.hidden = true;
    const input = this.input();
  },

  /* ---------- 最近搜索（只存在自己浏览器里） ---------- */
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
