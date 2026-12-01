/* Barcode-bridge: desktop toont de koppelcode, telefoon koppelt en verstuurt scans.
 * De bridge-endpoints zijn CSRF-exempt; scans komen server-side terecht en worden
 * door barcode_receiver.js op /books/ en /kiosk/ opgehaald. */
(function () {
    "use strict";

    var TOKEN_KEY = "aperioBridgeToken";
    var body = document.body;
    var mode = body.dataset.mode || "phone";
    var status = null;
    var lastScan = { text: "", at: 0 };
    var detector = null;
    var detectorTimer = null;
    var cameraStream = null;

    function showStatus(el, message, kind) {
        if (!el) return;
        el.className = "status-message" + (kind ? " " + kind : "");
        el.textContent = message || "";
    }

    async function requestJson(url, options) {
        try {
            var response = await fetch(url, options);
            var data = await response.json().catch(function () { return {}; });
            if (!response.ok) throw new Error(data.message || "Verzoek mislukt");
            return data;
        } catch (error) {
            throw error;
        }
    }

    function formatExpiry(iso) {
        if (!iso) return "Onbekende vervaltijd";
        var date = new Date(iso);
        if (isNaN(date.getTime())) return "Verloopt op " + iso.slice(0, 10);
        try {
            return "Geldig tot " + date.toLocaleString("nl-BE", {
                day: "numeric", month: "short", hour: "2-digit", minute: "2-digit"
            });
        } catch (e) {
            return "Geldig tot " + iso.slice(0, 16).replace("T", " ");
        }
    }

    /* ── Desktop: koppelcode tonen, verversen en intrekken ── */
    function initDesktop() {
        var codeEl = document.getElementById("bridgePairingCode");
        var expiryEl = document.getElementById("bridgePairingExpiry");
        var createBtn = document.getElementById("bridgeCreate");
        var revokeBtn = document.getElementById("bridgeRevoke");
        status = document.getElementById("bridgeStatus");
        if (!codeEl || !createBtn) return;

        var csrfToken = (document.querySelector('meta[name="csrf-token"]') || {}).content || '';
        var bootstrapToken = '';

        function render(code, expiresAt) {
            codeEl.textContent = code || "------";
            if (expiryEl) expiryEl.textContent = code ? formatExpiry(expiresAt) : "Nog geen actieve code.";
            if (revokeBtn) revokeBtn.disabled = !code;
            createBtn.textContent = code ? "Nieuwe code" : "Code maken";
        }

        async function refresh() {
            try {
                var data = await requestJson("/api/barcode/pairing");
                var pairing = data.pairing || null;
                render(pairing && pairing.code, pairing && pairing.expires_at);
            } catch (error) {
                showStatus(status, error.message || "Kon de koppelcode niet laden.", "error");
            }
        }

        createBtn.addEventListener("click", async function () {
            showStatus(status, "");
            try {
                var data = await requestJson("/api/barcode/pairing", {
                    method: "POST",
                    headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken },
                    body: JSON.stringify({})
                });
                bootstrapToken = data.token || '';
                render(data.code, data.expires_at);
                var link = window.location.origin + '/bridge/?mode=phone&code=' + encodeURIComponent(data.code) + '&token=' + encodeURIComponent(bootstrapToken);
                showStatus(status, "Nieuwe koppelcode aangemaakt. Open op je telefoon: " + link, "ok");
            } catch (error) {
                showStatus(status, error.message || "Geen code kunnen maken.", "error");
            }
        });

        if (revokeBtn) {
            revokeBtn.addEventListener("click", async function () {
                showStatus(status, "");
                try {
                    await requestJson("/api/barcode/pairing/revoke", {
                        method: "POST",
                        headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken },
                        body: JSON.stringify({})
                    });
                    bootstrapToken = '';
                    render(null, null);
                    showStatus(status, "Koppeling ingetrokken. Oude scans worden niet meer geleverd.", "ok");
                } catch (error) {
                    showStatus(status, error.message || "Koppeling intrekken mislukt.", "error");
                }
            });
        }

        render(codeEl.textContent === "------" ? "" : codeEl.textContent.trim(), codeEl.dataset.expires || "");
        refresh();
    }

    /* ── Telefoon: code inwisselen, camera en handmatige invoer ── */
    function initPhone() {
        var pairCard = document.getElementById("bridgePairCard");
        var scannerCard = document.getElementById("bridgeScannerCard");
        var codeInput = document.getElementById("bridgeCode");
        var deviceInput = document.getElementById("bridgeDeviceName");
        var pairBtn = document.getElementById("bridgePairBtn");
        var pairStatus = document.getElementById("bridgePairStatus");
        var scanStatus = document.getElementById("bridgeScanStatus");
        var manualInput = document.getElementById("bridgeManual");
        var manualBtn = document.getElementById("bridgeManualBtn");
        var cameraBtn = document.getElementById("bridgeCameraBtn");
        var forgetBtn = document.getElementById("bridgeForgetBtn");
        var video = document.getElementById("bridgeVideo");
        if (!pairCard || !scannerCard || !pairBtn) return;

        function storedToken() {
            try { return localStorage.getItem(TOKEN_KEY) || ""; } catch (e) { return ""; }
        }

        function saveToken(token) {
            try {
                if (token) localStorage.setItem(TOKEN_KEY, token);
                else localStorage.removeItem(TOKEN_KEY);
            } catch (e) {}
        }

        var tokenInput = document.getElementById('bridgeToken');
        var urlParams = new URLSearchParams(window.location.search || '');
        var urlCode = (urlParams.get('code') || '').replace(/\D/g, '').slice(0, 6);
        var urlToken = (urlParams.get('token') || '').trim();
        if (urlCode && codeInput) codeInput.value = urlCode;
        if (urlToken && tokenInput) tokenInput.value = urlToken;
        if (urlCode || urlToken) {
            try { window.history.replaceState({}, document.title, window.location.pathname + '?mode=phone'); } catch (e) {}
        }

        function stopCamera() {
            if (detectorTimer) { clearInterval(detectorTimer); detectorTimer = null; }
            if (cameraStream) {
                cameraStream.getTracks().forEach(function (track) { track.stop(); });
                cameraStream = null;
            }
            if (video) video.srcObject = null;
            if (cameraBtn) cameraBtn.textContent = "Camera starten";
        }

        function showScanner(message) {
            pairCard.classList.add("hidden");
            scannerCard.classList.remove("hidden");
            showStatus(scanStatus, message || "Gekoppeld. Klaar om te scannen.", "ok");
        }

        function showPair(message) {
            stopCamera();
            scannerCard.classList.add("hidden");
            pairCard.classList.remove("hidden");
            showStatus(pairStatus, message || "", message ? "error" : "");
        }

        function cleanText(value) {
            return String(value || "").replace(/[^A-Za-z0-9 ._-]/g, "").trim().slice(0, 128);
        }

        async function ingest(rawText, format) {
            var token = storedToken();
            var text = cleanText(rawText);
            if (!token) { showPair("Koppel eerst je telefoon met een code."); return; }
            if (!text) { showStatus(scanStatus, "Geen geldige barcode gelezen.", "error"); return; }
            if (lastScan.text === text && Date.now() - lastScan.at < 3000) return;
            lastScan = { text: text, at: Date.now() };
            showStatus(scanStatus, "Verzenden: " + text);
            try {
                await requestJson("/api/barcode/ingest", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ token: token, text: text, format: format || "manual" })
                });
                showStatus(scanStatus, "Verzonden: " + text, "ok");
            } catch (error) {
                if (error.message && /apparaat|gekoppeld/i.test(error.message)) {
                    saveToken("");
                    showPair("De koppeling is verlopen of ingetrokken. Voer opnieuw een code in.");
                    return;
                }
                showStatus(scanStatus, error.message || "Scan niet verzonden.", "error");
            }
        }

        pairBtn.addEventListener("click", async function () {
            var code = (codeInput.value || "").replace(/\D/g, "").trim();
            if (!/^\d{6}$/.test(code)) {
                showStatus(pairStatus, "Vul een zescijferige koppelcode in.", "error");
                return;
            }
            var token = (tokenInput && tokenInput.value ? tokenInput.value : urlToken).trim();
            if (!token) {
                showStatus(pairStatus, "Vul het koppeltoken uit de volledige koppellink in.", "error");
                return;
            }
            showStatus(pairStatus, "Koppelen...");
            try {
                var data = await requestJson("/api/barcode/pair", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        code: code,
                        device_name: (deviceInput.value || "").trim().slice(0, 80),
                        token: token
                    })
                });
                saveToken(data.token);
                showScanner("Gekoppeld. " + formatExpiry(data.expires_at) + ".");
            } catch (error) {
                showStatus(pairStatus, error.message || "Koppelen mislukt.", "error");
            }
        });

        codeInput.addEventListener("input", function () {
            codeInput.value = codeInput.value.replace(/\D/g, "").slice(0, 6);
        });
        codeInput.addEventListener("keydown", function (e) {
            if (e.key === "Enter") { e.preventDefault(); pairBtn.click(); }
        });

        manualBtn.addEventListener("click", function () {
            var value = manualInput.value;
            manualInput.value = "";
            ingest(value, "manual");
            manualInput.focus();
        });
        manualInput.addEventListener("keydown", function (e) {
            if (e.key === "Enter") { e.preventDefault(); manualBtn.click(); }
        });

        async function startCamera() {
            if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
                showStatus(scanStatus, "Camera niet beschikbaar in deze browser. Typ de code handmatig in.", "error");
                return;
            }
            if (!("BarcodeDetector" in window)) {
                showStatus(scanStatus, "Automatisch scannen wordt niet ondersteund door deze browser. Typ de code handmatig in.", "error");
                return;
            }
            try {
                cameraStream = await navigator.mediaDevices.getUserMedia({
                    video: { facingMode: { ideal: "environment" } }, audio: false
                });
                if (video) {
                    video.srcObject = cameraStream;
                    await video.play();
                }
                try {
                    detector = new window.BarcodeDetector({
                        formats: ["ean_13", "ean_8", "upc_a", "upc_e", "code_128", "code_39", "qr_code"]
                    });
                } catch (e) {
                    detector = null;
                }
                if (!detector) {
                    showStatus(scanStatus, "Dit barcodeformaat wordt niet ondersteund. Typ de code handmatig in.", "error");
                    return;
                }
                if (cameraBtn) cameraBtn.textContent = "Camera stoppen";
                detectorTimer = setInterval(async function () {
                    if (!video || !video.videoWidth || !detector) return;
                    try {
                        var found = await detector.detect(video);
                        if (found && found.length) {
                            await ingest(found[0].rawValue, found[0].format || "manual");
                        }
                    } catch (e) {}
                }, 400);
                showStatus(scanStatus, "Camera actief. Richt op een barcode.", "ok");
            } catch (error) {
                showStatus(scanStatus, "Camera niet gestart. Controleer de toestemming of typ de code handmatig in.", "error");
            }
        }

        if (cameraBtn) {
            cameraBtn.addEventListener("click", function () {
                if (cameraStream) { stopCamera(); showStatus(scanStatus, "Camera gestopt.", ""); }
                else startCamera();
            });
        }
        if (forgetBtn) {
            forgetBtn.addEventListener("click", function () {
                saveToken("");
                codeInput.value = "";
                showPair("Telefoon ontkoppeld. Voer een nieuwe code in.");
            });
        }

        if (storedToken()) showScanner("Deze telefoon is nog gekoppeld. Klaar om te scannen.");
    }

    if (mode === "desktop") initDesktop();
    else if (mode === "phone") initPhone();
})();
