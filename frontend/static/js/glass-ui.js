/* =========================================================================
   黑虎AI智剪 · 全局交互增强（Glass UI Runtime）
   纯增量：主题切换、极光光标、3D 倾斜、涟漪、滚动显现、浮动控件
   不依赖任何业务函数，不修改既有逻辑。
   ========================================================================= */
(function () {
  'use strict';

  var STORE_KEY = 'jjybAppearance';
  var reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var isTouch = window.matchMedia && window.matchMedia('(hover: none)').matches;

  /* ---------------- 主题 ---------------- */
  function readAppearance() {
    try {
      return JSON.parse(localStorage.getItem(STORE_KEY) || '{}') || {};
    } catch (e) {
      return {};
    }
  }

  function isLightNow() {
    var theme = readAppearance().theme;
    if (theme === 'light') return true;
    if (theme === 'dark') return false;
    return !!(window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches);
  }

  function syncBodyClasses() {
    if (!document.body) return;
    var light = document.documentElement.getAttribute('data-theme') === 'light';
    document.body.classList.toggle('light-theme', light);
    document.body.classList.toggle('dark-theme', !light);
  }

  function paintTheme(light) {
    var root = document.documentElement;
    root.setAttribute('data-theme', light ? 'light' : 'dark');
    root.style.colorScheme = light ? 'light' : 'dark';
    syncBodyClasses();
    syncThemeUI();
  }

  // 其他脚本（theme-sync）可能只改 data-theme，这里保持 body 主题类一致
  function watchThemeAttribute() {
    if (!('MutationObserver' in window)) return;
    new MutationObserver(syncBodyClasses).observe(document.documentElement, {
      attributes: true,
      attributeFilter: ['data-theme']
    });
  }

  function applyTheme(light, persist) {
    var appearance = readAppearance();
    appearance.theme = light ? 'light' : 'dark';
    if (persist) {
      try { localStorage.setItem(STORE_KEY, JSON.stringify(appearance)); } catch (e) { /* ignore */ }
    }

    var run = function () {
      if (typeof window.applyJJYBAppearance === 'function') {
        try { window.applyJJYBAppearance(appearance); } catch (e) { paintTheme(light); }
      } else {
        paintTheme(light);
      }
      syncThemeUI();
    };

    // 支持 View Transitions 的浏览器使用柔和过渡
    if (!reduceMotion && document.startViewTransition) {
      try { document.startViewTransition(run); return; } catch (e) { /* fallback */ }
    }
    run();
  }

  function syncThemeUI() {
    var light = document.documentElement.getAttribute('data-theme') === 'light';
    document.querySelectorAll('.gx-theme-toggle .gx-knob i').forEach(function (icon) {
      icon.className = 'fa ' + (light ? 'fa-sun-o' : 'fa-moon-o');
    });
    document.querySelectorAll('[data-gx-theme] i').forEach(function (icon) {
      icon.className = 'fa ' + (light ? 'fa-sun-o' : 'fa-moon-o');
    });
    var navBtn = document.getElementById('gx-theme-toggle');
    if (navBtn) navBtn.setAttribute('aria-label', light ? '切换到深色' : '切换到浅色');
  }

  window.GXTheme = {
    toggle: function () { applyTheme(!isLightNow(), true); },
    set: function (mode) { applyTheme(mode === 'light', true); },
    isLight: isLightNow,
    refresh: syncThemeUI
  };

  /* ---------------- 极光光标 ---------------- */
  function initSpotlight() {
    if (reduceMotion || isTouch) return;
    if (document.querySelector('.gx-spotlight')) return;
    var layer = document.createElement('div');
    layer.className = 'gx-spotlight';
    document.body.appendChild(layer);

    var x = 50, y = 18, tx = x, ty = y, raf = 0;
    function loop() {
      x += (tx - x) * 0.12;
      y += (ty - y) * 0.12;
      document.documentElement.style.setProperty('--gx-pointer-x', x + '%');
      document.documentElement.style.setProperty('--gx-pointer-y', y + '%');
      if (Math.abs(tx - x) > 0.05 || Math.abs(ty - y) > 0.05) {
        raf = requestAnimationFrame(loop);
      } else {
        raf = 0;
      }
    }
    document.addEventListener('pointermove', function (event) {
      tx = (event.clientX / window.innerWidth) * 100;
      ty = (event.clientY / window.innerHeight) * 100;
      if (!raf) raf = requestAnimationFrame(loop);
    }, { passive: true });
  }

  /* ---------------- 光标跟随高光 + 3D 倾斜 ---------------- */
  var tiltSelector = '.glass-card, .mode-card, .feature-card, .tool-card, .stat-card, .project-card';

  function bindTilt(el) {
    if (el.dataset.gxTiltBound === '1') return;
    el.dataset.gxTiltBound = '1';

    el.addEventListener('pointermove', function (event) {
      var rect = el.getBoundingClientRect();
      if (rect.height > 520 || rect.width < 180) return;
      var px = (event.clientX - rect.left) / rect.width;
      var py = (event.clientY - rect.top) / rect.height;
      el.style.setProperty('--gx-mx', (px * 100) + '%');
      el.style.setProperty('--gx-my', (py * 100) + '%');
      if (!reduceMotion && !isTouch) {
        el.style.setProperty('--ry', ((px - 0.5) * 3.6).toFixed(2) + 'deg');
        el.style.setProperty('--rx', ((0.5 - py) * 3.6).toFixed(2) + 'deg');
        el.style.setProperty('--ty', '-3px');
      }
    }, { passive: true });

    el.addEventListener('pointerleave', function () {
      el.style.setProperty('--rx', '0deg');
      el.style.setProperty('--ry', '0deg');
      el.style.setProperty('--ty', '0px');
    });
  }

  function bindTilts(root) {
    (root || document).querySelectorAll(tiltSelector).forEach(bindTilt);
  }

  /* ---------------- 按钮涟漪 ---------------- */
  function initRipple() {
    document.addEventListener('click', function (event) {
      var target = event.target.closest('button, .btn-gradient, .operation-btn, .gx-link, .gx-quick');
      if (!target || target.disabled) return;
      var style = window.getComputedStyle(target);
      if (style.position === 'static') target.style.position = 'relative';
      var rect = target.getBoundingClientRect();
      var size = Math.max(rect.width, rect.height) * 0.9;
      var ripple = document.createElement('span');
      ripple.className = 'gx-ripple';
      ripple.style.width = ripple.style.height = size + 'px';
      ripple.style.left = (event.clientX - rect.left - size / 2) + 'px';
      ripple.style.top = (event.clientY - rect.top - size / 2) + 'px';
      target.appendChild(ripple);
      ripple.addEventListener('animationend', function () { ripple.remove(); });
    }, true);
  }

  /* ---------------- 滚动显现 ---------------- */
  function initReveal() {
    var items = document.querySelectorAll('.gx-reveal:not(.gx-in)');
    if (!items.length) return;
    if (!('IntersectionObserver' in window) || reduceMotion) {
      items.forEach(function (el) { el.classList.add('gx-in'); });
      return;
    }
    var observer = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) {
          entry.target.classList.add('gx-in');
          observer.unobserve(entry.target);
        }
      });
    }, { rootMargin: '0px 0px -8% 0px', threshold: 0.08 });
    items.forEach(function (el, index) {
      el.style.transitionDelay = Math.min(index * 45, 320) + 'ms';
      observer.observe(el);
    });
  }

  /* ---------------- 独立页面浮动控件 ---------------- */
  function initStandaloneControls() {
    if (document.getElementById('gx-nav') || document.querySelector('.gx-fab-stack')) return;
    var stack = document.createElement('div');
    stack.className = 'gx-fab-stack';
    // 页面已有返回入口时不再重复注入返回按钮
    var hasBack = !!document.querySelector('.back-btn, .back-button');
    var svgHome = '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="7" height="7" rx="1.6"/><rect x="14" y="3" width="7" height="7" rx="1.6"/><rect x="3" y="14" width="7" height="7" rx="1.6"/><rect x="14" y="14" width="7" height="7" rx="1.6"/></svg>';
    var svgMoon = '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.8A8.5 8.5 0 1 1 11.2 3a6.6 6.6 0 0 0 9.8 9.8z"/></svg>';
    var svgUp = '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 19V5M5 12l7-7 7 7"/></svg>';
    stack.innerHTML =
      (hasBack ? '' : '<a class="gx-fab" href="/" title="返回工作台" aria-label="返回工作台">' + svgHome + '</a>') +
      '<button class="gx-fab" data-gx-theme type="button" title="切换主题" aria-label="切换主题">' + svgMoon + '</button>' +
      '<button class="gx-fab" data-gx-top type="button" title="回到顶部" aria-label="回到顶部">' + svgUp + '</button>';
    document.body.appendChild(stack);

    stack.querySelector('[data-gx-theme]').addEventListener('click', function () {
      applyTheme(!isLightNow(), true);
    });
    stack.querySelector('[data-gx-top]').addEventListener('click', function () {
      window.scrollTo({ top: 0, behavior: reduceMotion ? 'auto' : 'smooth' });
      var main = document.getElementById('app-main');
      if (main) main.scrollTo({ top: 0, behavior: reduceMotion ? 'auto' : 'smooth' });
    });
  }

  /* ---------------- 导航高亮与细节 ---------------- */
  function initNav() {
    var nav = document.getElementById('gx-nav');
    if (!nav) return;
    var toggle = document.getElementById('gx-theme-toggle');
    if (toggle) {
      toggle.addEventListener('click', function (event) {
        event.preventDefault();
        applyTheme(!isLightNow(), true);
      });
    }
    // 轻微滚动阴影增强
    window.addEventListener('scroll', function () {
      nav.classList.toggle('is-scrolled', window.scrollY > 8);
    }, { passive: true });
  }

  /* ---------------- 动态内容监听（loadPage 注入） ---------------- */
  function observeDynamic() {
    var main = document.getElementById('app-main');
    if (!main || !('MutationObserver' in window)) return;
    var timer = 0;
    var observer = new MutationObserver(function () {
      clearTimeout(timer);
      timer = setTimeout(function () {
        bindTilts(main);
        initReveal();
        syncThemeUI();
      }, 120);
    });
    observer.observe(main, { childList: true, subtree: true });
  }

  /* ---------------- 启动 ---------------- */
  function boot() {
    paintTheme(isLightNow());
    syncBodyClasses();
    watchThemeAttribute();
    initSpotlight();
    initRipple();
    initNav();
    initStandaloneControls();
    bindTilts(document);
    initReveal();
    observeDynamic();

    // Alt + T 快速切换主题
    document.addEventListener('keydown', function (event) {
      if (event.altKey && (event.key === 't' || event.key === 'T')) {
        event.preventDefault();
        applyTheme(!isLightNow(), true);
      }
    });

    // 跨标签页同步
    window.addEventListener('storage', function (event) {
      if (event.key === STORE_KEY) paintTheme(isLightNow());
    });

    // 其他脚本可能在初始化阶段覆盖主题，加载完成后再校正一次
    function enforceStoredTheme() {
      var light = isLightNow();
      var current = document.documentElement.getAttribute('data-theme') === 'light';
      if (light !== current) paintTheme(light);
    }
    window.addEventListener('load', function () {
      enforceStoredTheme();
      setTimeout(enforceStoredTheme, 400);
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})();
