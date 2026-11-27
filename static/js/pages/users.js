const PAGE = document.currentScript;
const ROLE = PAGE.dataset.role;
const CURRENT_USER_UUID = PAGE.dataset.userUuid;
const ALL_ROLES = ['user', 'leerkracht', 'admin', 'co-owner', 'owner'];
const ROLE_LABELS = {user: 'Lener', leerkracht: 'Leerkracht', admin: 'Beheerder', 'co-owner': 'Co-eigenaar', owner: 'Eigenaar', super_owner: 'Super-eigenaar'};
const IS_TOP_ROLE = ROLE === 'owner' || ROLE === 'super_owner';
const TRASH_SVG = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"></polyline><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path></svg>';

const MEMBERS_DATA = JSON.parse(document.getElementById('users-data').textContent).map(m => ({
    uuid: m.uuid,
    first_name: m.first_name || '',
    middle_name: m.middle_name || '',
    last_name: m.last_name || '',
    role: m.role,
    code: m.code || '',
    email: m.email || '',
    missed: m.missed,
    badges: m.badges || [],
    avatar: m.avatar || ''
}));

const BADGE_LABELS = {
    welcome: 'Welkom',
    first_loan: 'Eerste uitlening',
    first_reservation: 'Eerste reservering',
    first_return: 'Teruggebracht',
    three_loans: 'Vlotte start',
    five_loans: 'Boekenworm',
    star_collector: 'Sterrenverzamelaar',
    twenty_five_loans: 'Boekenverslinder'
};

function getAllowedRoles() {
    if (IS_TOP_ROLE) return ALL_ROLES;
    if (ROLE === 'co-owner') return ['user', 'leerkracht', 'admin', 'co-owner'];
    if (ROLE === 'admin') return ['user', 'leerkracht'];
    return ['user'];
}

function esc(str) {
    return String(str === undefined || str === null ? '' : str).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
}

function fullName(m) {
    return [m.first_name, m.middle_name, m.last_name].filter(Boolean).join(' ');
}

function renderTable(members) {
    const tbody = document.getElementById('membersBody');
    const countEl = document.getElementById('memberCount');

    if (members.length === 0) {
        tbody.innerHTML = '<tr><td colspan="99" style="text-align:center;color:#999;padding:32px;">Geen leden gevonden.</td></tr>';
        countEl.classList.add('hidden');
        return;
    }

    countEl.classList.remove('hidden');
    countEl.textContent = `${members.length} ${members.length === 1 ? 'lid' : 'leden'}`;

    tbody.innerHTML = members.map(m => {
        let html = `<tr data-uuid="${esc(m.uuid)}" style="cursor:pointer">`;
        html += `<td>${esc(m.code) || '-'}</td>`;
        const badgePills = (m.badges || []).map(b => {
            const label = typeof b === 'object' && b !== null ? b.name : (BADGE_LABELS[b] || b);
            return `<span class="badge-pill" title="Badge: ${esc(label)}">${esc(label)}</span>`;
        }).join('');
        const avatarHtml = m.avatar
            ? `<span class="avatar-thumb"><img src="${esc(m.avatar)}" alt="Profielfoto van ${esc(fullName(m))}"></span>`
            : '';
        html += `<td><span class="member-cell">${avatarHtml}<a href="/members/${esc(m.uuid)}/">${esc(fullName(m))}</a></span>${badgePills ? `<div class="badge-row">${badgePills}</div>` : ''}</td>`;
        html += `<td>${esc(ROLE_LABELS[m.role] || m.role)}</td>`;
        if (IS_TOP_ROLE) html += `<td>${esc(m.missed)}</td>`;
        if (ROLE in {'owner':1, 'super_owner':1, 'co-owner':1, 'admin':1}) {
            html += '<td class="cell-actions">';
            html += `<button class="edit-member-btn primary" data-uuid="${esc(m.uuid)}">Bewerken</button> `;
            if (IS_TOP_ROLE && m.uuid !== CURRENT_USER_UUID) {
                html += `<button class="delete-member-btn danger icon-btn" title="Verwijderen" data-uuid="${esc(m.uuid)}">${TRASH_SVG}</button>`;
            }
            html += '</td>';
        }
        html += '</tr>';
        return html;
    }).join('');

    tbody.querySelectorAll('tr[data-uuid]').forEach(row => {
        row.addEventListener('click', (e) => {
            if (e.target.closest('.edit-member-btn') || e.target.closest('.delete-member-btn')) return;
            window.location.href = `/members/${row.dataset.uuid}/`;
        });
    });

    tbody.querySelectorAll('.edit-member-btn').forEach(btn => {
        btn.addEventListener('click', () => openEditModal(btn.dataset.uuid));
    });

    if (IS_TOP_ROLE) {
        tbody.querySelectorAll('.delete-member-btn').forEach(btn => {
            btn.addEventListener('click', async () => {
                if (!confirm('Dit lid definitief verwijderen?')) return;
                try {
                    const response = await fetch(`/api/members/${btn.dataset.uuid}`, {method: 'DELETE'});
                    const data = await response.json();
                    if (!response.ok) throw new Error(data.message || 'Verwijderen mislukt');
                    location.reload();
                } catch (error) {
                    showToast(error.message, 'error');
                }
            });
        });
    }
}

function filterMembers() {
    const q = document.getElementById('memberSearch').value.toLowerCase();
    const filtered = MEMBERS_DATA.filter(m => {
        if (!q) return true;
        return fullName(m).toLowerCase().includes(q) || (m.code || '').toLowerCase().includes(q) || (m.role || '').toLowerCase().includes(q);
    });
    renderTable(filtered);
}

function openSearchDropdown() {
    const q = document.getElementById('memberSearch').value.toLowerCase();
    const resultsDiv = document.getElementById('memberResults');
    if (q.length < 1) {
        resultsDiv.classList.remove('visible');
        return;
    }
    const matches = MEMBERS_DATA.filter(m => fullName(m).toLowerCase().includes(q) || (m.code || '').toLowerCase().includes(q)).slice(0, 10);
    if (matches.length === 0) {
        resultsDiv.innerHTML = '<div class="book-result empty">Geen resultaten</div>';
    } else {
        resultsDiv.innerHTML = matches.map(m =>
            `<div class="book-result" data-uuid="${esc(m.uuid)}" style="cursor:pointer">
                <div class="book-info"><span class="book-title">${esc(fullName(m))}</span><span class="book-genre">${esc(m.code || '') ? '(' + esc(m.code) + ')' : ''} &middot; ${esc(ROLE_LABELS[m.role] || m.role)}</span></div>
            </div>`
        ).join('');
        resultsDiv.querySelectorAll('.book-result[data-uuid]').forEach(el => {
            el.addEventListener('click', () => {
                window.location.href = `/members/${el.dataset.uuid}/`;
            });
        });
    }
    resultsDiv.classList.add('visible');
}

document.getElementById('memberSearch').addEventListener('input', () => {
    filterMembers();
    openSearchDropdown();
});

document.addEventListener('click', (e) => {
    const search = document.getElementById('memberSearch');
    const results = document.getElementById('memberResults');
    if (!search.contains(e.target) && !results.contains(e.target)) {
        results.classList.remove('visible');
    }
});

if (document.getElementById('newMemberBtn')) {
    const allowedRoles = getAllowedRoles();

    function populateRoleSelect(selectId) {
        const select = document.getElementById(selectId);
        select.innerHTML = '';
        allowedRoles.forEach(r => {
            const opt = document.createElement('option');
            opt.value = r;
            opt.textContent = ROLE_LABELS[r] || r;
            select.appendChild(opt);
        });
    }

    function openEditModal(uuid) {
        const member = MEMBERS_DATA.find(m => m.uuid === uuid);
        const editMemberModal = document.getElementById('editMemberModal');
        if (!member || !editMemberModal) return;
        editingMemberUuid = uuid;
        document.getElementById('editFirstName').value = member.first_name;
        document.getElementById('editMiddleName').value = member.middle_name || '';
        document.getElementById('editLastName').value = member.last_name;
        document.getElementById('editEmail').value = member.email || '';
        document.getElementById('editMemberStatus').className = 'status-message';
        document.getElementById('editMemberStatus').textContent = '';
        populateRoleSelect('editRole');
        const editRoleEl = document.getElementById('editRole');
        if (allowedRoles.includes(member.role)) {
            editRoleEl.value = member.role;
        } else {
            const opt = document.createElement('option');
            opt.value = member.role;
            opt.textContent = ROLE_LABELS[member.role] || member.role;
            opt.disabled = true;
            editRoleEl.appendChild(opt);
            editRoleEl.value = member.role;
        }
        editMemberModal.classList.remove('hidden');
        document.getElementById('editFirstName').focus();
    }

    const newMemberModal = document.getElementById('newMemberModal');
    const editMemberModal = document.getElementById('editMemberModal');
    let editingMemberUuid = null;

    document.getElementById('newMemberBtn').addEventListener('click', () => {
        document.getElementById('newFirstName').value = '';
        document.getElementById('newMiddleName').value = '';
        document.getElementById('newLastName').value = '';
        document.getElementById('newEmail').value = '';
        document.getElementById('newMemberStatus').className = 'status-message';
        document.getElementById('newMemberStatus').textContent = '';
        populateRoleSelect('newRole');
        newMemberModal.classList.remove('hidden');
        document.getElementById('newFirstName').focus();
    });

    document.getElementById('newMemberCancel').addEventListener('click', () => newMemberModal.classList.add('hidden'));
    newMemberModal.addEventListener('click', (e) => { if (e.target === newMemberModal) newMemberModal.classList.add('hidden'); });

    document.getElementById('newMemberSave').addEventListener('click', async () => {
        const statusEl = document.getElementById('newMemberStatus');
        statusEl.className = 'status-message';
        statusEl.textContent = '';
        try {
            const response = await fetch('/api/members', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({
                    first_name: document.getElementById('newFirstName').value,
                    middle_name: document.getElementById('newMiddleName').value,
                    last_name: document.getElementById('newLastName').value,
                    email: document.getElementById('newEmail').value.trim(),
                    role: document.getElementById('newRole').value
                })
            });
            const data = await response.json();
            if (!response.ok) throw new Error(data.message || 'Aanmaken mislukt');
            location.reload();
        } catch (error) {
            statusEl.className = 'status-message error';
            statusEl.textContent = error.message;
        }
    });

    document.getElementById('editMemberCancel').addEventListener('click', () => editMemberModal.classList.add('hidden'));
    editMemberModal.addEventListener('click', (e) => { if (e.target === editMemberModal) editMemberModal.classList.add('hidden'); });

    document.getElementById('editMemberSave').addEventListener('click', async () => {
        const statusEl = document.getElementById('editMemberStatus');
        statusEl.className = 'status-message';
        statusEl.textContent = '';
        try {
            const response = await fetch(`/api/members/${editingMemberUuid}/info`, {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({
                    first_name: document.getElementById('editFirstName').value,
                    middle_name: document.getElementById('editMiddleName').value,
                    last_name: document.getElementById('editLastName').value,
                    email: document.getElementById('editEmail').value.trim()
                })
            });
            const data = await response.json();
            if (!response.ok) throw new Error(data.message || 'Opslaan mislukt');

            const newRole = document.getElementById('editRole').value;
            const origMember = MEMBERS_DATA.find(m => m.uuid === editingMemberUuid);
            if (origMember && newRole !== origMember.role) {
                const roleResp = await fetch(`/api/members/${editingMemberUuid}/role`, {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({role: newRole})
                });
                if (!roleResp.ok) {
                    const rd = await roleResp.json();
                    throw new Error(rd.message || 'Rol opslaan mislukt');
                }
            }
            location.reload();
        } catch (error) {
            statusEl.className = 'status-message error';
            statusEl.textContent = error.message;
        }
    });

    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') {
            newMemberModal.classList.add('hidden');
            editMemberModal.classList.add('hidden');
            document.getElementById('exportModal').classList.add('hidden');
        }
    });

    const exportModal = document.getElementById('exportModal');
    document.getElementById('exportBtn').addEventListener('click', () => {
        exportModal.classList.remove('hidden');
    });
    document.getElementById('exportCancel').addEventListener('click', () => exportModal.classList.add('hidden'));
    exportModal.addEventListener('click', (e) => { if (e.target === exportModal) exportModal.classList.add('hidden'); });

    function buildExportUrl(fmt) {
        const params = new URLSearchParams();
        document.querySelectorAll('.export-columns input:checked').forEach(cb => params.append('columns', cb.value));
        const role = document.getElementById('exportRole').value;
        if (role) params.set('role', role);
        return `/export/members.${fmt}?${params.toString()}`;
    }
    document.getElementById('exportCsvBtn').addEventListener('click', () => { window.location.href = buildExportUrl('csv'); exportModal.classList.add('hidden'); });
    document.getElementById('exportJsonBtn').addEventListener('click', () => { window.location.href = buildExportUrl('json'); exportModal.classList.add('hidden'); });
    document.getElementById('exportPdfBtn').addEventListener('click', () => { window.location.href = buildExportUrl('pdf'); exportModal.classList.add('hidden'); });
}

filterMembers();
