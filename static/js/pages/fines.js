document.addEventListener('DOMContentLoaded', function () {
    const tbody = document.querySelector('#finesTable tbody');
    const msg = document.getElementById('finesMsg');
    const searchBtn = document.getElementById('fineSearchBtn');
    const userInput = document.getElementById('fineUser');
    const role = (document.body.dataset.role || '').toLowerCase();
    const isAdmin = ['super_owner', 'owner', 'co-owner', 'admin'].indexOf(role) !== -1;

    function setStatus(text, ok) {
        if (!msg) return;
        msg.textContent = text || '';
        msg.className = 'status-message ' + (ok ? 'ok' : 'error');
    }

    async function load(userUuid) {
        if (!tbody) return;
        tbody.innerHTML = '<tr><td colspan="6">Laden...</td></tr>';
        let url = '/api/fines';
        if (userUuid) url += '?user_uuid=' + encodeURIComponent(userUuid);
        try {
            const response = await fetch(url, { credentials: 'same-origin' });
            const data = await response.json();
            if (!response.ok) throw new Error(data.message || 'Laden mislukt');
            const items = data.fines || [];
            tbody.innerHTML = '';
            if (!items.length) {
                tbody.innerHTML = '<tr><td colspan="6">Geen boetes.</td></tr>';
                return;
            }
            items.forEach(fine => tbody.appendChild(fineRow(fine)));
        } catch (error) {
            tbody.innerHTML = `<tr><td colspan="6">${escapeHtml(error.message)}</td></tr>`;
        }
    }

    function fineRow(fine) {
        const tr = document.createElement('tr');
        const when = fine.created_at ? new Date(fine.created_at).toLocaleString('nl-BE') : '';
        const statusBadge = fine.paid
            ? '<span class="badge badge-available">Betaald</span>'
            : '<span class="badge badge-loaned">Open</span>';
        const payBtn = (!fine.paid && isAdmin)
            ? `<button class="fine-pay-btn primary" data-id="${fine.id}">Betaald markeren</button>`
            : '';
        tr.innerHTML = `
            <td>${escapeHtml(fine.user_name || fine.user_uuid)}</td>
            <td style="white-space:nowrap; color:var(--text-muted);">${escapeHtml(when)}</td>
            <td>${escapeHtml(fine.reason || '-')}</td>
            <td>€ ${escapeHtml(Number(fine.amount).toFixed(2))}</td>
            <td>${statusBadge}</td>
            <td>${payBtn}</td>`;
        const btn = tr.querySelector('.fine-pay-btn');
        if (btn) {
            btn.addEventListener('click', async () => {
                try {
                    const r = await fetch(`/api/fines/${fine.id}/pay`, { method: 'POST', credentials: 'same-origin' });
                    const d = await r.json();
                    if (!r.ok) throw new Error(d.message || 'Betalen mislukt');
                    setStatus(d.message || 'Boete betaald', true);
                    load(userInput ? userInput.value.trim() : '');
                } catch (e) {
                    setStatus(e.message, false);
                }
            });
        }
        return tr;
    }

    function escapeHtml(str) {
        return String(str === undefined || str === null ? '' : str).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
    }

    if (searchBtn) {
        searchBtn.addEventListener('click', () => load(userInput ? userInput.value.trim() : ''));
    }
    load('');
});
