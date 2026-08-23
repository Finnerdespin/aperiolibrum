document.getElementById('forgotForm').addEventListener('submit', async (event) => {
    event.preventDefault();
    const statusEl = document.getElementById('statusMessage');
    statusEl.className = 'status-message';
    statusEl.textContent = 'Bezig met aanvragen...';

    const name_db = document.getElementById('name_db').value.trim();
    const email = document.getElementById('email_input').value.trim();

    try {
        const response = await fetch('/api/forgot-password', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({library: name_db, email: email})
        });
        const data = await response.json();

        if (response.ok) {
            statusEl.className = 'status-message ok';
            statusEl.textContent = data.message;
        } else {
            statusEl.className = 'status-message error';
            statusEl.textContent = data.message || 'Er is iets misgegaan.';
        }
    } catch (error) {
        statusEl.className = 'status-message error';
        statusEl.textContent = 'Netwerkfout.';
    }
});
