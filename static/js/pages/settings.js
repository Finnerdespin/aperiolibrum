document.querySelectorAll('.loan-tab').forEach(tab => {
    tab.addEventListener('click', () => {
        document.querySelectorAll('.loan-tab').forEach(t => t.classList.remove('active'));
        document.querySelectorAll('.loan-tab-content').forEach(c => c.classList.add('hidden'));
        tab.classList.add('active');
        document.getElementById('tab-' + tab.dataset.tab).classList.remove('hidden');
    });
});

// Barcode-bridge: 'Enter na scan' direct opslaan bij aanvinken.
if (document.getElementById('barcodeEnter')) {
    const barcodeEnterToggle = document.getElementById('barcodeEnter');
    const barcodeEnterStatus = document.getElementById('barcodeEnterStatus');
    barcodeEnterToggle.addEventListener('change', async () => {
        try {
            const response = await fetch('/api/settings/barcode-enter', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({barcode_enter: barcodeEnterToggle.checked})
            });
            const data = await response.json();
            if (!response.ok) throw new Error(data.message || 'Opslaan mislukt');
            barcodeEnterStatus.className = 'status-message ok';
            barcodeEnterStatus.textContent = data.barcode_enter ? 'Enter na scan ingeschakeld.' : 'Enter na scan uitgeschakeld.';
        } catch (error) {
            barcodeEnterToggle.checked = !barcodeEnterToggle.checked;
            barcodeEnterStatus.className = 'status-message error';
            barcodeEnterStatus.textContent = error.message;
        }
    });
}

if (document.getElementById('saveWebhook')) {
    document.getElementById('saveWebhook').addEventListener('click', async () => {
        const statusEl = document.getElementById('webhookStatus');
        statusEl.className = 'status-message';
        statusEl.textContent = '';
        const url = document.getElementById('discordWebhook').value.trim();
        try {
            const response = await fetch('/api/settings/discord-webhook', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({webhook_url: url})
            });
            const data = await response.json();
            if (!response.ok) throw new Error(data.message || 'Opslaan mislukt');
            statusEl.className = 'status-message ok';
            statusEl.textContent = 'Opgeslagen!';
        } catch (error) {
            statusEl.className = 'status-message error';
            statusEl.textContent = error.message;
        }
    });

    document.getElementById('testWebhook').addEventListener('click', async () => {
        const statusEl = document.getElementById('webhookStatus');
        statusEl.className = 'status-message';
        statusEl.textContent = '';
        const url = document.getElementById('discordWebhook').value.trim();
        if (!url) {
            statusEl.className = 'status-message error';
            statusEl.textContent = 'Vul eerst een webhook URL in.';
            return;
        }
        try {
            const response = await fetch(url, {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({
                    content: '',
                    embeds: [{
                        title: 'AperioLibrum Test',
                        description: 'Dit is een testbericht. Als je dit ziet, werkt je webhook!',
                        color: 65280
                    }]
                })
            });
            if (!response.ok) throw new Error('Testbericht mislukt');
            statusEl.className = 'status-message ok';
            statusEl.textContent = 'Testbericht verstuurd!';
        } catch (error) {
            statusEl.className = 'status-message error';
            statusEl.textContent = error.message;
        }
    });

    document.getElementById('saveCodeSystem').addEventListener('click', async () => {
        const statusEl = document.getElementById('codeSystemStatus');
        statusEl.className = 'status-message';
        statusEl.textContent = '';
        const codeSystem = document.getElementById('bookCodeSystem').value;
        const customPrefix = document.getElementById('customPrefix').value.trim();
        try {
            const response = await fetch('/api/settings/book-code-system', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({code_system: codeSystem, custom_prefix: customPrefix})
            });
            const data = await response.json();
            if (!response.ok) throw new Error(data.message || 'Opslaan mislukt');
            statusEl.className = 'status-message ok';
            statusEl.textContent = 'Opgeslagen!';
        } catch (error) {
            statusEl.className = 'status-message error';
            statusEl.textContent = error.message;
        }
    });

    document.getElementById('bookCodeSystem').addEventListener('change', () => {
        const wrap = document.getElementById('customPrefixWrap');
        wrap.style.display = document.getElementById('bookCodeSystem').value === 'custom_prefix' ? 'flex' : 'none';
    });

    if (document.getElementById('saveFines')) {
        document.getElementById('saveFines').addEventListener('click', async () => {
            const statusEl = document.getElementById('finesStatus');
            statusEl.className = 'status-message';
            statusEl.textContent = '';
            const perDay = parseFloat(document.getElementById('finePerDay').value);
            const esc = parseFloat(document.getElementById('fineEscalation').value);
            const max = parseFloat(document.getElementById('fineMax').value);
            try {
                const response = await fetch('/api/settings/fines', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({fine_per_day: perDay, fine_escalation: esc, fine_max: max})
                });
                const data = await response.json();
                if (!response.ok) throw new Error(data.message || 'Opslaan mislukt');
                statusEl.className = 'status-message ok';
                statusEl.textContent = 'Opgeslagen!';
            } catch (error) {
                statusEl.className = 'status-message error';
                statusEl.textContent = error.message;
            }
        });
    }

    document.getElementById('saveEmailSuffix').addEventListener('click', async () => {
        const statusEl = document.getElementById('emailSuffixStatus');
        statusEl.className = 'status-message';
        statusEl.textContent = '';
        const suffix = document.getElementById('emailSuffix').value.trim();
        try {
            const response = await fetch('/api/settings/email-suffix', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({email_suffix: suffix})
            });
            const data = await response.json();
            if (!response.ok) throw new Error(data.message || 'Opslaan mislukt');
            statusEl.className = 'status-message ok';
            statusEl.textContent = 'Opgeslagen!';
        } catch (error) {
            statusEl.className = 'status-message error';
            statusEl.textContent = error.message;
        }
    });

    // Kiosk-PIN (alleen owner+; bij co-owner bestaat dit blok niet).
    if (document.getElementById('saveKioskPin')) {
        const kioskStatus = document.getElementById('kioskPinStatus');
        const kioskInput = document.getElementById('kioskPin');

        const sendKioskPin = async (pin) => {
            kioskStatus.className = 'status-message';
            kioskStatus.textContent = '';
            try {
                const response = await fetch('/api/settings/kiosk-pin', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({pin: pin})
                });
                const data = await response.json();
                if (!response.ok) throw new Error(data.message || 'Opslaan mislukt');
                kioskStatus.className = 'status-message ok';
                kioskStatus.textContent = data.message;
                kioskInput.value = '';
            } catch (error) {
                kioskStatus.className = 'status-message error';
                kioskStatus.textContent = error.message;
            }
        };

        document.getElementById('saveKioskPin').addEventListener('click', () => {
            const pin = kioskInput.value.trim();
            if (!pin) {
                kioskStatus.className = 'status-message error';
                kioskStatus.textContent = 'Vul eerst een PIN in.';
                return;
            }
            sendKioskPin(pin);
        });

        document.getElementById('clearKioskPin').addEventListener('click', () => sendKioskPin(''));
    }
}

// Thema: primaire kleur per bibliotheek
if (document.getElementById('savePrimaryColor')) {
    document.getElementById('savePrimaryColor').addEventListener('click', async () => {
        const statusEl = document.getElementById('primaryColorStatus');
        statusEl.className = 'status-message';
        statusEl.textContent = '';
        const colorEl = document.getElementById('primaryColor');
        const textEl = document.getElementById('primaryColorText');
        const color = (textEl && textEl.value ? textEl.value.trim() : '') || (colorEl ? colorEl.value : '');
        if (!/^#[0-9a-fA-F]{6}$/.test(color)) {
            statusEl.className = 'status-message error';
            statusEl.textContent = 'Ongeldige kleur (hex, bv. #89bfa3).';
            return;
        }
        const body = { primary_color: color };
        try {
            const response = await fetch('/api/settings/library', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify(body)
            });
            const data = await response.json();
            if (!response.ok) throw new Error(data.message || 'Opslaan mislukt');
            statusEl.className = 'status-message ok';
            statusEl.textContent = 'Opgeslagen!';
        } catch (error) {
            statusEl.className = 'status-message error';
            statusEl.textContent = error.message;
        }
    });
}

// Nieuwe bibliotheekinstellingen (uitlening/reserveringen)
if (document.getElementById('saveLoanSettings')) {
    document.getElementById('saveLoanSettings').addEventListener('click', async () => {
        const statusEl = document.getElementById('loanSettingsStatus');
        statusEl.className = 'status-message';
        statusEl.textContent = '';
        const body = {
            default_loan_days: parseInt(document.getElementById('defaultLoanDays').value, 10),
            reservation_hold_days: parseInt(document.getElementById('reservationHoldDays').value, 10),
            reservation_max_active: parseInt(document.getElementById('reservationMaxActive').value, 10),
            reservation_max_missed: parseInt(document.getElementById('reservationMaxMissed').value, 10),
            retention_loans_days: parseInt(document.getElementById('retentionLoansDays').value, 10),
            retention_reservations_days: parseInt(document.getElementById('retentionReservationsDays').value, 10),
            fine_grace_days: parseInt(document.getElementById('fineGraceDays').value, 10),
        };
        try {
            const response = await fetch('/api/settings/library', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify(body)
            });
            const data = await response.json();
            if (!response.ok) throw new Error(data.message || 'Opslaan mislukt');
            statusEl.className = 'status-message ok';
            statusEl.textContent = 'Opgeslagen!';
        } catch (error) {
            statusEl.className = 'status-message error';
            statusEl.textContent = error.message;
        }
    });
}

if (document.getElementById('saveNotifySettings')) {
    document.getElementById('saveNotifySettings').addEventListener('click', async () => {
        const statusEl = document.getElementById('notifySettingsStatus');
        statusEl.className = 'status-message';
        statusEl.textContent = '';
        const body = {
            loan_reminder_days: document.getElementById('loanReminderDays').value.trim(),
            notify_hour: parseInt(document.getElementById('notifyHour').value, 10),
            email_notifications_default: document.getElementById('emailNotificationsDefault').checked,
            kiosk_roles: document.getElementById('kioskRoles').value.trim(),
        };
        try {
            const response = await fetch('/api/settings/library', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify(body)
            });
            const data = await response.json();
            if (!response.ok) throw new Error(data.message || 'Opslaan mislukt');
            statusEl.className = 'status-message ok';
            statusEl.textContent = 'Opgeslagen!';
        } catch (error) {
            statusEl.className = 'status-message error';
            statusEl.textContent = error.message;
        }
    });
}

const SAMPLES = {
    books: {
        csv: "code,name,genre,state\nFVR1,De Kleine Prins,Fictie,available\nNFR2,Python for Beginners,Non-fictie,loaned",
        json: JSON.stringify([{code:"FVR1",name:"De Kleine Prins",genre:"Fictie",state:"available"},{code:"NFR2",name:"Python for Beginners",genre:"Non-fictie",state:"loaned"}], null, 2)
    },
    members: {
        csv: "code,first_name,middle_name,last_name,role\nFR1,Finn,,Rijnhout,owner\nJD2,Jan,de,Vries,user",
        json: JSON.stringify([{code:"FR1",first_name:"Finn",middle_name:"",last_name:"Rijnhout",role:"owner"},{code:"JD2",first_name:"Jan",middle_name:"de",last_name:"Vries",role:"user"}], null, 2)
    },
    genres: {
        csv: "name,code\nFictie,FVR\nNon-fictie,NFR",
        json: JSON.stringify([{name:"Fictie",code:"FVR"},{name:"Non-fictie",code:"NFR"}], null, 2)
    }
};

document.querySelectorAll('.import-sample-btn').forEach(btn => {
    btn.addEventListener('click', () => {
        const type = btn.dataset.type;
        const format = btn.dataset.format;
        const content = SAMPLES[type][format];
        const ext = format === 'csv' ? 'csv' : 'json';
        const mime = format === 'csv' ? 'text/csv' : 'application/json';
        const blob = new Blob([content], {type: mime});
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `voorbeeld_${type}.${ext}`;
        a.click();
        URL.revokeObjectURL(url);
    });
});

function setupImport(type, apiEndpoint) {
    const fileInput = document.getElementById('import' + type + 'File');
    const nameSpan = document.getElementById('import' + type + 'Name');
    const selectBtn = document.getElementById('import' + type + 'Select');
    const saveBtn = document.getElementById('import' + type + 'Save');
    const statusEl = document.getElementById('import' + type + 'Status');
    const conflictsEl = document.getElementById('import' + type + 'Conflicts');

    selectBtn.addEventListener('click', () => fileInput.click());
    fileInput.addEventListener('change', () => {
        if (fileInput.files.length > 0) nameSpan.textContent = fileInput.files[0].name;
    });

    saveBtn.addEventListener('click', async () => {
        statusEl.className = 'status-message';
        statusEl.textContent = '';
        conflictsEl.classList.add('hidden');

        if (!fileInput.files.length) {
            statusEl.className = 'status-message error';
            statusEl.textContent = 'Kies een bestand.';
            return;
        }

        const file = fileInput.files[0];
        const text = await file.text();
        let items = [];

        try {
            if (file.name.endsWith('.json')) {
                const parsed = JSON.parse(text);
                items = Array.isArray(parsed) ? parsed : (parsed.items || Object.values(parsed).find(v => Array.isArray(v)) || []);
            } else if (file.name.endsWith('.csv')) {
                const lines = text.split(/\r?\n/).filter(l => l.trim());
                if (lines.length < 2) { statusEl.className = 'status-message error'; statusEl.textContent = 'CSV moet minimaal 1 header + 1 rij bevatten.'; return; }
                const headers = lines[0].split(',').map(h => h.trim().toLowerCase().replace(/\s+/g, '_'));
                for (let i = 1; i < lines.length; i++) {
                    const cols = lines[i].split(',');
                    const item = {};
                    headers.forEach((h, idx) => { item[h] = cols[idx]?.trim() || ''; });
                    items.push(item);
                }
            } else {
                statusEl.className = 'status-message error';
                statusEl.textContent = 'Alleen .csv en .json worden ondersteund.';
                return;
            }
        } catch (e) {
            statusEl.className = 'status-message error';
            statusEl.textContent = 'Fout bij het lezen van het bestand: ' + e.message;
            return;
        }

        if (items.length === 0) {
            statusEl.className = 'status-message error';
            statusEl.textContent = 'Geen geldige items gevonden.';
            return;
        }

        const mode = document.querySelector('input[name="import' + type + 'Mode"]:checked').value;

        try {
            const response = await fetch(apiEndpoint, {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({items, mode})
            });
            const data = await response.json();
            if (!response.ok) throw new Error(data.message || 'Import mislukt');

            statusEl.className = 'status-message ok';
            statusEl.textContent = data.message;

            if (data.conflicts && data.conflicts.length > 0) {
                conflictsEl.innerHTML = '<p style="font-weight:600; margin-bottom:6px;">Conflicten (' + data.conflicts.length + '):</p><ul>' + data.conflicts.map(c => '<li>' + c + '</li>').join('') + '</ul>';
                conflictsEl.classList.remove('hidden');
            }
        } catch (error) {
            statusEl.className = 'status-message error';
            statusEl.textContent = error.message;
        }
    });
}

setupImport('Books', '/api/import/books');
setupImport('Members', '/api/import/users');
setupImport('Genres', '/api/import/genres');
