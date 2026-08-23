document.getElementById('resetForm').addEventListener('submit', async (event) => {
    event.preventDefault();
    const statusEl = document.getElementById('statusMessage');
    statusEl.className = 'status-message';
    statusEl.textContent = '';

    const token = document.getElementById('token').value;
    const password = document.getElementById('newPassword').value;
    const confirm = document.getElementById('newPasswordConfirm').value;

    if (password !== confirm) {
        statusEl.className = 'status-message error';
        statusEl.textContent = 'Wachtwoorden komen niet overeen.';
        return;
    }
    if (password.length < 8) {
        statusEl.className = 'status-message error';
        statusEl.textContent = 'Wachtwoord moet minimaal 8 tekens bevatten.';
        return;
    }

    try {
        const response = await fetch('/api/reset-password', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({token: token, password: password})
        });
        const data = await response.json();

        if (response.ok) {
            statusEl.className = 'status-message ok';
            statusEl.textContent = data.message + ' Je wordt doorgestuurd...';
            setTimeout(() => { window.location.href = '/login/'; }, 2000);
        } else {
            statusEl.className = 'status-message error';
            statusEl.textContent = data.message || 'Er is iets misgegaan.';
        }
    } catch (error) {
        statusEl.className = 'status-message error';
        statusEl.textContent = 'Netwerkfout.';
    }
});
