/* Initializers voor het beheerportaal (/admin/...). Elke pagina roept één
   init*-functie aan. Hergebruikt de theme-componenten van de hoofdbapp
   (tabellen, modals, toasts) en de globale helpers uit common.js/base.js. */

function adminEsc(value) {
    return String(value === undefined || value === null ? '' : value).replace(/[&<>"']/g, c => ({
        '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
    }[c]));
}

/* showToast() zet de tekst zelf veilig als tekst weg; hier niet opnieuw escapen. */
function adminToast(message, type) {
    const kind = type === 'error' ? 'error' : 'success';
    if (typeof showToast !== 'function') return;
    showToast(message || 'Er ging iets mis.', kind);
}

async function adminApi(url, options) {
    const opts = Object.assign({ method: 'GET', credentials: 'same-origin', headers: {} }, options || {});
    if (opts.body !== undefined && opts.body !== null) {
        opts.headers['Content-Type'] = 'application/json';
        opts.body = JSON.stringify(opts.body);
    }
    const response = await fetch(url, opts);
    let data = {};
    try {
        data = await response.json();
    } catch (e) {}
    if (!response.ok) {
        throw new Error(data.message || 'Er ging iets mis.');
    }
    return data;
}

function adminSetStatus(element, message, ok) {
    if (!element) return;
    element.className = 'status-message ' + (ok ? 'success' : 'error');
    element.textContent = message || '';
}

function adminBadge(text, kind) {
    const tone = kind || 'neutral';
    if (tone === 'neutral') {
        return `<span class="badge">${adminEsc(text)}</span>`;
    }
    return `<span class="badge" style="background:var(--badge-${tone}-bg); color:var(--badge-${tone}-text);">${adminEsc(text)}</span>`;
}

function adminFillSelect(select, values, placeholder) {
    if (!select) return;
    select.innerHTML = '';
    const first = document.createElement('option');
    first.value = '';
    first.textContent = placeholder;
    select.appendChild(first);
    values.forEach(value => {
        const option = document.createElement('option');
        option.value = value;
        option.textContent = value;
        select.appendChild(option);
    });
}

function adminOpenModal(modal) {
    if (modal) modal.classList.remove('hidden');
}

function adminCloseModal(modal) {
    if (modal) modal.classList.add('hidden');
}

async function adminLibraryNames() {
    const data = await adminApi('/api/admin/libraries');
    return (data.libraries || []).map(lib => lib.name_db);
}

/* ── Bibliotheken ── */
function initLibrariesPage() {
    const tbody = document.querySelector('#librariesTable tbody');
    if (!tbody) return;

    function load() {
        Promise.all([
            adminApi('/api/admin/libraries'),
            adminApi('/api/admin/subscriptions').catch(() => ({ features: [] }))
        ]).then(([libs, subs]) => {
            const addons = (subs.features || []).filter(f => f.purchasable && f.feature !== 'tier');
            tbody.innerHTML = '';
            (libs.libraries || []).forEach(lib => tbody.appendChild(libraryRow(lib, addons)));
            if (!(libs.libraries || []).length) {
                tbody.innerHTML = '<tr><td colspan="9">Nog geen bibliotheken.</td></tr>';
            }
        }).catch(error => {
            tbody.innerHTML = `<tr><td colspan="9">${adminEsc(error.message)}</td></tr>`;
        });
    }

    load();
    window.adminReloadLibraries = load;
}

function libraryRow(lib, addons) {
    const codeSystems = ['genre', 'initials', 'custom_prefix', 'custom'];
    const names = {};
    (addons || []).forEach(feature => { names[feature.feature] = feature.display_name || feature.feature; });
    const keys = (addons || []).map(feature => feature.feature);
    (lib.add_ons || []).forEach(key => {
        if (!keys.includes(key)) {
            keys.push(key);
            names[key] = names[key] || key;
        }
    });
    const current = new Set(lib.add_ons || []);
    const addonCell = keys.length
        ? keys.map(key => `<label style="display:block; font-weight:400; white-space:nowrap;"><input type="checkbox" data-addon="${adminEsc(key)}" ${current.has(key) ? 'checked' : ''}> ${adminEsc(names[key])}</label>`).join('')
        : '<span style="color:var(--text-muted);">-</span>';

    const tr = document.createElement('tr');
    tr.innerHTML = `
        <td>${adminEsc(lib.name_db)}</td>
        <td><input type="checkbox" data-field="hidden" ${lib.hidden ? 'checked' : ''}></td>
        <td><input type="checkbox" data-field="beta_always_on" ${lib.beta_always_on ? 'checked' : ''}></td>
        <td><select data-field="book_code_system">${codeSystems.map(value => `<option value="${value}" ${lib.book_code_system === value ? 'selected' : ''}>${value}</option>`).join('')}</select></td>
        <td><input type="text" data-field="book_code_custom_prefix" value="${adminEsc(lib.book_code_custom_prefix || '')}" style="width:100px;"></td>
        <td><input type="text" data-field="email_suffix" value="${adminEsc(lib.email_suffix || '')}" placeholder="-" style="width:150px;"></td>
        <td><input type="text" data-field="discord_webhook" value="${adminEsc(lib.discord_webhook || '')}" placeholder="-" style="min-width:180px;"></td>
        <td>${addonCell}</td>
        <td class="cell-actions"><button class="danger" data-action="delete">Verwijderen</button></td>`;

    tr.querySelectorAll('[data-field]').forEach(input => {
        input.addEventListener('change', async () => {
            const value = input.type === 'checkbox' ? input.checked : input.value;
            try {
                await adminApi('/api/admin/libraries/update', {
                    method: 'POST',
                    body: { name: lib.name_db, field: input.dataset.field, value: value }
                });
                adminToast('Opgeslagen.');
            } catch (error) {
                adminToast(error.message, 'error');
            }
        });
    });

    tr.querySelectorAll('[data-addon]').forEach(checkbox => {
        checkbox.addEventListener('change', async () => {
            const list = Array.from(tr.querySelectorAll('[data-addon]'))
                .filter(item => item.checked)
                .map(item => item.dataset.addon);
            try {
                await adminApi('/api/admin/libraries/add-ons', {
                    method: 'POST',
                    body: { name: lib.name_db, add_ons: list }
                });
                adminToast('Opgeslagen.');
            } catch (error) {
                checkbox.checked = !checkbox.checked;
                adminToast(error.message, 'error');
            }
        });
    });

    tr.querySelector('[data-action="delete"]').addEventListener('click', () => deleteLibrary(lib.name_db));
    return tr;
}

async function deleteLibrary(name) {
    const typed = window.prompt(
        `Verwijderen wist alle tabellen van "${name}" en kan niet ongedaan gemaakt worden.\nTyp de naam om te bevestigen:`
    );
    if (typed === null) return;
    try {
        const data = await adminApi('/api/admin/libraries/delete', {
            method: 'POST',
            body: { name: name, confirm: typed }
        });
        adminToast(data.message);
        if (window.adminReloadLibraries) window.adminReloadLibraries();
    } catch (error) {
        adminToast(error.message, 'error');
    }
}

/* ── Nieuwe bibliotheek ── */
function initNewLibraryPage() {
    const form = document.getElementById('newLibraryForm');
    if (!form) return;
    const status = document.getElementById('newLibStatus');
    const button = document.getElementById('newLibBtn');

    form.addEventListener('submit', async event => {
        event.preventDefault();
        const name = document.getElementById('newLibName').value.trim();
        const confirmName = document.getElementById('newLibConfirm').value.trim();
        if (name !== confirmName) {
            adminSetStatus(status, 'De namen komen niet overeen.', false);
            return;
        }
        setButtonLoading(button, true);
        adminSetStatus(status, '', true);
        try {
            const data = await adminApi('/api/admin/libraries/create', { method: 'POST', body: { name: name } });
            adminSetStatus(status, data.message, true);
            setTimeout(() => { window.location.href = '/admin/libraries/'; }, 900);
        } catch (error) {
            adminSetStatus(status, error.message, false);
        } finally {
            setButtonLoading(button, false);
        }
    });
}

/* ── Abonnement & prijzen ── */
function initSubscriptionsPage() {
    const tbody = document.querySelector('#subsTable tbody');
    if (!tbody) return;
    const modal = document.getElementById('newFeatureModal');

    function load() {
        adminApi('/api/admin/subscriptions').then(data => {
            tbody.innerHTML = '';
            (data.features || []).forEach(feature => tbody.appendChild(subscriptionRow(feature)));
        }).catch(error => {
            tbody.innerHTML = `<tr><td colspan="9">${adminEsc(error.message)}</td></tr>`;
        });
    }

    document.getElementById('addFeatBtn').addEventListener('click', () => {
        document.getElementById('newFeatureKey').value = '';
        document.getElementById('newFeatureName').value = '';
        adminSetStatus(document.getElementById('newFeatureStatus'), '', true);
        adminOpenModal(modal);
        document.getElementById('newFeatureKey').focus();
    });
    document.getElementById('newFeatureCancel').addEventListener('click', () => adminCloseModal(modal));
    document.getElementById('newFeatureSave').addEventListener('click', async () => {
        const key = document.getElementById('newFeatureKey').value.trim();
        const name = document.getElementById('newFeatureName').value.trim();
        const status = document.getElementById('newFeatureStatus');
        if (!key) {
            adminSetStatus(status, 'Sleutel is verplicht.', false);
            return;
        }
        try {
            await adminApi('/api/admin/subscriptions/upsert', {
                method: 'POST',
                body: { feature: key, display_name: name || key }
            });
            adminCloseModal(modal);
            adminToast('Toegevoegd.');
            load();
        } catch (error) {
            adminSetStatus(status, error.message, false);
        }
    });

    load();
    window.adminReloadSubs = load;
}

function subscriptionRow(feature) {
    const tr = document.createElement('tr');
    tr.innerHTML = `
        <td>${adminEsc(feature.feature)}</td>
        <td><input type="text" data-f="display_name" value="${adminEsc(feature.display_name)}" style="min-width:140px;"></td>
        <td><input type="checkbox" data-f="free" ${feature.free ? 'checked' : ''}></td>
        <td><input type="checkbox" data-f="purchasable" ${feature.purchasable ? 'checked' : ''}></td>
        <td><input type="number" step="0.01" min="0" data-f="monthly_pricing" value="${feature.monthly_pricing}" style="width:100px;"></td>
        <td><input type="number" step="0.01" min="0" data-f="yearly_pricing" value="${feature.yearly_pricing}" style="width:100px;"></td>
        <td><input type="text" data-f="badge" value="${adminEsc(feature.badge)}" style="width:100px;"></td>
        <td><input type="checkbox" data-f="in_development" ${feature.in_development ? 'checked' : ''}></td>
        <td class="cell-actions">
            <button class="primary" data-action="save">Opslaan</button>
            ${feature.feature !== 'tier' ? '<button class="danger" data-action="delete">&times;</button>' : ''}
        </td>`;

    tr.querySelector('[data-action="save"]').addEventListener('click', async () => {
        const body = { feature: feature.feature };
        tr.querySelectorAll('[data-f]').forEach(input => {
            body[input.dataset.f] = input.type === 'checkbox' ? input.checked : input.value;
        });
        try {
            await adminApi('/api/admin/subscriptions/upsert', { method: 'POST', body: body });
            adminToast('Opgeslagen.');
        } catch (error) {
            adminToast(error.message, 'error');
        }
    });

    const remove = tr.querySelector('[data-action="delete"]');
    if (remove) {
        remove.addEventListener('click', async () => {
            if (!confirm(`Feature "${feature.feature}" verwijderen?`)) return;
            try {
                await adminApi('/api/admin/subscriptions/delete', {
                    method: 'POST',
                    body: { feature: feature.feature }
                });
                adminToast('Verwijderd.');
                if (window.adminReloadSubs) window.adminReloadSubs();
            } catch (error) {
                adminToast(error.message, 'error');
            }
        });
    }
    return tr;
}

/* ── Gebruikers & flags ── */
function initUsersPage() {
    const select = document.getElementById('usersLibrary');
    if (!select) return;
    const table = document.getElementById('usersTable');
    const tbody = table.querySelector('tbody');

    adminLibraryNames()
        .then(names => adminFillSelect(select, names, 'Kies een bibliotheek...'))
        .catch(error => adminToast(error.message, 'error'));

    select.addEventListener('change', async () => {
        if (!select.value) {
            table.classList.add('hidden');
            return;
        }
        table.classList.remove('hidden');
        tbody.innerHTML = '<tr><td colspan="8">Laden...</td></tr>';
        try {
            const data = await adminApi('/api/admin/users?library=' + encodeURIComponent(select.value));
            tbody.innerHTML = '';
            (data.users || []).forEach(user => tbody.appendChild(userRow(select.value, user, data.roles || [])));
            if (!(data.users || []).length) {
                tbody.innerHTML = '<tr><td colspan="8">Geen leden gevonden.</td></tr>';
            }
        } catch (error) {
            tbody.innerHTML = `<tr><td colspan="8">${adminEsc(error.message)}</td></tr>`;
        }
    });
}

function userRow(library, user, roles) {
    const roleOptions = roles
        .map(role => `<option value="${adminEsc(role)}" ${user.role === role ? 'selected' : ''}>${adminEsc(role)}</option>`)
        .join('');
    const status = user.locked_until
        ? adminBadge('geblokkeerd', 'loaned')
        : (user.failed_login_attempts ? `${user.failed_login_attempts} mislukte pogingen` : adminBadge('ok', 'available'));

    const tr = document.createElement('tr');
    tr.innerHTML = `
        <td>${adminEsc(user.name)}</td>
        <td style="color:var(--text-muted);">${adminEsc(user.email || '')}</td>
        <td><select data-f="role">${roleOptions}</select></td>
        <td><input type="checkbox" data-f="is_beta_tester" ${user.is_beta_tester ? 'checked' : ''}></td>
        <td><input type="checkbox" data-f="can_report" ${user.can_report ? 'checked' : ''}></td>
        <td><input type="checkbox" data-f="email_notifications" ${user.email_notifications ? 'checked' : ''}></td>
        <td data-status>${status}</td>
        <td class="cell-actions">${user.locked_until ? '<button data-action="unlock">Ontgrendel</button>' : ''}</td>`;

    tr.querySelectorAll('[data-f]').forEach(input => {
        input.addEventListener('change', async () => {
            const value = input.type === 'checkbox' ? input.checked : input.value;
            try {
                await adminApi('/api/admin/users/update', {
                    method: 'POST',
                    body: { library: library, user_uuid: user.uuid, field: input.dataset.field, value: value }
                });
                adminToast('Opgeslagen.');
            } catch (error) {
                adminToast(error.message, 'error');
            }
        });
    });

    const unlock = tr.querySelector('[data-action="unlock"]');
    if (unlock) {
        unlock.addEventListener('click', async () => {
            try {
                await adminApi('/api/admin/users/update', {
                    method: 'POST',
                    body: { library: library, user_uuid: user.uuid, field: 'unlock' }
                });
                adminToast('Ontgrendeld.');
                tr.querySelector('[data-status]').innerHTML = adminBadge('ok', 'available');
                unlock.remove();
            } catch (error) {
                adminToast(error.message, 'error');
            }
        });
    }
    return tr;
}

/* ── Demo-boeken ── */
function initDemoBooksPage() {
    const tbody = document.querySelector('#demoTable tbody');
    if (!tbody) return;
    const modal = document.getElementById('newDemoModal');
    const states = ['available', 'loaned', 'reserved', 'lost'];

    function load() {
        adminApi('/api/admin/demo-books').then(data => {
            tbody.innerHTML = '';
            (data.books || []).forEach(book => tbody.appendChild(demoRow(book, data.states || states)));
            if (!(data.books || []).length) {
                tbody.innerHTML = '<tr><td colspan="4">Nog geen demoboeken.</td></tr>';
            }
        }).catch(error => {
            tbody.innerHTML = `<tr><td colspan="4">${adminEsc(error.message)}</td></tr>`;
        });
    }

    document.getElementById('addDemoBtn').addEventListener('click', () => {
        document.getElementById('newDemoName').value = '';
        document.getElementById('newDemoGenre').value = '';
        document.getElementById('newDemoState').value = 'available';
        adminSetStatus(document.getElementById('newDemoStatus'), '', true);
        adminOpenModal(modal);
        document.getElementById('newDemoName').focus();
    });
    document.getElementById('newDemoCancel').addEventListener('click', () => adminCloseModal(modal));
    document.getElementById('newDemoSave').addEventListener('click', async () => {
        const name = document.getElementById('newDemoName').value.trim();
        const genre = document.getElementById('newDemoGenre').value.trim();
        const state = document.getElementById('newDemoState').value;
        const status = document.getElementById('newDemoStatus');
        if (!name) {
            adminSetStatus(status, 'Titel is verplicht.', false);
            return;
        }
        try {
            await adminApi('/api/admin/demo-books/create', {
                method: 'POST',
                body: { name: name, genre: genre, state: state }
            });
            adminCloseModal(modal);
            adminToast('Toegevoegd.');
            load();
        } catch (error) {
            adminSetStatus(status, error.message, false);
        }
    });

    load();
    window.adminReloadDemo = load;
}

function demoRow(book, states) {
    const tr = document.createElement('tr');
    tr.innerHTML = `
        <td><input type="text" data-f="name" value="${adminEsc(book.name)}" style="min-width:160px;"></td>
        <td><input type="text" data-f="genre" value="${adminEsc(book.genre || '')}"></td>
        <td><select data-f="state">${states.map(state => `<option value="${state}" ${book.state === state ? 'selected' : ''}>${state}</option>`).join('')}</select></td>
        <td class="cell-actions">
            <button class="primary" data-action="save">Opslaan</button>
            <button class="danger" data-action="delete">&times;</button>
        </td>`;

    tr.querySelector('[data-action="save"]').addEventListener('click', async () => {
        const body = { uuid: book.uuid };
        tr.querySelectorAll('[data-f]').forEach(input => { body[input.dataset.f] = input.value; });
        try {
            await adminApi('/api/admin/demo-books/update', { method: 'POST', body: body });
            adminToast('Opgeslagen.');
        } catch (error) {
            adminToast(error.message, 'error');
        }
    });
    tr.querySelector('[data-action="delete"]').addEventListener('click', async () => {
        if (!confirm('Dit demoboek verwijderen?')) return;
        try {
            await adminApi('/api/admin/demo-books/delete', { method: 'POST', body: { uuid: book.uuid } });
            adminToast('Verwijderd.');
            if (window.adminReloadDemo) window.adminReloadDemo();
        } catch (error) {
            adminToast(error.message, 'error');
        }
    });
    return tr;
}

/* ── Verificatielinks ── */
function initVerifyLinksPage() {
    const librarySelect = document.getElementById('vlLibrary');
    if (!librarySelect) return;
    const memberSelect = document.getElementById('vlMember');
    const generateButton = document.getElementById('vlGenerateBtn');
    const result = document.getElementById('vlResult');
    const urlInput = document.getElementById('vlUrl');
    const tbody = document.querySelector('#vlTable tbody');

    adminLibraryNames()
        .then(names => adminFillSelect(librarySelect, names, 'Kies een bibliotheek...'))
        .catch(error => adminToast(error.message, 'error'));

    function loadLinks() {
        adminApi('/api/admin/verify-links').then(data => {
            tbody.innerHTML = '';
            (data.links || []).forEach(link => tbody.appendChild(verifyLinkRow(link)));
            if (!(data.links || []).length) {
                tbody.innerHTML = '<tr><td colspan="6">Nog geen verificatielinks.</td></tr>';
            }
        }).catch(error => {
            tbody.innerHTML = `<tr><td colspan="6">${adminEsc(error.message)}</td></tr>`;
        });
    }

    librarySelect.addEventListener('change', async () => {
        memberSelect.disabled = true;
        generateButton.disabled = true;
        if (!librarySelect.value) {
            memberSelect.innerHTML = '<option value="">Kies eerst een bibliotheek</option>';
            return;
        }
        memberSelect.innerHTML = '<option value="">Laden...</option>';
        try {
            const data = await adminApi('/api/admin/users?library=' + encodeURIComponent(librarySelect.value));
            memberSelect.innerHTML = '<option value="">Kies een persoon...</option>';
            (data.users || []).filter(user => user.has_password).forEach(user => {
                const option = document.createElement('option');
                option.value = user.uuid;
                option.textContent = user.name;
                memberSelect.appendChild(option);
            });
            memberSelect.disabled = false;
        } catch (error) {
            adminToast(error.message, 'error');
        }
    });
    memberSelect.addEventListener('change', () => {
        generateButton.disabled = !memberSelect.value;
    });

    generateButton.addEventListener('click', async () => {
        setButtonLoading(generateButton, true);
        try {
            const data = await adminApi('/api/admin/verify-links/create', {
                method: 'POST',
                body: { library: librarySelect.value, user_uuid: memberSelect.value }
            });
            urlInput.value = data.url;
            result.classList.remove('hidden');
            adminToast('Link gegenereerd.');
            loadLinks();
        } catch (error) {
            adminToast(error.message, 'error');
        } finally {
            setButtonLoading(generateButton, false);
        }
    });

    document.getElementById('vlCopyBtn').addEventListener('click', () => {
        navigator.clipboard.writeText(urlInput.value)
            .then(() => adminToast('Gekopieerd.'))
            .catch(() => {
                urlInput.select();
                document.execCommand('copy');
                adminToast('Gekopieerd.');
            });
    });

    loadLinks();
    window.adminReloadVerifyLinks = loadLinks;
}

function verifyLinkRow(link) {
    let status = adminBadge('actief', 'available');
    if (link.used_at) {
        status = adminBadge('gebruikt', 'loaned');
    } else if (link.expires_at && new Date(link.expires_at) < new Date()) {
        status = adminBadge('verlopen', 'reserved');
    }
    const tr = document.createElement('tr');
    tr.innerHTML = `
        <td>${adminEsc(link.user_name || link.user_uuid)}</td>
        <td>${adminEsc(link.library)}</td>
        <td>${status}</td>
        <td style="color:var(--text-muted);">${adminEsc((link.created_at || '').slice(0, 10))}</td>
        <td style="color:var(--text-muted);">${adminEsc((link.expires_at || '').slice(0, 10))}</td>
        <td class="cell-actions"><button class="danger" data-action="delete">&times;</button></td>`;
    tr.querySelector('[data-action="delete"]').addEventListener('click', async () => {
        try {
            await adminApi('/api/admin/verify-links/delete', { method: 'POST', body: { token: link.token } });
            adminToast('Verwijderd.');
            if (window.adminReloadVerifyLinks) window.adminReloadVerifyLinks();
        } catch (error) {
            adminToast(error.message, 'error');
        }
    });
    return tr;
}

/* ── Bug-melder labels ── */
function initBugLabelsPage() {
    const tbody = document.querySelector('#labelsTable tbody');
    if (!tbody) return;
    const modal = document.getElementById('newLabelModal');

    function load() {
        adminApi('/api/admin/bug-labels').then(data => {
            tbody.innerHTML = '';
            (data.labels || []).forEach(label => tbody.appendChild(labelRow(label)));
            if (!(data.labels || []).length) {
                tbody.innerHTML = '<tr><td colspan="5">Nog geen labels.</td></tr>';
            }
        }).catch(error => {
            tbody.innerHTML = `<tr><td colspan="5">${adminEsc(error.message)}</td></tr>`;
        });
    }

    document.getElementById('addLabelBtn').addEventListener('click', () => {
        document.getElementById('newLabelName').value = '';
        document.getElementById('newLabelColor').value = 'ededed';
        document.getElementById('newLabelGit').value = '';
        adminSetStatus(document.getElementById('newLabelStatus'), '', true);
        adminOpenModal(modal);
        document.getElementById('newLabelName').focus();
    });
    document.getElementById('newLabelCancel').addEventListener('click', () => adminCloseModal(modal));
    document.getElementById('newLabelSave').addEventListener('click', async () => {
        const name = document.getElementById('newLabelName').value.trim();
        const color = document.getElementById('newLabelColor').value.trim();
        const gitName = document.getElementById('newLabelGit').value.trim();
        const status = document.getElementById('newLabelStatus');
        if (!name) {
            adminSetStatus(status, 'Naam is verplicht.', false);
            return;
        }
        try {
            await adminApi('/api/admin/bug-labels/upsert', {
                method: 'POST',
                body: { name: name, color: color || 'ededed', git_name: gitName }
            });
            adminCloseModal(modal);
            adminToast('Toegevoegd.');
            load();
        } catch (error) {
            adminSetStatus(status, error.message, false);
        }
    });

    load();
    window.adminReloadLabels = load;
}

function labelRow(label) {
    const tr = document.createElement('tr');
    tr.innerHTML = `
        <td><input type="text" data-f="name" value="${adminEsc(label.name)}" style="min-width:140px;"></td>
        <td><input type="text" data-f="color" value="${adminEsc(label.color)}" maxlength="6" style="width:100px;"></td>
        <td><input type="text" data-f="git_name" value="${adminEsc(label.git_name || '')}"></td>
        <td><input type="number" data-f="sort_order" value="${label.sort_order}" style="width:90px;"></td>
        <td class="cell-actions">
            <button class="primary" data-action="save">Opslaan</button>
            <button class="danger" data-action="delete">&times;</button>
        </td>`;

    tr.querySelector('[data-action="save"]').addEventListener('click', async () => {
        const body = { id: label.id };
        tr.querySelectorAll('[data-f]').forEach(input => { body[input.dataset.f] = input.value; });
        try {
            await adminApi('/api/admin/bug-labels/upsert', { method: 'POST', body: body });
            adminToast('Opgeslagen.');
        } catch (error) {
            adminToast(error.message, 'error');
        }
    });
    tr.querySelector('[data-action="delete"]').addEventListener('click', async () => {
        if (!confirm(`Label "${label.name}" verwijderen?`)) return;
        try {
            await adminApi('/api/admin/bug-labels/delete', { method: 'POST', body: { id: label.id } });
            adminToast('Verwijderd.');
            if (window.adminReloadLabels) window.adminReloadLabels();
        } catch (error) {
            adminToast(error.message, 'error');
        }
    });
    return tr;
}

/* ── Moderatie ── */
function initModerationPage() {
    const tbody = document.querySelector('#moderationTable tbody');
    if (!tbody) return;

    function load() {
        adminApi('/api/admin/moderation').then(data => {
            const items = data.items || [];
            if (!items.length) {
                tbody.innerHTML = '<tr><td colspan="9">Niets te controleren.</td></tr>';
                return;
            }
            tbody.innerHTML = '';
            items.forEach(item => tbody.appendChild(moderationRow(item, load)));
        }).catch(error => {
            tbody.innerHTML = `<tr><td colspan="9">${adminEsc(error.message)}</td></tr>`;
        });
    }

    load();
}

function moderationRow(item, reload) {
    const verdict = item.ai_action
        ? adminBadge(item.ai_action, 'reserved') +
          (item.ai_category ? `<br><small style="color:var(--text-muted);">${adminEsc(item.ai_category)}${item.ai_severity != null ? ' · ' + adminEsc(item.ai_severity) : ''}</small>` : '')
        : '<span style="color:var(--text-muted);">-</span>';
    const source = item.source === 'user'
        ? adminBadge('melding', 'reserved') + (item.reporter_name ? `<br><small style="color:var(--text-muted);">${adminEsc(item.reporter_name)}</small>` : '')
        : adminBadge('AI');

    const tr = document.createElement('tr');
    tr.innerHTML = `
        <td>${adminEsc(item.library || '')}</td>
        <td>${adminEsc(item.entity_type_label || item.entity_type)}</td>
        <td>${adminEsc(item.author_name || 'Onbekend')}</td>
        <td style="max-width:380px;">${adminEsc(item.message || '')}
            ${item.ai_reason ? `<br><small style="color:var(--text-muted);">${adminEsc(item.ai_reason)}</small>` : ''}</td>
        <td style="color:var(--text-muted);">${adminEsc(item.entity_label || item.entity_id || '')}</td>
        <td>${verdict}</td>
        <td>${source}</td>
        <td style="color:var(--text-muted);">${adminEsc((item.created_at || '').slice(0, 10))}</td>
        <td class="cell-actions">
            <button class="primary" data-action="allow">Toestaan</button>
            <button class="danger" data-action="block">Blokkeren</button>
        </td>`;

    tr.querySelector('[data-action="allow"]').addEventListener('click', () => moderateDecide(item.id, 'allow', reload));
    tr.querySelector('[data-action="block"]').addEventListener('click', () => moderateDecide(item.id, 'block', reload));
    return tr;
}

async function moderateDecide(id, action, reload) {
    if (action === 'block' && !confirm('Deze inhoud blokkeren (verbergen/verwijderen)?')) return;
    try {
        const data = await adminApi(`/api/admin/moderation/${id}/${action}`, { method: 'POST' });
        adminToast(data.message);
        reload();
    } catch (error) {
        adminToast(error.message, 'error');
    }
}

/* ── Audit-log ── */
function initAuditPage() {
    const tbody = document.querySelector('#auditTable tbody');
    if (!tbody) return;
    const select = document.getElementById('auditLibrary');

    function load() {
        const query = select.value ? '?library=' + encodeURIComponent(select.value) : '';
        tbody.innerHTML = '<tr><td colspan="6">Laden...</td></tr>';
        adminApi('/api/admin/audit' + query).then(data => {
            tbody.innerHTML = '';
            (data.entries || []).forEach(entry => tbody.appendChild(auditRow(entry)));
            if (!(data.entries || []).length) {
                tbody.innerHTML = '<tr><td colspan="6">Nog geen audit-regels.</td></tr>';
            }
        }).catch(error => {
            tbody.innerHTML = `<tr><td colspan="6">${adminEsc(error.message)}</td></tr>`;
        });
    }

    adminLibraryNames().then(names => {
        const all = document.createElement('option');
        all.value = '';
        all.textContent = 'Alle bibliotheken';
        select.innerHTML = '';
        select.appendChild(all);
        names.forEach(name => {
            const option = document.createElement('option');
            option.value = name;
            option.textContent = name;
            select.appendChild(option);
        });
    }).catch(() => {});

    select.addEventListener('change', load);
    document.getElementById('auditRefresh').addEventListener('click', load);
    load();
}

function auditRow(entry) {
    const when = entry.created_at ? new Date(entry.created_at).toLocaleString('nl-BE') : '';
    const tr = document.createElement('tr');
    tr.innerHTML = `
        <td style="white-space:nowrap; color:var(--text-muted);">${adminEsc(when)}</td>
        <td><code>${adminEsc(entry.action)}</code></td>
        <td>${adminEsc(entry.actor_library || '-')}</td>
        <td>${adminEsc(entry.actor_name || entry.actor_uuid || '-')}</td>
        <td>${adminEsc(entry.target_library || '-')}</td>
        <td style="max-width:420px;">${adminEsc(entry.detail || '')}</td>`;
    return tr;
}

/* ── E-mail tracking ── */
const EMAIL_TRACKING_TEMPLATES = [
    'welcome-email', 'password-forgotten', 'first-login-code', 'super-owner-mail',
    'last-loan-day', 'missed-loan', 'reservation-available-book', 'reservation-loaned-book',
];

function initEmailTrackingPage() {
    const tbody = document.querySelector('#etTable tbody');
    if (!tbody) return;
    const librarySelect = document.getElementById('etLibrary');
    const statusSelect = document.getElementById('etStatus');
    const searchInput = document.getElementById('etSearch');
    const totalEl = document.getElementById('etTotal');
    const openedEl = document.getElementById('etOpened');
    const rateEl = document.getElementById('etRate');

    adminLibraryNames().then(names => {
        if (!librarySelect) return;
        names.forEach(name => {
            const option = document.createElement('option');
            option.value = name;
            option.textContent = name;
            librarySelect.appendChild(option);
        });
    }).catch(() => {});

    function buildQuery() {
        const params = new URLSearchParams();
        if (librarySelect && librarySelect.value) params.set('library', librarySelect.value);
        if (statusSelect && statusSelect.value) params.set('status', statusSelect.value);
        if (searchInput && searchInput.value && searchInput.value.trim()) params.set('recipient', searchInput.value.trim());
        params.set('limit', '200');
        return '?' + params.toString();
    }

    function load() {
        tbody.innerHTML = '<tr><td colspan="6">Laden...</td></tr>';
        adminApi('/api/admin/email-tracking' + buildQuery()).then(data => {
            const items = data.items || [];
            if (totalEl) totalEl.textContent = items.length;
            if (openedEl) openedEl.textContent = items.filter(e => e.read).length;
            if (rateEl) {
                rateEl.textContent = items.length
                    ? (items.filter(e => e.read).length / items.length * 100).toFixed(0) + '%'
                    : '-';
            }

            tbody.innerHTML = '';
            items.forEach(entry => tbody.appendChild(emailTrackingRow(entry)));
            if (!items.length) {
                tbody.innerHTML = '<tr><td colspan="6">Nog geen e-mails getrackt.</td></tr>';
            }
        }).catch(error => {
            tbody.innerHTML = `<tr><td colspan="6">${adminEsc(error.message)}</td></tr>`;
        });
    }

    if (librarySelect) librarySelect.addEventListener('change', load);
    if (statusSelect) statusSelect.addEventListener('change', load);
    if (searchInput) {
        searchInput.addEventListener('input', () => {
            clearTimeout(searchInput._t);
            searchInput._t = setTimeout(load, 300);
        });
    }
    const refreshBtn = document.getElementById('etRefresh');
    if (refreshBtn) refreshBtn.addEventListener('click', load);
    load();
}

function emailTrackingRow(entry) {
    const sent = entry.sent_at ? new Date(entry.sent_at).toLocaleString('nl-BE') : '';
    const opened = entry.opened_at ? new Date(entry.opened_at).toLocaleString('nl-BE') : '';
    const statusBadge = entry.read
        ? '<span class="badge badge-available">Gelezen</span>'
        : '<span class="badge badge-loaned">Ongelezen</span>';
    const tr = document.createElement('tr');
    tr.innerHTML = `
        <td style="white-space:nowrap; color:var(--text-muted);">${adminEsc(sent)}</td>
        <td>${adminEsc(entry.subject || '-')}</td>
        <td>${adminEsc(entry.recipient_email || '-')}</td>
        <td>${statusBadge}</td>
        <td style="white-space:nowrap; color:var(--text-muted);">${adminEsc(opened || '-')}</td>
        <td style="text-align:center;">${adminEsc(entry.open_count != null ? entry.open_count : (entry.read ? 1 : 0))}</td>`;
    return tr;
}
