/* AutoCut 通用草稿：所有页面表单自动存 localStorage（按页面路径区分），
   刷新 / 页面间切换 / 关闭软件后重开均自动恢复。
   排除 file/hidden/button 类字段；可用 data-no-draft 属性或容器排除单个字段或区块。
   API：window.AutoCutDraft.save() / restore() / clear() */
(function () {
    'use strict';
    if (window.AutoCutDraft) return;
    var KEY = 'autocut.draft.' + location.pathname;
    var SKIP_TYPE = { file: 1, hidden: 1, submit: 1, button: 1, reset: 1, image: 1 };
    var busy = false, saveTimer = null;

    function skip(el) {
        return SKIP_TYPE[el.type] || el.disabled || (el.closest && el.closest('[data-no-draft]'));
    }

    function path(el) {
        var parts = [];
        for (var n = el; n && n !== document.body; n = n.parentElement) {
            var i = Array.prototype.indexOf.call(n.parentElement.children, n);
            parts.unshift(n.tagName.toLowerCase() + ':' + i);
        }
        return parts.join('>');
    }

    function fkey(el) {
        if (el.type === 'checkbox' || el.type === 'radio')
            return 'name:' + (el.name || path(el)) + ':' + el.type;
        return el.id ? 'id:' + el.id : (el.name ? 'name:' + el.name : 'path:' + path(el));
    }

    function collect() {
        var out = {}, seen = {};
        document.querySelectorAll('input, textarea, select').forEach(function (el) {
            if (skip(el)) return;
            var k = fkey(el);
            if (el.type === 'radio') {
                if (seen[k]) return;
                seen[k] = 1;
                var c = document.querySelector('input[type=radio][name="' + el.name + '"]:checked');
                if (c) out[k] = c.value;
            } else if (el.type === 'checkbox') {
                var group = document.querySelectorAll('input[type=checkbox][name="' + el.name + '"]');
                if (group.length > 1) {
                    var vals = [];
                    group.forEach(function (g) { if (g.checked) vals.push(g.value); });
                    out[k] = vals;
                } else {
                    out[k] = el.checked;
                }
            } else if (el.tagName === 'SELECT' && el.multiple) {
                out[k] = Array.prototype.filter.call(el.options, function (o) { return o.selected; })
                    .map(function (o) { return o.value; });
            } else {
                out[k] = el.value;
            }
        });
        return out;
    }

    function save() {
        if (busy) return;
        try { localStorage.setItem(KEY, JSON.stringify(collect())); } catch (e) { /* 存储满等，静默 */ }
    }

    function saveDebounced() {
        clearTimeout(saveTimer);
        saveTimer = setTimeout(save, 400);
    }

    function restore() {
        var data = null;
        try { data = JSON.parse(localStorage.getItem(KEY) || 'null'); } catch (e) {}
        if (!data) return;
        busy = true;
        var seen = {};
        document.querySelectorAll('input, textarea, select').forEach(function (el) {
            if (skip(el)) return;
            var k = fkey(el);
            if (!(k in data) || data[k] === undefined) return;
            if ((el.type === 'radio' || el.type === 'checkbox') && seen[k]) return;
            seen[k] = 1;
            var v = data[k], changed = false;
            if (el.type === 'radio') {
                if (el.value === v && !el.checked) { el.checked = true; changed = true; }
            } else if (el.type === 'checkbox') {
                var target = Array.isArray(v) ? v.indexOf(el.value) >= 0 : !!v;
                if (el.checked !== target) { el.checked = target; changed = true; }
            } else if (el.tagName === 'SELECT' && el.multiple) {
                var arr = Array.isArray(v) ? v : [];
                el.options.forEach(function (o) {
                    var t = arr.indexOf(o.value) >= 0;
                    if (o.selected !== t) { o.selected = t; changed = true; }
                });
            } else if (el.value !== v) {
                el.value = v;
                changed = true;
            }
            if (changed) {
                el.dispatchEvent(new Event('input', { bubbles: true }));
                el.dispatchEvent(new Event('change', { bubbles: true }));
            }
        });
        busy = false;
        // layui 自定义 select/radio 由 div 渲染，恢复后需重绘
        try { if (window.layui && layui.form) layui.form.render(); } catch (e) {}
    }

    function init() {
        var handler = function (e) {
            if (e.target && e.target.matches && e.target.matches('input, textarea, select')) saveDebounced();
        };
        document.addEventListener('input', handler, true);
        document.addEventListener('change', handler, true);
        restore();
        // 再次恢复：兜底覆盖后端/脚本异步填充的默认值
        window.addEventListener('load', restore);
        setTimeout(restore, 800);
        setTimeout(restore, 2000);
    }

    window.AutoCutDraft = { save: save, restore: restore, key: KEY,
        clear: function () { try { localStorage.removeItem(KEY); } catch (e) {} } };

    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
    else init();
})();
