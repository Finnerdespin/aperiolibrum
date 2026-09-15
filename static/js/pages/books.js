const PAGE = document.currentScript;
const BOOKS_CACHE_KEY = 'aperioBooks_' + PAGE.dataset.library;
const BOOKS_CACHE_MAX_AGE = 5 * 60 * 1000;
const ROLE = PAGE.dataset.role;
const BOOK_CODE_SYSTEM = PAGE.dataset.codeSystem;
const CAN_SEE_CODE = ROLE !== 'user';
const TRASH_SVG = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"></polyline><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path></svg>';
let allBooks = [];
let allGenres = [];
let reserveAllowed = PAGE.dataset.reserveAllowed === 'true';

const STATE_LABELS = { available: 'Beschikbaar', reserved: 'Gereserveerd', loaned: 'Uitgeleend' };

function esc(str) {
    return String(str === undefined || str === null ? '' : str).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
}

function stateClass(state) {
    const s = (state || '').toLowerCase();
    if (s === 'available') return 'badge-available';
    if (s === 'loaned') return 'badge-loaned';
    return 'badge-reserved';
}

function renderTable(books) {
    const tbody = document.getElementById('booksBody');
    const countEl = document.getElementById('bookCount');
    const searchVal = document.getElementById('searchInput').value.trim();
    const empty = document.getElementById('noBooks');

    if (books.length === 0) {
        tbody.innerHTML = '';
        empty.classList.remove('hidden');
        countEl.classList.add('hidden');
        return;
    }

    empty.classList.add('hidden');
    countEl.classList.remove('hidden');
    countEl.textContent = `${books.length} boek${books.length !== 1 ? 'en' : ''}`;

    tbody.innerHTML = books.map(b => {
        let html = `<tr data-uuid="${esc(b.uuid)}" style="cursor:pointer">`;
        if (CAN_SEE_CODE) html += `<td>${esc(b.code) || '-'}</td>`;
        html += `<td>${esc(b.name)}</td>`;
        html += `<td>${esc(b.genre) || '-'}</td>`;
        html += `<td>${esc(b.class_name) || '-'}</td>`;
        html += `<td>${esc(b.subject) || '-'}</td>`;
        html += `<td><span class="badge ${stateClass(b.state)}">${STATE_LABELS[b.state] || esc(b.state)}</span></td>`;
        if (ROLE in {'super_owner':1,'owner':1,'co-owner':1,'admin':1,'leerkracht':1}) {
            html += '<td class="cell-actions">';
            html += `<button class="edit-book-btn primary" data-uuid="${esc(b.uuid)}">Bewerken</button> `;
            if (ROLE in {'super_owner':1,'owner':1,'co-owner':1,'admin':1}) {
                html += `<button class="delete-book-btn danger icon-btn" title="Verwijderen" data-uuid="${esc(b.uuid)}">${TRASH_SVG}</button>`;
            }
            html += '</td>';
        }
        html += '</tr>';
        return html;
    }).join('');

    tbody.querySelectorAll('tr[data-uuid]').forEach(row => {
        row.addEventListener('click', (e) => {
            if (e.target.closest('.edit-book-btn') || e.target.closest('.delete-book-btn')) return;
            window.location.href = `/books/${row.dataset.uuid}/`;
        });
    });

    tbody.querySelectorAll('.edit-book-btn').forEach(btn => {
        btn.addEventListener('click', () => openEditModal(btn.dataset.uuid));
    });

    tbody.querySelectorAll('.delete-book-btn').forEach(btn => {
        btn.addEventListener('click', async () => {
            if (!confirm('Dit boek definitief verwijderen?')) return;
            try {
                const response = await fetch(`/api/books/${btn.dataset.uuid}`, {method: 'DELETE'});
                const data = await response.json();
                if (!response.ok) throw new Error(data.message || 'Verwijderen mislukt');
                localStorage.removeItem(BOOKS_CACHE_KEY);
                location.reload();
            } catch (error) {
                showToast(error.message, 'error');
            }
        });
    });
}

function renderSearchDropdown(books) {
    const resultsDiv = document.getElementById('bookResults');
    const searchVal = document.getElementById('searchInput').value.trim();

    if (books.length === 0) {
        resultsDiv.innerHTML = '<div class="book-result empty">Geen boeken gevonden...</div>';
        resultsDiv.classList.add('visible');
        return;
    }

    resultsDiv.innerHTML = books.map(b =>
        `<div class="book-result" data-uuid="${esc(b.uuid)}">
            <div class="book-info"><span class="book-title">${esc(b.name)}</span><span class="book-genre">${esc(b.genre) || ''}${b.class_name || b.subject ? ' · ' + esc([b.class_name, b.subject].filter(Boolean).join(' · ')) : ''} ${CAN_SEE_CODE && b.code ? '(' + esc(b.code) + ')' : ''}</span></div>
            <span class="badge ${stateClass(b.state)}">${STATE_LABELS[b.state] || esc(b.state)}</span>
        </div>`
    ).join("");

    if (searchVal.length > 0) {
        resultsDiv.classList.add('visible');
    } else {
        resultsDiv.classList.remove('visible');
    }

    resultsDiv.querySelectorAll('.book-result[data-uuid]').forEach(el => {
        el.addEventListener('click', () => {
            window.location.href = `/books/${el.dataset.uuid}/`;
        });
    });
}

function populateNewBookGenre(genres) {
    const select = document.getElementById('newBookGenre');
    if (!select) return;
    select.innerHTML = '<option value="">Geen genre</option>';
    genres.forEach(g => {
        const opt = document.createElement('option');
        opt.value = g;
        opt.textContent = g;
        select.appendChild(opt);
    });
}

function populateEditBookGenre(genres) {
    const select = document.getElementById('editBookGenre');
    if (!select) return;
    select.innerHTML = '<option value="">Geen genre</option>';
    genres.forEach(g => {
        const opt = document.createElement('option');
        opt.value = g;
        opt.textContent = g;
        select.appendChild(opt);
    });
}

function filterBooks() {
    const q = document.getElementById('searchInput').value.toLowerCase();

    let filtered = allBooks.filter(b => {
        if (q && !(b.name || '').toLowerCase().includes(q) && !(b.code || '').toLowerCase().includes(q) && !(b.genre || '').toLowerCase().includes(q) && !(b.class_name || '').toLowerCase().includes(q) && !(b.subject || '').toLowerCase().includes(q)) return false;
        return true;
    });

    renderSearchDropdown(filtered);
    renderTable(filtered);
}

function updateReserveWarning(myActive, missed) {
    const warning = document.getElementById('reserveWarning');
    if (!reserveAllowed) {
        let reason = '';
        if (missed >= 5) {
            reason = `Je bent geblokkeerd omdat je ${missed} reserveringen hebt gemist. Vraag een beheerder om dit te resetten.`;
        } else if (myActive >= 5) {
            reason = `Je hebt het maximum van ${myActive} actieve reserveringen bereikt. Annuleer eerst een reservering.`;
        } else {
            reason = `Je kunt nu niet reserveren (${myActive} actief, ${missed} gemist).`;
        }
        warning.innerHTML = reason + ' Bekijk <a href="/reservations/">je reserveringen</a>.';
        warning.classList.remove('hidden');
    } else {
        warning.classList.add('hidden');
    }
}

function saveCache(data) {
    try {
        localStorage.setItem(BOOKS_CACHE_KEY, JSON.stringify({
            timestamp: Date.now(),
            books: data.books,
            genres: data.genres,
            reserve_allowed: data.reserve_allowed,
            my_active: data.my_active,
            missed: data.missed
        }));
    } catch (e) {}
}

function loadFromCache() {
    try {
        const raw = localStorage.getItem(BOOKS_CACHE_KEY);
        if (!raw) return null;
        const cached = JSON.parse(raw);
        if (Date.now() - cached.timestamp > BOOKS_CACHE_MAX_AGE) return null;
        return cached;
    } catch (e) {
        return null;
    }
}

async function fetchBooks() {
    try {
        const response = await fetch('/api/books/all');
        if (!response.ok) throw new Error();
        return await response.json();
    } catch (e) {
        return null;
    }
}

function applyData(data) {
    allBooks = data.books;
    allGenres = data.genres;
    reserveAllowed = data.reserve_allowed;
    populateNewBookGenre(data.genres);
    populateEditBookGenre(data.genres);
    updateReserveWarning(data.my_active, data.missed);
    filterBooks();
}

document.getElementById('searchInput').addEventListener('input', filterBooks);

document.addEventListener('click', (e) => {
    const search = document.getElementById('searchInput');
    const results = document.getElementById('bookResults');
    if (!search.contains(e.target) && !results.contains(e.target)) {
        results.classList.remove('visible');
    }
});

async function init() {
    const overlay = document.getElementById('loadingOverlay');
    const cached = loadFromCache();

    if (cached) {
        applyData(cached);
        overlay.classList.add('hidden');
    }

    const fresh = await fetchBooks();
    if (fresh) {
        applyData(fresh);
        saveCache(fresh);
    }

    if (!cached && !fresh) {
        overlay.innerHTML = '<p class="status-message error">Kon boeken niet laden. Probeer opnieuw.</p>';
    } else if (!cached) {
        overlay.classList.add('hidden');
    }
}

if (document.getElementById('newBookBtn')) {
    const newBookModal = document.getElementById('newBookModal');
    const editBookModal = document.getElementById('editBookModal');
    let editingBookUuid = null;

    document.getElementById('newBookBtn').addEventListener('click', () => {
        document.getElementById('newBookName').value = '';
        document.getElementById('newBookGenre').value = '';
        document.getElementById('newBookClass').value = '';
        document.getElementById('newBookSubject').value = '';
        document.getElementById('newBookStatus').className = 'status-message';
        document.getElementById('newBookStatus').textContent = '';
        const codeWrap = document.getElementById('newBookCodeWrap');
        if (BOOK_CODE_SYSTEM === 'custom') {
            codeWrap.style.display = 'block';
            document.getElementById('newBookCode').value = '';
        } else {
            codeWrap.style.display = 'none';
        }
        newBookModal.classList.remove('hidden');
        document.getElementById('newBookName').focus();
    });

    function closeNewBookModal() { newBookModal.classList.add('hidden'); }
    document.getElementById('newBookCancel').addEventListener('click', closeNewBookModal);
    newBookModal.addEventListener('click', (e) => { if (e.target === newBookModal) closeNewBookModal(); });

    document.getElementById('newBookSave').addEventListener('click', async () => {
        const statusEl = document.getElementById('newBookStatus');
        statusEl.className = 'status-message';
        statusEl.textContent = '';
        const payload = {
            name: document.getElementById('newBookName').value,
            genre: document.getElementById('newBookGenre').value,
            class_name: document.getElementById('newBookClass') ? document.getElementById('newBookClass').value : '',
            subject: document.getElementById('newBookSubject') ? document.getElementById('newBookSubject').value : ''
        };
        if (BOOK_CODE_SYSTEM === 'custom') {
            payload.code = document.getElementById('newBookCode').value;
        }
        try {
            const response = await fetch('/api/books', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify(payload)
            });
            const data = await response.json();
            if (!response.ok) throw new Error(data.message || 'Toevoegen mislukt');
            localStorage.removeItem(BOOKS_CACHE_KEY);
            location.reload();
        } catch (error) {
            statusEl.className = 'status-message error';
            statusEl.textContent = error.message;
        }
    });

    function openEditModal(uuid) {
        const book = allBooks.find(b => b.uuid === uuid);
        if (!book) return;
        editingBookUuid = uuid;
        document.getElementById('editBookName').value = book.name;
        document.getElementById('editBookGenre').value = book.genre || '';
        document.getElementById('editBookCode').value = book.code || '';
        if (document.getElementById('editBookClass')) document.getElementById('editBookClass').value = book.class_name || '';
        if (document.getElementById('editBookSubject')) document.getElementById('editBookSubject').value = book.subject || '';
        document.getElementById('editBookStatus').className = 'status-message';
        document.getElementById('editBookStatus').textContent = '';
        editBookModal.classList.remove('hidden');
        document.getElementById('editBookName').focus();
    }

    document.getElementById('editBookCancel').addEventListener('click', () => { editBookModal.classList.add('hidden'); });
    editBookModal.addEventListener('click', (e) => { if (e.target === editBookModal) editBookModal.classList.add('hidden'); });

    document.getElementById('editBookSave').addEventListener('click', async () => {
        const statusEl = document.getElementById('editBookStatus');
        statusEl.className = 'status-message';
        statusEl.textContent = '';
        try {
            const response = await fetch(`/api/books/${editingBookUuid}`, {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({
                    name: document.getElementById('editBookName').value,
                    genre: document.getElementById('editBookGenre').value,
                    code: document.getElementById('editBookCode').value,
                    class_name: document.getElementById('editBookClass') ? document.getElementById('editBookClass').value : '',
                    subject: document.getElementById('editBookSubject') ? document.getElementById('editBookSubject').value : ''
                })
            });
            const data = await response.json();
            if (!response.ok) throw new Error(data.message || 'Opslaan mislukt');
            localStorage.removeItem(BOOKS_CACHE_KEY);
            location.reload();
        } catch (error) {
            statusEl.className = 'status-message error';
            statusEl.textContent = error.message;
        }
    });

    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') { closeNewBookModal(); editBookModal.classList.add('hidden'); if (document.getElementById('exportModal')) document.getElementById('exportModal').classList.add('hidden'); }
    });

    const exportModal = document.getElementById('exportModal');
    if (exportModal && document.getElementById('exportBtn')) {
        document.getElementById('exportBtn').addEventListener('click', () => {
            const select = document.getElementById('exportGenre');
            if (select.options.length <= 1) {
                allGenres.forEach(g => {
                    const opt = document.createElement('option');
                    opt.value = g;
                    opt.textContent = g;
                    select.appendChild(opt);
                });
            }
            exportModal.classList.remove('hidden');
        });
        document.getElementById('exportCancel').addEventListener('click', () => exportModal.classList.add('hidden'));
        exportModal.addEventListener('click', (e) => { if (e.target === exportModal) exportModal.classList.add('hidden'); });

        function buildExportUrl(fmt) {
            const params = new URLSearchParams();
            document.querySelectorAll('.export-columns input:checked').forEach(cb => params.append('columns', cb.value));
            const genre = document.getElementById('exportGenre').value;
            const state = document.getElementById('exportState').value;
            if (genre) params.set('genre', genre);
            if (state) params.set('state', state);
            return `/export/books.${fmt}?${params.toString()}`;
        }
        document.getElementById('exportCsvBtn').addEventListener('click', () => { window.location.href = buildExportUrl('csv'); exportModal.classList.add('hidden'); });
        document.getElementById('exportJsonBtn').addEventListener('click', () => { window.location.href = buildExportUrl('json'); exportModal.classList.add('hidden'); });
    }
}

init();

async function refreshPageData(callback) {
    const fresh = await fetchBooks();
    if (fresh) {
        applyData(fresh);
        saveCache(fresh);
    }
    if (callback) callback();
}
