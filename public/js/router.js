

(function () {
  const PAGES = {
    '/': { key: 'home', script: '/js/home.js' },
    '/list': { key: 'list', script: '/js/list.js' },
    '/featured': { key: 'featured', script: '/js/list.js' },   
    '/my': { key: 'my', script: '/js/my.js' }
  };

  let seq = 0;
  let controller = null;
  
  let epoch = 0;
  window.PageEpoch = () => epoch;

  
  function pageOf(url) {
    try {
      const u = new URL(url, location.href);
      if (u.origin !== location.origin) return null;
      if (PAGES[u.pathname]) return PAGES[u.pathname];
      
      if (/^\/group\/[^/]+$/.test(u.pathname)) return { key: 'group', script: '/js/group.js' };
      return null;
    } catch (e) {
      return null;
    }
  }

  function loadScript(src) {
    return new Promise((resolve, reject) => {
      const existing = document.querySelector('script[data-soft-module="' + src + '"]');
      if (existing) {
        
        
        
        if (existing.dataset.loaded === '1') return resolve();
        existing.addEventListener('load', resolve, { once: true });
        existing.addEventListener('error', reject, { once: true });
        return;
      }
      const s = document.createElement('script');
      s.src = src;
      s.dataset.softModule = src;
      s.onload = () => { s.dataset.loaded = '1'; resolve(); };
      s.onerror = reject;
      document.body.appendChild(s);
    });
  }

  function loadCss(href) {
    if (document.querySelector('link[rel="stylesheet"][href="' + href + '"]')) return Promise.resolve();
    return new Promise(resolve => {
      const l = document.createElement('link');
      l.rel = 'stylesheet';
      l.href = href;
      l.onload = resolve;
      l.onerror = resolve;
      document.head.appendChild(l);
    });
  }

  function closeOverlays() {
    ['modal', 'authModal', 'noticeModal', 'avatarModal'].forEach(id => {
      const el = document.getElementById(id);
      if (el) el.classList.remove('open');
    });
    if (typeof UI !== 'undefined' && UI.unlockScroll) UI.unlockScroll();
    if (typeof Search !== 'undefined' && Search.close) Search.close();
    const userBtn = document.getElementById('userBtn');
    if (userBtn) userBtn.setAttribute('aria-expanded', 'false');
  }

  
  function chromeNodes() {
    return {
      topbar: document.querySelector('.topbar'),
      
      side: document.getElementById('sideNavHost'),
      footer: document.querySelector('.site-footer'),
      backTop: document.getElementById('backTop'),
      modal: document.getElementById('modal'),
      notice: document.getElementById('noticeModal'),
      toast: document.getElementById('toast')
    };
  }

  function putBack(hostId, node) {
    const host = document.getElementById(hostId);
    if (host && node) { host.replaceWith(node); return; }
    if (!host && node && !document.contains(node)) document.body.appendChild(node);
  }

  async function softNavigate(url, push) {
    const target = new URL(url, location.href);
    const page = pageOf(target.href);
    if (!page) { location.href = target.href; return; }

    
    const needLogin = page.key === 'my'
      || (API.loginRequired() && (page.key === 'list' || page.key === 'featured' || page.key === 'group'));
    if (needLogin && !API.userToken) {
      location.href = '/login?next=' + encodeURIComponent(target.pathname + target.search);
      return;
    }

    const mySeq = ++seq;
    epoch += 1;                                  
    
    try {
      const prevKey = (document.body && document.body.dataset.page) || '';
      const prev = window.Pages && prevKey ? window.Pages[prevKey] : null;
      if (prev && prev !== window.Pages[page.key] && typeof prev.destroy === 'function') prev.destroy();
    } catch (e) {  }
    if (controller) controller.abort();
    controller = (typeof AbortController !== 'undefined') ? new AbortController() : null;

    try {
      const res = await fetch(target.href, {
        credentials: 'same-origin',
        signal: controller ? controller.signal : undefined,
        headers: { 'X-Soft-Nav': '1' }
      });
      if (!res.ok) throw new Error('HTTP ' + res.status);
      const html = await res.text();
      if (mySeq !== seq) return;

      const doc = new DOMParser().parseFromString(html, 'text/html');
      const newMain = doc.querySelector('main#main');
      if (!newMain) throw new Error('页面结构不完整');

      
      if (page.key === 'my') await loadCss('/css/my.css');
      if (mySeq !== seq) return;

      const chrome = chromeNodes();
      closeOverlays();

      
      doc.body.querySelectorAll('script').forEach(s => s.remove());
      document.body.className = doc.body.className || 'sky-bg';
      document.body.dataset.page = page.key;
      
      
      document.body.dataset.softNav = '1';
      document.body.innerHTML = doc.body.innerHTML;

      putBack('topbarHost', chrome.topbar);
      
      if (chrome.side) {
        const sideHost = document.getElementById('sideNavHost');
        if (sideHost) sideHost.replaceWith(chrome.side);
      }
      putBack('footerHost', chrome.footer);
      putBack('modalHost', chrome.modal);
      putBack('toastHost', chrome.toast);
      if (chrome.backTop) document.body.appendChild(chrome.backTop);
      if (chrome.notice) document.body.appendChild(chrome.notice);

      
      const kw = target.searchParams.get('keyword') || '';
      const searchInput = document.getElementById('searchInput');
      if (searchInput) {
        searchInput.value = kw;
        const clearBtn = document.getElementById('searchClear');
        if (clearBtn) clearBtn.hidden = !kw;
      }

      if (push) {
        history.pushState({ soft: true }, '', target.pathname + target.search + target.hash);
      }

      if (!window.Pages || !window.Pages[page.key]) await loadScript(page.script);
      if (mySeq !== seq) return;

      await window.Pages[page.key].init();
      if (mySeq !== seq) return;
      window.scrollTo(0, 0);
      
      
      requestAnimationFrame(() => {
        requestAnimationFrame(() => { delete document.body.dataset.softNav; });
      });
    } catch (err) {
      if (err && err.name === 'AbortError') return;
      
      location.href = target.href;
    }
  }

  function onClick(e) {
    if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    const a = e.target.closest && e.target.closest('a[href]');
    if (!a || a.hasAttribute('download') || a.hasAttribute('data-no-soft')) return;
    if (a.target && a.target !== '_self') return;
    const href = a.getAttribute('href');
    if (!href || href.charAt(0) === '#') return;
    if (/^(mailto:|tel:|javascript:)/i.test(href)) return;

    const u = new URL(href, location.href);
    if (u.origin !== location.origin || !pageOf(u.href)) return;
    e.preventDefault();

    const menu = document.getElementById('authModal');
    if (menu) menu.classList.remove('open');
    softNavigate(u.href, true);
  }

  
  window.SoftRouter = {
    go(url) { softNavigate(url, true); }
  };

  function boot() {
    document.addEventListener('click', onClick);
    window.addEventListener('popstate', () => {
      if (pageOf(location.href)) softNavigate(location.href, false);
    });
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
