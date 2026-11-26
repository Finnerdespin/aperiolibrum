const DATA = JSON.parse(document.getElementById('lend-data').textContent);
const BOOKS_DATA = DATA.books.map(b => ({uuid: b.uuid, name: b.name, code: b.code || ''}));
const USERS_DATA = DATA.users.map(u => ({uuid: u.uuid, name: u.name}));
const SELF_DATA = document.getElementById('lend-self') ? JSON.parse(document.getElementById('lend-self').textContent) : null;

let selectedBook = null;
let selectedUser = null;

const due = document.getElementById('loan-due');
const d = new Date();
d.setDate(d.getDate() + (window.DEFAULT_LOAN_DAYS || 21));
due.value = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;

if (SELF_DATA) {
    selectedUser = {uuid: SELF_DATA.uuid, name: SELF_DATA.name};
} else {
    setupAutocomplete(
        document.getElementById('loan-user-search'),
        document.getElementById('loan-user-results'),
        USERS_DATA,
        (item) => {
            selectedUser = item;
            const el = document.getElementById('loan-user-selected');
            if (item) { el.textContent = item.name; el.className = 'status-message ok'; }
            else { el.textContent = ''; el.className = 'status-message'; }
        },
        (typedName) => {
            if (!typedName || !typedName.includes(' ')) return null;
            const btn = document.createElement('div');
            btn.className = 'autocomplete-item create';
            btn.textContent = `+ Voeg gebruiker '${typedName}' toe`;
            btn.addEventListener('click', async () => {
                if (btn.dataset.busy) return;
                btn.dataset.busy = '1';
                const statusEl = document.getElementById('loan-user-selected');
                try {
                    const response = await fetch('/api/users/quick-add', {
                        method: 'POST',
                        headers: {'Content-Type': 'application/json'},
                        body: JSON.stringify({name: typedName})
                    });
                    const data = await response.json();
                    if (!response.ok) throw new Error(data.message || 'Aanmaken van gebruiker mislukt');
                    USERS_DATA.push({uuid: data.uuid, name: data.name});
                    selectedUser = {uuid: data.uuid, name: data.name};
                    document.getElementById('loan-user-search').value = data.name;
                    statusEl.textContent = `${data.message}: ${data.name}`;
                    statusEl.className = 'status-message ok';
                } catch (error) {
                    statusEl.textContent = error.message;
                    statusEl.className = 'status-message error';
                } finally {
                    delete btn.dataset.busy;
                }
                document.getElementById('loan-user-results').classList.remove('visible');
            });
            return btn;
        }
    );
}

// Auto-select boek vanuit ?book=<uuid> query-param (bv. via QR-code)
const urlParams = new URLSearchParams(window.location.search);
const preBookUuid = urlParams.get('book');
if (preBookUuid) {
    const preBook = BOOKS_DATA.find(b => b.uuid === preBookUuid);
    if (preBook) {
        selectedBook = preBook;
        const el = document.getElementById('loan-book-selected');
        if (el) { el.textContent = preBook.name; el.className = 'status-message ok'; }
        const search = document.getElementById('loan-book-search');
        if (search) search.value = preBook.name;
    }
}

setupAutocomplete(
    document.getElementById('loan-book-search'),
    document.getElementById('loan-book-results'),
    BOOKS_DATA,
    (item) => {
        selectedBook = item;
        const el = document.getElementById('loan-book-selected');
        if (item) { el.textContent = item.name; el.className = 'status-message ok'; }
        else { el.textContent = ''; el.className = 'status-message'; }
    }
);

document.getElementById('loanSave').addEventListener('click', async () => {
    const statusEl = document.getElementById('loanStatus');
    statusEl.className = 'status-message';
    statusEl.textContent = '';

    if (!selectedBook) { statusEl.className = 'status-message error'; statusEl.textContent = 'Kies een boek.'; return; }
    if (!selectedUser) { statusEl.className = 'status-message error'; statusEl.textContent = 'Kies een lener.'; return; }

    const payload = {book_uuid: selectedBook.uuid, user_uuid: selectedUser.uuid, due_date: due.value};
    if (SELF_DATA) {
        const className = document.getElementById('loan-class') ? document.getElementById('loan-class').value.trim() : '';
        const subject = document.getElementById('loan-subject') ? document.getElementById('loan-subject').value.trim() : '';
        if (!className || !subject) {
            statusEl.className = 'status-message error';
            statusEl.textContent = 'Klas en vak zijn verplicht.';
            return;
        }
        payload.class_name = className;
        payload.subject = subject;
    }

    try {
        const response = await fetch('/api/loans', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify(payload)
        });
        const data = await response.json();
        if (!response.ok) throw new Error(data.message || 'Uitlenen mislukt');
        statusEl.className = 'status-message ok';
        statusEl.textContent = data.message;
        setTimeout(() => window.location.href = '/loans/', 800);
    } catch (error) {
        statusEl.className = 'status-message error';
        statusEl.textContent = error.message;
    }
});
