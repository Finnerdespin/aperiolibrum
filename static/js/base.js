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
    const originalFetch = window.fetch;
    window.fetch = function(url, opts = {}) {
        const method = (opts.method || 'GET').toUpperCase();
        if (method !== 'GET' && method !== 'HEAD') {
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
