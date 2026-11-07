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
        packageSelect: document.getElementById("packageSelect"),
        total:         document.getElementById("planTotal"),
        planPer:       document.getElementById("planPer"),
        breakdown:     document.getElementById("planBreakdown"),
        includedList:  document.getElementById("includedList"),
        cta:           document.getElementById("planCta"),
        billingToggle: document.getElementById("billingToggle"),
        modal:         document.getElementById("requestModal"),
        modalRecap:    document.getElementById("modalRecap"),
        form:          document.getElementById("requestForm"),
        formError:     document.getElementById("formError"),
        modalCancel:   document.getElementById("modalCancel"),
        toast:         document.getElementById("toast")
    };
    var billingOpts = el.billingToggle ? el.billingToggle.querySelectorAll(".billing-opt") : [];

    function metaOf(feature) { return SUBSCRIPTION_CATALOG.features[feature]; }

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

    function renderPackages() {
        if (!el.packageSelect) return;
        var pkgs = SUBSCRIPTION_CATALOG.packages || [];
        el.packageSelect.innerHTML = '<option value="">Geen pakket (alleen basis)</option>';
        var customOpt = document.createElement("option");
        customOpt.value = "__custom__";
        customOpt.textContent = "Eigen pakket samenstellen";
        if (state.package === "__custom__") customOpt.selected = true;
        el.packageSelect.appendChild(customOpt);
        pkgs.forEach(function (pkg) {
            var opt = document.createElement("option");
            opt.value = pkg.name;
            opt.textContent = pkg.label + " (+" + euro(packagePrice(pkg)) + perLabel() + ")";
            if (state.package === pkg.name) opt.selected = true;
            el.packageSelect.appendChild(opt);
        });
    }

    function applyPackage(name) {
        Object.keys(state.addons).forEach(function (f) { state.addons[f] = false; });
        if (name === '__custom__') {
            state.package = '__custom__';
            // all addons remain toggleable, none pre-enabled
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

    if (el.packageSelect) {
        el.packageSelect.addEventListener("change", function () {
            applyPackage(el.packageSelect.value);
        });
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
        renderPackages();
        renderAddons();
        renderSummary();
    }

    /* ---- betaalperiode ---- */

    function setPeriod(period) {
        state.period = period === "yearly" ? "yearly" : "monthly";
        Array.prototype.forEach.call(billingOpts, function (b) {
            b.classList.toggle("is-active", b.getAttribute("data-period") === state.period);
        });
        renderAll();
    }

    Array.prototype.forEach.call(billingOpts, function (b) {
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

    renderAll();
})();
