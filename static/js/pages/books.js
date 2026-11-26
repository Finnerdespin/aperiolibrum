const PAGE = document.currentScript;
const BOOKS_CACHE_KEY = 'aperioBooks_' + PAGE.dataset.library;
const BOOKS_CACHE_MAX_AGE = 5 * 60 * 1000;
const ROLE = PAGE.dataset.role;
const CAN_SEE_CODE = ROLE !== 'user';
const TRASH_SVG = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"></polyline><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path></svg>';
let allBooks = [];
let allGenres = [];
let allSubLibraries = [];
let subLibsLoaded = false;
let reserveAllowed = PAGE.dataset.reserveAllowed === 'true';
const ISBN_LOOKUP_ENABLED = PAGE.dataset.barcodeBridge === 'true';
let pendingIsbnBook = null;
let isbnLookupTimer = null;
let isbnLookupSeq = 0;

const STATE_LABELS = { available: 'Beschikbaar', reserved: 'Gereserveerd', loaned: 'Uitgeleend' };
const COLLECTION_LABELS = { active: 'Actief', damaged: 'Beschadigd', lost: 'Verloren', withdrawn: 'Afgeschreven' };

function esc(str) {
    return String(str === undefined || str === null ? '' : str).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
}

function stateClass(state) {
    const s = (state || '').toLowerCase();
    if (s === 'available') return 'badge-available';
    if (s === 'loaned') return 'badge-loaned';
    return 'badge-reserved';
}

function groupBooks(books) {
    const map = new Map();
    for (const b of books) {
        const key = (b.name || '').trim().toLowerCase();
        if (!map.has(key)) {
            map.set(key, {key, name: b.name, genre: b.genre, members: [], states: {available: 0, reserved: 0, loaned: 0}});
        }
        const g = map.get(key);
        g.members.push(b);
        const s = (b.state || '').toLowerCase();
        if (s in g.states) g.states[s] += 1;
    }
    const groups = [];
    for (const g of map.values()) {
        g.members.sort((a, b) => (b.state === 'available' ? 1 : 0) - (a.state === 'available' ? 1 : 0));
        g.primary = g.members.find(m => m.state === 'available') || g.members[0];
        g.total = g.members.length;
        groups.push(g);
    }
    return groups;
}

function groupStatusHtml(g) {
    const parts = [];
    if (g.states.available) parts.push(`<span class="badge badge-available">${g.states.available} beschikbaar</span>`);
    if (g.states.reserved) parts.push(`<span class="badge badge-reserved">${g.states.reserved} gereserveerd</span>`);
    if (g.states.loaned) parts.push(`<span class="badge badge-loaned">${g.states.loaned} uitgeleend</span>`);
    if (!parts.length) parts.push(`<span class="badge ${stateClass(g.primary.state)}">${STATE_LABELS[g.primary.state] || esc(g.primary.state)}</span>`);
    return parts.join(' ');
}

function groupSubLibHtml(g) {
    const names = [...new Set(g.members.map(m => m.sub_library_name || null))];
    return names.map(name => name
        ? `<span class="sublib-badge">${esc(name)}</span>`
        : '<span class="sublib-muted">Hoofdbib</span>'
    ).join(' ');
}

function groupHasAccess(g) {
    return g.members.some(m => m.can_access !== false);
}

function bookCollectionStatus(book) {
    return (book.collection_status || 'active').toLowerCase();
}

function groupCollectionHtml(g) {
    const statuses = [...new Set(g.members.map(bookCollectionStatus))];
    return statuses.map(cs => cs === 'active'
        ? '<span class="collection-muted">Actief</span>'
        : `<span class="badge badge-collection-${esc(cs)}">${esc(COLLECTION_LABELS[cs] || cs)}</span>`
    ).join(' ');
}

function currentCollectionFilter() {
    const select = document.getElementById('collectionFilter');
    return select ? select.value : '';
}

function matchesCollectionFilter(book) {
    const filter = currentCollectionFilter();
    return !filter || bookCollectionStatus(book) === filter;
}

function renderTable(groups) {
    const tbody = document.getElementById('booksBody');
    const countEl = document.getElementById('bookCount');
    const empty = document.getElementById('noBooks');
    const collectionHeader = document.getElementById('collectionHeader');

    if (groups.length === 0) {
        tbody.innerHTML = '';
        empty.classList.remove('hidden');
        countEl.classList.add('hidden');
        return;
    }

    empty.classList.add('hidden');
    countEl.classList.remove('hidden');
    const subLibHeader = document.getElementById('subLibHeader');
    if (subLibHeader) subLibHeader.classList.toggle('hidden', allSubLibraries.length === 0);
    const showCollection = !!collectionHeader && (!!currentCollectionFilter() || allBooks.some(b => bookCollectionStatus(b) !== 'active'));
    if (collectionHeader) collectionHeader.classList.toggle('hidden', !showCollection);
    const collectionCount = document.getElementById('collectionFilterCount');
    if (collectionCount) {
        const notActive = allBooks.filter(b => bookCollectionStatus(b) !== 'active').length;
        collectionCount.textContent = notActive ? `${notActive} boek${notActive === 1 ? '' : 'en'} niet actief` : '';
        collectionCount.classList.toggle('hidden', notActive === 0);
    }
    const totalCopies = groups.reduce((n, g) => n + g.total, 0);
    countEl.textContent = `${groups.length} titel${groups.length !== 1 ? 's' : ''} · ${totalCopies} boek${totalCopies !== 1 ? 'en' : ''}`;

    tbody.innerHTML = groups.map(g => {
        const p = g.primary;
        const subLibClass = allSubLibraries.length ? '' : ' hidden';
        let html = `<tr data-primary="${esc(p.uuid)}" style="cursor:pointer">`;
        if (CAN_SEE_CODE) {
            const codes = [...new Set(g.members.map(m => m.code || null))].filter(Boolean);
            html += `<td>${codes.length ? esc(codes.join(', ')) : '-'}</td>`;
        }
        html += `<td>${esc(g.name)}${g.total > 1 ? ` <span class="badge">${g.total} kopieën</span>` : ''}${groupHasAccess(g) ? '' : ' <span class="sublib-locked" title="Je hebt geen toegang tot deze deelbib">Geen toegang</span>'}</td>`;
        html += `<td>${esc(g.genre) || '-'}</td>`;
        html += `<td class="sub-lib-cell${subLibClass}">${groupSubLibHtml(g)}</td>`;
        html += `<td>${groupStatusHtml(g)}</td>`;
        if (collectionHeader) {
            html += `<td class="collection-cell${showCollection ? '' : ' hidden'}">${groupCollectionHtml(g)}</td>`;
        }
        if (ROLE in {'super_owner':1,'owner':1,'co-owner':1,'admin':1,'leerkracht':1}) {
            html += '<td class="cell-actions">';
            html += `<button class="edit-book-btn primary" data-uuid="${esc(p.uuid)}">Bewerken</button> `;
            if (ROLE in {'super_owner':1,'owner':1,'co-owner':1,'admin':1}) {
                html += `<button class="delete-book-btn danger icon-btn" title="Verwijderen" data-uuid="${esc(p.uuid)}">${TRASH_SVG}</button>`;
            }
            html += '</td>';
        }
        html += '</tr>';
        return html;
    }).join('');

    tbody.querySelectorAll('tr[data-primary]').forEach(row => {
        row.addEventListener('click', (e) => {
            if (e.target.closest('.edit-book-btn') || e.target.closest('.delete-book-btn')) return;
            window.location.href = `/books/${row.dataset.primary}/`;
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

function renderSearchDropdown(groups) {
    const resultsDiv = document.getElementById('bookResults');
    const searchVal = document.getElementById('searchInput').value.trim();

    if (groups.length === 0) {
        resultsDiv.innerHTML = '<div class="book-result empty">Geen boeken gevonden...</div>';
        resultsDiv.classList.add('visible');
        return;
    }

    resultsDiv.innerHTML = groups.map(g => {
        const p = g.primary;
        const stateLabel = g.total > 1 ? `${g.total} kopieën · ${STATE_LABELS[p.state] || p.state}` : (STATE_LABELS[p.state] || p.state);
        const subLibNames = [...new Set(g.members.map(m => m.sub_library_name).filter(Boolean))];
        return `<div class="book-result" data-primary="${esc(p.uuid)}">
            <div class="book-info"><span class="book-title">${esc(g.name)}${g.total > 1 ? ` <span class="badge">×${g.total}</span>` : ''}</span><span class="book-genre">${esc(g.genre) || ''} ${CAN_SEE_CODE && p.code ? '(' + esc(p.code) + ')' : ''}${subLibNames.length ? ' <span class="sublib-badge">' + esc(subLibNames.join(', ')) + '</span>' : ''}</span></div>
            <span class="badge ${stateClass(p.state)}">${esc(stateLabel)}</span>
        </div>`;
    }).join("");

    if (searchVal.length > 0) {
        resultsDiv.classList.add('visible');
    } else {
        resultsDiv.classList.remove('visible');
    }

    resultsDiv.querySelectorAll('.book-result[data-primary]').forEach(el => {
        el.addEventListener('click', () => {
            window.location.href = `/books/${el.dataset.primary}/`;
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

/* Leden zien alleen deelbibs waarin ze daadwerkelijk boeken kunnen lenen;
   anders lekt het filter namen van afgeschermde collecties en kies je een
   filter dat altijd een lege lijst geeft. */
function filterSubLibsForRole(list) {
    if (ROLE !== 'user') return list;
    return list.filter(item => allBooks.some(book =>
        String(book.sub_library_id || '') === String(item.id) && book.can_access !== false
    ));
}

function setSubLibFieldVisible(selectId, visible) {
    const select = document.getElementById(selectId);
    if (!select) return;
    select.classList.toggle('hidden', !visible);
    const label = document.querySelector('label[for="' + selectId + '"]');
    if (label) label.classList.toggle('hidden', !visible);
}

/* Alleen meesturen als de lijst echt geladen is: anders zou opslaan de
   deelbib van een boek wissen terwijl de gebruiker alleen de titel wijzigde. */
function appendSubLibId(formData, selectId) {
    if (!subLibsLoaded) return;
    const select = document.getElementById(selectId);
    if (!select) return;
    formData.append('sub_library_id', select.value);
}

function populateSubLibSelects(list) {
    const filter = document.getElementById('subLibFilter');
    if (filter) {
        const current = filter.value;
        filter.innerHTML = '<option value="">Alle boeken</option><option value="hoofdbib">Alleen hoofdbib</option>';
        filterSubLibsForRole(list).forEach(item => {
            const opt = document.createElement('option');
            opt.value = 'id:' + item.id;
            opt.textContent = item.name;
            filter.appendChild(opt);
        });
        filter.value = current;
    }

    ['newBookSubLib', 'editBookSubLib'].forEach(id => {
        const select = document.getElementById(id);
        if (!select) return;
        const current = select.value;
        select.innerHTML = '<option value="">Hoofdbib (geen deelbib)</option>';
        list.forEach(item => {
            const opt = document.createElement('option');
            opt.value = String(item.id);
            opt.textContent = item.name;
            select.appendChild(opt);
        });
        select.value = current;
        setSubLibFieldVisible(id, list.length > 0);
    });

    const row = document.getElementById('subLibFilterRow');
    if (row) row.classList.toggle('hidden', list.length === 0);
}

function currentSubLibFilter() {
    const select = document.getElementById('subLibFilter');
    return select ? select.value : '';
}

function matchesSubLibFilter(book) {
    const filter = currentSubLibFilter();
    if (!filter) return true;
    if (filter === 'hoofdbib') return !book.sub_library_id;
    return String(book.sub_library_id || '') === filter.slice(3);
}

function filterBooks() {
    const q = document.getElementById('searchInput').value.toLowerCase();

    let filtered = allBooks.filter(b => {
        if (!matchesSubLibFilter(b)) return false;
        if (!matchesCollectionFilter(b)) return false;
        if (q && !(b.name || '').toLowerCase().includes(q) && !(b.code || '').toLowerCase().includes(q) && !(b.genre || '').toLowerCase().includes(q) && !(b.sub_library_name || '').toLowerCase().includes(q)) return false;
        return true;
    });

    const groups = groupBooks(filtered);
    renderSearchDropdown(groups);
    renderTable(groups);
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

async function fetchSubLibraries() {
    try {
        const response = await fetch('/api/sublibraries');
        if (!response.ok) throw new Error();
        return await response.json();
    } catch (e) {
        return null;
    }
}

function applyData(data) {
    // Leden zien geen niet-actieve boeken: die kunnen ze toch niet lenen of reserveren.
    allBooks = ROLE === 'user'
        ? (data.books || []).filter(b => bookCollectionStatus(b) === 'active')
        : data.books;
    allGenres = data.genres;
    reserveAllowed = data.reserve_allowed;
    populateNewBookGenre(data.genres);
    populateEditBookGenre(data.genres);
    updateReserveWarning(data.my_active, data.missed);
    filterBooks();
}

document.getElementById('searchInput').addEventListener('input', filterBooks);

const subLibFilter = document.getElementById('subLibFilter');
if (subLibFilter) subLibFilter.addEventListener('change', filterBooks);

const collectionFilter = document.getElementById('collectionFilter');
if (collectionFilter) collectionFilter.addEventListener('change', filterBooks);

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

    const subLibData = await fetchSubLibraries();
    if (subLibData) {
        subLibsLoaded = true;
        allSubLibraries = subLibData.sub_libraries || [];
        populateSubLibSelects(allSubLibraries);
        filterBooks();
    } else {
        // Zonder lijst geen deelbib-veld tonen: het veld zou "Hoofdbib" suggereren
        // en bij opslaan de bestaande deelbib van een boek wissen.
        setSubLibFieldVisible('newBookSubLib', false);
        setSubLibFieldVisible('editBookSubLib', false);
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
    let lastRecommendedCode = null;

    /* ── ISBN-lookup via de barcode-bridge (alleen na bevestiging invullen) ── */
    function isbnLookupStatus(message, kind) {
        const el = document.getElementById('isbnLookupStatus');
        if (!el) return;
        el.className = 'status-message' + (kind ? ' ' + kind : '');
        el.textContent = message || '';
    }

    function hideIsbnConfirm() {
        const card = document.getElementById('isbnConfirmCard');
        if (card) card.classList.add('hidden');
    }

    function clearIsbnLookup() {
        pendingIsbnBook = null;
        const token = document.getElementById('newBookCoverToken');
        if (token) token.value = '';
        hideIsbnConfirm();
        isbnLookupStatus('');
    }

    function isValidIsbn(value) {
        const bare = String(value || '').replace(/[^0-9Xx]/g, '');
        return bare.length === 10 || bare.length === 13;
    }

    function showIsbnConfirm(book, fallbackIsbn) {
        const card = document.getElementById('isbnConfirmCard');
        if (!card) return;
        const cover = document.getElementById('isbnConfirmCover');
        if (cover) {
            if (book.cover) {
                cover.src = book.cover;
                cover.classList.remove('hidden');
            } else {
                cover.removeAttribute('src');
                cover.classList.add('hidden');
            }
        }
        const title = document.getElementById('isbnConfirmTitle');
        if (title) title.textContent = book.title || 'Onbekende titel';
        const author = document.getElementById('isbnConfirmAuthor');
        if (author) author.textContent = book.author || '';
        const link = document.getElementById('isbnConfirmLink');
        if (link) {
            if (book.link) {
                link.href = book.link;
                link.classList.remove('hidden');
            } else {
                link.href = '#';
                link.classList.add('hidden');
            }
        }
        card.dataset.isbn = book.isbn || fallbackIsbn || '';
        card.classList.remove('hidden');
        isbnLookupStatus('Controleer de gevonden gegevens en bevestig.', 'ok');
    }

    function scheduleIsbnLookup(value) {
        if (!ISBN_LOOKUP_ENABLED) return;
        clearTimeout(isbnLookupTimer);
        const isbn = String(value || '').trim();
        if (!isValidIsbn(isbn)) {
            clearIsbnLookup();
            return;
        }
        isbnLookupTimer = setTimeout(() => lookupIsbn(isbn), 450);
    }

    async function lookupIsbn(rawIsbn) {
        if (!ISBN_LOOKUP_ENABLED) return;
        const isbn = String(rawIsbn || '').trim();
        const seq = ++isbnLookupSeq;
        isbnLookupStatus('Boekgegevens opzoeken...');
        try {
            const response = await fetch('/api/isbn/lookup?isbn=' + encodeURIComponent(isbn));
            const data = await response.json().catch(() => ({}));
            if (seq !== isbnLookupSeq) return;
            if (!response.ok || !data.book) {
                pendingIsbnBook = null;
                hideIsbnConfirm();
                const token = document.getElementById('newBookCoverToken');
                if (token) token.value = '';
                isbnLookupStatus(data.message || 'Geen boek gevonden voor dit ISBN.', 'error');
                return;
            }
            pendingIsbnBook = data.book;
            showIsbnConfirm(data.book, isbn);
        } catch (error) {
            if (seq === isbnLookupSeq) isbnLookupStatus('Kon de boekgegevens niet opzoeken.', 'error');
        }
    }

    function useIsbnBook() {
        if (!pendingIsbnBook) return;
        const book = pendingIsbnBook;
        const card = document.getElementById('isbnConfirmCard');
        document.getElementById('newBookName').value = book.title || '';
        document.getElementById('newBookIsbn').value = book.isbn || (card && card.dataset.isbn) || '';
        const token = document.getElementById('newBookCoverToken');
        if (token) token.value = book.cover_token || '';
        hideIsbnConfirm();
        isbnLookupStatus('Gegevens ingevuld. Controleer en voeg het boek toe.', 'ok');
        refreshBookCodeSuggestion();
    }

    /* Aangeroepen door barcode_receiver.js via data-callback. */
    window.onBarcodeScan = function (text) {
        if (!ISBN_LOOKUP_ENABLED || !document.getElementById('newBookBtn')) return;
        const modal = document.getElementById('newBookModal');
        if (modal && modal.classList.contains('hidden')) document.getElementById('newBookBtn').click();
        const isbnInput = document.getElementById('newBookIsbn');
        if (!isbnInput) return;
        isbnInput.value = String(text || '').trim();
        scheduleIsbnLookup(isbnInput.value);
    };

    async function refreshBookCodeSuggestion() {
        const codeInput = document.getElementById('newBookCode');
        if (!codeInput) return;
        try {
            const response = await fetch('/api/books/suggest-code?name=' + encodeURIComponent(document.getElementById('newBookName').value) + '&genre=' + encodeURIComponent(document.getElementById('newBookGenre').value));
            if (!response.ok) return;
            const data = await response.json();
            const code = data.code || '';
            if (codeInput.value === '' || codeInput.value === lastRecommendedCode) {
                codeInput.value = code;
            }
            lastRecommendedCode = code;
        } catch (e) {}
    }

    function resetNewBookForm(message) {
        document.getElementById('newBookName').value = '';
        document.getElementById('newBookGenre').value = '';
        document.getElementById('newBookSubLib').value = '';
        document.getElementById('newBookIsbn').value = '';
        document.getElementById('newBookCover').value = '';
        clearTimeout(isbnLookupTimer);
        isbnLookupSeq += 1;
        clearIsbnLookup();
        const codeInput = document.getElementById('newBookCode');
        codeInput.value = '';
        lastRecommendedCode = null;
        const statusEl = document.getElementById('newBookStatus');
        statusEl.className = message ? 'status-message success' : 'status-message';
        statusEl.textContent = message || '';
        refreshBookCodeSuggestion();
        document.getElementById('newBookName').focus();
    }

    document.getElementById('newBookBtn').addEventListener('click', () => {
        newBookModal.classList.remove('hidden');
        resetNewBookForm();
    });

    document.getElementById('newBookName').addEventListener('input', () => { refreshBookCodeSuggestion(); });
    document.getElementById('newBookGenre').addEventListener('change', () => { refreshBookCodeSuggestion(); });
    document.getElementById('newBookIsbn').addEventListener('input', (e) => { scheduleIsbnLookup(e.target.value); });

    const isbnConfirmUse = document.getElementById('isbnConfirmUse');
    if (isbnConfirmUse) isbnConfirmUse.addEventListener('click', useIsbnBook);
    const isbnConfirmCancel = document.getElementById('isbnConfirmCancel');
    if (isbnConfirmCancel) isbnConfirmCancel.addEventListener('click', () => {
        pendingIsbnBook = null;
        const token = document.getElementById('newBookCoverToken');
        if (token) token.value = '';
        hideIsbnConfirm();
        isbnLookupStatus('');
    });

    function closeNewBookModal() { newBookModal.classList.add('hidden'); }
    document.getElementById('newBookCancel').addEventListener('click', closeNewBookModal);
    newBookModal.addEventListener('click', (e) => { if (e.target === newBookModal) closeNewBookModal(); });

    let isSavingBook = false;
    const keepOpenToggle = document.getElementById('newBookKeepOpen');
    const KEEP_OPEN_KEY = 'aperioNewBookKeepOpen';
    try { keepOpenToggle.checked = localStorage.getItem(KEEP_OPEN_KEY) === '1'; } catch (e) {}
    keepOpenToggle.addEventListener('change', () => {
        try {
            if (keepOpenToggle.checked) localStorage.setItem(KEEP_OPEN_KEY, '1');
            else localStorage.removeItem(KEEP_OPEN_KEY);
        } catch (e) {}
    });

    async function submitNewBook(keepOpen) {
        if (isSavingBook) return;
        const statusEl = document.getElementById('newBookStatus');
        const saveBtn = document.getElementById('newBookSave');
        const name = document.getElementById('newBookName').value.trim();
        statusEl.className = 'status-message';
        statusEl.textContent = '';
        const formData = new FormData();
        formData.append('name', name);
        formData.append('genre', document.getElementById('newBookGenre').value);
        appendSubLibId(formData, 'newBookSubLib');
        formData.append('code', document.getElementById('newBookCode').value);
        formData.append('isbn', document.getElementById('newBookIsbn').value);
        const coverToken = document.getElementById('newBookCoverToken');
        formData.append('cover_token', coverToken ? coverToken.value.trim() : '');
        const coverInput = document.getElementById('newBookCover');
        if (coverInput && coverInput.files && coverInput.files[0]) {
            formData.append('cover', coverInput.files[0]);
        }
        isSavingBook = true;
        keepOpenToggle.disabled = true;
        if (window.setButtonLoading) window.setButtonLoading(saveBtn, true);
        try {
            const response = await fetch('/api/books', {
                method: 'POST',
                body: formData
            });
            const data = await response.json();
            if (!response.ok) throw new Error(data.message || 'Toevoegen mislukt');
            if (!keepOpen) {
                localStorage.removeItem(BOOKS_CACHE_KEY);
                location.reload();
                return;
            }
            resetNewBookForm(`"${name}" toegevoegd. Je kunt direct het volgende boek invoeren.`);
            const fresh = await fetchBooks();
            if (fresh) {
                applyData(fresh);
                saveCache(fresh);
            }
        } catch (error) {
            statusEl.className = 'status-message error';
            statusEl.textContent = error.message;
        } finally {
            isSavingBook = false;
            keepOpenToggle.disabled = false;
            if (window.setButtonLoading) window.setButtonLoading(saveBtn, false);
        }
    }

    document.getElementById('newBookSave').addEventListener('click', () => { submitNewBook(keepOpenToggle.checked); });

    function openEditModal(uuid) {
        const book = allBooks.find(b => b.uuid === uuid);
        if (!book) return;
        editingBookUuid = uuid;
        document.getElementById('editBookName').value = book.name;
        document.getElementById('editBookIsbn').value = book.isbn || '';
        document.getElementById('editBookCover').value = '';
        document.getElementById('editBookGenre').value = book.genre || '';
        document.getElementById('editBookSubLib').value = book.sub_library_id ? String(book.sub_library_id) : '';
        document.getElementById('editBookCode').value = book.code || '';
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
        const formData = new FormData();
        formData.append('name', document.getElementById('editBookName').value);
        formData.append('genre', document.getElementById('editBookGenre').value);
        appendSubLibId(formData, 'editBookSubLib');
        formData.append('code', document.getElementById('editBookCode').value);
        formData.append('isbn', document.getElementById('editBookIsbn').value);
        const coverInput = document.getElementById('editBookCover');
        if (coverInput && coverInput.files && coverInput.files[0]) {
            formData.append('cover', coverInput.files[0]);
        }
        try {
            const response = await fetch(`/api/books/${editingBookUuid}`, {
                method: 'POST',
                body: formData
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
            const exportCollection = document.getElementById('exportCollection');
            if (exportCollection) exportCollection.value = currentCollectionFilter();
            exportModal.classList.remove('hidden');
        });
        document.getElementById('exportCancel').addEventListener('click', () => exportModal.classList.add('hidden'));
        exportModal.addEventListener('click', (e) => { if (e.target === exportModal) exportModal.classList.add('hidden'); });

        function buildExportUrl(fmt) {
            const params = new URLSearchParams();
            document.querySelectorAll('.export-columns input:checked').forEach(cb => params.append('columns', cb.value));
            const genre = document.getElementById('exportGenre').value;
            const state = document.getElementById('exportState').value;
            const collectionSelect = document.getElementById('exportCollection');
            const collection = collectionSelect ? collectionSelect.value : '';
            if (genre) params.set('genre', genre);
            if (state) params.set('state', state);
            if (collection) params.set('collection_status', collection);
            return `/export/books.${fmt}?${params.toString()}`;
        }
        document.getElementById('exportCsvBtn').addEventListener('click', () => { window.location.href = buildExportUrl('csv'); exportModal.classList.add('hidden'); });
        document.getElementById('exportJsonBtn').addEventListener('click', () => { window.location.href = buildExportUrl('json'); exportModal.classList.add('hidden'); });
        document.getElementById('exportPdfBtn').addEventListener('click', () => { window.location.href = buildExportUrl('pdf'); exportModal.classList.add('hidden'); });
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
