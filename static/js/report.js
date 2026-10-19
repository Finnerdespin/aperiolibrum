// Rapporteer-knop: meldt inhoud van anderen aan de moderatie.
// Elke knop draagt data-entity-type en data-entity-id; de server controleert of
// de gebruiker het item mag zien.
(function () {
    document.addEventListener('click', async (event) => {
        const button = event.target.closest('.report-btn');
        if (!button) return;
        event.preventDefault();

        const entityType = button.dataset.entityType;
        const entityId = button.dataset.entityId;
        if (!entityType || !entityId) return;
        if (!confirm('Dit item melden bij de beheerder?')) return;

        try {
            const response = await fetch('/api/report', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({entity_type: entityType, entity_id: entityId})
            });
            const payload = await response.json().catch(() => ({}));
            if (!response.ok) throw new Error(payload.message || 'Melden mislukt');
            if (typeof showToast === 'function') showToast(payload.message || 'Gemeld', 'success');
        } catch (error) {
            if (typeof showToast === 'function') showToast(error.message, 'error');
        }
    });
})();
