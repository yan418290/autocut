/* ============================================================
   三种模式页面工作台化
   - 左侧流程导航（编号取自原页面步骤编号）
   - 默认分步展示：一次只展示一个步骤，避免超长页面
   - 可切换「全览」查看整页；步骤仍可单独折叠
   - 仅增强展示与导航，不修改任何表单、ID、事件或业务逻辑
   ============================================================ */
(function () {
    'use strict';

    var content = document.querySelector('.layout-two-cols');
    if (!content) return;

    var body = document.body;
    body.classList.add('mode-workbench', 'mw-wizard');

    var reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    /* ---------- 工具 ---------- */
    function pad(n) {
        return (n < 10 ? '0' : '') + n;
    }

    /* 业务侧隐藏（内联 display:none / hidden 属性 / hidden 类），
       忽略本脚本添加的状态类，避免分步切换被误判为“步骤消失”。 */
    function isBizHidden(el) {
        var node = el;
        while (node && node !== document.body) {
            if (node.hasAttribute && node.hasAttribute('hidden')) return true;
            if (node.style && node.style.display === 'none') return true;
            if (node.classList && (node.classList.contains('is-hidden') || node.classList.contains('hidden'))) return true;
            node = node.parentElement;
        }
        return false;
    }

    function scrollToContent() {
        var top = content.getBoundingClientRect().top + window.pageYOffset - 76;
        window.scrollTo({ top: top > 0 ? top : 0, behavior: reduceMotion ? 'auto' : 'smooth' });
    }

    /* ---------- 收集顶层步骤 ---------- */
    var all = Array.prototype.slice.call(content.querySelectorAll('.step, .section'));
    var items = all.filter(function (el) {
        var parent = el.parentElement;
        while (parent && parent !== content) {
            if (parent.classList && (parent.classList.contains('step') || parent.classList.contains('section'))) {
                return false;
            }
            parent = parent.parentElement;
        }
        return true;
    });
    if (items.length < 2) return;

    items.forEach(function (el, index) {
        el.classList.add('mw-page');
        if (!el.id) el.id = 'mw-step-' + index;
    });

    /* ---------- 编号与标签 ---------- */
    var keycapMap = { '0': '0', '1': '1', '2': '2', '3': '3', '4': '4', '5': '5', '6': '6', '7': '7', '8': '8', '9': '9', '#': '#', '*': '*' };

    function getNumber(el) {
        var badge = el.querySelector(':scope > .step-title > .step-number, :scope > .section-title > .step-number');
        if (badge) {
            var badgeText = (badge.textContent || '').trim();
            if (badgeText) return badgeText;
        }
        var title = el.querySelector(':scope > .step-title, :scope > .section-title');
        if (!title) return '';
        var text = (title.textContent || '').trim();
        var keycap = text.match(/^([0-9#*])\uFE0F?\u20E3/);
        if (keycap) return keycapMap[keycap[1]] || '';
        var lead = text.match(/^(\d+(?:\.\d+)*)\s*[、.:：)）]?\s*/);
        if (lead) return lead[1];
        return '';
    }

    function cleanLabel(el) {
        var title = el.querySelector(':scope > .step-title, :scope > .section-title');
        var text = '';
        if (title) {
            var clone = title.cloneNode(true);
            var junk = clone.querySelectorAll('.step-number, .mode-collapse-btn, .step-badge, .step-tag, .mw-modal-open, .mw-modal-close');
            Array.prototype.forEach.call(junk, function (node) {
                node.parentNode.removeChild(node);
            });
            text = clone.textContent;
        }
        text = text
            .replace(/[\u2460-\u2473\u24EA\u2776-\u277f]/g, '')
            .replace(/[\u{1F000}-\u{1FAFF}\u{2600}-\u{27BF}\u{2B00}-\u{2BFF}\u{FE0F}\u{20E3}]/gu, '')
            .replace(/^\s*第\s*[一二三四五六七八九十百\d]+\s*步\s*[：:·]?\s*/, '')
            .replace(/^\s*\d+(?:\.\d+)*\s*[、.:：)）]?\s*/, '')
            .replace(/\s+/g, ' ')
            .trim();
        return text || '未命名步骤';
    }

    /* ---------- 高级配置区块：改为弹窗承载 ---------- */
    var modalized = items.filter(function (el) {
        return /高级配置|高级设置|进阶配置/i.test(cleanLabel(el));
    });
    modalized.forEach(function (el) {
        el.classList.add('mw-modalized');
    });

    /* ---------- 折叠 ---------- */
    var chevron = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4 6l4 4 4-4" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>';

    function collapseBtnOf(el) {
        return el.querySelector(':scope > .step-title > .mode-collapse-btn, :scope > .section-title > .mode-collapse-btn');
    }

    function setCollapsed(el, collapsed) {
        el.classList.toggle('is-collapsed', collapsed);
        var btn = collapseBtnOf(el);
        if (btn) btn.setAttribute('aria-expanded', String(!collapsed));
    }

    items.forEach(function (el) {
        if (el.classList.contains('mw-modalized')) return;
        var title = el.querySelector(':scope > .step-title, :scope > .section-title');
        if (!title) return;

        var btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'mode-collapse-btn';
        btn.title = '收起 / 展开';
        btn.setAttribute('aria-label', '收起或展开该部分');
        btn.setAttribute('aria-expanded', 'true');
        btn.innerHTML = chevron;
        btn.addEventListener('click', function (event) {
            event.preventDefault();
            event.stopPropagation();
            setCollapsed(el, !el.classList.contains('is-collapsed'));
        });
        title.appendChild(btn);
    });

    /* ---------- 高级配置弹窗 ---------- */
    var modalLayer = document.createElement('div');
    modalLayer.className = 'mw-modal-layer';
    modalLayer.hidden = true;

    var modalBackdrop = document.createElement('div');
    modalBackdrop.className = 'mw-modal-backdrop';

    var modalShell = document.createElement('div');
    modalShell.className = 'mw-modal-shell';
    modalShell.setAttribute('role', 'dialog');
    modalShell.setAttribute('aria-modal', 'true');
    modalShell.setAttribute('tabindex', '-1');

    modalLayer.appendChild(modalBackdrop);
    modalLayer.appendChild(modalShell);
    document.body.appendChild(modalLayer);

    var activeModal = null;
    var modalAnchor = null;
    var modalReturnFocus = null;

    function openModal(el) {
        if (activeModal === el) return;
        if (activeModal) closeModal();

        modalReturnFocus = document.activeElement;
        modalAnchor = document.createComment('mw-modal-anchor');
        el.parentNode.insertBefore(modalAnchor, el);
        modalShell.appendChild(el);
        el.classList.add('is-modal-open');

        modalLayer.hidden = false;
        body.classList.add('mw-modal-on');
        void modalLayer.offsetWidth;
        modalLayer.classList.add('is-open');

        var closeBtn = el.querySelector('.mw-modal-close');
        (closeBtn || modalShell).focus();
        activeModal = el;
    }

    function closeModal() {
        if (!activeModal) return;
        var el = activeModal;
        activeModal = null;

        el.classList.remove('is-modal-open');
        modalLayer.classList.remove('is-open');
        modalLayer.hidden = true;
        body.classList.remove('mw-modal-on');

        if (modalAnchor && modalAnchor.parentNode) {
            modalAnchor.parentNode.insertBefore(el, modalAnchor);
            modalAnchor.parentNode.removeChild(modalAnchor);
        }
        modalAnchor = null;

        if (modalReturnFocus && modalReturnFocus.focus) {
            try { modalReturnFocus.focus(); } catch (err) { /* noop */ }
        }
        modalReturnFocus = null;
    }

    modalBackdrop.addEventListener('click', closeModal);
    document.addEventListener('keydown', function (event) {
        if (event.key === 'Escape' && activeModal) {
            event.preventDefault();
            closeModal();
        }
    });

    modalized.forEach(function (el) {
        var title = el.querySelector(':scope > .step-title, :scope > .section-title');
        if (!title) return;

        var openBtn = document.createElement('button');
        openBtn.type = 'button';
        openBtn.className = 'mw-modal-open';
        openBtn.textContent = '打开配置';
        openBtn.addEventListener('click', function (event) {
            event.preventDefault();
            event.stopPropagation();
            openModal(el);
        });

        var closeBtn = document.createElement('button');
        closeBtn.type = 'button';
        closeBtn.className = 'mw-modal-close';
        closeBtn.textContent = '×';
        closeBtn.title = '关闭弹窗';
        closeBtn.setAttribute('aria-label', '关闭弹窗');
        closeBtn.addEventListener('click', function (event) {
            event.preventDefault();
            event.stopPropagation();
            closeModal();
        });

        title.appendChild(openBtn);
        title.appendChild(closeBtn);

        title.addEventListener('click', function (event) {
            if (event.target.closest('.mw-modal-open, .mw-modal-close')) return;
            if (el.classList.contains('is-modal-open')) return;
            openModal(el);
        });
    });

    /* ---------- 左侧导航 ---------- */
    var rail = document.createElement('aside');
    rail.className = 'mode-rail';
    rail.setAttribute('aria-label', '流程导航');

    var head = document.createElement('div');
    head.className = 'mode-rail-head';

    var titleEl = document.createElement('span');
    titleEl.className = 'mode-rail-title';
    titleEl.textContent = '流程导航';

    var progress = document.createElement('span');
    progress.className = 'mode-rail-progress';
    progress.textContent = '01 / ' + pad(items.length);

    var overviewToggle = document.createElement('button');
    overviewToggle.type = 'button';
    overviewToggle.className = 'mode-rail-toggle';
    overviewToggle.textContent = '全览';
    overviewToggle.title = '切换到整页全览';

    head.appendChild(titleEl);
    head.appendChild(progress);
    head.appendChild(overviewToggle);

    var list = document.createElement('nav');
    list.className = 'mode-rail-list';
    list.setAttribute('aria-label', '页面步骤');

    var railButtons = [];

    items.forEach(function (el, index) {
        var btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'mode-rail-item';

        var num = document.createElement('span');
        num.className = 'mode-rail-num';
        num.textContent = getNumber(el) || '·';

        var label = document.createElement('span');
        label.className = 'mode-rail-label';
        label.textContent = cleanLabel(el);

        btn.appendChild(num);
        btn.appendChild(label);
        btn.title = cleanLabel(el);
        if (el.classList.contains('mw-modalized')) {
            btn.classList.add('is-modal-entry');
            btn.title = cleanLabel(el) + '（弹窗打开）';
            btn.addEventListener('click', function () {
                openModal(el);
            });
        } else {
            btn.addEventListener('click', function () {
                setCurrent(index, { scroll: true, expand: true });
            });
        }

        list.appendChild(btn);
        railButtons.push(btn);
    });

    var foot = document.createElement('div');
    foot.className = 'mode-rail-foot';

    var prevBtn = document.createElement('button');
    prevBtn.type = 'button';
    prevBtn.className = 'mode-rail-nav';
    prevBtn.textContent = '上一步';

    var nextBtn = document.createElement('button');
    nextBtn.type = 'button';
    nextBtn.className = 'mode-rail-nav';
    nextBtn.textContent = '下一步';

    foot.appendChild(prevBtn);
    foot.appendChild(nextBtn);

    rail.appendChild(head);
    rail.appendChild(list);
    rail.appendChild(foot);
    content.insertBefore(rail, content.firstChild);

    /* ---------- 状态与切换 ---------- */
    var current = -1;

    function visibleItems() {
        return items.filter(function (el) {
            return !isBizHidden(el);
        });
    }

    function visibleIndex(target) {
        return visibleItems().indexOf(target);
    }

    /* 上一步 / 下一步与进度只统计非弹窗区块 */
    function navItems() {
        return visibleItems().filter(function (el) {
            return !el.classList.contains('mw-modalized');
        });
    }

    function syncNavState() {
        var vis = navItems();
        var pos = current >= 0 ? vis.indexOf(items[current]) : -1;
        progress.textContent = pad(pos >= 0 ? pos + 1 : 1) + ' / ' + pad(vis.length);
        prevBtn.disabled = pos <= 0;
        nextBtn.disabled = pos < 0 || pos >= vis.length - 1;
    }

    function setCurrent(index, options) {
        var el = items[index];
        if (!el || isBizHidden(el)) return;
        options = options || {};

        items.forEach(function (item) {
            item.classList.remove('mw-current');
        });
        el.classList.add('mw-current');

        railButtons.forEach(function (btn, i) {
            btn.classList.toggle('is-active', i === index);
            if (i === index) btn.setAttribute('aria-current', 'step');
            else btn.removeAttribute('aria-current');
        });

        current = index;

        if (options.expand) setCollapsed(el, false);
        syncNavState();
        if (options.scroll) {
            if (body.classList.contains('mw-wizard')) {
                scrollToContent();
            } else {
                el.scrollIntoView({ behavior: reduceMotion ? 'auto' : 'smooth', block: 'start' });
            }
        }
    }

    function move(step) {
        var vis = navItems();
        var pos = current >= 0 ? vis.indexOf(items[current]) : -1;
        var next = pos + step;
        if (next < 0 || next >= vis.length) return;
        setCurrent(items.indexOf(vis[next]), { scroll: true, expand: true });
    }

    prevBtn.addEventListener('click', function () {
        move(-1);
    });
    nextBtn.addEventListener('click', function () {
        move(1);
    });

    /* 全览 / 分步 */
    var overview = false;
    function setOverview(on) {
        overview = on;
        body.classList.toggle('mw-wizard', !on);
        overviewToggle.textContent = on ? '分步' : '全览';
        overviewToggle.title = on ? '切换为一次只看一步' : '切换到整页全览';
        if (on) {
            items.forEach(function (el) {
                el.classList.remove('mw-current');
            });
            syncNavState();
        } else {
            var nav = navItems();
            setCurrent(current >= 0 ? current : items.indexOf(nav[0]), { scroll: false, expand: false });
        }
    }
    overviewToggle.addEventListener('click', function () {
        setOverview(!overview);
    });

    /* ---------- 业务动态显隐同步 ---------- */
    var pending = false;
    function syncVisibility() {
        var vis = visibleItems();
        items.forEach(function (el, i) {
            railButtons[i].hidden = vis.indexOf(el) === -1;
        });
        if (current < 0 || vis.indexOf(items[current]) === -1) {
            var nav = navItems();
            if (nav.length) setCurrent(items.indexOf(nav[0]), { scroll: false, expand: false });
        } else {
            syncNavState();
        }
    }

    function requestSync() {
        if (pending) return;
        pending = true;
        window.requestAnimationFrame(function () {
            pending = false;
            syncVisibility();
        });
    }

    if (window.MutationObserver) {
        var observer = new MutationObserver(function (mutations) {
            for (var i = 0; i < mutations.length; i += 1) {
                var target = mutations[i].target;
                if (target && (target.classList && (target.classList.contains('step') || target.classList.contains('section')) ||
                    (target.closest && target.closest('.step, .section')))) {
                    requestSync();
                    return;
                }
            }
        });
        observer.observe(content, { attributes: true, subtree: true, attributeFilter: ['style', 'class', 'hidden'] });
    }

    /* ---------- 初始化 ---------- */
    items.forEach(function (el) {
        if (el.classList.contains('mw-modalized')) return;
        var label = cleanLabel(el);
        if (/高级|进阶|可选|更多设置|advanced/i.test(label)) {
            setCollapsed(el, true);
        }
    });

    var firstVisible = navItems()[0];
    if (firstVisible) {
        setCurrent(items.indexOf(firstVisible), { scroll: false, expand: true });
    }
    syncVisibility();
})();
