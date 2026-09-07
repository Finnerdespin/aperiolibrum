/* ── PWA-installatieknop (rechtsonder naast het snelmenu) ──────────────
   Toont een install-knop wanneer de app installeerbaar is (beforeinstallprompt)
   of op iOS (altijd zichtbaar, want iOS vuurt geen beforeinstallprompt).
   Bij klik: native prompt als beschikbaar, anders een instructie-modal met
   platform-specifieke stappen. */
(function () {
    if (!('serviceWorker' in navigator)) return;

    var isInstalled = window.matchMedia('(display-mode: standalone)').matches || window.navigator.standalone === true;
    if (isInstalled) return;

    var ua = navigator.userAgent;
    var isIOS = /iPhone|iPad|iPod/i.test(ua);
    var deferredPrompt = null;

    function svg(vb, inner, cls) {
        return '<svg class="' + (cls || '') + '" viewBox="' + vb + '" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">' + inner + '</svg>';
    }

    function makeButton() {
        if (document.getElementById('aperioPwaInstall')) return;
        var btn = document.createElement('button');
        btn.type = 'button';
        btn.id = 'aperioPwaInstall';
        btn.className = 'float-action pwa-install';
        btn.style.display = 'none';
        btn.setAttribute('aria-label', 'App installeren');
        btn.title = 'App installeren';
        btn.innerHTML =
            svg('0 0 24 24',
                '<path d="M12 3v12"></path>' +
                '<path d="M7 10l5 5 5-5"></path>' +
                '<path d="M5 21h14"></path>');
        document.body.appendChild(btn);
        btn.addEventListener('click', onInstallClick);
        return btn;
    }

    function makeModal() {
        if (document.getElementById('aperioPwaModal')) return;
        var modal = document.createElement('div');
        modal.id = 'aperioPwaModal';
        modal.className = 'pwa-modal';
        modal.style.display = 'none';
        modal.innerHTML =
            '<div class="pwa-modal-content">' +
            '  <div class="pwa-modal-header">' +
            '    <h3 id="aperioPwaTitle">App installeren</h3>' +
            '    <button type="button" id="aperioPwaClose" class="pwa-close-btn" aria-label="Sluiten">&times;</button>' +
            '  </div>' +
            '  <div id="aperioPwaSteps" class="pwa-steps"></div>' +
            '</div>';
        document.body.appendChild(modal);
        modal.querySelector('#aperioPwaClose').addEventListener('click', function () {
            modal.style.display = 'none';
        });
        modal.addEventListener('click', function (e) {
            if (e.target === modal) modal.style.display = 'none';
        });
        return modal;
    }

    function stepsForPlatform() {
        if (isIOS) {
            if (ua.includes('CriOS')) {
                return '<p>1. Tik op de <strong>Delen</strong>-knop in de adresbalk van Chrome.</p>' +
                       '<p>2. Scroll omlaag en kies <strong>Zet op beginscherm</strong>.</p>';
            }
            if (ua.includes('FxiOS')) {
                return '<p>1. Open het <strong>menu</strong> (drie streepjes) onderaan.</p>' +
                       '<p>2. Tik op <strong>Delen</strong> en daarna <strong>Zet op beginscherm</strong>.</p>';
            }
            if (ua.includes('EdgiOS')) {
                return '<p>1. Tik het <strong>menu</strong> (drie puntjes) middenonder aan.</p>' +
                       '<p>2. Scroll omlaag en kies <strong>Zet op beginscherm</strong>.</p>';
            }
            return '<p>1. Tik op de <strong>Delen</strong>-knop in Safari (vierkant met pijl omhoog).</p>' +
                   '<p>2. Kies <strong>Zet op beginscherm</strong>.</p>';
        }
        if (/Android/i.test(ua) && !deferredPrompt) {
            return '<p>1. Tik op het <strong>menu</strong> van je browser (drie puntjes).</p>' +
                   '<p>2. Kies <strong>App installeren</strong> of <strong>Zet op beginscherm</strong>.</p>';
        }
        return '<p>1. Kijk in het browsermenu (drie puntjes of streepjes rechtsboven).</p>' +
               '<p>2. Klik op <strong>App installeren</strong> of <strong>Opslaan en delen</strong>.</p>';
    }

    function onInstallClick() {
        if (deferredPrompt) {
            deferredPrompt.prompt();
            deferredPrompt.userChoice.then(function (choice) {
                if (choice.outcome === 'accepted') {
                    document.getElementById('aperioPwaInstall').style.display = 'none';
                }
                deferredPrompt = null;
            });
            return;
        }
        var modal = makeModal();
        document.getElementById('aperioPwaTitle').textContent = isIOS ? 'Installeer op iOS' : 'App installeren';
        document.getElementById('aperioPwaSteps').innerHTML = stepsForPlatform();
        modal.style.display = 'flex';
    }

    function init() {
        var btn = makeButton();

        if (!isIOS && 'serviceWorker' in navigator) {
            window.addEventListener('beforeinstallprompt', function (e) {
                e.preventDefault();
                deferredPrompt = e;
                btn.style.display = 'flex';
            });
            window.addEventListener('appinstalled', function () {
                btn.style.display = 'none';
                if (document.getElementById('aperioPwaModal')) {
                    document.getElementById('aperioPwaModal').style.display = 'none';
                }
                deferredPrompt = null;
            });
        } else if (isIOS) {
            btn.style.display = 'flex';
        }
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();