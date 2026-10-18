(function () {
    const dataEl = document.getElementById('friends-data');
    const data = dataEl ? JSON.parse(dataEl.textContent) : {members: [], friends: [], recommend_blocked: false};

    let selectedMember = null;
    let selectedBook = null;

    async function send(url, options) {
        const opts = Object.assign({method: 'POST', headers: {'Content-Type': 'application/json'}}, options || {});
        const response = await fetch(url, opts);
        let payload = {};
        try {
            payload = await response.json();
        } catch (e) {
            payload = {};
        }
        if (!response.ok) throw new Error(payload.message || 'Actie mislukt');
        return payload;
    }

    // --- Vriend toevoegen -------------------------------------------------
    const searchInput = document.getElementById('friend-search');
    const searchResults = document.getElementById('friend-search-results');
    const selectedEl = document.getElementById('friend-selected');

    if (searchInput && searchResults) {
        setupAutocomplete(searchInput, searchResults, data.members, (item) => {
            selectedMember = item;
            selectedEl.className = 'status-message';
            selectedEl.textContent = item ? 'Gekozen: ' + item.name : '';
        });
    }

    const requestBtn = document.getElementById('friend-request-btn');
    if (requestBtn) {
        requestBtn.addEventListener('click', async () => {
            const statusEl = document.getElementById('friend-status');
            statusEl.className = 'status-message';
            statusEl.textContent = '';
            if (!selectedMember) {
                statusEl.className = 'status-message error';
                statusEl.textContent = 'Kies eerst een lid.';
                return;
            }
            try {
                await send('/api/friends/request', {
                    method: 'POST',
                    body: JSON.stringify({receiver_uuid: selectedMember.uuid})
                });
                location.reload();
            } catch (error) {
                statusEl.className = 'status-message error';
                statusEl.textContent = error.message;
            }
        });
    }

    // --- Verzoeken aanvaarden/weigeren -----------------------------------
    document.querySelectorAll('.request-accept-btn').forEach(button => {
        button.addEventListener('click', async () => {
            try {
                await send(`/api/friends/request/${button.dataset.id}/accept`);
                location.reload();
            } catch (error) {
                showToast(error.message, 'error');
            }
        });
    });

    document.querySelectorAll('.request-decline-btn').forEach(button => {
        button.addEventListener('click', async () => {
            try {
                await send(`/api/friends/request/${button.dataset.id}/decline`);
                location.reload();
            } catch (error) {
                showToast(error.message, 'error');
            }
        });
    });

    // --- Vriend verwijderen ----------------------------------------------
    document.querySelectorAll('.friend-remove-btn').forEach(button => {
        button.addEventListener('click', async () => {
            if (!confirm(`Vriendschap met ${button.dataset.name} beëindigen?`)) return;
            try {
                await send(`/api/friends/${button.dataset.uuid}`, {method: 'DELETE'});
                location.reload();
            } catch (error) {
                showToast(error.message, 'error');
            }
        });
    });

    // --- Aanbeveling als gelezen markeren --------------------------------
    document.querySelectorAll('.recommendation-read-btn').forEach(button => {
        button.addEventListener('click', async () => {
            try {
                await send(`/api/friends/recommendation/${button.dataset.id}/read`);
                location.reload();
            } catch (error) {
                showToast(error.message, 'error');
            }
        });
    });

    // --- Boek aanbevelen --------------------------------------------------
    const modal = document.getElementById('recommendModal');
    const bookInput = document.getElementById('recommend-book-search');
    const bookResults = document.getElementById('recommend-book-results');
    const bookSelectedEl = document.getElementById('recommend-book-selected');

    function closeModal() {
        modal.classList.add('hidden');
    }

    function openRecommendModal(friendUuid, friendName) {
        selectedBook = null;
        const statusEl = document.getElementById('recommend-status');
        document.getElementById('recommendTo').textContent = 'Aan: ' + friendName;
        document.getElementById('recommendTo').dataset.uuid = friendUuid;
        bookInput.value = '';
        bookResults.innerHTML = '';
        bookResults.classList.remove('visible');
        bookSelectedEl.textContent = '';
        document.getElementById('recommend-note').value = '';
        statusEl.className = 'status-message';
        statusEl.textContent = '';
        if (data.recommend_blocked) {
            statusEl.className = 'status-message error';
            statusEl.textContent = 'Je kunt geen boeken meer aanbevelen.';
        }
        modal.classList.remove('hidden');
        bookInput.focus();
    }

    document.querySelectorAll('.friend-recommend-btn').forEach(button => {
        button.addEventListener('click', () => openRecommendModal(button.dataset.uuid, button.dataset.name));
    });

    if (document.getElementById('recommend-cancel')) {
        document.getElementById('recommend-cancel').addEventListener('click', closeModal);
    }
    if (modal) {
        modal.addEventListener('click', (event) => {
            if (event.target === modal) closeModal();
        });
    }
    document.addEventListener('keydown', (event) => {
        if (event.key === 'Escape' && modal && !modal.classList.contains('hidden')) closeModal();
    });

    // Boekzoeken gaat via de API (de catalogus kan groot zijn), dus hier een
    // eigen debounced autocomplete in plaats van setupAutocomplete.
    let bookTimer;
    if (bookInput) {
        bookInput.addEventListener('input', () => {
            clearTimeout(bookTimer);
            const query = bookInput.value.trim();
            if (query.length < 2) {
                bookResults.innerHTML = '';
                bookResults.classList.remove('visible');
                return;
            }
            bookTimer = setTimeout(async () => {
                try {
                    const response = await fetch('/api/friends/search-books?q=' + encodeURIComponent(query));
                    const payload = await response.json();
                    const books = payload.books || [];
                    if (books.length === 0) {
                        bookResults.innerHTML = '<div class="autocomplete-item empty">Geen resultaten</div>';
                    } else {
                        bookResults.innerHTML = books.map(book =>
                            `<div class="autocomplete-item" data-uuid="${esc(book.uuid)}" data-name="${esc(book.name)}">${esc(book.name)}${book.code ? ' (' + esc(book.code) + ')' : ''}</div>`
                        ).join('');
                        bookResults.querySelectorAll('.autocomplete-item[data-uuid]').forEach(item => {
                            item.addEventListener('click', () => {
                                selectedBook = {uuid: item.dataset.uuid, name: item.dataset.name};
                                bookInput.value = item.dataset.name;
                                bookResults.classList.remove('visible');
                                bookSelectedEl.className = 'status-message';
                                bookSelectedEl.textContent = 'Gekozen: ' + item.dataset.name;
                            });
                        });
                    }
                    bookResults.classList.add('visible');
                } catch (error) {
                    bookResults.classList.remove('visible');
                }
            }, 200);
        });
    }

    if (document.getElementById('recommend-save')) {
        document.getElementById('recommend-save').addEventListener('click', async () => {
            const statusEl = document.getElementById('recommend-status');
            statusEl.className = 'status-message';
            statusEl.textContent = '';
            if (data.recommend_blocked) {
                statusEl.className = 'status-message error';
                statusEl.textContent = 'Je kunt geen boeken meer aanbevelen.';
                return;
            }
            if (!selectedBook) {
                statusEl.className = 'status-message error';
                statusEl.textContent = 'Kies eerst een boek.';
                return;
            }
            try {
                await send('/api/friends/recommend', {
                    method: 'POST',
                    body: JSON.stringify({
                        receiver_uuid: document.getElementById('recommendTo').dataset.uuid,
                        book_uuid: selectedBook.uuid,
                        note: document.getElementById('recommend-note').value
                    })
                });
                location.reload();
            } catch (error) {
                statusEl.className = 'status-message error';
                statusEl.textContent = error.message;
            }
        });
    }
})();
