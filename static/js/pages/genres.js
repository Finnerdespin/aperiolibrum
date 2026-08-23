let editingGenreName = null;

function openModal(modal) {
    modal.classList.remove('hidden');
}

function closeModal(modal) {
    modal.classList.add('hidden');
}

const newGenreModal = document.getElementById('newGenreModal');
const editGenreModal = document.getElementById('editGenreModal');

document.getElementById('newGenreBtn').addEventListener('click', () => {
    document.getElementById('newGenreName').value = '';
    document.getElementById('newGenreCode').value = '';
    document.getElementById('newGenreStatus').className = 'status-message';
    document.getElementById('newGenreStatus').textContent = '';
    openModal(newGenreModal);
    document.getElementById('newGenreName').focus();
});

document.getElementById('newGenreCancel').addEventListener('click', () => closeModal(newGenreModal));
document.getElementById('editGenreCancel').addEventListener('click', () => closeModal(editGenreModal));

[newGenreModal, editGenreModal].forEach(modal => {
    modal.addEventListener('click', (event) => {
        if (event.target === modal) closeModal(modal);
    });
});

document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') {
        closeModal(newGenreModal);
        closeModal(editGenreModal);
    }
});

document.getElementById('newGenreSave').addEventListener('click', async () => {
    const statusEl = document.getElementById('newGenreStatus');
    statusEl.className = 'status-message';
    statusEl.textContent = '';

    try {
        const response = await fetch('/api/genres', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({
                name: document.getElementById('newGenreName').value,
                code: document.getElementById('newGenreCode').value
            })
        });
        const data = await response.json();
        if (!response.ok) throw new Error(data.message || 'Toevoegen mislukt');
        location.reload();
    } catch (error) {
        statusEl.className = 'status-message error';
        statusEl.textContent = error.message;
    }
});

document.querySelectorAll('.genre-edit-btn').forEach(button => {
    button.addEventListener('click', () => {
        const row = button.closest('tr');
        editingGenreName = row.dataset.name;
        document.getElementById('editGenreName').value = editingGenreName;
        document.getElementById('editGenreCode').value = row.dataset.code;
        document.getElementById('editGenreStatus').className = 'status-message';
        document.getElementById('editGenreStatus').textContent = '';
        openModal(editGenreModal);
        document.getElementById('editGenreName').focus();
    });
});

document.getElementById('editGenreSave').addEventListener('click', async () => {
    const statusEl = document.getElementById('editGenreStatus');
    statusEl.className = 'status-message';
    statusEl.textContent = '';

    try {
        const response = await fetch('/api/genres/rename', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({
                old_name: editingGenreName,
                new_name: document.getElementById('editGenreName').value,
                code: document.getElementById('editGenreCode').value
            })
        });
        const data = await response.json();
        if (!response.ok) throw new Error(data.message || 'Hernoemen mislukt');
        location.reload();
    } catch (error) {
        statusEl.className = 'status-message error';
        statusEl.textContent = error.message;
    }
});

document.querySelectorAll('.genre-delete-btn').forEach(button => {
    button.addEventListener('click', async () => {
        const name = button.closest('tr').dataset.name;
        if (!confirm(`Genre "${name}" verwijderen? Boeken zonder genre blijven behouden.`)) return;

        try {
            const response = await fetch('/api/genres/delete', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({name: name})
            });
            const data = await response.json();
            if (!response.ok) throw new Error(data.message || 'Verwijderen mislukt');
            location.reload();
        } catch (error) {
            showToast(error.message, 'error');
        }
    });
});
