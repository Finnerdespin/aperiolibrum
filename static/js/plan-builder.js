/* "Bouw je abonnement"-wizard op de landingspagina: pure JS, geen framework.
   De catalogus komt serverside uit Flask (public.subscription_features) en wordt
   als window.SUBSCRIPTION_CATALOG in main.html geïnjecteerd; deze module rendert
   alleen nog. Er zijn geen tiers meer: de bezoeker start met het basispakket
   (base, prijs uit de DB) en kiest daar add-ons bovenop (per maand of per jaar).
   Gratis features (free = true) zijn altijd inbegrepen. De aanvraag gaat via een
   mailto naar subscriptions@aperiolibrum.com (geen backend). */

(function () {
    "use strict";

    var SUBSCRIPTION_CATALOG = window.SUBSCRIPTION_CATALOG || null;

    var ICONS = {
        book:     '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/></svg>',
        swap:     '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17 2l4 4-4 4"/><path d="M3 11v-1a4 4 0 0 1 4-4h14"/><path d="M7 22l-4-4 4-4"/><path d="M21 13v1a4 4 0 0 1-4 4H3"/></svg>',
        users:    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>',
        calendar: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/></svg>',
        chart:    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 3v18h18"/><path d="M7 14l4-4 4 3 5-6"/></svg>',
        download: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="M7 10l5 5 5-5"/><path d="M12 15V3"/></svg>',
        mail:     '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="4" width="20" height="16" rx="2"/><path d="M22 7l-10 6L2 7"/></svg>',
        request:  '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 5v14M5 12h14"/></svg>',
        discord:  '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="9" cy="12" r="1.5"/><circle cx="15" cy="12" r="1.5"/><path d="M7.5 7.5C9 7 10.5 6.7 12 6.7s3 .3 4.5.8c2.5 3.5 3.5 7 3.2 11-1.5 1-3 1.7-4.5 2l-1-1.7c.8-.2 1.7-.6 2.4-1.1M7.5 7.5C5 11 4 14.5 4.3 18c1.5 1 3 1.7 4.5 2l1-1.7c-.8-.2-1.7-.6-2.4-1.1"/></svg>',
        trophy:   '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M8 21h8M12 17v4M7 4h10v6a5 5 0 0 1-10 0V4z"/><path d="M17 6h3a3 3 0 0 1-3 3M7 6H4a3 3 0 0 0 3 3"/></svg>',
        sparkles: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l1.8 4.7L18.5 9.5 13.8 11.3 12 16l-1.8-4.7L5.5 9.5l4.7-1.8L12 3z"/><path d="M19 15l.9 2.1L22 18l-2.1.9L19 21l-.9-2.1L16 18l2.1-.9L19 15z"/></svg>',
        vakanties: '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3.5 19.5a1 1 0 0 0 1.73.44l2.83-2.83a1 1 0 0 1 1.42 1.17l-1.06 2.05a1 1 0 0 1-.32.78l-3.5 2.5a1 1 0 0 1-1.64-.58l-2.83 2.83a1 1 0 0 1-.7-.31l1.96-3.37Z"/><circle cx="8.5" cy="8.5" r="3"/><path d="M15.5 19.5a1 1 0 0 0 1.73.44l2.83-2.83a1 1 0 0 1 1.42 1.17l-1.06 2.05a1 1 0 0 1-.32.78l-3.5 2.5a1 1 0 0 1-1.64-.58l-2.83 2.83a1 1 0 0 1-.7-.31l1.96-3.37Z"/></svg>',
        voorraadcontrole: '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="6" width="18" height="14" rx="2" ry="2"/><rect x="5" y="10" width="14" height="6" rx="1" ry="1"/><rect x="9" y="10" width="14" height="6" rx="1" ry="1"/><rect x="13" y="10" width="14" height="6" rx="1" ry="1"/></svg>',
        'xp-leaderboard': '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 9l12-9L6 9Z"/><path d="M6 15h12"/><path d="M12 9v6l6-3"/></svg>',
        check:    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M20 6L9 17l-5-5"/></svg>'
    };

    var state = {
        period: "monthly",
        addons: {},
        package: null
    };

    var el = {
        addonStep:     document.getElementById("addonStep"),
        addonList:     document.getElementById("addonList"),
        addonEmpty:    document.getElementById("addonEmpty"),
        addonSection:  document.getElementById("addonSection"),
        carouselTrack: document.getElementById("carouselTrack"),
        carouselPrev:  document.getElementById("carouselPrev"),
        carouselNext:  document.getElementById("carouselNext"),
        packageDetail: document.getElementById("packageDetail"),
        total:         document.getElementById("planTotal"),
        planPer:       document.getElementById("planPer"),
        breakdown:     document.getElementById("planBreakdown"),
        includedList:  document.getElementById("includedList"),
        cta:           document.getElementById("planCta"),
        billingToggle: document.getElementById("billingToggle"),
        billingToggleTop: document.getElementById("billingToggleTop"),
        modal:         document.getElementById("requestModal"),
        modalRecap:    document.getElementById("modalRecap"),
        form:          document.getElementById("requestForm"),
        formError:     document.getElementById("formError"),
        modalCancel:   document.getElementById("modalCancel"),
        toast:         document.getElementById("toast")
    };
    var billingOpts = el.billingToggle ? el.billingToggle.querySelectorAll(".billing-opt") : [];
    var billingOptsTop = el.billingToggleTop ? el.billingToggleTop.querySelectorAll(".billing-opt") : [];

    function metaOf(feature) { return SUBSCRIPTION_CATALOG.features[feature]; }
    function featureLabel(feature) {
        var m = metaOf(feature);
        return m ? m.label : feature;
    }

    function isHidden(feature) {
        var meta = metaOf(feature);
        return !meta || meta.inDevelopment;
    }

    /** Add-ons = koopbaar, niet in ontwikkeling en niet al gratis inbegrepen. */
    function availableAddons() {
        var pkgFeats = packageFeatures();
        return (SUBSCRIPTION_CATALOG.addons || []).filter(function (f) {
            var meta = metaOf(f);
            if (!meta || meta.inDevelopment || meta.free) return false;
            if (pkgFeats.indexOf(f) !== -1) return false; // already in package
            return meta.purchasable;
        });
    }

    function includedFeatures() {
        return (SUBSCRIPTION_CATALOG.included || []).filter(function (f) {
            return !isHidden(f);
        });
    }

    /* ---- prijzen (afhankelijk van maand/jaar) ---- */

    function basePrice() {
        var base = SUBSCRIPTION_CATALOG.base || {};
        return state.period === "yearly" ? (base.yearlyPrice || 0) : (base.monthlyPrice || 0);
    }
    function addonPrice(meta) { return state.period === "yearly" ? meta.yearlyPrice : meta.monthlyPrice; }
    function perLabel() { return state.period === "yearly" ? "/jaar" : "/maand"; }

    function addonTotal() {
        var pkgPrice = packagePrice(selectedPackage());
        var pkgFeats = packageFeatures();
        var addOnSum = availableAddons().reduce(function (sum, f) {
            if (pkgFeats.indexOf(f) !== -1) return sum; // already in package, don't double-charge
            return sum + (state.addons[f] ? addonPrice(metaOf(f)) : 0);
        }, 0);
        return pkgPrice + addOnSum;
    }

    function euro(n) {
        var v = Math.round((n || 0) * 100) / 100;
        return "\u20ac" + (v % 1 === 0 ? v : v.toFixed(2));
    }

    /* ---- render: add-ons ---- */

    function packagePrice(pkg) {
        if (!pkg) return 0;
        return state.period === "yearly" ? (pkg.yearlyPrice || 0) : (pkg.monthlyPrice || 0);
    }

    function selectedPackage() {
        var pkgs = SUBSCRIPTION_CATALOG.packages || [];
        for (var i = 0; i < pkgs.length; i++) {
            if (pkgs[i].name === state.package) return pkgs[i];
        }
        return null;
    }

    function packageFeatures() {
        var pkg = selectedPackage();
        return pkg ? (pkg.features || []) : [];
    }

    // Alle items in de carousel: pakketten (op prijs) + "Eigen pakket"
    function allCarouselItems() {
        var pkgs = (SUBSCRIPTION_CATALOG.packages || []).slice().sort(function (a, b) {
            return (state.period === "yearly" ? (a.yearlyPrice || 0) : (a.monthlyPrice || 0)) -
                   (state.period === "yearly" ? (b.yearlyPrice || 0) : (b.monthlyPrice || 0));
        });
        var items = pkgs.map(function (p) { return { type: "package", data: p }; });
        items.push({ type: "custom", data: { name: "__custom__", label: "Eigen pakket samenstellen", monthlyPrice: 0, yearlyPrice: 0, features: [], badge: "", icon: "sparkles" } });
        return items;
    }

    // state.activeIndex = index of the center/featured card
    if (typeof state.activeIndex === "undefined") state.activeIndex = 1;

    function renderCarousel() {
        if (!el.carouselTrack) return;
        var items = allCarouselItems();
        if (items.length === 0) return;
        // clamp
        if (state.activeIndex < 0) state.activeIndex = 0;
        if (state.activeIndex >= items.length) state.activeIndex = items.length - 1;

        el.carouselTrack.innerHTML = "";
        var n = items.length;
        // show 3: left, center, right (with wrap-around)
        var indices = [];
        if (n === 1) indices = [0];
        else if (n === 2) indices = [0, 1];
        else {
            var left = (state.activeIndex - 1 + n) % n;
            var center = state.activeIndex;
            var right = (state.activeIndex + 1) % n;
            indices = [left, center, right];
        }

        indices.forEach(function (idx, pos) {
            var item = items[idx];
            var card = document.createElement("div");
            card.className = "carousel-card" + (pos === 1 || (n < 3 && idx === state.activeIndex) ? " carousel-center" : " carousel-side");
            if (pos === 0) card.classList.add("carousel-left");
            if (pos === 2) card.classList.add("carousel-right");

            var isCustom = item.type === "custom";
            var pkg = item.data;
            var price = state.period === "yearly" ? (pkg.yearlyPrice || 0) : (pkg.monthlyPrice || 0);

            card.innerHTML =
                '<div class="carousel-badge">' + (pkg.badge ? pkg.badge : '') + '</div>' +
                '<div class="carousel-icon">' + (ICONS[pkg.icon] || ICONS.sparkles) + '</div>' +
                '<div class="carousel-name">' + pkg.label + '</div>' +
                '<div class="carousel-desc">' + ((pkg.features || []).length > 0 ? (pkg.features || []).map(function(f) { return featureLabel(f); }).join(', ') : 'Geen add-ons') + '</div>' +
                '<div class="carousel-price">' + (isCustom ? 'Kies zelf' : euro(price) + perLabel()) + '</div>' +
                '<div class="carousel-features">' + (pkg.features || []).map(function(f) { return '• ' + featureLabel(f); }).join('<br>') + '</div>' +
                (pos === 1 || (n < 3 && idx === state.activeIndex) ? '<button type="button" class="carousel-choose-btn">Kies dit pakket</button>' : '');

            card.addEventListener("click", function (e) {
                if (e.target && e.target.classList && e.target.classList.contains('carousel-choose-btn')) return;
                if (pos === 1) return; // center: do nothing on card click (use button)
                // shift carousel en selecteer nieuw middelste pakket
                if (pos === 0) state.activeIndex = (state.activeIndex - 1 + n) % n;
                else state.activeIndex = (state.activeIndex + 1) % n;
                var newCenter = items[state.activeIndex];
                applyPackage(newCenter.type === "custom" ? "__custom__" : newCenter.data.name);
                // Toon addon sectie, verberg carousel
                if (el.addonSection) el.addonSection.style.display = 'block';
                if (el.carouselTrack) el.carouselTrack.style.display = 'none';
                if (el.carouselPrev) el.carouselPrev.style.display = 'none';
                if (el.carouselNext) el.carouselNext.style.display = 'none';
                var summaryStep2 = document.getElementById('summaryStep');
                if (summaryStep2) {
                    summaryStep2.style.display = 'none';
                    var grid2 = summaryStep2.closest('.builder-grid');
                    if (grid2) grid2.classList.add('carousel-full-width');
                }
                var changePkg2 = document.getElementById('changePackageSection');
                if (changePkg2) changePkg2.style.display = 'block';
            });

            var chooseBtn = card.querySelector('.carousel-choose-btn');
            if (chooseBtn) {
                chooseBtn.addEventListener('click', function (e) {
                    e.stopPropagation();
                    var centerItem = items[state.activeIndex];
                    applyPackage(centerItem.type === "custom" ? "__custom__" : centerItem.data.name);
                    if (el.addonSection) el.addonSection.style.display = 'block';
                    if (el.carouselTrack) el.carouselTrack.style.display = 'none';
                    if (el.carouselPrev) el.carouselPrev.style.display = 'none';
                    if (el.carouselNext) el.carouselNext.style.display = 'none';
                    var summaryStep = document.getElementById('summaryStep');
                    if (summaryStep) {
                        summaryStep.style.display = 'none';
                        var grid = summaryStep.closest('.builder-grid');
                        if (grid) grid.classList.add('carousel-full-width');
                    }
                    var changePkg = document.getElementById('changePackageSection');
                    if (changePkg) changePkg.style.display = 'block';
                });
            }

            el.carouselTrack.appendChild(card);
        });

        // update detail text
        if (el.packageDetail) {
            var centerItem = items[state.activeIndex];
            if (centerItem.type === "custom") {
                el.packageDetail.innerHTML = "<p>Kies zelf welke add-ons je wilt — alle extra's zijn hieronder beschikbaar.</p>";
            } else {
                var p = centerItem.data;
                el.packageDetail.innerHTML = "<p><strong>" + p.label + "</strong> bevat: " + (p.features || []).map(function(f) { return featureLabel(f); }).join(", ") + "</p>";
            }
        }
    }

    function applyPackage(name) {
        Object.keys(state.addons).forEach(function (f) { state.addons[f] = false; });
        if (name === "__custom__") {
            state.package = "__custom__";
        } else if (name) {
            state.package = name;
            var pkg = selectedPackage();
            if (pkg) {
                (pkg.features || []).forEach(function (f) {
                    state.addons[f] = true;
                });
            }
        } else {
            state.package = null;
        }
        renderAll();
    }

    function selectedPackage() {
        var pkgs = SUBSCRIPTION_CATALOG.packages || [];
        for (var i = 0; i < pkgs.length; i++) {
            if (pkgs[i].name === state.package) return pkgs[i];
        }
        return null;
    }

    // navigation arrows
    if (el.carouselPrev) {
        el.carouselPrev.addEventListener("click", function () {
            var items = allCarouselItems();
            state.activeIndex = (state.activeIndex - 1 + items.length) % items.length;
            var center = items[state.activeIndex];
            applyPackage(center.type === "custom" ? "__custom__" : center.data.name);
        });
    }
    if (el.carouselNext) {
        el.carouselNext.addEventListener("click", function () {
            var items = allCarouselItems();
            state.activeIndex = (state.activeIndex + 1) % items.length;
            var center = items[state.activeIndex];
            applyPackage(center.type === "custom" ? "__custom__" : center.data.name);
        });
    }

    // "Verander pakket" knop: toon carousel weer en verberg samenvatting/addons
    var changePkgBtn = document.getElementById("changePackageBtn");
    if (changePkgBtn) {
        changePkgBtn.addEventListener("click", function () {
            state.package = null;
            Object.keys(state.addons).forEach(function (f) { state.addons[f] = false; });
            if (el.carouselTrack) el.carouselTrack.style.display = 'block';
            if (el.carouselPrev) el.carouselPrev.style.display = 'block';
            if (el.carouselNext) el.carouselNext.style.display = 'block';
            var addonSection = document.getElementById('addonSection');
            if (addonSection) addonSection.style.display = 'none';
            var changePkg = document.getElementById('changePackageSection');
            if (changePkg) changePkg.style.display = 'none';
            var summaryStep = document.getElementById('summaryStep');
            if (summaryStep) {
                summaryStep.style.display = 'none';
                var grid = summaryStep.closest('.builder-grid');
                if (grid) grid.classList.add('carousel-full-width');
            }
            renderCarousel();
        });
    }

    // initial: center on the middle package (index 1 if 3+ packages)
    var initItems = allCarouselItems();
    if (initItems.length >= 3) state.activeIndex = 1;
    else state.activeIndex = 0;
    var initCenter = initItems[state.activeIndex];
    if (initCenter) {
        applyPackage(initCenter.type === "custom" ? "__custom__" : initCenter.data.name);
    }
    function renderAddons() {
        var list = availableAddons();
        el.addonList.innerHTML = "";
        el.addonEmpty.classList.toggle("invisible", list.length > 0);

        list.forEach(function (feature) {
            var meta = metaOf(feature);
            var li = document.createElement("li");
            li.className = "addon-row";

            var icon = document.createElement("span");
            icon.className = "addon-icon";
            icon.innerHTML = ICONS[meta.icon] || ICONS.sparkles;
            icon.setAttribute("aria-hidden", "true");

            var info = document.createElement("div");
            info.className = "addon-info";
            info.innerHTML =
                '<div class="addon-name">' + meta.label +
                    (meta.badge ? ' <span class="addon-badge">' + meta.badge + "</span>" : "") +
                "</div>" +
                '<div class="addon-price">+' + euro(addonPrice(meta)) + perLabel() + "</div>";

            var toggle = document.createElement("button");
            toggle.type = "button";
            toggle.className = "addon-toggle";
            toggle.setAttribute("role", "switch");
            toggle.setAttribute("aria-checked", state.addons[feature] ? "true" : "false");
            toggle.setAttribute("aria-label", meta.label + " aan/uit");
            toggle.addEventListener("click", function () {
                state.addons[feature] = !state.addons[feature];
                toggle.setAttribute("aria-checked", state.addons[feature] ? "true" : "false");
                renderSummary();
            });

            li.appendChild(icon);
            li.appendChild(info);
            li.appendChild(toggle);
            el.addonList.appendChild(li);
        });
    }

    function renderSummary() {
        var baseValue = basePrice();
        var addOnSum = addonTotal();

        el.total.textContent = euro(baseValue + addOnSum);
        el.planPer.textContent = perLabel();
        el.breakdown.textContent =
            "Basis " + euro(baseValue) + " + add-ons " + euro(addOnSum) + " " + perLabel();

        el.includedList.innerHTML = "";
        includedFeatures().forEach(function (feature) {
            var meta = metaOf(feature);
            var li = document.createElement("li");
            li.innerHTML =
                '<span class="included-check" aria-hidden="true">' + ICONS.check + "</span>" +
                "<span>" + meta.label + "</span>";
            el.includedList.appendChild(li);
        });
    }

    function renderAll() {
        renderCarousel();
        renderAddons();
        renderSummary();
    }

    /* ---- betaalperiode ---- */

    function setPeriod(period) {
        state.period = period === "yearly" ? "yearly" : "monthly";
        Array.prototype.forEach.call(billingOpts, function (b) {
            b.classList.toggle("is-active", b.getAttribute("data-period") === state.period);
        });
        Array.prototype.forEach.call(billingOptsTop, function (b) {
            b.classList.toggle("is-active", b.getAttribute("data-period") === state.period);
        });
        renderAll();
    }

    Array.prototype.forEach.call(billingOpts, function (b) {
        b.addEventListener("click", function () { setPeriod(b.getAttribute("data-period")); });
    });
    Array.prototype.forEach.call(billingOptsTop, function (b) {
        b.addEventListener("click", function () { setPeriod(b.getAttribute("data-period")); });
    });

    /* ---- CTA: aanvraagformulier ---- */

    function selectedAddonFeatures() {
        var result = availableAddons().filter(function (f) { return state.addons[f]; });
        // add package features that aren't already in result
        packageFeatures().forEach(function (f) {
            if (result.indexOf(f) === -1) result.push(f);
        });
        return result;
    }

    function periodWord() { return state.period === "yearly" ? "jaarlijks" : "maandelijks"; }
    function baseLabel() { return (SUBSCRIPTION_CATALOG.base || {}).label || "Abonnement"; }

    function openModal() {
        var addOns = selectedAddonFeatures();
        var label = function (f) {
            var m = metaOf(f);
            return m.label + " (+" + euro(addonPrice(m)) + perLabel() + ")";
        };
        var lines = [
            "<strong>Basispakket:</strong> " + baseLabel() + " (" + euro(basePrice()) + perLabel() + ")",
            "<strong>Add-ons:</strong> " + (addOns.length ? addOns.map(label).join(", ") : "geen"),
            "<strong>Totaal:</strong> " + euro(basePrice() + addonTotal()) + perLabel() + " (" + periodWord() + ")"
        ];
        el.modalRecap.innerHTML = lines.join("<br>");
        el.formError.classList.add("invisible");
        el.modal.classList.remove("invisible");
        document.getElementById("reqEmail").focus();
    }

    function closeModal() {
        el.modal.classList.add("invisible");
    }

    el.cta.addEventListener("click", openModal);
    el.modalCancel.addEventListener("click", closeModal);
    el.modal.addEventListener("click", function (e) {
        if (e.target === el.modal) { closeModal(); }
    });

    var REQUEST_EMAIL = "subscriptions@aperiolibrum.com";

    el.form.addEventListener("submit", function (e) {
        e.preventDefault();
        var email = document.getElementById("reqEmail").value.trim();
        if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
            el.formError.textContent = "Vul een geldig e-mailadres in.";
            el.formError.classList.remove("invisible");
            return;
        }

        var addOns = selectedAddonFeatures();
        var library = document.getElementById("reqLibrary").value.trim();
        var message = document.getElementById("reqMessage").value.trim();
        var total = basePrice() + addonTotal();

        var lines = [
            "Basispakket: " + baseLabel() + " (" + euro(basePrice()) + perLabel() + ")",
            "Betaalperiode: " + periodWord(),
            "Add-ons: " + (addOns.length
                ? addOns.map(function (f) {
                    var m = metaOf(f);
                    return m.label + " (+" + euro(addonPrice(m)) + perLabel() + ")";
                }).join(", ")
                : "geen"),
            "Totaal: " + euro(total) + perLabel(),
            "",
            "Bibliotheek: " + (library || "-"),
            "Contact e-mail: " + email
        ];
        if (message) { lines.push("", "Bericht:", message); }

        /* Geen backend: de aanvraag gaat via het e-mailprogramma van de bezoeker
           naar subscriptions@aperiolibrum.com. */
        var mailto = "mailto:" + REQUEST_EMAIL +
            "?subject=" + encodeURIComponent("Aanvraag abonnement: " + baseLabel()) +
            "&body=" + encodeURIComponent(lines.join("\n"));

        window.location.href = mailto;

        closeModal();
        el.form.reset();
        showToast("Je e-mailprogramma opent met de aanvraag.");
    });

    function showToast(text) {
        el.toast.textContent = text;
        el.toast.classList.remove("invisible");
        setTimeout(function () { el.toast.classList.add("invisible"); }, 4000);
    }

    /* ---- init ---- */

    /* Zonder catalogus (leeg/DB-fout) of zonder de wizard-DOM niets doen, zodat
       de landingspagina niet met JS-fouten blijft zitten. */
    if (!SUBSCRIPTION_CATALOG || !SUBSCRIPTION_CATALOG.features || !el.addonStep) { return; }

    // Initial: summaryStep hidden → carousel full width
    var _ss = document.getElementById('summaryStep');
    var _grid = _ss ? _ss.closest('.builder-grid') : null;
    if (_grid && _ss && _ss.style.display === 'none') {
        _grid.classList.add('carousel-full-width');
    }

    renderAll();
})();
