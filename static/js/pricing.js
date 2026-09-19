(function () {
    const toggleBtns = document.querySelectorAll('.billing-btn');
    const cards = document.querySelectorAll('.pricing-card');
    if (!toggleBtns.length || !cards.length) return;

    let currentPeriod = 'monthly';
    let currentPlan = '';

    function applyPeriod(period) {
        currentPeriod = period;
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

    // ── Contactmodal ──
    const modal = document.getElementById('contactModal');
    const modalClose = document.getElementById('contactModalClose');
    const modalSummary = document.getElementById('contactModalSummary');
    const contactForm = document.getElementById('contactForm');
    const contactStatus = document.getElementById('contactStatus');
    const contactSubmit = document.getElementById('contactSubmit');
    if (!modal || !contactForm) return;

    function openModal(plan) {
        currentPlan = plan || 'Abonnement';
        modalSummary.textContent = currentPlan + ' – ' + (currentPeriod === 'monthly' ? 'maandelijks betalen' : 'jaarlijks betalen');
        contactForm.reset();
        contactStatus.className = 'status-message';
        contactStatus.textContent = '';
        modal.classList.remove('hidden');
        document.body.style.overflow = 'hidden';
        const nameField = document.getElementById('contactName');
        if (nameField) nameField.focus();
    }

    function closeModal() {
        modal.classList.add('hidden');
        document.body.style.overflow = '';
    }

    cards.forEach(card => {
        const pay = card.querySelector('.pricing-pay');
        if (pay) {
            pay.addEventListener('click', () => openModal(pay.dataset.plan || ''));
        }
    });

    if (modalClose) modalClose.addEventListener('click', closeModal);
    modal.addEventListener('click', e => {
        if (e.target === modal) closeModal();
    });
    document.addEventListener('keydown', e => {
        if (e.key === 'Escape') closeModal();
    });

    if (!contactSubmit) return;

    contactForm.addEventListener('submit', function (e) {
        e.preventDefault();

        const name = document.getElementById('contactName').value.trim();
        const email = document.getElementById('contactEmail').value.trim();
        const library = document.getElementById('contactLibrary').value.trim();
        const message = document.getElementById('contactMessage').value.trim();

        if (!name || !email || !library) {
            contactStatus.className = 'status-message error';
            contactStatus.textContent = 'Vul naam, e-mailadres en bibliotheeknaam in.';
            return;
        }
        if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) {
            contactStatus.className = 'status-message error';
            contactStatus.textContent = 'Dat lijkt geen geldig e-mailadres.';
            return;
        }

        contactSubmit.disabled = true;
        contactStatus.className = 'status-message';
        contactStatus.textContent = 'Je aanvraag wordt verstuurd...';

        fetch('/api/contact/subscription', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                name: name,
                email: email,
                library: library,
                plan: currentPlan,
                period: currentPeriod,
                message: message
            })
        })
        .then(function (res) { return res.json().then(function (data) { return { ok: res.ok, data: data }; }); })
        .then(function (result) {
            contactSubmit.disabled = false;
            if (result.ok && result.data.status === 'success') {
                contactStatus.className = 'status-message success';
                contactStatus.textContent = result.data.message || 'Bedankt! We nemen snel contact op.';
                setTimeout(closeModal, 2500);
            } else {
                contactStatus.className = 'status-message error';
                contactStatus.textContent = 'Er ging iets mis: ' + (result.data.message || 'onbekende fout');
            }
        })
        .catch(function () {
            contactSubmit.disabled = false;
            contactStatus.className = 'status-message error';
            contactStatus.textContent = 'Netwerkfout. Probeer het later opnieuw.';
        });
    });
})();