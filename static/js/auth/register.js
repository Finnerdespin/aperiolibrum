let loggedInLibrary = null;
let selectedUserUuid = null;
let otp = null;
const LIBRARY_SESSION_KEY = 'aperioLibroLibrarySession';
const otpTryHintEl = document.getElementById('otpTryHint');

function generateTryHint() {
    const code = String(Math.floor(Math.random() * 1000000)).padStart(6, '0');
    return `Probeer ${code}`;
}

function setVisible(element, visible) {
    element.classList.remove(visible ? 'invisible' : 'visible');
    element.classList.add(visible ? 'visible' : 'invisible');
}

function hideAllSteps() {
    ['step1', 'stepChoice', 'step2', 'step3', 'step4'].forEach(id => {
        setVisible(document.getElementById(id), false);
    });
}

function setStatus(id, message, isError) {
    const el = document.getElementById(id);
    el.className = isError ? 'status-message error' : 'status-message';
    el.textContent = message || '';
}

function redirectForRole(role) {
    // Alle rollen landen op de gedeelde startpagina ("Home").
    window.location.href = "/start/";
}

async function loadLibraries() {
    try {
        const response = await fetch('/api/libraries');
        const data = await response.json();
        if (data.status === 'success') window.allLibraries = data.libraries;
    } catch (e) {}
}

function setupLibrarySearch() {
    const input = document.getElementById('name_db');
    const results = document.getElementById('libraryResults');
    let debounceTimer;

    input.addEventListener('input', () => {
        clearTimeout(debounceTimer);
        const btn = document.getElementById('googleSignupBtn');
        if (btn) btn.style.display = 'none';
        const q = input.value.trim().toLowerCase();
        if (q.length < 1) {
            results.innerHTML = '';
            results.classList.remove('visible');
            return;
        }
        debounceTimer = setTimeout(() => {
            const matches = (window.allLibraries || []).filter(l => l.toLowerCase().includes(q));
            if (matches.length === 0) {
                results.innerHTML = '<div class="book-result empty">Geen bibliotheek gevonden...</div>';
            } else {
                results.innerHTML = matches.map(l =>
                    `<div class="book-result library-option" data-name="${l}">
                        <div class="book-info"><span class="book-title">${l}</span></div>
                    </div>`
                ).join('');
            }
            results.classList.add('visible');

            results.querySelectorAll('.library-option').forEach(el => {
                el.addEventListener('click', () => {
                    input.value = el.dataset.name;
                    results.classList.remove('visible');
                    const btn = document.getElementById('googleSignupBtn');
                    if (btn) btn.style.display = '';
                });
            });
        }, 200);
    });

    input.addEventListener('blur', () => {
        setTimeout(() => results.classList.remove('visible'), 200);
    });
}

loadLibraries();
setupLibrarySearch();

const googleSignupBtn = document.getElementById('googleSignupBtn');
if (googleSignupBtn) {
    googleSignupBtn.addEventListener('click', () => {
        if (!loggedInLibrary) {
            showToast('Kies eerst een bibliotheek.', 'error');
            return;
        }
        window.location.href = '/api/auth/google/start?library=' + encodeURIComponent(loggedInLibrary);
    });
}

const regParams = new URLSearchParams(window.location.search);
const regGoogleError = regParams.get('google_error');
if (regGoogleError) {
    showToast(decodeURIComponent(regGoogleError.replace(/\+/g, ' ')), 'error');
}

// ── Stap 1: bibliotheek kiezen ──
document.getElementById('step1').addEventListener('submit', async (event) => {
    event.preventDefault();

    try {
        const response = await fetch('/api/form-handlers/login/1', {
            method: 'POST',
            body: new FormData(document.getElementById('step1'))
        });
        if (response.ok) {
            const data = await response.json();
            loggedInLibrary = data.library || document.getElementById('name_db').value;
            localStorage.setItem(LIBRARY_SESSION_KEY, data.token);
            hideAllSteps();
            setVisible(document.getElementById('stepChoice'), true);
        } else {
            showToast('Bibliotheek niet gevonden.', 'error');
        }
    } catch (error) {
        console.error('Netwerkfout:', error);
    }
});

// ── Stap 2: naam + e-mail → account aanmaken en code versturen ──
document.getElementById('step2').addEventListener('submit', async (event) => {
    event.preventDefault();
    setStatus('identityStatus', '', false);

    const first_name = document.getElementById('first_name_input').value.trim();
    const last_name = document.getElementById('last_name_input').value.trim();
    const email = document.getElementById('email_input').value.trim();
    const token = localStorage.getItem(LIBRARY_SESSION_KEY) || '';

    try {
        const response = await fetch('/api/register/start', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({
                library: loggedInLibrary,
                token: token,
                first_name: first_name,
                last_name: last_name,
                email: email
            })
        });
        const data = await response.json();

        if (response.ok && data.status === 'code_sent') {
            selectedUserUuid = data.user_uuid;
            hideAllSteps();
            document.getElementById('sentToEmail').textContent = email;
            setVisible(document.getElementById('step3'), true);
            if (!otp) {
                otp = createOtpInput(document.getElementById('otpInput'), { length: 6 });
            }
            otp.clear();
            otp.focus();
            if (otpTryHintEl) otpTryHintEl.textContent = generateTryHint();
        } else {
            setStatus('identityStatus', data.message || 'Registreren mislukt.', true);
        }
    } catch (error) {
        setStatus('identityStatus', 'Netwerkfout.', true);
    }
});

document.getElementById('backToStep1').addEventListener('click', () => {
    loggedInLibrary = null;
    localStorage.removeItem(LIBRARY_SESSION_KEY);
    hideAllSteps();
    setVisible(document.getElementById('step1'), true);
    document.getElementById('name_db').focus();
});

document.getElementById('emailSignupBtn')?.addEventListener('click', () => {
    hideAllSteps();
    setVisible(document.getElementById('step2'), true);
    document.getElementById('first_name_input').focus();
});

document.getElementById('backToStep1Choice')?.addEventListener('click', () => {
    loggedInLibrary = null;
    localStorage.removeItem(LIBRARY_SESSION_KEY);
    hideAllSteps();
    setVisible(document.getElementById('step1'), true);
    document.getElementById('name_db').focus();
});

// ── Stap 3: code verifiëren ──
document.getElementById('codeVerifyForm').addEventListener('submit', async (event) => {
    event.preventDefault();
    setStatus('codeVerifyStatus', '', false);

    const code = otp ? otp.value : '';
    if (code.length !== 6 || !selectedUserUuid) return;

    try {
        const response = await fetch('/api/login/check-code', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({library: loggedInLibrary, user_uuid: selectedUserUuid, code: code})
        });
        const data = await response.json();

        if (response.ok) {
            if (data.has_password) {
                redirectForRole(data.role);
            } else {
                hideAllSteps();
                setVisible(document.getElementById('step4'), true);
                document.getElementById('newPassword').value = '';
                document.getElementById('newPasswordConfirm').value = '';
                document.getElementById('newPassword').focus();
            }
        } else {
            setStatus('codeVerifyStatus', data.message || 'Ongeldige code.', true);
        }
    } catch (error) {
        setStatus('codeVerifyStatus', 'Netwerkfout.', true);
    }
});

// ── Stap 4: wachtwoord instellen ──
document.getElementById('step4').addEventListener('submit', async (event) => {
    event.preventDefault();
    setStatus('setPasswordStatus', '', false);

    const password = document.getElementById('newPassword').value;
    const confirm = document.getElementById('newPasswordConfirm').value;

    if (password !== confirm) {
        setStatus('setPasswordStatus', 'Wachtwoorden komen niet overeen.', true);
        return;
    }
    if (password.length < 8) {
        setStatus('setPasswordStatus', 'Wachtwoord moet minimaal 8 tekens bevatten.', true);
        return;
    }

    try {
        const response = await fetch('/api/login/set-password', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({password: password})
        });
        const data = await response.json();

        if (response.ok) {
            redirectForRole(data.role || null);
        } else {
            setStatus('setPasswordStatus', data.message || 'Wachtwoord instellen mislukt.', true);
        }
    } catch (error) {
        setStatus('setPasswordStatus', 'Netwerkfout.', true);
    }
});
