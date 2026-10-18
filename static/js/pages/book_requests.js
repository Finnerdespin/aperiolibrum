const newRequestModal = document.getElementById('newRequestModal');

function openModal(modal) {
    modal.classList.remove('hidden');
}

function closeModal(modal) {
    modal.classList.add('hidden');
}

document.getElementById('newRequestBtn').addEventListener('click', () => {
    document.getElementById('newRequestTitle').value = '';
    document.getElementById('newRequestAuthor').value = '';
    document.getElementById('newRequestStatus').className = 'status-message';
    document.getElementById('newRequestStatus').textContent = '';
    openModal(newRequestModal);
    document.getElementById('newRequestTitle').focus();
});

document.getElementById('newRequestCancel').addEventListener('click', () => closeModal(newRequestModal));

newRequestModal.addEventListener('click', (event) => {
    if (event.target === newRequestModal) closeModal(newRequestModal);
});

document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') closeModal(newRequestModal);
});

document.getElementById('newRequestSave').addEventListener('click', async () => {
    const statusEl = document.getElementById('newRequestStatus');
    statusEl.className = 'status-message';
    statusEl.textContent = '';

    try {
        const response = await fetch('/api/book-requests', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({
                title: document.getElementById('newRequestTitle').value,
                author: document.getElementById('newRequestAuthor').value
            })
        });
        const data = await response.json();
        if (!response.ok) throw new Error(data.message || 'Aanvragen mislukt');
        location.reload();
    } catch (error) {
        statusEl.className = 'status-message error';
        statusEl.textContent = error.message;
    }
});

document.querySelectorAll('.request-vote-btn').forEach(button => {
    button.addEventListener('click', async () => {
        const row = button.closest('tr');
        const uuid = button.dataset.uuid;
        const voted = button.dataset.voted === 'true';
        try {
            const response = await fetch(`/api/book-requests/${uuid}/vote`, {
                method: voted ? 'DELETE' : 'POST',
                headers: {'Content-Type': 'application/json'}
            });
            const data = await response.json();
            if (!response.ok) throw new Error(data.message || 'Stemmen mislukt');
            location.reload();
        } catch (error) {
            showToast(error.message, 'error');
        }
    });
});

document.querySelectorAll('.request-status-select').forEach(select => {
    select.addEventListener('change', async () => {
        const uuid = select.dataset.uuid;
        try {
            const response = await fetch(`/api/book-requests/${uuid}/status`, {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({status: select.value})
            });
            const data = await response.json();
            if (!response.ok) throw new Error(data.message || 'Status bijwerken mislukt');
            location.reload();
        } catch (error) {
            showToast(error.message, 'error');
            location.reload();
        }
    });
});

document.querySelectorAll('.request-delete-btn').forEach(button => {
    button.addEventListener('click', async () => {
        const row = button.closest('tr');
        const uuid = button.dataset.uuid;
        const title = row.children[0].textContent;
        if (!confirm(`Boekaanvraag "${title}" verwijderen?`)) return;

        try {
            const response = await fetch(`/api/book-requests/${uuid}`, {
                method: 'DELETE',
                headers: {'Content-Type': 'application/json'}
            });
            const data = await response.json();
            if (!response.ok) throw new Error(data.message || 'Verwijderen mislukt');
            location.reload();
        } catch (error) {
            showToast(error.message, 'error');
        }
    });
});