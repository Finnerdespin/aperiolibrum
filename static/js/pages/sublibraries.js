/* Beheer van deelbibs: lijst, aanmaken/bewerken/verwijderen en ledentoegang. */

let subLibraries = [];
let editingSubLibId = null;
let membersSubLibId = null;
let memberSearchTimer = null;

function subLibEsc(str) {
    return String(str === undefined || str === null ? '' : str).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
}

function subLibOpen(modal) {
    modal.classList.remove('hidden');
}

function subLibClose(modal) {
    modal.classList.add('hidden');
}

async function subLibApi(url, options) {
    const response = await fetch(url, options);
    let data = {};
    try {
        data = await response.json();
    } catch (e) {}
    if (!response.ok) throw new Error(data.message || 'Er ging iets mis');
    return data;
}

function subLibSetStatus(element, message, isError) {
    element.className = isError ? 'status-message error' : 'status-message';
    element.textContent = message || '';
}

function renderSubLibTable() {
    const tbody = document.getElementById('subLibsBody');
    const empty = document.getElementById('subLibsEmpty');
    const query = (document.getElementById('subLibSearch').value || '').trim().toLowerCase();

    const rows = subLibraries.filter(item => {
        if (!query) return true;
        return (item.name || '').toLowerCase().includes(query) || (item.description || '').toLowerCase().includes(query);
    });

    if (rows.length === 0) {
        tbody.innerHTML = '';
        empty.textContent = subLibraries.length === 0
            ? 'Nog geen deelbibs. Maak er een aan om boeken per doelgroep af te schermen.'
            : 'Geen deelbib gevonden voor deze zoekopdracht.';
        empty.classList.remove('hidden');
        return;
    }

    empty.classList.add('hidden');
    tbody.innerHTML = rows.map(item => `
        <tr data-id="${item.id}">
            <td class="sublib-name-cell">
                <span class="sublib-badge">${subLibEsc(item.name)}</span>
            </td>
            <td>${item.description ? subLibEsc(item.description) : '<span class="sublib-muted">-</span>'}</td>
            <td>${item.book_count}</td>
            <td>${item.member_count}</td>
            <td class="cell-actions">
                <button class="sublib-members-btn primary" data-id="${item.id}">Leden</button>
                <button class="sublib-edit-btn" data-id="${item.id}">Bewerken</button>
                <button class="sublib-delete-btn danger" data-id="${item.id}">Verwijderen</button>
            </td>
        </tr>
    `).join('');

    tbody.querySelectorAll('.sublib-members-btn').forEach(btn => {
        btn.addEventListener('click', () => openMembersModal(Number(btn.dataset.id)));
    });
    tbody.querySelectorAll('.sublib-edit-btn').forEach(btn => {
        btn.addEventListener('click', () => openEditModal(Number(btn.dataset.id)));
    });
    tbody.querySelectorAll('.sublib-delete-btn').forEach(btn => {
        btn.addEventListener('click', () => deleteSubLib(Number(btn.dataset.id)));
    });
}

async function loadSubLibraries() {
    const errorEl = document.getElementById('subLibsError');
    errorEl.classList.add('hidden');
    try {
        const data = await subLibApi('/api/sublibraries');
        subLibraries = data.sub_libraries || [];
        renderSubLibTable();
    } catch (error) {
        errorEl.textContent = 'Kon de deelbibs niet laden: ' + error.message;
        errorEl.classList.remove('hidden');
        document.getElementById('subLibsBody').innerHTML = '';
    }
}

const newSubLibModal = document.getElementById('newSubLibModal');
const editSubLibModal = document.getElementById('editSubLibModal');
const membersSubLibModal = document.getElementById('membersSubLibModal');

document.getElementById('newSubLibBtn').addEventListener('click', () => {
    document.getElementById('newSubLibName').value = '';
    document.getElementById('newSubLibDescription').value = '';
    subLibSetStatus(document.getElementById('newSubLibStatus'), '');
    subLibOpen(newSubLibModal);
    document.getElementById('newSubLibName').focus();
});

document.getElementById('newSubLibCancel').addEventListener('click', () => subLibClose(newSubLibModal));
document.getElementById('editSubLibCancel').addEventListener('click', () => subLibClose(editSubLibModal));
document.getElementById('membersSubLibClose').addEventListener('click', () => subLibClose(membersSubLibModal));

[newSubLibModal, editSubLibModal, membersSubLibModal].forEach(modal => {
    modal.addEventListener('click', (event) => {
        if (event.target === modal) subLibClose(modal);
    });
});

document.addEventListener('keydown', (event) => {
    if (event.key !== 'Escape') return;
    subLibClose(newSubLibModal);
    subLibClose(editSubLibModal);
    subLibClose(membersSubLibModal);
});

document.getElementById('subLibSearch').addEventListener('input', renderSubLibTable);

document.getElementById('newSubLibSave').addEventListener('click', async () => {
    const statusEl = document.getElementById('newSubLibStatus');
    const name = document.getElementById('newSubLibName').value.trim();
    subLibSetStatus(statusEl, '');
    if (!name) {
        subLibSetStatus(statusEl, 'Naam is verplicht.', true);
        return;
    }
    const button = document.getElementById('newSubLibSave');
    if (window.setButtonLoading) window.setButtonLoading(button, true);
    try {
        await subLibApi('/api/sublibraries', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({
                name: name,
                description: document.getElementById('newSubLibDescription').value.trim()
            })
        });
        subLibClose(newSubLibModal);
        showToast('Deelbib aangemaakt', 'success');
        await loadSubLibraries();
    } catch (error) {
        subLibSetStatus(statusEl, error.message, true);
    } finally {
        if (window.setButtonLoading) window.setButtonLoading(button, false);
    }
});

function openEditModal(id) {
    const item = subLibraries.find(entry => entry.id === id);
    if (!item) return;
    editingSubLibId = id;
    document.getElementById('editSubLibName').value = item.name || '';
    document.getElementById('editSubLibDescription').value = item.description || '';
    subLibSetStatus(document.getElementById('editSubLibStatus'), '');
    subLibOpen(editSubLibModal);
    document.getElementById('editSubLibName').focus();
}

document.getElementById('editSubLibSave').addEventListener('click', async () => {
    const statusEl = document.getElementById('editSubLibStatus');
    const name = document.getElementById('editSubLibName').value.trim();
    subLibSetStatus(statusEl, '');
    if (!name) {
        subLibSetStatus(statusEl, 'Naam is verplicht.', true);
        return;
    }
    const button = document.getElementById('editSubLibSave');
    if (window.setButtonLoading) window.setButtonLoading(button, true);
    try {
        await subLibApi(`/api/sublibraries/${editingSubLibId}`, {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({
                name: name,
                description: document.getElementById('editSubLibDescription').value.trim()
            })
        });
        subLibClose(editSubLibModal);
        showToast('Deelbib bijgewerkt', 'success');
        await loadSubLibraries();
    } catch (error) {
        subLibSetStatus(statusEl, error.message, true);
    } finally {
        if (window.setButtonLoading) window.setButtonLoading(button, false);
    }
});

async function deleteSubLib(id) {
    const item = subLibraries.find(entry => entry.id === id);
    if (!item) return;
    const warning = item.book_count > 0
        ? `Deelbib "${item.name}" verwijderen? ${item.book_count} boek(en) vallen terug op de hoofdbib. Leden verliezen hun toegang.`
        : `Deelbib "${item.name}" verwijderen? Leden verliezen hun toegang.`;
    if (!confirm(warning)) return;
    try {
        await subLibApi(`/api/sublibraries/${id}`, {method: 'DELETE'});
        showToast('Deelbib verwijderd', 'success');
        await loadSubLibraries();
    } catch (error) {
        showToast(error.message, 'error');
    }
}

function renderMembers(members) {
    const list = document.getElementById('subLibMemberList');
    if (!members.length) {
        list.innerHTML = '<p class="sublib-empty">Nog geen leden met toegang.</p>';
        return;
    }
    list.innerHTML = members.map(member => `
        <div class="sublib-member" data-uuid="${subLibEsc(member.uuid)}">
            <span class="sublib-member-info">
                <strong>${subLibEsc(member.name)}</strong>
                ${member.code ? `<small>${subLibEsc(member.code)}</small>` : ''}
            </span>
            <button class="sublib-member-remove danger" data-uuid="${subLibEsc(member.uuid)}">Verwijderen</button>
        </div>
    `).join('');

    list.querySelectorAll('.sublib-member-remove').forEach(btn => {
        btn.addEventListener('click', () => changeMember(btn.dataset.uuid, 'remove'));
    });
}

async function loadMembers() {
    if (!membersSubLibId) return;
    const statusEl = document.getElementById('membersSubLibStatus');
    subLibSetStatus(statusEl, '');
    try {
        const data = await subLibApi(`/api/sublibraries/${membersSubLibId}/members`);
        renderMembers(data.members || []);
    } catch (error) {
        subLibSetStatus(statusEl, error.message, true);
    }
}

function renderCandidates(candidates) {
    const list = document.getElementById('subLibCandidates');
    if (!candidates.length) {
        const query = document.getElementById('subLibMemberSearch').value.trim();
        list.innerHTML = query
            ? '<p class="sublib-empty">Geen leden gevonden die nog geen toegang hebben.</p>'
            : '';
        return;
    }
    list.innerHTML = candidates.map(member => `
        <div class="sublib-member" data-uuid="${subLibEsc(member.uuid)}">
            <span class="sublib-member-info">
                <strong>${subLibEsc(member.name)}</strong>
                ${member.code ? `<small>${subLibEsc(member.code)}</small>` : ''}
            </span>
            <button class="sublib-member-add primary" data-uuid="${subLibEsc(member.uuid)}">Toevoegen</button>
        </div>
    `).join('');

    list.querySelectorAll('.sublib-member-add').forEach(btn => {
        btn.addEventListener('click', () => changeMember(btn.dataset.uuid, 'add'));
    });
}

async function searchCandidates() {
    if (!membersSubLibId) return;
    const query = document.getElementById('subLibMemberSearch').value.trim();
    if (!query) {
        renderCandidates([]);
        return;
    }
    try {
        const data = await subLibApi(`/api/sublibraries/${membersSubLibId}/candidates?q=${encodeURIComponent(query)}`);
        renderCandidates(data.candidates || data.members || []);
    } catch (error) {
        document.getElementById('subLibCandidates').innerHTML = '';
    }
}

async function changeMember(userUuid, action) {
    if (!membersSubLibId) return;
    const statusEl = document.getElementById('membersSubLibStatus');
    subLibSetStatus(statusEl, '');
    try {
        await subLibApi(`/api/sublibraries/${membersSubLibId}/members`, {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({user_uuids: [userUuid], action: action})
        });
        await loadMembers();
        await searchCandidates();
        await loadSubLibraries();
        subLibSetStatus(statusEl, action === 'add' ? 'Lid toegevoegd.' : 'Lid verwijderd.');
    } catch (error) {
        subLibSetStatus(statusEl, error.message, true);
    }
}

function openMembersModal(id) {
    const item = subLibraries.find(entry => entry.id === id);
    if (!item) return;
    membersSubLibId = id;
    document.getElementById('membersSubLibTitle').textContent = 'Leden van ' + item.name;
    document.getElementById('subLibMemberSearch').value = '';
    document.getElementById('subLibCandidates').innerHTML = '';
    subLibSetStatus(document.getElementById('membersSubLibStatus'), '');
    subLibOpen(membersSubLibModal);
    loadMembers();
}

document.getElementById('subLibMemberSearch').addEventListener('input', () => {
    clearTimeout(memberSearchTimer);
    memberSearchTimer = setTimeout(searchCandidates, 250);
});

loadSubLibraries();
