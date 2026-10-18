(function () {
    const toggleBtns = document.querySelectorAll('.billing-btn');
    const tables = document.querySelectorAll('.pricing-table');
    if (!toggleBtns.length || !tables.length) return;

    function applyPeriod(period) {
        toggleBtns.forEach(btn => {
            const active = btn.dataset.period === period;
            btn.classList.toggle('active', active);
            btn.setAttribute('aria-pressed', String(active));
        });
        tables.forEach(table => {
            const monthly = period === 'monthly';
            table.querySelectorAll('.price-option-monthly').forEach(el => el.classList.toggle('active', monthly));
            table.querySelectorAll('.price-option-yearly').forEach(el => el.classList.toggle('active', !monthly));
        });
    }

    toggleBtns.forEach(btn => {
        btn.addEventListener('click', () => applyPeriod(btn.dataset.period));
    });

    applyPeriod('monthly');
})();