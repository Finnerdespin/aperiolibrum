(function () {
    const toggleBtns = document.querySelectorAll('.billing-btn');
    const cards = document.querySelectorAll('.pricing-card');
    if (!toggleBtns.length || !cards.length) return;

    function applyPeriod(period) {
        toggleBtns.forEach(btn => {
            const active = btn.dataset.period === period;
            btn.classList.toggle('active', active);
            btn.setAttribute('aria-pressed', String(active));
        });
        cards.forEach(card => {
            const monthly = period === 'monthly';
            card.querySelectorAll('.price-option-monthly').forEach(el => el.classList.toggle('active', monthly));
            card.querySelectorAll('.price-option-yearly').forEach(el => el.classList.toggle('active', !monthly));
        });
    }

    toggleBtns.forEach(btn => {
        btn.addEventListener('click', () => applyPeriod(btn.dataset.period));
    });

    applyPeriod('monthly');
})();