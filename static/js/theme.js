/* ── Thema (licht/donker) ─────────────────────────────────────────────
   De initiële waarde wordt door een klein inline-script in de <head>
   gezet (data-theme op <html>) vóór de eerste paint, om een witte flits
   te voorkomen. Dit bestand injecteert een zwevende thema-knop rechtsonder
   op elke pagina en verzorgt de opslag. */
(function () {
    var KEY = 'aperioTheme';

    function current() {
        return document.documentElement.getAttribute('data-theme') || 'light';
    }

    function updateMeta(theme) {
        var meta = document.querySelector('meta[name="theme-color"]');
        if (!meta) {
            meta = document.createElement('meta');
            meta.name = 'theme-color';
            document.head.appendChild(meta);
        }
        meta.setAttribute('content', theme === 'dark' ? '#121a18' : '#c0ddcf');
    }

    function apply(theme) {
        var dark = theme === 'dark';
        document.documentElement.setAttribute('data-theme', theme);
        try { localStorage.setItem(KEY, theme); } catch (e) {}
        var btn = document.getElementById('aperioThemeToggle');
        if (btn) {
            btn.setAttribute('aria-label', dark ? 'Licht thema inschakelen' : 'Donker thema inschakelen');
            btn.title = dark ? 'Licht thema' : 'Donker thema';
            btn.classList.toggle('is-dark', dark);
        }
        updateMeta(theme);
    }

    function injectWidget() {
        if (document.getElementById('aperioThemeToggle')) return;
        var btn = document.createElement('button');
        btn.type = 'button';
        btn.id = 'aperioThemeToggle';
        btn.className = 'theme-float-toggle';
        btn.setAttribute('aria-label', 'Donker thema inschakelen');
        btn.title = 'Donker thema';
        // Maan (zichtbaar in licht thema) en zon (zichtbaar in donker thema)
        btn.innerHTML =
            '<svg class="theme-float-icon icon-moon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">' +
                '<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"></path>' +
            '</svg>' +
            '<svg class="theme-float-icon icon-sun" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">' +
                '<circle cx="12" cy="12" r="5"></circle>' +
                '<line x1="12" y1="1" x2="12" y2="3"></line>' +
                '<line x1="12" y1="21" x2="12" y2="23"></line>' +
                '<line x1="4.22" y1="4.22" x2="5.64" y2="5.64"></line>' +
                '<line x1="18.36" y1="18.36" x2="19.78" y2="19.78"></line>' +
                '<line x1="1" y1="12" x2="3" y2="12"></line>' +
                '<line x1="21" y1="12" x2="23" y2="12"></line>' +
                '<line x1="4.22" y1="19.78" x2="5.64" y2="18.36"></line>' +
                '<line x1="18.36" y1="5.64" x2="19.78" y2="4.22"></line>' +
            '</svg>';
        btn.addEventListener('click', function () {
            apply(current() === 'dark' ? 'light' : 'dark');
        });
        document.body.appendChild(btn);
        return btn;
    }

    function init() {
        var btn = injectWidget();
        apply(current());
        if (btn) btn.classList.toggle('is-dark', current() === 'dark');
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }

    window.AperioTheme = {
        toggle: function () { apply(current() === 'dark' ? 'light' : 'dark'); },
        apply: apply,
        current: current
    };
})();
