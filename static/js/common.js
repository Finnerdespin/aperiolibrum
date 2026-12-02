/* ── Leeslijst (offline / PWA) ─────────────────────────────────────────
   Boeken die de gebruiker "leest" (of wil lezen) worden lokaal bewaard
   in localStorage — beschikbaar offline in de PWA. Geen server-state:
   puur client-side, per browser. */
(function () {
    var KEY = 'aperioReadingList';
    var listeners = [];

    function read() {
        try {
            var raw = localStorage.getItem(KEY);
            var arr = raw ? JSON.parse(raw) : [];
            return Array.isArray(arr) ? arr.filter(function (x) { return typeof x === 'string'; }) : [];
        } catch (e) { return []; }
    }

    function write(list) {
        try { localStorage.setItem(KEY, JSON.stringify(list)); } catch (e) {}
        listeners.forEach(function (fn) { fn(list); });
    }

    function notify() { listeners.forEach(function (fn) { fn(read()); }); }

    function all() { return read(); }
    function has(uuid) { return read().indexOf(uuid) !== -1; }
    function add(uuid) {
        var list = read();
        if (list.indexOf(uuid) !== -1) return false;
        list.push(uuid);
        write(list);
        return true;
    }
    function remove(uuid) {
        var list = read();
        var i = list.indexOf(uuid);
        if (i === -1) return false;
        list.splice(i, 1);
        write(list);
        return true;
    }
    function toggle(uuid) { return has(uuid) ? remove(uuid) : add(uuid); }
    function clear() { write([]); }

    window.AperioReadingList = { all: all, has: has, add: add, remove: remove, toggle: toggle, clear: clear };

    window.addEventListener('aperioReadingListChange', function (e) { listeners.forEach(function (fn) { fn(e.detail ? e.detail.list : read()); }); });
})();

function showToast(message, type) {
    type = type || 'info';
    const container = document.getElementById('toastContainer');
    const toast = document.createElement('div');
    toast.className = 'toast ' + type;
    const text = document.createElement('span');
    text.textContent = message;
    const close = document.createElement('button');
    close.className = 'toast-close';
    close.textContent = '×';
    close.addEventListener('click', function() {
        toast.remove();
    });
    toast.appendChild(text);
    toast.appendChild(close);
    container.appendChild(toast);
    setTimeout(function() {
        if (toast.parentElement) toast.remove();
    }, 4000);
}

/* ── Laad-iconen op formulieren ───────────────────────────────────────
   Elke form-submit krijgt automatisch een spinner op de knop.
   Bij JS-afgehandelde submits (preventDefault) blijft de spinner staan
   tot alle lopende fetch()-verzoeken klaar zijn; bij een echte POST
   volgt gewoon de paginanavigatie. */
(function () {
    let __inflight = 0;
    const __origFetch = window.fetch ? window.fetch.bind(window) : null;

    if (__origFetch) {
        window.fetch = function () {
            __inflight++;
            return __origFetch.apply(null, arguments).finally(function () {
                __inflight--;
            });
        };
    }
    window.__aperioInflight = function () { return __inflight; };

    window.setButtonLoading = function (btn, on) {
        if (!btn) return;
        if (on) {
            if (btn.dataset.loading === '1') return;
            btn.dataset.loading = '1';
            btn.disabled = true;
            btn.setAttribute('aria-busy', 'true');
            btn.classList.add('btn-loading');
            if (btn.tagName === 'INPUT') {
                btn.dataset.origValue = btn.value;
                btn.value = 'Laden...';
            } else {
                btn.dataset.origHtml = btn.innerHTML;
                btn.innerHTML = '<span class="btn-spinner" aria-hidden="true"></span>' + btn.innerHTML;
            }
        } else {
            if (btn.dataset.loading !== '1') return;
            delete btn.dataset.loading;
            btn.disabled = false;
            btn.removeAttribute('aria-busy');
            btn.classList.remove('btn-loading');
            if (btn.tagName === 'INPUT') {
                if (btn.dataset.origValue !== undefined) btn.value = btn.dataset.origValue;
                delete btn.dataset.origValue;
            } else if (btn.dataset.origHtml !== undefined) {
                btn.innerHTML = btn.dataset.origHtml;
                delete btn.dataset.origHtml;
            }
        }
    };

    document.addEventListener('submit', function (e) {
        const form = e.target;
        if (!(form instanceof HTMLFormElement)) return;
        const btn = e.submitter || form.querySelector('[type="submit"]');
        if (!btn) return;

        setButtonLoading(btn, true);

        setTimeout(function () {
            if (!e.defaultPrevented) return; // echte POST: browser navigeert
            const start = Date.now();
            const timer = setInterval(function () {
                const done = __inflight === 0;
                const timeout = Date.now() - start > 15000;
                if (done || timeout) {
                    clearInterval(timer);
                    setTimeout(function () {
                        if (!document.hidden && btn.isConnected) {
                            setButtonLoading(btn, false);
                        }
                    }, done ? 250 : 0);
                }
            }, 120);
        }, 0);
    }, true);
})();
