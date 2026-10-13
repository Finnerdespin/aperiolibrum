/* Port van de "Build your plan"-component: pure JS, geen framework.
   SUBSCRIPTION_CATALOG spiegelt de geplande Supabase-structuur:
   - tiers + tierFeatures  -> public.subscriptions (rij per tier, BOOLEAN per feature)
   - features[...].monthlyPrice / purchasable / inDevelopment -> public.subscription_features
   In de echte app injecteert Flask dit object serverside ({{ catalog | tojson }}).
   Features met inDevelopment: true staan WEL in de DB maar worden NIET getoond. */

(function () {
    "use strict";

    var SUBSCRIPTION_CATALOG = {
        tiers: {
            starter: { displayName: "Starter", monthly: 20, yearly: 180,
                description: "De basis voor kleine bibliotheken: boeken, leden en uitleningen." },
            pro: { displayName: "Pro", monthly: 25, yearly: 220,
                description: "Voor bibliotheken die willen groeien met reserveringen en statistieken." },
            ultra: { displayName: "Ultra", monthly: 30, yearly: 275,
                description: "Alles, inclusief Discord-koppeling en prestaties." }
        },
        tierOrder: ["starter", "pro", "ultra"],
        /* public.subscriptions: feature -> { starter: bool, pro: bool, ultra: bool } */
        tierFeatures: {
            boeken:           { starter: true,  pro: true,  ultra: true  },
            uitleningen:      { starter: true,  pro: true,  ultra: true  },
            leden:            { starter: true,  pro: true,  ultra: true  },
            reserveringen:    { starter: false, pro: true,  ultra: true  },
            statistieken:     { starter: false, pro: true,  ultra: true  },
            exports:          { starter: false, pro: true,  ultra: true  },
            "e-mail_meldingen": { starter: false, pro: true, ultra: true },
            boek_aanvragen:   { starter: false, pro: true,  ultra: true  },
            discord:          { starter: false, pro: false, ultra: true  },
            prestaties:       { starter: false, pro: false, ultra: true  },
            /* Voorbeeld in-ontwikkeling: WEL in de DB, NIET in de UI */
            slimme_aanbevelingen: { starter: false, pro: false, ultra: false }
        },
        /* public.subscription_features: feature -> meta */
        features: {
            boeken:               { label: "Boeken",                 monthlyPrice: 0,  purchasable: false, inDevelopment: false, icon: "book" },
            uitleningen:          { label: "Uitleningen",            monthlyPrice: 0,  purchasable: false, inDevelopment: false, icon: "swap" },
            leden:                { label: "Leden",                  monthlyPrice: 0,  purchasable: false, inDevelopment: false, icon: "users" },
            reserveringen:        { label: "Reserveringen",          monthlyPrice: 3,  purchasable: true,  inDevelopment: false, icon: "calendar" },
            statistieken:         { label: "Statistieken",           monthlyPrice: 4,  purchasable: true,  inDevelopment: false, icon: "chart" },
            exports:              { label: "Exports",                monthlyPrice: 3,  purchasable: true,  inDevelopment: false, icon: "download" },
            "e-mail_meldingen":   { label: "E-mailmeldingen",        monthlyPrice: 3,  purchasable: true,  inDevelopment: false, icon: "mail" },
            boek_aanvragen:       { label: "Boek aanvragen",         monthlyPrice: 3,  purchasable: true,  inDevelopment: false, icon: "request" },
            discord:              { label: "Discord",                monthlyPrice: 4,  purchasable: true,  inDevelopment: false, icon: "discord" },
            prestaties:           { label: "Prestaties",             monthlyPrice: 5,  purchasable: true,  inDevelopment: false, icon: "trophy" },
            slimme_aanbevelingen: { label: "Slimme aanbevelingen",   monthlyPrice: 0,  purchasable: false, inDevelopment: true,  icon: "sparkles" }
        }
    };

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
        step: 2,                 /* start op stap 2 zodra een tier gekozen is; hier default 2 met starter */
        tier: "starter",
        addons: {}               /* feature -> true/false */
    };

    var el = {
        tierStep:    document.getElementById("tierStep"),
        addonStep:   document.getElementById("addonStep"),
        stepPill1:   document.getElementById("stepPill1"),
        stepPill2:   document.getElementById("stepPill2"),
        tierCards:   document.getElementById("tierCards"),
        addonList:   document.getElementById("addonList"),
        addonEmpty:  document.getElementById("addonEmpty"),
        selectionLine: document.getElementById("planSelectionLine"),
        total:       document.getElementById("planTotal"),
        breakdown:   document.getElementById("planBreakdown"),
        includedList: document.getElementById("includedList"),
        cta:         document.getElementById("planCta"),
        backToTiers: document.getElementById("backToTiers"),
        modal:       document.getElementById("requestModal"),
        modalRecap:  document.getElementById("modalRecap"),
        form:        document.getElementById("requestForm"),
        formError:   document.getElementById("formError"),
        modalCancel: document.getElementById("modalCancel"),
        toast:       document.getElementById("toast")
    };

    /* ---- selecties ---- */

    function includedInTier(feature, tier) {
        var row = SUBSCRIPTION_CATALOG.tierFeatures[feature];
        return !!(row && row[tier]);
    }

    function isHidden(feature) {
        var meta = SUBSCRIPTION_CATALOG.features[feature];
        return !meta || meta.inDevelopment;
    }

    /** Add-ons = koopbaar, niet in ontwikkeling, en niet al in het basistier inbegrepen. */
    function availableAddons(tier) {
        return Object.keys(SUBSCRIPTION_CATALOG.features).filter(function (f) {
            var meta = SUBSCRIPTION_CATALOG.features[f];
            return meta.purchasable && !meta.inDevelopment && !includedInTier(f, tier);
        });
    }

    function includedFeatures(tier) {
        return Object.keys(SUBSCRIPTION_CATALOG.tierFeatures).filter(function (f) {
            return includedInTier(f, tier) && !isHidden(f);
        });
    }

    function addonTotal() {
        return availableAddons(state.tier).reduce(function (sum, f) {
            return sum + (state.addons[f] ? SUBSCRIPTION_CATALOG.features[f].monthlyPrice : 0);
        }, 0);
    }

    function euro(n) { return "€" + n; }

    /* ---- render: stap 1 ---- */

    function renderTiers() {
        el.tierCards.innerHTML = "";
        SUBSCRIPTION_CATALOG.tierOrder.forEach(function (tierId) {
            var t = SUBSCRIPTION_CATALOG.tiers[tierId];
            var btn = document.createElement("button");
            btn.type = "button";
            btn.className = "tier-card" + (state.tier === tierId ? " is-selected" : "");
            btn.setAttribute("role", "radio");
            btn.setAttribute("aria-checked", state.tier === tierId ? "true" : "false");
            btn.innerHTML =
                '<div class="tier-card-name">' + t.displayName + "</div>" +
                '<div class="tier-card-price">' + euro(t.monthly) + ' <small>/maand</small></div>' +
                '<p class="tier-card-desc">' + t.description + "</p>" +
                '<span class="tier-card-cta">' + (state.tier === tierId ? "Gekozen" : "Kiezen") + "</span>";
            btn.addEventListener("click", function () {
                state.tier = tierId;
                state.addons = {};           /* add-ons opnieuw kiezen bij ander tier */
                showStep(2);
                renderAll();
            });
            el.tierCards.appendChild(btn);
        });
    }

    /* ---- render: stap 2 ---- */

    function renderAddons() {
        var list = availableAddons(state.tier);
        el.addonList.innerHTML = "";
        el.addonEmpty.classList.toggle("invisible", list.length > 0);

        list.forEach(function (feature) {
            var meta = SUBSCRIPTION_CATALOG.features[feature];
            var li = document.createElement("li");
            li.className = "addon-row";

            var icon = document.createElement("span");
            icon.className = "addon-icon";
            icon.innerHTML = ICONS[meta.icon] || ICONS.sparkles;
            icon.setAttribute("aria-hidden", "true");

            var info = document.createElement("div");
            info.className = "addon-info";
            info.innerHTML =
                '<div class="addon-name">' + meta.label + "</div>" +
                '<div class="addon-price">+' + euro(meta.monthlyPrice) + "/maand</div>";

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
        var tier = SUBSCRIPTION_CATALOG.tiers[state.tier];
        var count = availableAddons(state.tier).filter(function (f) { return state.addons[f]; }).length;
        var addOnSum = addonTotal();

        el.selectionLine.textContent =
            "Basistier " + tier.displayName.toLowerCase() + " + " + count + " add-on" + (count === 1 ? "" : "s") + " geselecteerd";
        el.total.textContent = euro(tier.monthly + addOnSum);
        el.breakdown.textContent = "Basis: " + euro(tier.monthly) + " + Add-ons: " + euro(addOnSum);

        el.includedList.innerHTML = "";
        includedFeatures(state.tier).forEach(function (feature) {
            var meta = SUBSCRIPTION_CATALOG.features[feature];
            var li = document.createElement("li");
            li.innerHTML =
                '<span class="included-check" aria-hidden="true">' + ICONS.check + "</span>" +
                "<span>" + meta.label + "</span>";
            el.includedList.appendChild(li);
        });
    }

    function renderAll() {
        renderTiers();
        renderAddons();
        renderSummary();
    }

    /* ---- navigatie ---- */

    function showStep(n) {
        state.step = n;
        el.tierStep.classList.toggle("invisible", n !== 1);
        el.addonStep.classList.toggle("invisible", n !== 2);
        el.stepPill1.classList.toggle("is-active", n === 1);
        el.stepPill2.classList.toggle("is-active", n === 2);
        if (n === 1) { renderTiers(); }
    }

    el.stepPill1.addEventListener("click", function () { showStep(1); });
    el.stepPill2.addEventListener("click", function () { showStep(2); });
    el.backToTiers.addEventListener("click", function () { showStep(1); });

    /* ---- CTA: aanvraagformulier ---- */

    function selectedAddonFeatures() {
        return availableAddons(state.tier).filter(function (f) { return state.addons[f]; });
    }

    function openModal() {
        var tier = SUBSCRIPTION_CATALOG.tiers[state.tier];
        var addOns = selectedAddonFeatures();
        var lines = [
            "<strong>Basistier:</strong> " + tier.displayName + " (" + euro(tier.monthly) + "/maand)",
            "<strong>Add-ons:</strong> " + (addOns.length
                ? addOns.map(function (f) {
                    return SUBSCRIPTION_CATALOG.features[f].label + " (+" + euro(SUBSCRIPTION_CATALOG.features[f].monthlyPrice) + ")";
                }).join(", ")
                : "geen"),
            "<strong>Totaal:</strong> " + euro(tier.monthly + addonTotal()) + "/maand"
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

    el.form.addEventListener("submit", function (e) {
        e.preventDefault();
        var email = document.getElementById("reqEmail").value.trim();
        if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
            el.formError.textContent = "Vul een geldig e-mailadres in.";
            el.formError.classList.remove("invisible");
            return;
        }

        var payload = {
            library: document.getElementById("reqLibrary").value.trim() || null,
            email: email,
            base_tier: state.tier,
            add_ons: selectedAddonFeatures(),
            monthly_total: SUBSCRIPTION_CATALOG.tiers[state.tier].monthly + addonTotal(),
            message: document.getElementById("reqMessage").value.trim() || null
        };

        /* In de echte app: POST /api/subscription-requests (Flask, slaat op in
           public.subscription_requests + mailt de super-owners). De statische
           port logt het payload en toont een bevestiging. */
        console.log("POST /api/subscription-requests", payload);

        closeModal();
        el.form.reset();
        showToast("Aanvraag verstuurd! We nemen snel contact op.");
    });

    function showToast(text) {
        el.toast.textContent = text;
        el.toast.classList.remove("invisible");
        setTimeout(function () { el.toast.classList.add("invisible"); }, 4000);
    }

    /* ---- init ---- */

    renderAll();
    showStep(2);
})();
