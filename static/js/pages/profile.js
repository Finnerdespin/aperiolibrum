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
        const notifyReminders = document.getElementById('notifyReminders') ? document.getElementById('notifyReminders').checked : true;
        const notifyOverdue = document.getElementById('notifyOverdue') ? document.getElementById('notifyOverdue').checked : true;
        savePrefsBtn.disabled = true;
        statusEl.className = 'status-message';
        statusEl.textContent = '';
        try {
            const response = await fetch('/api/me/settings', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({email_notifications: emailNotifications, notify_reminders: notifyReminders, notify_overdue: notifyOverdue})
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

/* ── Uiterlijk & taal ───────────────────────────────────────────── */
const saveAppearanceBtn = document.getElementById('saveAppearanceBtn');
if (saveAppearanceBtn) {
    saveAppearanceBtn.addEventListener('click', async () => {
        const statusEl = document.getElementById('appearanceStatus');
        statusEl.className = 'status-message';
        statusEl.textContent = '';
        const theme = document.getElementById('themeSelect').value;
        const language = document.getElementById('languageSelect').value;
        const timezone = document.getElementById('timezoneInput').value.trim();
        const dashboardPeriod = document.getElementById('dashboardPeriodSelect').value;
        const profileVisibility = document.getElementById('profileVisibilitySelect').value;
        saveAppearanceBtn.disabled = true;
        try {
            const response = await fetch('/api/me/settings', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({theme, language, timezone, dashboard_period: dashboardPeriod, profile_visibility: profileVisibility})
            });
            const data = await response.json();
            if (!response.ok) throw new Error(data.message || 'Opslaan mislukt');
            statusEl.className = 'status-message success';
            statusEl.textContent = data.message || 'Opgeslagen.';
            if (theme) document.body.setAttribute('data-theme', theme);
        } catch (error) {
            statusEl.className = 'status-message error';
            statusEl.textContent = error.message;
        } finally {
            saveAppearanceBtn.disabled = false;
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

/* ── Over mij (bio) ────────────────────────────────────────────── */
const saveBioBtn = document.getElementById('saveBioBtn');
if (saveBioBtn) {
    const bioInput = document.getElementById('bioInput');
    const bioCount = document.getElementById('bioCount');
    const refreshCount = () => {
        if (bioCount) bioCount.textContent = `${bioInput.value.length}/600 tekens`;
    };
    bioInput.addEventListener('input', refreshCount);
    refreshCount();

    saveBioBtn.addEventListener('click', async () => {
        const statusEl = document.getElementById('bioStatus');
        saveBioBtn.disabled = true;
        statusEl.className = 'status-message';
        statusEl.textContent = '';
        try {
            const response = await fetch('/api/me/profile', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({bio: bioInput.value.trim()})
            });
            const data = await response.json();
            if (!response.ok) throw new Error(data.message || 'Opslaan mislukt');
            statusEl.className = 'status-message success';
            statusEl.textContent = data.message || 'Bio opgeslagen.';
        } catch (error) {
            statusEl.className = 'status-message error';
            statusEl.textContent = error.message;
        } finally {
            saveBioBtn.disabled = false;
        }
    });
}

/* ── Mijn favoriete boek (Google Books) ────────────────────────── */
function _escHtml(str) {
    return String(str === undefined || str === null ? '' : str).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
}

const favBookSearch = document.getElementById('favBookSearch');
const favBookResults = document.getElementById('favBookResults');
const favBookSaveBtn = document.getElementById('favBookSaveBtn');
const favBookRemoveBtn = document.getElementById('favBookRemoveBtn');
const favBookStatus = document.getElementById('favBookStatus');
const favBookCurrent = document.getElementById('favBookCurrent');
let stagedFavorite = null;
let favBookTimer = null;

function renderFavorite(item) {
    if (!favBookCurrent) return;
    if (!item) {
        favBookCurrent.innerHTML = '<p class="status-message" style="margin-bottom: 8px;">Nog geen favoriet boek gekozen.</p>';
        return;
    }
    favBookCurrent.innerHTML =
        '<div class="fav-book-item">' +
        (item.cover ? `<img src="${_escHtml(item.cover)}" alt="" class="fav-book-cover" referrerpolicy="no-referrer" loading="lazy">` : '') +
        '<div class="fav-book-info">' +
        (item.link ? `<a href="${_escHtml(item.link)}" target="_blank" rel="noopener"><strong>${_escHtml(item.title)}</strong></a>` : `<strong>${_escHtml(item.title)}</strong>`) +
        (item.author ? `<span>${_escHtml(item.author)}</span>` : '') +
        '</div></div>';
}

if (favBookSearch) {
    favBookSearch.addEventListener('input', () => {
        clearTimeout(favBookTimer);
        const q = favBookSearch.value.trim();
        if (q.length < 2) {
            favBookResults.innerHTML = '';
            favBookResults.classList.remove('visible');
            return;
        }
        favBookTimer = setTimeout(async () => {
            favBookStatus.className = 'status-message';
            favBookStatus.textContent = '';
            try {
                const response = await fetch(`/api/books/google-search?q=${encodeURIComponent(q)}`);
                const data = await response.json();
                if (!response.ok) throw new Error(data.message || 'Zoeken mislukt');
                favBookResults.innerHTML = '';
                if (!data.items || data.items.length === 0) {
                    favBookResults.innerHTML = '<div class="autocomplete-item fav-book-result empty">Geen resultaten</div>';
                } else {
                    data.items.forEach(item => {
                        const div = document.createElement('div');
                        div.className = 'autocomplete-item fav-book-result';
                        div.dataset.gid = item.gid;
                        div.dataset.title = item.title;
                        div.dataset.author = item.author || '';
                        div.dataset.cover = item.cover || '';
                        div.dataset.link = item.link || '';
                        div.innerHTML =
                            (item.cover ? `<img src="${_escHtml(item.cover)}" alt="" class="fav-book-thumb" referrerpolicy="no-referrer" loading="lazy">` : '') +
                            `<span>${_escHtml(item.title)}${item.author ? ' &mdash; ' + _escHtml(item.author) : ''}</span>`;
                        div.addEventListener('click', () => {
                            stagedFavorite = {
                                gid: div.dataset.gid,
                                title: div.dataset.title,
                                author: div.dataset.author,
                                cover: div.dataset.cover,
                                link: div.dataset.link
                            };
                            favBookResults.classList.remove('visible');
                            favBookSearch.value = '';
                            renderFavorite(stagedFavorite);
                            favBookSaveBtn.disabled = false;
                            favBookStatus.className = 'status-message';
                            favBookStatus.textContent = 'Klaar om op te slaan.';
                        });
                        favBookResults.appendChild(div);
                    });
                }
                favBookResults.classList.add('visible');
            } catch (error) {
                favBookStatus.className = 'status-message error';
                favBookStatus.textContent = error.message;
            }
        }, 250);
    });

    favBookSearch.addEventListener('focus', () => {
        if (favBookSearch.value.trim().length >= 2) favBookSearch.dispatchEvent(new Event('input'));
    });

    favBookSearch.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') favBookResults.classList.remove('visible');
    });

    document.addEventListener('click', (e) => {
        if (!favBookSearch.contains(e.target) && !favBookResults.contains(e.target)) {
            favBookResults.classList.remove('visible');
        }
    });
}

if (favBookSaveBtn) {
    favBookSaveBtn.addEventListener('click', async () => {
        if (!stagedFavorite) return;
        favBookSaveBtn.disabled = true;
        favBookStatus.className = 'status-message';
        favBookStatus.textContent = '';
        try {
            const response = await fetch('/api/me/profile', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({favorite_book: stagedFavorite})
            });
            const data = await response.json();
            if (!response.ok) throw new Error(data.message || 'Opslaan mislukt');
            favBookStatus.className = 'status-message success';
            favBookStatus.textContent = data.message || 'Favoriete boek opgeslagen.';
        } catch (error) {
            favBookStatus.className = 'status-message error';
            favBookStatus.textContent = error.message;
        } finally {
            favBookSaveBtn.disabled = false;
        }
    });
}

if (favBookRemoveBtn) {
    favBookRemoveBtn.addEventListener('click', async () => {
        if (!confirm('Favoriete boek verwijderen?')) return;
        favBookRemoveBtn.disabled = true;
        favBookStatus.className = 'status-message';
        favBookStatus.textContent = '';
        try {
            const response = await fetch('/api/me/profile', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({favorite_book: null})
            });
            const data = await response.json();
            if (!response.ok) throw new Error(data.message || 'Verwijderen mislukt');
            stagedFavorite = null;
            renderFavorite(null);
            favBookStatus.className = 'status-message success';
            favBookStatus.textContent = data.message || 'Favoriete boek verwijderd.';
        } catch (error) {
            favBookStatus.className = 'status-message error';
            favBookStatus.textContent = error.message;
        } finally {
            favBookRemoveBtn.disabled = false;
        }
    });
}