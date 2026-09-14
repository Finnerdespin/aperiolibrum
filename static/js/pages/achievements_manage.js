document.querySelectorAll('.ach-toggle').forEach(btn => {
    btn.addEventListener('click', async () => {
        const statusEl = document.getElementById('achManageStatus');
        statusEl.className = 'status-message';
        statusEl.textContent = '';

        const key = btn.dataset.key;
        const userUuid = btn.dataset.userUuid;
        const earned = btn.dataset.earned === '1';
        const method = earned ? 'DELETE' : 'POST';
        const label = btn.closest('.achievement-card').querySelector('.achievement-info strong').textContent;

        const origText = btn.textContent;
        const origClass = btn.className;
        btn.disabled = true;

        try {
            const resp = await fetch(`/api/members/${userUuid}/achievements/${key}`, {method});
            const data = await resp.json();
            if (!resp.ok) throw new Error(data.message || 'Actie mislukt');

            btn.dataset.earned = earned ? '0' : '1';
            btn.textContent = earned ? 'Geven' : 'Afnemen';
            btn.classList.toggle('primary', earned);
            btn.classList.toggle('danger', !earned);
            const card = document.getElementById(`ach-card-${key}`);
            if (card) {
                card.classList.toggle('earned', !earned);
                card.classList.toggle('locked', earned);
            }
            statusEl.className = 'status-message success';
            statusEl.textContent = earned ? `'${label}' ingetrokken.` : `'${label}' toegekend.`;
        } catch (error) {
            statusEl.className = 'status-message error';
            statusEl.textContent = error.message;
            btn.textContent = origText;
            btn.className = origClass;
        } finally {
            btn.disabled = false;
        }
    });
});

/* ── XP beheren (owner/super_owner) ─────────────────────────────── */
const xpAddBtn = document.getElementById('xpAddBtn');
if (xpAddBtn) {
    const xpInput = document.getElementById('xpAmount');
    const xpSubBtn = document.getElementById('xpSubBtn');
    const statusEl = document.getElementById('xpStatus');
    const xpLevelVal = document.getElementById('xpLevelVal');
    const xpTotalVal = document.getElementById('xpTotalVal');
    const memberLevelVal = document.getElementById('memberLevelVal');

    async function adjustXp(sign, btn) {
        statusEl.className = 'status-message';
        statusEl.textContent = '';
        const amount = Math.abs(parseInt(xpInput.value || '10', 10));
        if (!amount || amount > 1000) {
            statusEl.className = 'status-message error';
            statusEl.textContent = 'Voer een bedrag tussen 1 en 1000 in.';
            return;
        }
        btn.disabled = true;
        try {
            const resp = await fetch(`/api/members/${btn.dataset.userUuid}/xp`, {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({amount: sign * amount})
            });
            const data = await resp.json();
            if (!resp.ok) throw new Error(data.message || 'Actie mislukt');
            const p = data.progress;
            if (xpLevelVal) xpLevelVal.textContent = p.level + (p.maxed ? ' (max)' : '');
            if (xpTotalVal) xpTotalVal.textContent = p.xp;
            if (memberLevelVal) memberLevelVal.textContent = `Level ${p.level}${p.maxed ? ' (max)' : ''} (${p.xp} XP)`;
            statusEl.className = 'status-message success';
            statusEl.textContent = data.message || 'XP bijgewerkt.';
        } catch (error) {
            statusEl.className = 'status-message error';
            statusEl.textContent = error.message;
        } finally {
            btn.disabled = false;
        }
    }

    xpAddBtn.addEventListener('click', () => adjustXp(1, xpAddBtn));
    xpSubBtn.addEventListener('click', () => adjustXp(-1, xpSubBtn));
}

/* ── XP-boosts (owner/super_owner) ─────────────────────────────── */
function formatBoostRemaining(expiresAtIso) {
    if (!expiresAtIso) return 'verlopen';
    const diffMs = new Date(expiresAtIso).getTime() - Date.now();
    if (isNaN(diffMs) || diffMs <= 0) return 'verlopen';
    const minutes = Math.floor(diffMs / 60000);
    if (minutes < 60) return minutes + ' minuut' + (minutes === 1 ? '' : 'en');
    const hours = Math.floor(minutes / 60);
    if (hours < 24) return hours + ' uur';
    const days = Math.floor(hours / 24);
    return days + ' dag' + (days === 1 ? '' : 'en');
}

function renderBoostRemaining() {
    const remainEl = document.getElementById('boostRemaining');
    if (!remainEl) return;
    const host = document.querySelector('[data-expires-at]');
    remainEl.textContent = host ? formatBoostRemaining(host.dataset.expiresAt) : '';
}

renderBoostRemaining();
setInterval(renderBoostRemaining, 60000);

const xpBoostX2Btn = document.getElementById('xpBoostX2Btn');
const xpBoostX3Btn = document.getElementById('xpBoostX3Btn');
const boostStatusEl = document.getElementById('boostStatus');

function setBoostDisplay(multiplier, expiresAtIso) {
    const card = document.getElementById('boostCard');
    if (!card) return;
    if (expiresAtIso) card.dataset.expiresAt = expiresAtIso;
    const titleEl = document.getElementById('boostTitle');
    if (titleEl) titleEl.textContent = 'Actieve boost: x' + multiplier;
    const subEl = document.getElementById('boostSub');
    if (subEl) subEl.innerHTML = '<span id="boostRemaining"></span> resterend';
    renderBoostRemaining();
}

async function grantBoost(btn, multiplier) {
    boostStatusEl.className = 'status-message';
    boostStatusEl.textContent = '';
    if (window.setButtonLoading) window.setButtonLoading(btn, true);
    try {
        const resp = await fetch(`/api/members/${btn.dataset.userUuid}/xp-boost`, {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({multiplier})
        });
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.message || 'Actie mislukt');
        setBoostDisplay(data.multiplier, data.expires_at);
        boostStatusEl.className = 'status-message success';
        boostStatusEl.textContent = data.message + ' (x' + data.multiplier + ')';
    } catch (error) {
        boostStatusEl.className = 'status-message error';
        boostStatusEl.textContent = error.message;
    } finally {
        if (window.setButtonLoading) window.setButtonLoading(btn, false);
    }
}

if (xpBoostX2Btn) xpBoostX2Btn.addEventListener('click', () => grantBoost(xpBoostX2Btn, 2));
if (xpBoostX3Btn) xpBoostX3Btn.addEventListener('click', () => grantBoost(xpBoostX3Btn, 3));