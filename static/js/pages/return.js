const LOANS_DATA = JSON.parse(document.getElementById('return-data').textContent);

let selectedReturn = null;

setupAutocomplete(
    document.getElementById('return-search'),
    document.getElementById('return-results'),
    LOANS_DATA,
    (item) => {
        selectedReturn = item;
        const el = document.getElementById('return-selected');
        if (item) { el.textContent = item.name; el.className = 'status-message ok'; }
        else { el.textContent = ''; el.className = 'status-message'; }
    }
);

document.getElementById('returnSave').addEventListener('click', async () => {
    const statusEl = document.getElementById('returnStatus');
    statusEl.className = 'status-message';
    statusEl.textContent = '';

    if (!selectedReturn) { statusEl.className = 'status-message error'; statusEl.textContent = 'Kies een uitlening.'; return; }

    try {
        const response = await fetch(`/api/loans/${selectedReturn.uuid}/return`, {method: 'POST'});
        const data = await response.json();
        if (!response.ok) throw new Error(data.message || 'Terugbrengen mislukt');
        statusEl.className = 'status-message ok';
        statusEl.textContent = data.message;
        setTimeout(() => window.location.href = '/loans/', 800);
    } catch (error) {
        statusEl.className = 'status-message error';
        statusEl.textContent = error.message;
    }
});
