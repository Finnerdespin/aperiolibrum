const PAGE = document.currentScript;
const USER_UUID = PAGE.dataset.userUuid;
const MAX_AVATAR_DIMENSION = 1024;

/* ── Profielfoto ─────────────────────────────────────────────────── */
const avatarFileInput = document.getElementById('avatarFileInput');
const avatarChooseBtn = document.getElementById('avatarChooseBtn');
const avatarSaveBtn = document.getElementById('avatarSaveBtn');
const avatarRemoveBtn = document.getElementById('avatarRemoveBtn');
const avatarPreview = document.getElementById('avatarPreview');
const avatarStatus = document.getElementById('avatarStatus');
let stagedAvatar = null;

if (avatarChooseBtn) {
    avatarChooseBtn.addEventListener('click', () => avatarFileInput.click());
}

if (avatarFileInput) {
    avatarFileInput.addEventListener('change', () => {
        const file = avatarFileInput.files && avatarFileInput.files[0];
        if (!file) return;
        if (!file.type.startsWith('image/')) {
            avatarStatus.className = 'status-message error';
            avatarStatus.textContent = 'Dit bestand is geen afbeelding.';
            avatarFileInput.value = '';
            return;
        }
        const reader = new FileReader();
        reader.onload = (e) => {
            const img = new Image();
            img.onload = () => {
                const canvas = document.createElement('canvas');
                let w = img.naturalWidth;
                let h = img.naturalHeight;
                const scale = Math.min(1, MAX_AVATAR_DIMENSION / Math.max(w, h));
                w = Math.round(w * scale);
                h = Math.round(h * scale);
                canvas.width = w;
                canvas.height = h;
                canvas.getContext('2d').drawImage(img, 0, 0, w, h);
                stagedAvatar = canvas.toDataURL('image/jpeg', 0.85);
                avatarPreview.innerHTML = `<img src="${stagedAvatar}" alt="Profielfoto">`;
                avatarPreview.classList.remove('avatar-preview-placeholder');
                avatarPreview.classList.add('has-image');
                avatarSaveBtn.disabled = false;
                avatarStatus.className = 'status-message';
                avatarStatus.textContent = 'Klaar om op te slaan.';
            };
            img.onerror = () => {
                avatarStatus.className = 'status-message error';
                avatarStatus.textContent = 'De afbeelding kan niet gelezen worden.';
                avatarFileInput.value = '';
            };
            img.src = e.target.result;
        };
        reader.readAsDataURL(file);
    });
}

async function saveAvatar() {
    if (!stagedAvatar) return;
    avatarSaveBtn.disabled = true;
    try {
        const response = await fetch('/api/me/avatar', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({avatar: stagedAvatar})
        });
        const data = await response.json();
        if (!response.ok) throw new Error(data.message || 'Opslaan mislukt');
        stagedAvatar = null;
        avatarFileInput.value = '';
        avatarSaveBtn.disabled = true;
        avatarStatus.className = 'status-message success';
        avatarStatus.textContent = data.message || 'Profielfoto opgeslagen.';
    } catch (error) {
        avatarStatus.className = 'status-message error';
        avatarStatus.textContent = error.message;
        avatarSaveBtn.disabled = false;
    }
}

if (avatarSaveBtn) {
    avatarSaveBtn.addEventListener('click', saveAvatar);
}

if (avatarRemoveBtn) {
    avatarRemoveBtn.addEventListener('click', async () => {
        if (!confirm('Profielfoto verwijderen?')) return;
        avatarRemoveBtn.disabled = true;
        try {
            const response = await fetch('/api/me/avatar', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({avatar: ''})
            });
            const data = await response.json();
            if (!response.ok) throw new Error(data.message || 'Verwijderen mislukt');
            stagedAvatar = null;
            avatarFileInput.value = '';
            avatarSaveBtn.disabled = true;
            avatarPreview.classList.add('avatar-preview-placeholder');
            avatarPreview.classList.remove('has-image');
            avatarPreview.innerHTML = '<span class="avatar-preview-placeholder-icon">' +
                '<svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg></span>';
            avatarStatus.className = 'status-message success';
            avatarStatus.textContent = data.message || 'Profielfoto verwijderd.';
        } catch (error) {
            avatarStatus.className = 'status-message error';
            avatarStatus.textContent = error.message;
        } finally {
            avatarRemoveBtn.disabled = false;
        }
    });
}

/* ── Voorkeuren ─────────────────────────────────────────────────── */
const savePrefsBtn = document.getElementById('savePrefsBtn');
if (savePrefsBtn) {
    savePrefsBtn.addEventListener('click', async () => {
        const statusEl = document.getElementById('prefsStatus');
        const emailNotifications = document.getElementById('emailNotifications').checked;
        savePrefsBtn.disabled = true;
        statusEl.className = 'status-message';
        statusEl.textContent = '';
        try {
            const response = await fetch('/api/me/settings', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({email_notifications: emailNotifications})
            });
            const data = await response.json();
            if (!response.ok) throw new Error(data.message || 'Opslaan mislukt');
            statusEl.className = 'status-message success';
            statusEl.textContent = data.message || 'Voorkeuren opgeslagen.';
        } catch (error) {
            statusEl.className = 'status-message error';
            statusEl.textContent = error.message;
        } finally {
            savePrefsBtn.disabled = false;
        }
    });
}

/* ── Wachtwoord wijzigen ────────────────────────────────────────── */
const changePasswordSave = document.getElementById('changePasswordSave');
if (changePasswordSave) {
    changePasswordSave.addEventListener('click', async () => {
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
            const response = await fetch(`/api/members/${USER_UUID}/password/change`, {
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
}

/* ── GDPR: export + verwijderen ─────────────────────────────────── */
const exportDataBtn = document.getElementById('exportDataBtn');
if (exportDataBtn) {
    exportDataBtn.addEventListener('click', async () => {
        const statusEl = document.getElementById('exportStatus');
        exportDataBtn.disabled = true;
        statusEl.className = 'status-message';
        statusEl.textContent = '';
        try {
            const response = await fetch('/api/me/export');
            const data = await response.json();
            if (!response.ok) throw new Error(data.message || 'Exporteren mislukt');
            const blob = new Blob([JSON.stringify(data, null, 2)], {type: 'application/json'});
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = 'aperiolibrum-export.json';
            document.body.appendChild(a);
            a.click();
            a.remove();
            URL.revokeObjectURL(url);
            statusEl.className = 'status-message success';
            statusEl.textContent = 'Export gedownload.';
        } catch (error) {
            statusEl.className = 'status-message error';
            statusEl.textContent = error.message;
        } finally {
            exportDataBtn.disabled = false;
        }
    });
}

const deleteAccountBtn = document.getElementById('deleteAccountBtn');
if (deleteAccountBtn) {
    deleteAccountBtn.addEventListener('click', async () => {
        const statusEl = document.getElementById('deleteStatus');
        const typed = prompt('Typ VERWIJDEREN om te bevestigen dat je je account definitief wilt verwijderen:');
        if (typed === null) return;
        if (typed.trim() !== 'VERWIJDEREN') {
            statusEl.className = 'status-message error';
            statusEl.textContent = 'Bevestiging mislukt: typ precies VERWIJDEREN.';
            return;
        }
        deleteAccountBtn.disabled = true;
        statusEl.className = 'status-message';
        statusEl.textContent = '';
        try {
            const response = await fetch('/api/me/delete', {method: 'POST'});
            const data = await response.json();
            if (!response.ok) throw new Error(data.message || 'Verwijderen mislukt');
            window.location.href = '/';
        } catch (error) {
            statusEl.className = 'status-message error';
            statusEl.textContent = error.message;
            deleteAccountBtn.disabled = false;
        }
    });
}