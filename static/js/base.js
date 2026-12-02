(function() {
    const SESSION_TIMEOUT_MS = 60 * 60 * 1000;
    const WARNING_MS = 55 * 60 * 1000;
    let timeoutId;
    let warningShown = false;

    function resetTimer() {
        clearTimeout(timeoutId);
        warningShown = false;
        timeoutId = setTimeout(() => {
            window.location.href = '/logout/';
        }, SESSION_TIMEOUT_MS);

        setTimeout(() => {
            if (!warningShown) {
                warningShown = true;
            }
        }, WARNING_MS);
    }

    ['mousemove', 'keydown', 'click', 'scroll', 'touchstart'].forEach(evt => {
        document.addEventListener(evt, resetTimer, { passive: true });
    });

    resetTimer();
})();

(function() {
    function sanitizeInput(str) {
        return str.replace(/[<>]/g, '').trim();
    }

    document.querySelectorAll('input[type="text"], input[type="password"]').forEach(input => {
        if (input.closest('.hero-card') || input.closest('#loginForm1') || input.closest('#userForm') || input.closest('#passwordForm')) return;
        input.addEventListener('blur', () => {
            input.value = sanitizeInput(input.value);
        });
    });

    document.querySelectorAll('form').forEach(form => {
        form.addEventListener('submit', () => {
            form.querySelectorAll('input[type="text"], input[type="password"]').forEach(input => {
                input.value = sanitizeInput(input.value);
            });
        });
    });
})();

(function() {
    const csrfToken = document.querySelector('meta[name="csrf-token"]')?.content;
    if (!csrfToken) return;
    function isSameOrigin(u) {
        if (u instanceof URL) u = u.href;
        if (typeof u !== 'string') return true;
        try {
            return new URL(u, window.location.href).origin === window.location.origin;
        } catch (e) {
            return false;
        }
    }
    const originalFetch = window.fetch;
    window.fetch = function(url, opts = {}) {
        const method = (opts.method || 'GET').toUpperCase();
        if (method !== 'GET' && method !== 'HEAD' && isSameOrigin(url)) {
            opts.headers = opts.headers || {};
            if (opts.headers instanceof Headers) {
                if (!opts.headers.has('X-CSRFToken')) {
                    opts.headers.set('X-CSRFToken', csrfToken);
                }
            } else if (typeof opts.headers === 'object') {
                if (!opts.headers['X-CSRFToken']) {
                    opts.headers['X-CSRFToken'] = csrfToken;
                }
            }
        }
        return originalFetch.call(this, url, opts);
    };
})();

function handleRefresh() {
    const btn = document.querySelector('.refresh-btn');
    btn.classList.add('spinning');
    if (typeof refreshPageData === 'function') {
        refreshPageData(() => btn.classList.remove('spinning'));
    } else {
        location.reload();
    }
}

(function() {
    const multRaw = document.body.getAttribute('data-pending-boost');
    if (!multRaw) return;
    const mult = multRaw === '3' ? 3 : 2;
    fetch('/api/session/notify-boost', {method: 'POST'}).catch(() => {});

    setTimeout(() => {
        const container = document.getElementById('toastContainer');
        const tpl = document.getElementById('boostToastTpl');
        if (!container || !tpl) return;

        const toast = tpl.content.firstElementChild.cloneNode(true);
        const sub = toast.querySelector('.boost-toast-sub');
        sub.innerHTML = 'Je hebt een <em>x' + mult + '</em> XP-boost voor 3 dagen. Verzamel extra XP met uitlenen en prestaties!';

        const close = () => { if (toast.parentElement) toast.parentElement.removeChild(toast); };
        toast.querySelector('.boost-toast-close').addEventListener('click', close);
        container.appendChild(toast);
        setTimeout(close, 5800);
    }, 400);
})();

(function() {
    const toggle = document.getElementById('sidebarToggle');
    if (!toggle) return;

    const STORAGE_KEY = 'aperioSidebar';
    const collapsedClass = 'sidebar-collapsed';

    function updateTooltips(collapsed) {
        document.querySelectorAll('.nav-btn').forEach(btn => {
            const span = btn.querySelector('span');
            if (collapsed && span) {
                btn.title = span.textContent.trim();
            } else {
                btn.removeAttribute('title');
            }
        });
    }

    function setCollapsed(collapsed) {
        document.body.classList.toggle(collapsedClass, collapsed);
        toggle.title = collapsed ? 'Zijbalk uitklappen' : 'Zijbalk inklappen';
        toggle.setAttribute('aria-expanded', collapsed ? 'false' : 'true');
        toggle.setAttribute('aria-label', collapsed ? 'Zijbalk uitklappen' : 'Zijbalk inklappen');
        updateTooltips(collapsed);
    }

    let collapsed = localStorage.getItem(STORAGE_KEY) === 'collapsed';
    setCollapsed(collapsed);

    toggle.addEventListener('click', () => {
        collapsed = !collapsed;
        localStorage.setItem(STORAGE_KEY, collapsed ? 'collapsed' : 'expanded');
        setCollapsed(collapsed);
    });
})();

(function() {
    // Mobiele off-canvas sidebarger: hamburger-knop + backdrop.
    const btn = document.getElementById('mobileMenuBtn');
    if (!btn) return;

    const backdrop = document.getElementById('sidebarBackdrop');
    const openClass = 'sidebar-open';

    function setOpen(open) {
        document.body.classList.toggle(openClass, open);
        btn.setAttribute('aria-expanded', open ? 'true' : 'false');
        btn.setAttribute('aria-label', open ? 'Menu sluiten' : 'Menu openen');
        // Voorkom scrollen van de hoofdpagina achter de drawer.
        document.body.style.overflow = open ? 'hidden' : '';
    }

    btn.addEventListener('click', () => {
        setOpen(!document.body.classList.contains(openClass));
    });

    if (backdrop) {
        backdrop.addEventListener('click', () => setOpen(false));
    }

    // Sluit bij navigatie binnen de drawer.
    document.querySelectorAll('.sidebar .nav-btn').forEach(link => {
        link.addEventListener('click', () => setOpen(false));
    });

    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') setOpen(false);
    });

    // Terug naar desktop: drawer-forceer altijd dicht.
    window.addEventListener('resize', () => {
        if (window.innerWidth > 768) setOpen(false);
    });
})();

(function() {
    // Globale toetsenbordsnelwerken: "/" focust het zoekveld, Escape ruimt
    // een gefocuste zoekinput op (sidebar.js behandelt eigen Escape voor
    // de navigatiezoeker; hier dus alleen de hoofdzoekinput).
    function isTypingTarget(el) {
        if (!el) return false;
        var tag = (el.tagName || '').toLowerCase();
        return tag === 'input' || tag === 'textarea' || tag === 'select' || !!el.isContentEditable;
    }

    function focusGlobalSearch() {
        var el = document.getElementById('searchInput') || document.getElementById('sidebarSearch');
        if (!el) return;
        el.focus();
        if (typeof el.select === 'function') el.select();
    }

    document.addEventListener('keydown', function(e) {
        if (isTypingTarget(e.target)) return;
        if (e.key === '/') {
            e.preventDefault();
            focusGlobalSearch();
        } else if (e.key === 'Escape') {
            var t = e.target;
            if (t && (t.id === 'searchInput')) {
                t.value = '';
                t.blur();
            }
        }
    });
})();
