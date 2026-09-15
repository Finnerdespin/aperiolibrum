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
            document.getElementById('editBookGenre').value = button.dataset.genre;
            document.getElementById('editBookCode').value = button.dataset.code;
            const classInput = document.getElementById('editBookClass');
            const subjectInput = document.getElementById('editBookSubject');
            if (classInput) classInput.value = button.dataset.className || '';
            if (subjectInput) subjectInput.value = button.dataset.subject || '';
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
            const response = await fetch(`/api/books/${editingBookUuid}`, {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({
                    name: document.getElementById('editBookName').value,
                    genre: document.getElementById('editBookGenre').value,
                    code: document.getElementById('editBookCode').value,
                    class_name: document.getElementById('editBookClass') ? document.getElementById('editBookClass').value : '',
                    subject: document.getElementById('editBookSubject') ? document.getElementById('editBookSubject').value : ''
                })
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
