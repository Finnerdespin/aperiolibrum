/* ── Snelmenu (rechtsonder) ───────────────────────────────────────────
   De initiële waarde wordt door een klein inline-script in de <head>
   gezet (data-theme op <html>) vóór de eerste paint, om een witte flits
   te voorkomen. Dit bestand injecteert een zwevend snelmenu rechtsonder
   op elke pagina: een instellingen-knop (stripes) die bij hover uitvouwt
   naar "Donker thema" en — alleen voor can_report-gebruikers — "Bug
   melden", dat de Jira issuecollector-dialoog opent. */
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

        /* Actie: bug melden via de Jira issuecollector.
           Alleen voor ingelogde gebruikers met can_report (server-side
           gezet op <body data-can-report="1">). De samplecode van Jira
           vraagt jQuery, dus we slaan de dialoog-opener met een vanilla
           triggerFunction op en laden het collecterscript dynamisch. */
        if (document.body.getAttribute('data-can-report') === '1') {
            var bugAction = document.createElement('button');
            bugAction.type = 'button';
            bugAction.className = 'float-action';
            bugAction.setAttribute('aria-label', 'Bug melden');
            bugAction.innerHTML =
                svg('0 0 24 24',
                    '<circle cx="12" cy="12" r="9"></circle>' +
                    '<line x1="12" y1="8" x2="12" y2="12"></line>' +
                    '<circle cx="12" cy="15" r="0.5" fill="currentColor"></circle>',
                    'icon-bug');
            bugAction.appendChild(span('Bug melden'));

            window.ATL_JQ_PAGE_PROPS = {
                triggerFunction: function (showCollectorDialog) {
                    window._openJiraCollector = showCollectorDialog;
                }
            };
            var collectorScript = document.createElement('script');
            collectorScript.type = 'text/javascript';
            collectorScript.src = 'https://aperiolibrum.atlassian.net/s/d41d8cd98f00b204e9800998ecf8427e-T/qtw0ha/b/1/c95134bc67d3a521bb3f4331beb9b804/_/download/batch/com.atlassian.jira.collector.plugin.jira-issue-collector-plugin:issuecollector/com.atlassian.jira.collector.plugin.jira-issue-collector-plugin:issuecollector.js?locale=nl-NL&collectorId=28bc80de';
            document.head.appendChild(collectorScript);

            bugAction.addEventListener('click', function (e) {
                e.preventDefault();
                if (typeof window._openJiraCollector === 'function') {
                    window._openJiraCollector();
                } else if (typeof showToast === 'function') {
                    showToast('Het feedbackformulier is nog niet geladen. Probeer het opnieuw.', 'error');
                }
            });

            cluster.appendChild(bugAction);
        }

        cluster.appendChild(themeAction);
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
        document.addEventListener('pointerdown', function closeOnOutside(e) {
            if (!cluster.contains(e.target)) {
                cluster.classList.remove('open');
            }
        });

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
