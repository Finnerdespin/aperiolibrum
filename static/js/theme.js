/* ── Snelmenu (rechtsonder) ───────────────────────────────────────────
   De initiële waarde wordt door een klein inline-script in de <head>
   gezet (data-theme op <html>) vóór de eerste paint, om een witte flits
   te voorkomen. Dit bestand injecteert een zwevend snelmenu rechtsonder
   op elke pagina: een instellingen-knop (stripes) die bij hover uitvouwt
   naar "Donker thema" en "Bug melden". */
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

    function updateThemeAction(dark) {
        var themeAction = document.getElementById('aperioThemeAction');
        if (!themeAction) return;
        var label = themeAction.querySelector('.float-action-label');
        if (label) label.textContent = dark ? 'Licht thema' : 'Donker thema';
        themeAction.classList.toggle('is-dark', dark);
        themeAction.setAttribute('aria-label', dark ? 'Licht thema inschakelen' : 'Donker thema inschakelen');
    }

    function apply(theme) {
        var dark = theme === 'dark';
        document.documentElement.setAttribute('data-theme', theme);
        try { localStorage.setItem(KEY, theme); } catch (e) {}
        updateThemeAction(dark);
        var toggle = document.getElementById('aperioFloatTrigger');
        if (toggle) toggle.classList.toggle('is-dark', dark);
        updateMeta(theme);
    }

    /* Stukje SVG als string: volgt currentColor zodat het meegaat met het thema */
    function svg(vb, inner, cls) {
        return '<svg class="' + (cls || '') + '" viewBox="' + vb + '" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">' + inner + '</svg>';
    }

    function injectWidget() {
        if (document.getElementById('aperioFloat')) return;

        var cluster = document.createElement('div');
        cluster.id = 'aperioFloat';
        cluster.className = 'float-actions';

        /* Stripes-instellingen icoon (trigger) */
        var trigger = document.createElement('button');
        trigger.type = 'button';
        trigger.id = 'aperioFloatTrigger';
        trigger.className = 'float-trigger';
        trigger.setAttribute('aria-label', 'Snelle acties');
        trigger.title = 'Snelle acties';
        trigger.innerHTML =
            svg('0 0 24 24',
                '<line x1="3" y1="6" x2="21" y2="6"></line>' +
                '<line x1="3" y1="12" x2="21" y2="12"></line>' +
                '<line x1="3" y1="18" x2="21" y2="18"></line>',
                'float-trigger-icon');

        /* Actie: thema wisselen */
        var themeAction = document.createElement('button');
        themeAction.type = 'button';
        themeAction.id = 'aperioThemeAction';
        themeAction.className = 'float-action';
        themeAction.setAttribute('aria-label', 'Donker thema inschakelen');
        themeAction.innerHTML =
            svg('0 0 24 24',
                '<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"></path>',
                'icon-moon') +
            svg('0 0 24 24',
                '<circle cx="12" cy="12" r="5"></circle>' +
                '<line x1="12" y1="1" x2="12" y2="3"></line>' +
                '<line x1="12" y1="21" x2="12" y2="23"></line>' +
                '<line x1="4.22" y1="4.22" x2="5.64" y2="5.64"></line>' +
                '<line x1="18.36" y1="18.36" x2="19.78" y2="19.78"></line>' +
                '<line x1="1" y1="12" x2="3" y2="12"></line>' +
                '<line x1="21" y1="12" x2="23" y2="12"></line>' +
                '<line x1="4.22" y1="19.78" x2="5.64" y2="18.36"></line>' +
                '<line x1="18.36" y1="5.64" x2="19.78" y2="4.22"></line>',
                'icon-sun');
        themeAction.appendChild(span('Donker thema'));
        themeAction.addEventListener('click', function (e) {
            e.preventDefault();
            apply(current() === 'dark' ? 'light' : 'dark');
        });

        /* Actie: bug melden */
        var bugAction = document.createElement('a');
        bugAction.href = '/report-bug';
        bugAction.className = 'float-action';
        bugAction.setAttribute('aria-label', 'Bug melden');
        bugAction.title = 'Bug melden';
        bugAction.innerHTML =
            svg('0 0 24 24',
                '<circle cx="12" cy="12" r="9"></circle>' +
                '<line x1="12" y1="8" x2="12" y2="12"></line>' +
                '<circle cx="12" cy="15" r="0.5" fill="currentColor"></circle>',
                'icon-bug');
        bugAction.appendChild(span('Bug melden'));

        /* Actie: taal wisselen */
        var langAction = document.createElement('button');
        langAction.type = 'button';
        langAction.id = 'aperioLangBtn';
        langAction.className = 'float-action';
        langAction.setAttribute('aria-label', 'Taal wijzigen / Change language');
        langAction.title = 'Taal wijzigen';
        langAction.innerHTML =
            svg('0 0 24 24',
                '<circle cx="12" cy="12" r="10"></circle>' +
                '<line x1="2" y1="12" x2="22" y2="12"></line>' +
                '<path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"></path>',
                'icon-globe');
        langAction.appendChild(span('Taal'));
        langAction.addEventListener('click', function (e) {
            e.preventDefault();
            e.stopPropagation();
            e.stopImmediatePropagation();
        }, true);
        window.addEventListener('click', function (e) {
            var t = e.target;
            if (t && (t.id === 'aperioLangBtn' || (t.closest && t.closest('#aperioLangBtn')))) {
                e.preventDefault();
                e.stopPropagation();
                e.stopImmediatePropagation();
                cluster.classList.remove('open');
                var currentLang = document.documentElement.getAttribute('lang') || 'nl';
                var nextLang = currentLang === 'nl' ? 'en' : 'nl';
                fetch('/api/lang', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({lang: nextLang})
                }).then(function (resp) {
                    if (resp.ok) {
                        window.location.reload();
                    }
                }).catch(function () {});
            }
        }, true);

        cluster.appendChild(themeAction);
        cluster.appendChild(bugAction);
        cluster.appendChild(langAction);
        cluster.appendChild(trigger);


        /* Uitklappen bij hover/focus + sluiten bij focusverlies */
        cluster.addEventListener('mouseleave', function () {
            cluster.classList.remove('open');
        });
        cluster.addEventListener('mouseenter', function () {
            cluster.classList.add('open');
        });
        trigger.addEventListener('focus', function () {
            cluster.classList.add('open');
        });

        /* Touch/klik: open-uitklapbaar, zodat het menu op mobiel bedienbaar is */
        trigger.addEventListener('click', function (e) {
            e.preventDefault();
            cluster.classList.toggle('open');
        });

        /* Sluiten zodra je ergens buiten het menu tikt (ook mobiel Safari) */
        function closeOnOutside(e) {
            var t = e.target;
            if (t && (t.id === 'aperioLangBtn' || (t.closest && t.closest('#aperioLangBtn')))) {
                cluster.classList.remove('open');
                return;
            }
            if (!cluster.contains(t)) {
                cluster.classList.remove('open');
            }
        }
        document.addEventListener('pointerdown', closeOnOutside, true);
        document.addEventListener('mousedown', closeOnOutside, true);
        document.addEventListener('click', function(e){
            var t = e.target;
            if (t && (t.id === 'aperioLangBtn' || (t.closest && t.closest('#aperioLangBtn')))) {
                cluster.classList.remove('open');
            }
        }, true);

        document.body.appendChild(cluster);
        return cluster;
    }

    function span(text) {
        var s = document.createElement('span');
        s.className = 'float-action-label';
        s.textContent = text;
        return s;
    }

    function init() {
        injectWidget();
        apply(current());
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
