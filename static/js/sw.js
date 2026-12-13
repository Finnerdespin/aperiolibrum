/* AperioLibrum service worker: offline support.
 * Strategie: netwerk-first voor pagina's, alleen netwerk voor /api/, cache-first voor statische assets.
 * De app is multi-tenant + dynamisch, dus data blijft altijd netwerk-vers; alleen shell/static wordt gecached.
 */
const CACHE = "aperio-v23";
const PRECACHE = [
    "/static/css/00-tokens.css",
    "/static/css/01-base.css",
    "/static/css/02-thema-pwa.css",
    "/static/css/03-controls.css",
    "/static/css/04-bugmelder.css",
    "/static/css/05-dashboard.css",
    "/static/css/06-boosts-modal.css",
    "/static/css/07-login.css",
    "/static/css/08-boekdetail.css",
    "/static/css/09-import-responsive.css",
    "/static/css/10-tabel-toast.css",
    "/static/css/11-profiel-boek.css",
    "/static/css/12-landing.css",
    "/static/css/13-landing-prijzen.css",
    "/static/css/14-landing-abonnement.css",
    "/static/css/15-sidebar.css",
    "/static/landing/landing.css",
    "/static/js/common.js",
    "/static/js/theme.js",
    "/static/js/tactile-highlight.js",
    "/static/js/plan-builder.js",
    "/static/js/sidebar.js",
    "/static/js/pages/sublibraries.js",
    "/static/js/pages/admin.js",
    "/static/js/pages/bridge.js",
    "/static/js/pages/barcode_receiver.js",
    "/static/images/favicon.ico",
    "/static/images/brand-logo.png",
    "/static/manifest.json",
    "/static/images/icons/icon-192.png",
    "/static/images/icons/icon-512.png",
];

self.addEventListener("install", (event) => {
    event.waitUntil(
        caches.open(CACHE).then((cache) => cache.addAll(PRECACHE)).then(() => self.skipWaiting())
    );
});

self.addEventListener("activate", (event) => {
    event.waitUntil(
        caches.keys()
            .then((keys) => Promise.all(keys.map((k) => (k !== CACHE ? caches.delete(k) : null))))
            .then(() => self.clients.claim())
    );
});

// Statische assets: cache-first (snel + offline)
self.addEventListener("fetch", (event) => {
    const req = event.request;
    if (req.method !== "GET") return;
    const url = new URL(req.url);

    // Alleen same-origin voor offline caching
    if (url.origin !== location.origin) return;

    // API: alleen netwerk (geen caching van dynamische data)
    if (url.pathname.startsWith("/api/")) return;

    // Static assets: cache-first
    if (url.pathname.startsWith("/static/")) {
        event.respondWith(
            caches.match(req).then((cached) => {
                const fetched = fetch(req)
                    .then((res) => {
                        if (res && res.status === 200) {
                            const clone = res.clone();
                            caches.open(CACHE).then((cache) => cache.put(req, clone));
                        }
                        return res;
                    })
                    .catch(() => cached);
                return cached || fetched;
            })
        );
        return;
    }

    // Navigaties / pagina's: network-first met offline fallback naar homepage
    if (req.mode === "navigate") {
        event.respondWith(
            fetch(req)
                .then((res) => {
                    if (res && res.status === 200) {
                        const clone = res.clone();
                        caches.open(CACHE).then((cache) => cache.put(req, clone));
                    }
                    return res;
                })
                .catch(() =>
                    caches.match(req).then((cached) => cached || caches.match("/"))
                )
        );
    }
});
