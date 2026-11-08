/* ============================================================
   router.js —— 前台菜单的同文档切换
   目的：点「首页 / 全部资源 / 精选 / 我的中心」时不再整页重载，
        顶栏、页脚、弹窗、浏览器标签页标题和图标都保持同一份 DOM，
        从根源上消除标签页和整页闪烁。
   ============================================================ */

(function () {
  const PAGES = {
    '/': { key: 'home', script: '/js/home.js' },
    '/list': { key: 'list', script: '/js/list.js' },
    '/featured': { key: 'featured', script: '/js/list.js' },   // 精选页与列表页共用同一套逻辑
    '/my': { key: 'my', script: '/js/my.js' }
  };

  let seq = 0;
  let controller = null;
  /**
   * 页面代数：每切一次页 +1。
   * ⚠️ 为什么需要它：`_loadSeq` / `_detailSeq` 只能识别「同一页面里又发了一次请求」，
   *    完全感知不到「页面已经被换掉了」。而 #resourceGrid / #modalPanel 这些 id
   *    在 list / group / my 里是同一个，旧请求回来时会写到新页面的元素上 ——
   *    典型症状：在 /list 点开卡片后立刻切到分组页，弹窗凭空出现在分组页上。
   *    页面在 await 之后用 PageEpoch() 对比一下，就能把过期响应丢掉。
   */
  let epoch = 0;
  window.PageEpoch = () => epoch;

  /**
   * 网址 → 页面定义。
   * 除了 PAGES 表里的固定页面，还支持动态路由：/group/<id>（每个分组一个独立页面）。
   */
  function pageOf(url) {
    try {
      const u = new URL(url, location.href);
      if (u.origin !== location.origin) return null;
      if (PAGES[u.pathname]) return PAGES[u.pathname];
      // 分组独立页：/group/<id>（id 由 group.js 自己从网址里解析）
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
        // ⚠️ 已经加载完成就立刻 resolve：以前这里无条件 addEventListener('load')，
        //    如果脚本加载完成但模块注册失败（Pages[key] 仍缺失），load 事件不会再触发，
        //    await 会永久挂住，整次软导航静默卡死。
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

  /** 保留常驻 DOM：顶栏/侧栏/页脚/弹窗/提示，只换页面主体 */
  function chromeNodes() {
    return {
      topbar: document.querySelector('.topbar'),
      // 侧栏也搬回去：它在每页都存在，让 body.innerHTML 重建一遍纯粹是白闪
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

    // 未登录访问会员页：直接走登录页（整页跳一次是预期行为）
    if ((page.key === 'list' || page.key === 'featured' || page.key === 'group' || page.key === 'my') && !API.userToken) {
      location.href = '/login?next=' + encodeURIComponent(target.pathname + target.search);
      return;
    }

    const mySeq = ++seq;
    epoch += 1;                                  // 立刻作废上一页还在飞的异步回调
    // 让上一页收尾：关弹窗、清定时器、解除它与 DOM 的联系
    try {
      const prevKey = (document.body && document.body.dataset.page) || '';
      const prev = window.Pages && prevKey ? window.Pages[prevKey] : null;
      if (prev && prev !== window.Pages[page.key] && typeof prev.destroy === 'function') prev.destroy();
    } catch (e) { /* 清理失败不该挡住跳转 */ }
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

      // 页面专属样式（我的中心）先加载好，避免切换后裸样式闪一下
      if (page.key === 'my') await loadCss('/css/my.css');
      if (mySeq !== seq) return;

      const chrome = chromeNodes();
      closeOverlays();

      // 目标页里的 <script> 不执行；模块由 router 负责加载/复用
      doc.body.querySelectorAll('script').forEach(s => s.remove());
      document.body.className = doc.body.className || 'sky-bg';
      document.body.dataset.page = page.key;
      // ⚠️ 首屏不播「淡入上浮」：整页重排后 15 张卡片同时 faded in，
      //    视觉上就是"整屏闪一下"。等 init 渲染完再移除这个标记（见文件末尾）。
      document.body.dataset.softNav = '1';
      document.body.innerHTML = doc.body.innerHTML;

      putBack('topbarHost', chrome.topbar);
      // 侧栏：只有目标页也有侧栏时才搬回（首页没有侧栏，旧节点直接丢弃）
      if (chrome.side) {
        const sideHost = document.getElementById('sideNavHost');
        if (sideHost) sideHost.replaceWith(chrome.side);
      }
      putBack('footerHost', chrome.footer);
      putBack('modalHost', chrome.modal);
      putBack('toastHost', chrome.toast);
      if (chrome.backTop) document.body.appendChild(chrome.backTop);
      if (chrome.notice) document.body.appendChild(chrome.notice);

      // 顶栏搜索框是常驻的：把输入值和目标页的 keyword 对齐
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
      // 首屏已经渲染完 → 恢复正常入场动画（之后再翻页/筛选新增的卡片照常淡入）。
      // 用两帧确保这一批卡片已经完成首次绘制，不会被意外地"补播"动画。
      requestAnimationFrame(() => {
        requestAnimationFrame(() => { delete document.body.dataset.softNav; });
      });
    } catch (err) {
      if (err && err.name === 'AbortError') return;
      // 软导航失败就退回普通跳转，保证功能不丢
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

  // 暴露给搜索框等组件，让站内跳转也走软导航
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
