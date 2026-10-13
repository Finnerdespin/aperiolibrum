/* text-highlight.js - vanille port voor animaties on viewport.
   Triggert .th-in-view zodra element zichtbaar wordt. */
(function () {
    'use strict';

    if (typeof window === 'undefined') return;

    const REDUCED = window.matchMedia
        ? window.matchMedia('(prefers-reduced-motion: reduce)').matches
        : false;

    function init() {
        const items = document.querySelectorAll('.th[data-th-trigger="true"], .th');
        if (items.length === 0) return;
        if (REDUCED || !('IntersectionObserver' in window)) {
            items.forEach((el) => el.classList.add('th-in-view'));
            return;
        }
        const observer = new IntersectionObserver(
            (entries) => {
                entries.forEach((entry) => {
                    if (entry.isIntersecting) {
                        entry.target.classList.add('th-in-view');
                        observer.unobserve(entry.target);
                    }
                });
            },
            { threshold: 0.2 },
        );
        items.forEach((el) => observer.observe(el));
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();