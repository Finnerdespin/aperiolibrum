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
