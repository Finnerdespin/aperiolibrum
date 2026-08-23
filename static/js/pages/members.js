const PAGE = document.currentScript;

document.getElementById('changePasswordSave').addEventListener('click', async () => {
    const statusEl = document.getElementById('changePasswordStatus');
    statusEl.className = 'status-message';
    statusEl.textContent = '';

    const oldPassword = document.getElementById('oldPassword').value;
    const newPassword = document.getElementById('changeNewPassword').value;
    const confirmPassword = document.getElementById('changeNewPasswordConfirm').value;

    if (!oldPassword || !newPassword || !confirmPassword) {
        statusEl.className = 'status-message error';
        statusEl.textContent = 'Alle velden zijn verplicht.';
        return;
    }
    if (newPassword !== confirmPassword) {
        statusEl.className = 'status-message error';
        statusEl.textContent = 'Nieuwe wachtwoorden komen niet overeen.';
        return;
    }
    if (newPassword.length < 8) {
        statusEl.className = 'status-message error';
        statusEl.textContent = 'Wachtwoord moet minimaal 8 tekens bevatten.';
        return;
    }

    try {
        const response = await fetch(`/api/members/${PAGE.dataset.memberUuid}/password/change`, {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({old_password: oldPassword, new_password: newPassword})
        });
        const data = await response.json();
        if (response.ok) {
            statusEl.className = 'status-message success';
            statusEl.textContent = 'Wachtwoord gewijzigd.';
            document.getElementById('oldPassword').value = '';
            document.getElementById('changeNewPassword').value = '';
            document.getElementById('changeNewPasswordConfirm').value = '';
        } else {
            statusEl.className = 'status-message error';
            statusEl.textContent = data.message || 'Wachtwoord wijzigen mislukt.';
        }
    } catch (error) {
        statusEl.className = 'status-message error';
        statusEl.textContent = 'Netwerkfout.';
    }
});
