/* AperioLibrum zijbalk: uitklapbare groepen (accordion) + live zoekfilter.
   De groep met de actieve pagina wordt server-side al open gerenderd; hier
   wint de actieve groep, met de opgeslagen voorkeur als fallback. */
(function() {
    const GROUP_KEY = 'aperioSidebarGroup';
    const nav = document.querySelector('.sidebar-nav');
    if (!nav) return;

    const groups = Array.from(nav.querySelectorAll('.nav-group'));

    function setGroupOpen(group, open) {
        if (!group) return;
        group.classList.toggle('open', open);
        const btn = group.querySelector('.nav-group-toggle');
        if (btn) btn.setAttribute('aria-expanded', open ? 'true' : 'false');
    }

    function storeGroup(groupId) {
        try {
            if (groupId) localStorage.setItem(GROUP_KEY, groupId);
            else localStorage.removeItem(GROUP_KEY);
        } catch (e) {}
    }

    // Accordion: slechts één groep open tegelijk.
    function openGroup(group) {
        groups.forEach(g => setGroupOpen(g, g === group));
    }

    // Beginstand: de actieve groep (server-side) wint, anders de opgeslagen voorkeur.
    function applyStartState() {
        const activeGroup = groups.find(g => g.classList.contains('open')) || null;
        if (activeGroup) {
            openGroup(activeGroup);
            return;
        }
        let stored = null;
        try {
            stored = localStorage.getItem(GROUP_KEY);
        } catch (e) {}
        const storedGroup = stored ? groups.find(g => g.dataset.group === stored) : null;
        openGroup(storedGroup || null);
    }

    groups.forEach(group => {
        const btn = group.querySelector('.nav-group-toggle');
        if (!btn) return;
        btn.addEventListener('click', () => {
            if (group.classList.contains('open')) {
                openGroup(null);
                storeGroup(null);
            } else {
                openGroup(group);
                storeGroup(group.dataset.group);
            }
        });
    });

    applyStartState();

    // ── Live zoekfilter op de navigatie ──
    const search = document.getElementById('sidebarSearch');
    if (!search) return;

    function labelOf(el) {
        const span = el.querySelector('span');
        return ((span ? span.textContent : el.textContent) || '').trim().toLowerCase();
    }

    function applyFilter() {
        const q = search.value.trim().toLowerCase();
        const filtering = q.length > 0;
        nav.classList.toggle('searching', filtering);

        groups.forEach(group => {
            let matches = 0;
            group.querySelectorAll('.nav-btn').forEach(link => {
                const match = !filtering || labelOf(link).includes(q);
                link.classList.toggle('search-hidden', !match);
                if (match) matches++;
            });
            group.classList.toggle('nav-group-empty', filtering && matches === 0);
            if (filtering && matches > 0) setGroupOpen(group, true);
        });

        const home = nav.querySelector('.nav-btn-home');
        if (home) {
            const match = !filtering || labelOf(home).includes(q);
            home.classList.toggle('search-hidden', !match);
        }

        if (!filtering) applyStartState();
    }

    search.addEventListener('input', applyFilter);
    search.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') {
            search.value = '';
            applyFilter();
            search.blur();
        }
    });
})();
