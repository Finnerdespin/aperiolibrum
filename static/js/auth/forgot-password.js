let allLibraries = [];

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

function setStatus(id, message, isError) {
    const el = document.getElementById(id);
    el.className = isError ? 'status-message error' : 'status-message';
    el.textContent = message || '';
}

loadLibraries();
setupLibrarySearch();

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