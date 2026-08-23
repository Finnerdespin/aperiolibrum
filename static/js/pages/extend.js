const LOANS_DATA = JSON.parse(document.getElementById('extend-data').textContent);

let selectedExtend = null;

setupAutocomplete(
    document.getElementById('extend-search'),
    document.getElementById('extend-results'),
    LOANS_DATA,
    (item) => {
        selectedExtend = item;
        const el = document.getElementById('extend-selected');
        if (item) { el.textContent = item.name; el.className = 'status-message ok'; }
        else { el.textContent = ''; el.className = 'status-message'; }
    }
);

document.getElementById('extendSave').addEventListener('click', async () => {
    const statusEl = document.getElementById('extendStatus');
    statusEl.className = 'status-message';
    statusEl.textContent = '';

    if (!selectedExtend) { statusEl.className = 'status-message error'; statusEl.textContent = 'Kies een uitlening.'; return; }

    try {
        const response = await fetch(`/api/loans/${selectedExtend.uuid}/extend`, {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({due_date: document.getElementById('extendDate').value})
        });
        const data = await response.json();
        if (!response.ok) throw new Error(data.message || 'Verlengen mislukt');
        statusEl.className = 'status-message ok';
        statusEl.textContent = data.message;
        setTimeout(() => window.location.href = '/loans/', 800);
    } catch (error) {
        statusEl.className = 'status-message error';
        statusEl.textContent = error.message;
    }
});
