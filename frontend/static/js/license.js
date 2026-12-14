/*
 * 黑虎AI智剪 - 功能授权前端（license-manager 接入）
 *
 * 策略：入口卡片/导航始终可见，但未授权功能加锁；点击触发激活弹窗。
 * 后端 /api/* 同步返回 403 LICENSE_REQUIRED，这里统一捕获并弹出激活窗。
 * 必须联网：心跳失败即全部功能锁定，因此状态会周期性刷新。
 *
 * 本文件自包含（自带样式与弹窗），base.html / home.html / mode_select.html
 * 只需引入 <script src=".../js/license.js"> 即可生效。
 */
(function () {
    'use strict';

    var STATUS_URL = '/api/license/status';
    var ACTIVATE_URL = '/api/license/activate';
    var REFRESH_MS = 60000;

    var state = null;
    var modalEl = null;
    var pendingFeature = '';
    var refreshing = false;

    // -------------------------------------------------------------- 样式注入
    var CSS = [
        '.hx-lock-badge{position:absolute;top:10px;right:10px;z-index:5;display:inline-flex;align-items:center;gap:5px;',
        'padding:4px 9px;border-radius:999px;font-size:12px;line-height:1.4;pointer-events:none;',
        'background:rgba(251,189,35,.16);color:#FBBD23;border:1px solid rgba(251,189,35,.4);',
        'backdrop-filter:blur(6px);-webkit-backdrop-filter:blur(6px);}',
        '.hx-lock-badge.hx-lock-open{background:rgba(54,211,153,.14);color:#36D399;border-color:rgba(54,211,153,.36);}',
        '.hx-locked{position:relative;}',
        '.hx-locked .hx-lock-veil{position:absolute;inset:0;z-index:4;border-radius:inherit;pointer-events:none;',
        'background:linear-gradient(180deg,rgba(15,23,42,.10) 0%,rgba(15,23,42,.46) 100%);',
        'box-shadow:inset 0 0 0 1px rgba(251,189,35,.24);}',
        '.hx-nav-lock{display:inline-block;margin-left:6px;font-size:11px;color:#FBBD23;}',
        '.hx-mask{position:fixed;inset:0;z-index:99998;background:rgba(3,7,18,.72);',
        'backdrop-filter:blur(6px);-webkit-backdrop-filter:blur(6px);display:flex;align-items:center;',
        'justify-content:center;padding:20px;animation:hxFade .18s ease-out;}',
        '@keyframes hxFade{from{opacity:0}to{opacity:1}}',
        '.hx-dialog{width:min(520px,100%);max-height:88vh;overflow:auto;border-radius:16px;',
        'background:linear-gradient(160deg,#0F172A 0%,#1B2536 100%);border:1px solid rgba(51,65,85,.6);',
        'box-shadow:0 24px 60px rgba(0,0,0,.55);color:#F8FAFC;font-size:14px;',
        'animation:hxPop .2s cubic-bezier(.2,.9,.3,1.2);}',
        '@keyframes hxPop{from{transform:translateY(14px) scale(.97);opacity:0}to{transform:none;opacity:1}}',
        '.hx-dialog header{padding:18px 20px 10px;border-bottom:1px solid rgba(51,65,85,.5);}',
        '.hx-dialog header h3{margin:0;font-size:17px;font-weight:700;}',
        '.hx-dialog header p{margin:6px 0 0;color:#94A3B8;font-size:13px;line-height:1.6;}',
        '.hx-dialog .hx-body{padding:16px 20px;display:flex;flex-direction:column;gap:12px;}',
        '.hx-dialog label{display:block;font-size:12px;color:#94A3B8;margin-bottom:6px;}',
        '.hx-dialog input,.hx-dialog textarea{width:100%;box-sizing:border-box;padding:10px 12px;border-radius:10px;',
        'background:rgba(51,65,85,.35);border:1px solid rgba(51,65,85,.6);color:#F8FAFC;font-size:14px;',
        'font-family:inherit;outline:none;}',
        '.hx-dialog input:focus{border-color:rgba(22,93,255,.6);box-shadow:0 0 0 3px rgba(22,93,255,.14);}',
        '.hx-tip{padding:10px 12px;border-radius:10px;font-size:13px;line-height:1.6;',
        'background:rgba(248,114,114,.10);border:1px solid rgba(248,114,114,.28);color:#FCA5A5;}',
        '.hx-tip.hx-ok{background:rgba(54,211,153,.10);border-color:rgba(54,211,153,.3);color:#6EE7B7;}',
        '.hx-tip.hx-info{background:rgba(22,93,255,.10);border-color:rgba(22,93,255,.28);color:#BFDBFE;}',
        '.hx-grid{display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px;}',
        '.hx-cell{padding:9px 10px;border-radius:10px;border:1px solid rgba(51,65,85,.55);',
        'background:rgba(15,23,42,.5);font-size:12px;line-height:1.5;}',
        '.hx-cell b{display:block;font-size:13px;margin-bottom:3px;color:#F8FAFC;}',
        '.hx-cell.hx-on{border-color:rgba(54,211,153,.45);}',
        '.hx-cell.hx-on b{color:#36D399;}',
        '.hx-cell.hx-off b{color:#FBBD23;}',
        '.hx-dialog footer{padding:12px 20px 18px;display:flex;gap:10px;justify-content:flex-end;',
        'border-top:1px solid rgba(51,65,85,.5);flex-wrap:wrap;}',
        '.hx-btn{padding:9px 16px;border-radius:10px;border:1px solid transparent;font-size:14px;',
        'cursor:pointer;font-family:inherit;transition:filter .15s ease,transform .15s ease;}',
        '.hx-btn:active{transform:translateY(1px);}',
        '.hx-btn-primary{background:linear-gradient(135deg,#165DFF,#0FC6C2);color:#fff;font-weight:600;}',
        '.hx-btn-primary:hover{filter:brightness(1.08);}',
        '.hx-btn-primary:disabled{filter:grayscale(.7) brightness(.7);cursor:not-allowed;}',
        '.hx-btn-ghost{background:transparent;border-color:rgba(51,65,85,.7);color:#CBD5E1;}',
        '.hx-btn-ghost:hover{border-color:rgba(22,93,255,.5);color:#F8FAFC;}',
        '.hx-muted{color:#64748B;font-size:12px;}',
        '.hx-fp{display:flex;gap:8px;align-items:center;}',
        '.hx-fp code{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;',
        'font-size:11px;color:#94A3B8;background:rgba(15,23,42,.6);padding:7px 9px;border-radius:8px;',
        'border:1px solid rgba(51,65,85,.5);}',
        '.hx-more{font-size:12px;color:#64748B;cursor:pointer;user-select:none;}',
        '.hx-more:hover{color:#94A3B8;}',
        '.hx-pill{position:fixed;right:16px;bottom:60px;z-index:9990;display:inline-flex;align-items:center;gap:6px;',
        'padding:6px 12px;border-radius:999px;font-size:12px;cursor:pointer;',
        'background:rgba(15,23,42,.92);border:1px solid rgba(51,65,85,.6);color:#CBD5E1;',
        'backdrop-filter:blur(8px);-webkit-backdrop-filter:blur(8px);box-shadow:0 6px 20px rgba(0,0,0,.35);}',
        '.hx-pill:hover{border-color:rgba(22,93,255,.5);color:#F8FAFC;}',
        '.hx-pill .hx-dot{width:7px;height:7px;border-radius:50%;background:#36D399;}',
        '.hx-pill.hx-warn .hx-dot{background:#FBBD23;}',
        '.hx-pill.hx-bad .hx-dot{background:#F87272;}',
        '@media (max-width:720px){.hx-grid{grid-template-columns:1fr}.hx-pill{bottom:64px;right:10px}}'
    ].join('\n');

    function injectStyle() {
        if (document.getElementById('hx-license-style')) return;
        var el = document.createElement('style');
        el.id = 'hx-license-style';
        el.textContent = CSS;
        (document.head || document.documentElement).appendChild(el);
    }

    // ------------------------------------------------------------------ 工具
    function esc(s) {
        return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
            return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
        });
    }

    function featureLabel(key) {
        if (!key) return '该功能';
        var f = state && state.features && state.features[key];
        return (f && f.label) || key;
    }

    function isEnabled(key) {
        if (!state) return false;
        if (state.enabled === false) return true;
        var f = state.features && state.features[key];
        return !!(f && f.enabled);
    }

    function routeFeature(href) {
        if (!href) return '';
        var path = '';
        try {
            path = new URL(href, window.location.href).pathname;
        } catch (e) {
            path = String(href);
        }
        if (path.charAt(path.length - 1) === '/') path = path.slice(0, -1);
        if (path.indexOf('/api/') === 0) return '';
        var map = (state && state.page_routes) || {};
        var raw = map[path] || map['/' + path.replace(/^\/+/, '')] || '';
        if (Object.prototype.toString.call(raw) === '[object Array]') raw = raw[0] || '';
        return raw;
    }

    // -------------------------------------------------------------- 状态刷新
    function refresh(markLocks) {
        if (refreshing) return Promise.resolve(state);
        refreshing = true;
        return fetch(STATUS_URL, { credentials: 'same-origin', cache: 'no-store' })
            .then(function (r) { return r.json(); })
            .then(function (json) {
                refreshing = false;
                if (json && json.code === 0 && json.data) {
                    state = json.data;
                    if (markLocks !== false) applyLocks();
                    renderPill();
                }
                return state;
            })
            .catch(function () {
                refreshing = false;
                return state;
            });
    }

    function applyLocks() {
        if (!state) return;
        var nodes = document.querySelectorAll('a[href], [data-license-feature], [data-mode]');
        Array.prototype.forEach.call(nodes, function (node) {
            var key = node.getAttribute('data-license-feature') || routeFeature(node.getAttribute('href') || '');
            if (!key) key = modeFeature(node.getAttribute('data-mode'));
            if (!key || !state.features || !state.features[key]) return;
            node.setAttribute('data-license-feature', key);
            var ok = isEnabled(key);
            var badge = node.querySelector(':scope > .hx-lock-badge');
            var veil = node.querySelector(':scope > .hx-lock-veil');
            if (ok) {
                node.classList.remove('hx-locked');
                if (veil) veil.remove();
                if (badge) {
                    badge.className = 'hx-lock-badge hx-lock-open';
                    badge.innerHTML = '<i class="fa fa-check-circle"></i><span>已授权</span>';
                }
                return;
            }
            node.classList.add('hx-locked');
            if (!veil) {
                veil = document.createElement('span');
                veil.className = 'hx-lock-veil';
                node.appendChild(veil);
            }
            if (!badge) {
                badge = document.createElement('span');
                badge.className = 'hx-lock-badge';
                node.appendChild(badge);
            }
            badge.innerHTML = '<i class="fa fa-lock"></i><span>未授权</span>';
        });
    }

    function modeFeature(mode) {
        if (!mode) return '';
        var m = String(mode).toLowerCase();
        if (m.indexOf('commentary') >= 0 || m.indexOf('original') >= 0) return 'original_commentary';
        if (m.indexOf('remix') >= 0 || m.indexOf('mix') >= 0 || m.indexOf('auto') >= 0) return 'remix_mode';
        if (m.indexOf('voice') >= 0 || m.indexOf('dub') >= 0) return 'ai_voiceover';
        return '';
    }

    // ---------------------------------------------------------------- 状态胶囊
    function renderPill() {
        if (!state) return;
        var pill = document.getElementById('hx-license-pill');
        if (!pill) {
            pill = document.createElement('button');
            pill.id = 'hx-license-pill';
            pill.type = 'button';
            pill.className = 'hx-pill';
            pill.addEventListener('click', function () { openModal(''); });
            document.body.appendChild(pill);
        }
        var cls = 'hx-pill';
        var text = '授权状态';
        if (state.enabled === false) {
            text = '授权校验已关闭';
        } else if (!state.activated) {
            cls += ' hx-bad';
            text = '未激活 · 点击输入授权码';
        } else if (!state.online) {
            cls += ' hx-bad';
            text = '授权服务器连接失败 · 功能已锁定';
        } else {
            var unlocked = 0;
            Object.keys(state.features || {}).forEach(function (k) {
                if (state.features[k].enabled) unlocked += 1;
            });
            if (unlocked === 0) {
                cls += ' hx-bad';
                text = '当前授权未包含任何功能';
            } else if (unlocked < Object.keys(state.features || {}).length) {
                cls += ' hx-warn';
                text = '已授权 ' + unlocked + ' / 3 个功能';
            } else {
                text = '全部功能已授权';
            }
        }
        pill.className = cls;
        pill.innerHTML = '<span class="hx-dot"></span><span>' + esc(text) + '</span>';
    }

    // -------------------------------------------------------------------- 弹窗
    function closeModal() {
        if (modalEl) {
            modalEl.remove();
            modalEl = null;
        }
        document.removeEventListener('keydown', onKeydown, true);
    }

    function onKeydown(ev) {
        if (ev.key === 'Escape') closeModal();
    }

    function featureGrid() {
        if (!state) return '';
        var keys = state.feature_keys || [];
        var cells = keys.map(function (k) {
            var f = (state.features || {})[k] || {};
            var on = !!f.enabled;
            var exp = f.expires_at ? String(f.expires_at).slice(0, 10) : (state.license && state.license.is_permanent ? '永久' : '—');
            return '<div class="hx-cell ' + (on ? 'hx-on' : 'hx-off') + '">'
                + '<b>' + (on ? '<i class="fa fa-unlock-alt"></i> ' : '<i class="fa fa-lock"></i> ') + esc(f.label || k) + '</b>'
                + '<span class="hx-muted">' + esc(f.description || '') + '</span>'
                + '<div class="hx-muted" style="margin-top:4px">到期：' + esc(exp) + '</div>'
                + (f.message ? '<div class="hx-muted" style="margin-top:2px">' + esc(f.message) + '</div>' : '')
                + '</div>';
        }).join('');
        return '<div class="hx-grid">' + cells + '</div>';
    }

    function openModal(featureKey) {
        injectStyle();
        closeModal();
        pendingFeature = featureKey || '';
        var wrap = document.createElement('div');
        wrap.className = 'hx-mask';
        var msg = '';
        if (pendingFeature && state && state.features && state.features[pendingFeature]) {
            msg = state.features[pendingFeature].message || '';
        } else if (state) {
            msg = state.message || '';
        }
        if (!msg) msg = '此功能需要授权后才能使用，请输入授权码完成激活。';

        var lic = (state && state.license) || null;
        var fp = (state && state.hardware_fingerprint) || '';
        var server = (state && state.server_url) || '';

        wrap.innerHTML =
            '<div class="hx-dialog" role="dialog" aria-modal="true">'
            + '<header>'
            + '<h3><i class="fa fa-shield" style="color:#165DFF"></i> '
            + (pendingFeature ? esc(featureLabel(pendingFeature)) + ' · 需要授权' : '软件授权') + '</h3>'
            + '<p>' + esc(msg) + '</p>'
            + '</header>'
            + '<div class="hx-body">'
            + featureGrid()
            + '<div id="hx-license-feedback"></div>'
            + '<div>'
            + '<label for="hx-auth-code">授权码</label>'
            + '<input id="hx-auth-code" type="text" autocomplete="off" spellcheck="false" '
            + 'placeholder="请输入 16 位授权码（不区分大小写）">'
            + '</div>'
            + '<div class="hx-more" id="hx-adv-toggle"><i class="fa fa-chevron-right"></i> 高级：授权服务器与设备指纹</div>'
            + '<div id="hx-adv" style="display:none;flex-direction:column;gap:12px">'
            + '<div><label for="hx-server-url">授权服务器地址</label>'
            + '<input id="hx-server-url" type="text" autocomplete="off" spellcheck="false" value="' + esc(server) + '" '
            + 'placeholder="留空使用默认地址"></div>'
            + '<div><label>本机设备指纹（联系客服解绑时提供）</label>'
            + '<div class="hx-fp"><code id="hx-fp-value">' + esc(fp) + '</code>'
            + '<button type="button" class="hx-btn hx-btn-ghost" id="hx-fp-copy">复制</button></div></div>'
            + (lic ? ('<div class="hx-muted">当前许可证：' + esc(lic.license_key || '')
                + (lic.status ? ' · 状态 ' + esc(lic.status) : '')
                + (lic.card_type_name ? ' · ' + esc(lic.card_type_name) : '')
                + (lic.authorization_code ? ' · 授权码 ' + esc(lic.authorization_code) : '') + '</div>') : '')
            + '</div>'
            + '</div>'
            + '<footer>'
            + '<button type="button" class="hx-btn hx-btn-ghost" id="hx-license-close">关闭</button>'
            + '<button type="button" class="hx-btn hx-btn-ghost" id="hx-license-refresh">重新校验</button>'
            + '<button type="button" class="hx-btn hx-btn-primary" id="hx-license-activate">激活解锁</button>'
            + '</footer>'
            + '</div>';

        document.body.appendChild(wrap);
        modalEl = wrap;
        document.addEventListener('keydown', onKeydown, true);

        wrap.addEventListener('click', function (ev) {
            if (ev.target === wrap) closeModal();
        });
        wrap.querySelector('#hx-license-close').addEventListener('click', closeModal);
        wrap.querySelector('#hx-license-refresh').addEventListener('click', function () {
            feedback('正在连接授权服务器校验…', 'hx-info');
            fetch('/api/license/verify', { method: 'POST', credentials: 'same-origin' })
                .then(function (r) { return r.json(); })
                .then(function (json) {
                    return refresh(false).then(function () {
                        applyLocks();
                        renderPill();
                        var d = json && json.data;
                        if (json && json.code === 0) feedback('校验通过，联网状态正常。', 'hx-ok');
                        else feedback((d && d.message) || json.msg || '校验失败', '');
                        setTimeout(function () { closeModal(); refresh(); }, 900);
                    });
                })
                .catch(function () { feedback('无法完成校验，请确认程序仍在运行。', ''); });
        });
        var adv = wrap.querySelector('#hx-adv');
        wrap.querySelector('#hx-adv-toggle').addEventListener('click', function () {
            var open = adv.style.display === 'flex';
            adv.style.display = open ? 'none' : 'flex';
            this.innerHTML = '<i class="fa fa-chevron-' + (open ? 'right' : 'down') + '"></i> 高级：授权服务器与设备指纹';
        });
        wrap.querySelector('#hx-fp-copy').addEventListener('click', function () {
            var v = wrap.querySelector('#hx-fp-value').textContent;
            copyText(v, this);
        });
        wrap.querySelector('#hx-license-activate').addEventListener('click', doActivate);
        var input = wrap.querySelector('#hx-auth-code');
        input.focus();
        input.addEventListener('keydown', function (ev) {
            if (ev.key === 'Enter') { ev.preventDefault(); doActivate(); }
        });
    }

    function copyText(text, btn) {
        var done = function () {
            if (!btn) return;
            var old = btn.textContent;
            btn.textContent = '已复制';
            setTimeout(function () { btn.textContent = old; }, 1200);
        };
        if (navigator.clipboard && navigator.clipboard.writeText) {
            navigator.clipboard.writeText(text).then(done, done);
        } else {
            var ta = document.createElement('textarea');
            ta.value = text;
            document.body.appendChild(ta);
            ta.select();
            try { document.execCommand('copy'); } catch (e) { /* 忽略 */ }
            ta.remove();
            done();
        }
    }

    function feedback(text, cls) {
        var box = modalEl && modalEl.querySelector('#hx-license-feedback');
        if (!box) return;
        if (!text) { box.innerHTML = ''; return; }
        box.innerHTML = '<div class="hx-tip ' + (cls || '') + '">' + esc(text) + '</div>';
    }

    function doActivate() {
        if (!modalEl) return;
        var codeEl = modalEl.querySelector('#hx-auth-code');
        var srvEl = modalEl.querySelector('#hx-server-url');
        var btn = modalEl.querySelector('#hx-license-activate');
        var code = (codeEl.value || '').trim();
        if (!code) { feedback('请先输入授权码。', ''); codeEl.focus(); return; }
        btn.disabled = true;
        btn.textContent = '激活中…';
        feedback('正在向授权服务器提交激活请求…', 'hx-info');
        fetch(ACTIVATE_URL, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            credentials: 'same-origin',
            body: JSON.stringify({ authorization_code: code, server_url: (srvEl.value || '').trim() })
        })
            .then(function (r) { return r.json().then(function (j) { return { status: r.status, json: j }; }); })
            .then(function (res) {
                btn.disabled = false;
                btn.textContent = '激活解锁';
                var j = res.json || {};
                if (res.status === 200 && j.code === 0) {
                    feedback(j.msg || '激活成功。', 'hx-ok');
                    return refresh(false).then(function () {
                        applyLocks();
                        renderPill();
                        setTimeout(closeModal, 700);
                        window.dispatchEvent(new CustomEvent('hxlicense:changed', { detail: state }));
                    });
                }
                feedback(j.msg || '激活失败，请检查授权码后重试。', '');
            })
            .catch(function () {
                btn.disabled = false;
                btn.textContent = '激活解锁';
                feedback('激活请求发送失败，请确认网络与授权服务器可达。', '');
            });
    }

    // ------------------------------------------------------------ 拦截与挂钩
    function onDocumentClick(ev) {
        var node = ev.target;
        if (!node || !node.closest) return;
        var host = node.closest('[data-license-feature]');
        if (!host) {
            var a = node.closest('a[href]');
            if (a) {
                var key = routeFeature(a.getAttribute('href'));
                if (key) { host = a; a.setAttribute('data-license-feature', key); }
            }
        }
        if (!host) {
            var card = node.closest('[data-mode]');
            if (card) {
                var mk = modeFeature(card.getAttribute('data-mode'));
                if (mk) { host = card; card.setAttribute('data-license-feature', mk); }
            }
        }
        if (!host || !state) return;
        var feature = host.getAttribute('data-license-feature');
        if (state.enabled === false) return;
        if (!isEnabled(feature)) {
            ev.preventDefault();
            ev.stopPropagation();
            openModal(feature);
        }
    }

    function licenseBlocked(payload) {
        return payload && (payload.error_code === 'LICENSE_REQUIRED' || payload.code === 403 && payload.feature);
    }

    function hookFetch() {
        if (!window.fetch || window.fetch.__hxLicense) return;
        var native = window.fetch;
        window.fetch = function () {
            return native.apply(this, arguments).then(function (resp) {
                try {
                    if (resp && resp.status === 403) {
                        resp.clone().json().then(function (json) {
                            if (licenseBlocked(json)) {
                                refresh(false).then(function () {
                                    applyLocks();
                                    renderPill();
                                    openModal(json.feature || '');
                                });
                            }
                        }).catch(function () { /* 非 JSON 响应忽略 */ });
                    }
                } catch (e) { /* 钩子本身不得影响业务请求 */ }
                return resp;
            });
        };
        window.fetch.__hxLicense = true;
    }

    function hookXhr() {
        if (!window.XMLHttpRequest || XMLHttpRequest.prototype.__hxLicense) return;
        var origSend = XMLHttpRequest.prototype.send;
        XMLHttpRequest.prototype.send = function () {
            var self = this;
            this.addEventListener('load', function () {
                try {
                    if (self.status === 403) {
                        var json = JSON.parse(self.responseText || '{}');
                        if (licenseBlocked(json)) {
                            refresh(false).then(function () {
                                applyLocks();
                                renderPill();
                                openModal(json.feature || '');
                            });
                        }
                    }
                } catch (e) { /* 忽略 */ }
            });
            return origSend.apply(self, arguments);
        };
        XMLHttpRequest.prototype.__hxLicense = true;
    }

    function start() {
        injectStyle();
        hookFetch();
        hookXhr();
        document.addEventListener('click', onDocumentClick, true);
        refresh();
        setInterval(function () {
            // 必须联网：定期刷新，心跳断开时立即反映到界面
            refresh();
        }, REFRESH_MS);
    }

    window.HxLicense = {
        state: function () { return state; },
        refresh: refresh,
        open: openModal,
        close: closeModal,
        isEnabled: isEnabled
    };

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', start);
    } else {
        start();
    }
})();
