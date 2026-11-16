document.querySelectorAll('.reserve-btn').forEach(button => {
    button.addEventListener('click', async () => {
        try {
            const response = await fetch(`/api/books/${button.dataset.uuid}/reserve`, {method: 'POST'});
            const data = await response.json();
            if (!response.ok) throw new Error(data.message || 'Reserveren mislukt');
            location.reload();
        } catch (error) {
            showToast(error.message, 'error');
        }
    });
});

document.querySelectorAll('.reserve-cancel-btn').forEach(button => {
    button.addEventListener('click', async () => {
        if (!confirm('Reservering annuleren?')) return;
        try {
            const response = await fetch(`/api/books/${button.dataset.uuid}/reserve`, {method: 'DELETE'});
            const data = await response.json();
            if (!response.ok) throw new Error(data.message || 'Annuleren mislukt');
            location.reload();
        } catch (error) {
            showToast(error.message, 'error');
        }
    });
});

if (document.getElementById('editBookModal')) {
    const editBookModal = document.getElementById('editBookModal');
    let editingBookUuid = null;

    document.querySelectorAll('.book-edit-btn').forEach(button => {
        button.addEventListener('click', () => {
            editingBookUuid = button.dataset.uuid;
            document.getElementById('editBookName').value = button.dataset.name;
            document.getElementById('editBookIsbn').value = button.dataset.isbn || '';
            document.getElementById('editBookCover').value = '';
            document.getElementById('editBookGenre').value = button.dataset.genre;
            document.getElementById('editBookCode').value = button.dataset.code;
            document.getElementById('editBookStatus').className = 'status-message';
            document.getElementById('editBookStatus').textContent = '';
            editBookModal.classList.remove('hidden');
            document.getElementById('editBookName').focus();
        });
    });

    function closeEditBookModal() {
        editBookModal.classList.add('hidden');
    }

    document.getElementById('editBookCancel').addEventListener('click', closeEditBookModal);

    editBookModal.addEventListener('click', (event) => {
        if (event.target === editBookModal) closeEditBookModal();
    });

    document.addEventListener('keydown', (event) => {
        if (event.key === 'Escape') closeEditBookModal();
    });

    document.getElementById('editBookSave').addEventListener('click', async () => {
        const statusEl = document.getElementById('editBookStatus');
        statusEl.className = 'status-message';
        statusEl.textContent = '';

        try {
            const formData = new FormData();
            formData.append('name', document.getElementById('editBookName').value);
            formData.append('genre', document.getElementById('editBookGenre').value);
            formData.append('code', document.getElementById('editBookCode').value);
            formData.append('isbn', document.getElementById('editBookIsbn').value);
            const coverInput = document.getElementById('editBookCover');
            if (coverInput && coverInput.files && coverInput.files[0]) {
                formData.append('cover', coverInput.files[0]);
            }
            const response = await fetch(`/api/books/${editingBookUuid}`, {
                method: 'POST',
                body: formData
            });
            const data = await response.json();
            if (!response.ok) throw new Error(data.message || 'Opslaan mislukt');
            location.reload();
        } catch (error) {
            statusEl.className = 'status-message error';
            statusEl.textContent = error.message;
        }
    });

    document.querySelectorAll('.book-delete-btn').forEach(button => {
        button.addEventListener('click', async () => {
            if (!confirm('Dit boek definitief verwijderen?')) return;

            try {
                const response = await fetch(`/api/books/${button.dataset.uuid}`, {method: 'DELETE'});
                const data = await response.json();
                if (!response.ok) throw new Error(data.message || 'Verwijderen mislukt');
                window.location.href = '/books/';
            } catch (error) {
                showToast(error.message, 'error');
            }
        });
    });
}

// ── Tags (Koha-inspiratie) ────────────────────────────────────────────────────
(function () {
    const container = document.querySelector('[data-book-uuid]');
    if (!container) return;
    const bookUuid = container.dataset.bookUuid;
    const tagsContainer = document.getElementById('tagsContainer');
    const tagInput = document.getElementById('tagInput');
    const tagAddBtn = document.getElementById('tagAddBtn');
    const tagMsg = document.getElementById('tagMsg');

    async function loadTags() {
        if (!tagsContainer) return;
        tagsContainer.innerHTML = '';
        try {
            const response = await fetch(`/api/books/${bookUuid}/tags`);
            const data = await response.json();
            (data.tags || []).forEach(tag => {
                const badge = document.createElement('span');
                badge.className = 'badge';
                badge.style.marginRight = '4px';
                badge.style.cursor = 'pointer';
                badge.textContent = tag + ' ×';
                badge.addEventListener('click', async () => {
                    try {
                        const r = await fetch(`/api/books/${bookUuid}/tags`, {
                            method: 'DELETE',
                            headers: { 'Content-Type': 'application/json' },
                            body: JSON.stringify({ tag })
                        });
                        const d = await r.json();
                        if (!r.ok) throw new Error(d.message || 'Verwijderen mislukt');
                        loadTags();
                    } catch (e) {
                        if (tagMsg) { tagMsg.textContent = e.message; tagMsg.className = 'status-message error'; }
                    }
                });
                tagsContainer.appendChild(badge);
            });
            if (!(data.tags || []).length) {
                tagsContainer.textContent = 'Geen tags';
                tagsContainer.style.color = 'var(--text-muted)';
            }
        } catch (e) {
            if (tagsContainer) tagsContainer.textContent = 'Laden mislukt';
        }
    }

    if (tagAddBtn) {
        tagAddBtn.addEventListener('click', async () => {
            const tag = (tagInput.value || '').trim().toLowerCase();
            if (!tag) return;
            try {
                const response = await fetch(`/api/books/${bookUuid}/tags`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ tag })
                });
                const data = await response.json();
                if (!response.ok) throw new Error(data.message || 'Toevoegen mislukt');
                tagInput.value = '';
                if (tagMsg) { tagMsg.textContent = ''; tagMsg.className = 'status-message'; }
                loadTags();
            } catch (error) {
                if (tagMsg) { tagMsg.textContent = error.message; tagMsg.className = 'status-message error'; }
            }
        });
    }

    loadTags();
})();
