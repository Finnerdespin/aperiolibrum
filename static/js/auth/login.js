let loggedInLibrary = null;
let allLibraries = [];
const LIBRARY_SESSION_KEY = 'aperioLibroLibrarySession';
const USER_EMAIL_KEY = 'aperioLibrumUserEmail';

function setVisible(element, visible) {
    element.classList.remove(visible ? 'invisible' : 'visible');
    element.classList.add(visible ? 'visible' : 'invisible');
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

function showCredentialsForm() {
    setVisible(document.getElementById('loginForm1'), false);
    setVisible(document.getElementById('credentialsForm'), true);
    const saved = localStorage.getItem(USER_EMAIL_KEY);
    if (saved) document.getElementById('email_input').value = saved;
    document.getElementById('password_user').focus();
}

function showLoginChoice() {
    setVisible(document.getElementById('loginForm1'), false);
    setVisible(document.getElementById('loginChoice'), true);
}

async function tryResumeLibrarySession() {
    const token = localStorage.getItem(LIBRARY_SESSION_KEY);
    if (!token) return;

    try {
        const response = await fetch('/api/form-handlers/login/session', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({token: token})
        });
        const data = await response.json();

        if (response.ok) {
            loggedInLibrary = data.library;
            const hint = document.getElementById('sessionHint');
            hint.textContent = `Bibliotheek "${data.library}" is ontgrendeld. `;
            const switchLink = document.createElement('a');
            switchLink.href = '#';
            switchLink.textContent = 'Wissel van bibliotheek';
            switchLink.addEventListener('click', (event) => {
                event.preventDefault();
                localStorage.removeItem(LIBRARY_SESSION_KEY);
                localStorage.removeItem(USER_EMAIL_KEY);
                location.reload();
            });
            hint.appendChild(switchLink);
            setVisible(hint, true);
            showLoginChoice();
        } else {
            localStorage.removeItem(LIBRARY_SESSION_KEY);
            localStorage.removeItem(USER_EMAIL_KEY);
        }
    } catch (error) {
        console.error('Netwerkfout:', error);
    }
}

async function loadLibraries() {
    try {
        const response = await fetch('/api/libraries');
        const data = await response.json();
        if (data.status === 'success') {
            allLibraries = data.libraries;
        }
    } catch (e) {}
}

function setupLibrarySearch() {
    const input = document.getElementById('name_db');
    const results = document.getElementById('libraryResults');
    let debounceTimer;

    input.addEventListener('input', () => {
        clearTimeout(debounceTimer);
        const q = input.value.trim().toLowerCase();
        if (q.length < 1) {
            results.innerHTML = '';
            results.classList.remove('visible');
            return;
        }
        debounceTimer = setTimeout(() => {
            const matches = allLibraries.filter(l => l.toLowerCase().includes(q));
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
                });
            });
        }, 200);
    });

    input.addEventListener('blur', () => {
        setTimeout(() => results.classList.remove('visible'), 200);
    });
}

// ── Stap 1: bibliotheek kiezen ──
document.getElementById('loginForm1').addEventListener('submit', async (event) => {
    event.preventDefault();

    try {
        const response = await fetch('/api/form-handlers/login/1', {
            method: 'POST',
            body: new FormData(event.target)
        });

        if (response.ok) {
            const data = await response.json();
            localStorage.setItem(LIBRARY_SESSION_KEY, data.token);
            loggedInLibrary = data.library || document.getElementById('name_db').value;
            showLoginChoice();
        } else {
            showToast('Bibliotheek niet gevonden.', 'error');
        }
    } catch (error) {
        console.error('Netwerkfout:', error);
    }
});

// ── Stap 2: inloggen met e-mail en wachtwoord ──
document.getElementById('credentialsForm').addEventListener('submit', async (event) => {
    event.preventDefault();
    setStatus('credentialsStatus', '', false);

    const email = document.getElementById('email_input').value.trim();
    const password = document.getElementById('password_user').value;
    if (!email || !password || !loggedInLibrary) return;

    try {
        const response = await fetch('/api/form-handlers/login/2', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({library: loggedInLibrary, email: email, password: password})
        });
        const data = await response.json();

        if (response.ok && data.status === 'success') {
            localStorage.setItem(USER_EMAIL_KEY, email);
            redirectForRole(data.role || null);
        } else {
            setStatus('credentialsStatus', data.message || 'Inloggen mislukt. Check de inloggegevens.', true);
        }
    } catch (error) {
        setStatus('credentialsStatus', 'Netwerkfout.', true);
    }
});

document.getElementById('backToLibraryBtn').addEventListener('click', () => {
    loggedInLibrary = null;
    localStorage.removeItem(LIBRARY_SESSION_KEY);
    localStorage.removeItem(USER_EMAIL_KEY);
    setVisible(document.getElementById('credentialsForm'), false);
    setVisible(document.getElementById('loginForm1'), true);
    document.getElementById('name_db').value = '';
    document.getElementById('name_db').focus();
});

const googleBtn = document.getElementById('googleLoginBtn');
if (googleBtn) {
    googleBtn.addEventListener('click', () => {
        if (!loggedInLibrary) {
            showToast('Kies eerst een bibliotheek.', 'error');
            return;
        }
        window.location.href = '/api/auth/google/start?library=' + encodeURIComponent(loggedInLibrary);
    });
}

const emailLoginBtn = document.getElementById('emailLoginBtn');
if (emailLoginBtn) {
    emailLoginBtn.addEventListener('click', () => {
        setVisible(document.getElementById('loginChoice'), false);
        setVisible(document.getElementById('credentialsForm'), true);
        const saved = localStorage.getItem(USER_EMAIL_KEY);
        if (saved) document.getElementById('email_input').value = saved;
        document.getElementById('password_user').focus();
    });
}

const backToLibraryChoice = document.getElementById('backToLibraryChoice');
if (backToLibraryChoice) {
    backToLibraryChoice.addEventListener('click', () => {
        loggedInLibrary = null;
        localStorage.removeItem(LIBRARY_SESSION_KEY);
        localStorage.removeItem(USER_EMAIL_KEY);
        setVisible(document.getElementById('loginChoice'), false);
        setVisible(document.getElementById('loginForm1'), true);
        document.getElementById('name_db').value = '';
        document.getElementById('name_db').focus();
    });
}

// Toon eventuele foutmelding van Google-login
const urlParams = new URLSearchParams(window.location.search);
const googleError = urlParams.get('google_error');
if (googleError) {
    showToast(decodeURIComponent(googleError.replace(/\+/g, ' ')), 'error');
}

tryResumeLibrarySession();
loadLibraries();
setupLibrarySearch();
