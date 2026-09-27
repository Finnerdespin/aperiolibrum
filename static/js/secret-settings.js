const PAGE = document.currentScript;
const MODE = PAGE ? PAGE.dataset.mode : null;

if (MODE === "panel") {
    const libSelect = document.getElementById("vLibrary");
    const memberSelect = document.getElementById("vMember");
    const genBtn = document.getElementById("genBtn");
    const genStatus = document.getElementById("genStatus");
    const genResult = document.getElementById("genResult");
    const genUrl = document.getElementById("genUrl");

    if (!libSelect || !memberSelect || !genBtn || !genStatus) {
        throw new Error("Panel-elementen ontbreken");
    }

    fetch("/api/libraries", { credentials: "same-origin" })
        .then(r => (r.ok ? r.json() : Promise.reject()))
        .then(d => {
            libSelect.innerHTML = '<option value="">Kies een bibliotheek...</option>';
            (d.libraries || []).forEach(name => {
                const opt = document.createElement("option");
                opt.value = name;
                opt.textContent = name;
                libSelect.appendChild(opt);
            });
        })
        .catch(() => {
            genStatus.textContent = "Kon bibliotheken niet laden.";
        });

    libSelect.addEventListener("change", async () => {
        memberSelect.innerHTML = '<option value="">Laden...</option>';
        memberSelect.disabled = true;
        genBtn.disabled = true;
        if (!libSelect.value) {
            memberSelect.innerHTML = '<option value="">Kies eerst een bibliotheek</option>';
            return;
        }
        try {
            const resp = await fetch(`/api/secret/members?library=${encodeURIComponent(libSelect.value)}`, {
                credentials: "same-origin"
            });
            const data = await resp.json();
            if (!resp.ok) throw new Error(data.message || "Ophalen mislukt");
            memberSelect.innerHTML = '<option value="">Kies een persoon...</option>';
            (data.members || []).forEach(m => {
                const opt = document.createElement("option");
                opt.value = m.uuid;
                opt.textContent = m.has_password ? m.name : `${m.name} (geen wachtwoord)`;
                opt.disabled = !m.has_password;
                memberSelect.appendChild(opt);
            });
            memberSelect.disabled = false;
        } catch (err) {
            showToast(err.message || "Er ging iets mis.", "fail");
            memberSelect.innerHTML = '<option value="">-</option>';
        }
    });

    memberSelect.addEventListener("change", () => {
        genBtn.disabled = !memberSelect.value;
    });

    genBtn.addEventListener("click", async () => {
        genStatus.textContent = "";
        if (window.setButtonLoading) window.setButtonLoading(genBtn, true);
        try {
            const resp = await fetch("/api/secret/generate-link", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                credentials: "same-origin",
                body: JSON.stringify({ library: libSelect.value, user_uuid: memberSelect.value })
            });
            const data = await resp.json();
            if (!resp.ok) throw new Error(data.message || "Genereren mislukt");
            genUrl.value = data.url;
            genResult.classList.remove("invisible");
        } catch (err) {
            showToast(err.message || "Er ging iets mis.", "fail");
        } finally {
            if (window.setButtonLoading) window.setButtonLoading(genBtn, false);
        }
    });

    document.getElementById("copyBtn").addEventListener("click", () => {
        navigator.clipboard.writeText(genUrl.value)
            .then(() => showToast("Link gekopieerd!", "success"))
            .catch(() => {
                genUrl.select();
                document.execCommand("copy");
                showToast("Link gekopieerd!", "success");
            });
    });

    /* ── Bug melden: can_report per gebruiker wisselen ── */
    const cLibrary = document.getElementById("cLibrary");
    const cMember = document.getElementById("cMember");
    const cToggleBtn = document.getElementById("cToggleBtn");
    const cStatus = document.getElementById("cStatus");
    let cMembers = [];

    fetch("/api/libraries", { credentials: "same-origin" })
        .then(r => (r.ok ? r.json() : Promise.reject()))
        .then(d => {
            cLibrary.innerHTML = '<option value="">Kies een bibliotheek...</option>';
            (d.libraries || []).forEach(name => {
                const opt = document.createElement("option");
                opt.value = name;
                opt.textContent = name;
                cLibrary.appendChild(opt);
            });
        })
        .catch(() => {
            cStatus.textContent = "Kon bibliotheken niet laden.";
        });

    cLibrary.addEventListener("change", async () => {
        cMember.innerHTML = '<option value="">Laden...</option>';
        cMember.disabled = true;
        cToggleBtn.disabled = true;
        cStatus.textContent = "";
        if (!cLibrary.value) {
            cMember.innerHTML = '<option value="">Kies eerst een bibliotheek</option>';
            return;
        }
        try {
            const resp = await fetch(`/api/secret/members?library=${encodeURIComponent(cLibrary.value)}`, {
                credentials: "same-origin"
            });
            const data = await resp.json();
            if (!resp.ok) throw new Error(data.message || "Ophalen mislukt");
            cMembers = data.members || [];
            cMember.innerHTML = '<option value="">Kies een persoon...</option>';
            cMembers.forEach(m => {
                const opt = document.createElement("option");
                opt.value = m.uuid;
                opt.textContent = `${m.name} (bug melden: ${m.can_report ? "aan" : "uit"})`;
                cMember.appendChild(opt);
            });
            cMember.disabled = false;
        } catch (err) {
            showToast(err.message || "Er ging iets mis.", "fail");
            cMember.innerHTML = '<option value="">-</option>';
        }
    });

    cMember.addEventListener("change", () => {
        const m = cMembers.find(x => x.uuid === cMember.value);
        if (!m) {
            cToggleBtn.disabled = true;
            cStatus.textContent = "";
            return;
        }
        cToggleBtn.disabled = false;
        cStatus.className = "status-message";
        cStatus.textContent = m.can_report
            ? "Deze gebruiker mag momenteel WEL bugs melden."
            : "Deze gebruiker mag momenteel GEEN bugs melden.";
    });

    cToggleBtn.addEventListener("click", async () => {
        const m = cMembers.find(x => x.uuid === cMember.value);
        if (!m) return;
        const newValue = !m.can_report;
        cToggleBtn.disabled = true;
        if (window.setButtonLoading) window.setButtonLoading(cToggleBtn, true);
        try {
            const resp = await fetch("/api/secret/can-report", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                credentials: "same-origin",
                body: JSON.stringify({ library: cLibrary.value, user_uuid: m.uuid, value: newValue })
            });
            const data = await resp.json();
            if (!resp.ok) throw new Error(data.message || "Opslaan mislukt");
            m.can_report = newValue;
            const opt = Array.from(cMember.options).find(o => o.value === m.uuid);
            if (opt) opt.textContent = `${m.name} (bug melden: ${m.can_report ? "aan" : "uit"})`;
            cStatus.className = "status-message success";
            cStatus.textContent = m.can_report
                ? "Toestemming WEL gegeven om bugs te melden."
                : "Toestemming verwijderd om bugs te melden.";
            showToast("Toestemming bijgewerkt.", "success");
        } catch (err) {
            showToast(err.message || "Er ging iets mis.", "fail");
        } finally {
            if (window.setButtonLoading) window.setButtonLoading(cToggleBtn, false);
            cToggleBtn.disabled = false;
        }
    });
}

if (MODE === "verify") {
    const form = document.getElementById("verifyForm");
    // Bij een verlopen/gebruikte/ongeldige link toont de pagina alleen een melding en geen formulier.
    if (form) {
        form.addEventListener("submit", async e => {
            e.preventDefault();
            const token = document.getElementById("verifyToken").value;
            const email = document.getElementById("email_input").value.trim();
            const password = document.getElementById("password_user").value;

            if (!email || !password) {
                showToast("Vul alle velden in.", "fail");
                return;
            }

            try {
                const resp = await fetch("/api/secret/verify-login", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    credentials: "same-origin",
                    body: JSON.stringify({ token, email, password })
                });
                const data = await resp.json().catch(() => ({}));
                if (!resp.ok) {
                    showToast(data.message || "Inloggen mislukt. Check de inloggegevens.", "fail");
                    return;
                }
                location.href = "/home/";
            } catch (err) {
                showToast("Er ging iets mis. Probeer het opnieuw.", "fail");
            }
        });
    }
}
