document.addEventListener('DOMContentLoaded', function () {
    const body = document.getElementById('asBody');
    const countEl = document.getElementById('asCount');
    const btn = document.getElementById('asSearchBtn');
    const genreSelect = document.getElementById('asGenre');

    async function loadGenres() {
        try {
            const r = await fetch('/api/books/all', { credentials: 'same-origin' });
            const d = await r.json();
            (d.genres || []).forEach(g => {
                const o = document.createElement('option');
                o.value = g; o.textContent = g;
                genreSelect.appendChild(o);
            });
        } catch (e) {}
    }

    async function search() {
        const q = document.getElementById('asQuery').value.trim();
        const genre = genreSelect.value;
        const state = document.getElementById('asState').value;
        const cs = document.getElementById('asCollection').value;
        const params = new URLSearchParams();
        if (q) params.set('q', q);
        if (genre) params.set('genre', genre);
        if (state) params.set('state', state);
        if (cs) params.set('collection_status', cs);
        if (!params.toString()) {
            body.innerHTML = '<tr><td colspan="5">Voer een zoekopdracht of filter in.</td></tr>';
            return;
        }
        body.innerHTML = '<tr><td colspan="5">Zoeken...</td></tr>';
        try {
            const r = await fetch('/api/books/search?' + params.toString(), { credentials: 'same-origin' });
            const d = await r.json();
            if (!r.ok) throw new Error(d.message || 'Zoeken mislukt');
            const items = d.books || [];
            body.innerHTML = '';
            if (!items.length) {
                body.innerHTML = '<tr><td colspan="5">Geen boeken gevonden.</td></tr>';
                if (countEl) countEl.classList.add('hidden');
                return;
            }
            items.forEach(b => {
                const tr = document.createElement('tr');
                tr.innerHTML = `
                    <td><a href="/books/${b.uuid}/">${escapeHtml(b.name)}</a></td>
                    <td>${escapeHtml(b.genre || '-')}</td>
                    <td><span class="badge ${escapeHtml(b.state)}">${escapeHtml({'available':'Beschikbaar','reserved':'Gereserveerd','loaned':'Uitgeleend'}[b.state] || b.state)}</span></td>
                    <td>${escapeHtml({'active':'Actief','damaged':'Beschadigd','lost':'Verloren','withdrawn':'Afgeschreven'}[b.collection_status] || b.collection_status)}</td>
                    <td>${escapeHtml(b.isbn || '-')}</td>`;
                body.appendChild(tr);
            });
            if (countEl) {
                countEl.textContent = `${items.length} resultaten`;
                countEl.classList.remove('hidden');
            }
        } catch (e) {
            body.innerHTML = `<tr><td colspan="5">${escapeHtml(e.message)}</td></tr>`;
        }
    }

    function escapeHtml(str) {
        return String(str === undefined || str === null ? '' : str).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
    }

    if (btn) btn.addEventListener('click', search);
    loadGenres();
});
