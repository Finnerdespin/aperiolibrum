/* Kioskmodus: scannen -> mandje -> ledenpas scannen -> bevestigen.
 *
 * Terugbrengen gebeurt direct bij het scannen van een boek dat uitgeleend is;
 * beschikbare boeken komen in het mandje en worden in één keer uitgeleend op
 * het moment dat de lener zijn ledenpas scant (of zichzelf opzoekt). De
 * daadwerkelijke lening loopt via de bestaande /api/loans-endpoints, zodat
 * reserveringen, XP en prestaties ongewijzigd blijven werken.
 */
(function () {
    "use strict";

    var state = "start";            /* start | scan | confirm | result */
    var basket = [];                /* [{uuid, name, reserved_for}] */
    var busy = false;
    var chain = Promise.resolve();  /* scannen serializeren zodat niets verloren gaat */
    var resetTimer = null;
    var flashTimer = null;
    var searchTimer = null;
    var lastMembers = [];

    var els = {
        start: document.getElementById("kioskStartCard"),
        scan: document.getElementById("kioskScanCard"),
        confirm: document.getElementById("kioskConfirmCard"),
        result: document.getElementById("kioskResultCard"),
        code: document.getElementById("kioskCode"),
        basket: document.getElementById("kioskBasket"),
        clear: document.getElementById("kioskClearBtn"),
        toConfirm: document.getElementById("kioskToConfirmBtn"),
        memberCode: document.getElementById("kioskMemberCode"),
        bookSearch: document.getElementById("kioskBookSearch"),
        bookResults: document.getElementById("kioskBookResults"),
        memberSearch: document.getElementById("kioskMemberSearch"),
        memberResults: document.getElementById("kioskMemberResults"),
        back: document.getElementById("kioskBackBtn"),
        again: document.getElementById("kioskAgainBtn"),
        resultBody: document.getElementById("kioskResultBody"),
        flash: document.getElementById("kioskFlash"),
        exitBtn: document.getElementById("kioskExitBtn"),
        exitModal: document.getElementById("kioskExitModal"),
        exitPin: document.getElementById("kioskExitPin"),
        exitStatus: document.getElementById("kioskExitStatus"),
        exitCancel: document.getElementById("kioskExitCancel"),
        exitConfirm: document.getElementById("kioskExitConfirm"),
        fsBtn: document.getElementById("kioskFsBtn")
    };

    if (!els.start || !els.code) return;

    function esc(value) {
        return String(value === null || value === undefined ? "" : value).replace(/[&<>"']/g, function (c) {
            return {"&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;"}[c];
        });
    }

    function flash(message, kind) {
        els.flash.className = "kiosk-flash " + (kind === "error" ? "error" : "ok");
        els.flash.textContent = message;
        clearTimeout(flashTimer);
        flashTimer = setTimeout(function () {
            els.flash.classList.add("hidden");
        }, kind === "error" ? 3400 : 2400);
    }

    function focusEl(el) {
        if (el && typeof el.focus === "function") {
            try { el.focus(); } catch (e) {}
        }
    }

    function focusActiveInput() {
        if (state === "scan") {
            focusEl(els.code);
        } else if (state === "confirm" && document.activeElement !== els.memberSearch) {
            focusEl(els.memberCode);
        }
    }

    function showPanel(name) {
        ["start", "scan", "confirm", "result"].forEach(function (key) {
            els[key].classList.toggle("hidden", key !== name);
        });
        state = name;
        if (name !== "result") clearTimeout(resetTimer);
        focusActiveInput();
    }

    function dueDate() {
        var d = new Date();
        d.setDate(d.getDate() + 21);
        return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
    }

    function fmtDate(iso) {
        var parts = String(iso).split("-");
        if (parts.length !== 3) return iso;
        var d = new Date(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2]));
        try {
            return d.toLocaleDateString("nl-BE", {day: "numeric", month: "short"});
        } catch (e) {
            return iso;
        }
    }

    function enqueue(task) {
        chain = chain.then(task).catch(function () {});
        return chain;
    }

    /* ── Scannen: één invoerveld per stap, Enter start de afhandeling ── */

    function bindScanInput(input, handler) {
        input.addEventListener("keydown", function (e) {
            if (e.key !== "Enter") return;
            e.preventDefault();
            var value = input.value.trim();
            input.value = "";
            if (!value) return;
            enqueue(function () { return handler(value); });
        });
    }

    function handleBookScan(raw) {
        var code = String(raw).trim();
        if (!code) return Promise.resolve();

        return fetch("/api/kiosk/book?code=" + encodeURIComponent(code))
            .then(function (res) {
                return res.json().then(function (data) {
                    if (res.ok) return handleBook(data.book);
                    if (res.status === 404) return hintAboutMemberCode(code);
                    flash(data.message || "Boek niet gevonden", "error");
                });
            })
            .catch(function () {
                flash("Geen verbinding met de server", "error");
            });
    }

    function handleBook(book) {
        if (book.state === "loaned") return returnBook(book);
        addToBasket(book);
        return Promise.resolve();
    }

    function returnBook(book) {
        return fetch("/api/loans/" + encodeURIComponent(book.uuid) + "/return", {method: "POST"})
            .then(function (res) {
                return res.json().then(function (data) {
                    if (!res.ok) {
                        flash(data.message || "Terugbrengen mislukt", "error");
                        return;
                    }
                    var suffix = book.borrower ? " (was van " + book.borrower + ")" : "";
                    flash("Teruggebracht: " + book.name + suffix, "ok");
                });
            })
            .catch(function () {
                flash("Geen verbinding met de server", "error");
            });
    }

    /* Een onbekende code kan een ledenpas zijn; zeg dat dan meteen. */
    function hintAboutMemberCode(code) {
        var bare = String(code).replace(/[^A-Za-z0-9]/g, "").toUpperCase();
        if (!bare) {
            flash("Geen boek gevonden met code " + code, "error");
            return Promise.resolve();
        }
        return fetch("/api/kiosk/members?q=" + encodeURIComponent(bare))
            .then(function (res) { return res.json(); })
            .then(function (data) {
                var hit = exactMember((data && data.members) || [], bare);
                if (hit) {
                    flash("Dat is de ledenpas van " + hit.name + ". Scan eerst je boeken.", "error");
                } else {
                    flash("Geen boek gevonden met code " + code, "error");
                }
            })
            .catch(function () {
                flash("Geen boek gevonden met code " + code, "error");
            });
    }

    function exactMember(members, bareCode) {
        for (var i = 0; i < members.length; i++) {
            var code = String(members[i].code || "").replace(/[^A-Za-z0-9]/g, "").toUpperCase();
            if (code && code === bareCode) return members[i];
        }
        return null;
    }

    function addToBasket(book) {
        for (var i = 0; i < basket.length; i++) {
            if (basket[i].uuid === book.uuid) {
                flash("Staat al in je mandje: " + book.name, "error");
                return;
            }
        }
        basket.push({uuid: book.uuid, name: book.name, reserved_for: book.reserved_for});
        renderBasket();
        flash("Toegevoegd: " + book.name, "ok");
    }

    function renderBasket() {
        els.basket.innerHTML = basket.map(function (item, index) {
            var note = item.reserved_for ? " · gereserveerd voor " + esc(item.reserved_for) : "";
            return "<li>" +
                "<span class=\"kiosk-basket-name\">" + esc(item.name) + note + "</span>" +
                "<button type=\"button\" class=\"kiosk-remove\" data-index=\"" + index + "\" aria-label=\"Verwijderen\">&times;</button>" +
                "</li>";
        }).join("");
        var count = basket.length;
        els.toConfirm.classList.toggle("hidden", count === 0);
        els.toConfirm.textContent = "Bevestigen — scan je ledenpas (" + count + ")";
    }

    /* ── Bevestigen: ledenpas scannen of zelf zoeken ── */

    function resolveMemberCode(raw) {
        var q = String(raw).trim();
        if (!q) return Promise.resolve();
        var bare = q.replace(/[^A-Za-z0-9]/g, "").toUpperCase();

        return fetch("/api/kiosk/members?q=" + encodeURIComponent(bare))
            .then(function (res) { return res.json(); })
            .then(function (data) {
                var hit = exactMember((data && data.members) || [], bare);
                if (!hit) {
                    flash("Geen lid met code " + q, "error");
                    return;
                }
                return confirmMember(hit);
            })
            .catch(function () {
                flash("Geen verbinding met de server", "error");
            });
    }

    function confirmMember(member) {
        if (busy) return Promise.resolve();
        if (!basket.length) {
            /* Zonder boeken is dit een opzoeking: toon de openstaande leningen. */
            var host = window.KioskHost;
            if (host && host.lookupMember) return host.lookupMember(member);
            flash("Scan eerst je boeken.", "error");
            return Promise.resolve();
        }
        busy = true;

        var items = basket.slice();
        var due = dueDate();
        var results = [];

        var sequence = items.reduce(function (prev, item) {
            return prev.then(function () {
                return fetch("/api/loans", {
                    method: "POST",
                    headers: {"Content-Type": "application/json"},
                    body: JSON.stringify({book_uuid: item.uuid, user_uuid: member.uuid, due_date: due})
                }).then(function (res) {
                    return res.json().then(function (data) {
                        results.push({name: item.name, ok: res.ok, message: data.message || ""});
                    });
                }).catch(function () {
                    results.push({name: item.name, ok: false, message: "Geen verbinding met de server"});
                });
            });
        }, Promise.resolve());

        return sequence
            .then(function () { return fetchLoans(member.uuid); })
            .then(function (loans) {
                basket = [];
                renderBasket();
                renderResult(member, results, loans);
                showPanel("result");
            })
            .then(function () { busy = false; }, function () { busy = false; });
    }

    function fetchLoans(uuid) {
        return fetch("/api/kiosk/members/" + encodeURIComponent(uuid) + "/loans")
            .then(function (res) { return res.ok ? res.json() : {count: 0, loans: []}; })
            .catch(function () { return {count: 0, loans: []}; });
    }

    function renderResult(member, results, loans) {
        els.again.textContent = "Volgende lener";
        var okCount = results.filter(function (r) { return r.ok; }).length;
        var active = (loans && loans.loans) || [];
        var overdue = active.filter(function (l) { return l.overdue; }).length;
        var firstDue = null;
        active.forEach(function (l) {
            if (l.due_date && (!firstDue || l.due_date < firstDue)) firstDue = l.due_date;
        });

        var avatar = member.avatar_url
            ? "<img class=\"kiosk-avatar kiosk-avatar-lg\" src=\"" + esc(member.avatar_url) + "\" alt=\"\">"
            : "<span class=\"kiosk-avatar kiosk-avatar-fallback kiosk-avatar-lg\">" + esc(String(member.name || "?").charAt(0)) + "</span>";

        var html = "<div class=\"kiosk-result-head\">" + avatar + "<div>" +
            "<h2>Uitgeleend aan " + esc(member.name) + "</h2>" +
            "<p class=\"kiosk-hint\">" + okCount + " van de " + results.length + " boeken uitgeleend" +
            (firstDue ? " · inleveren voor " + esc(fmtDate(firstDue)) : "") + "</p>" +
            "</div></div>";

        html += "<ul class=\"kiosk-basket kiosk-result-list\">" + results.map(function (r) {
            return "<li><span class=\"kiosk-basket-name\">" + (r.ok ? "&#10003; " : "&#10007; ") +
                esc(r.name) + (r.ok ? "" : " — " + esc(r.message)) + "</span></li>";
        }).join("") + "</ul>";

        html += "<p class=\"kiosk-loans\">Actieve leningen: <strong>" + (loans.count || 0) + "</strong>" +
            (overdue ? " <span class=\"kiosk-overdue\">" + overdue + " over tijd</span>" : "") + "</p>";

        els.resultBody.innerHTML = html;
        clearTimeout(resetTimer);
        resetTimer = setTimeout(function () { showPanel("scan"); }, 15000);
    }

    function renderMembers(members) {
        lastMembers = members;
        if (!members.length) {
            els.memberResults.innerHTML = "<div class=\"book-result empty\">Geen lid gevonden</div>";
        } else {
            els.memberResults.innerHTML = members.map(function (m) {
                var avatar = m.avatar_url
                    ? "<img class=\"kiosk-avatar\" src=\"" + esc(m.avatar_url) + "\" alt=\"\">"
                    : "<span class=\"kiosk-avatar kiosk-avatar-fallback\">" + esc(String(m.name || "?").charAt(0)) + "</span>";
                return "<div class=\"book-result\" data-uuid=\"" + esc(m.uuid) + "\">" +
                    "<span class=\"book-info kiosk-member-info\">" + avatar +
                    "<span class=\"kiosk-member-text\"><span class=\"book-title\">" + esc(m.name) + "</span>" +
                    "<span class=\"book-genre\">" + esc(m.code || m.email || "") + "</span></span></span></div>";
            }).join("");
        }
        els.memberResults.classList.add("visible");
    }

    /* ── Fullscreen, verlaten en de panelen ── */

    function toggleFullscreen() {
        try {
            if (document.fullscreenElement) {
                if (document.exitFullscreen) document.exitFullscreen();
            } else if (document.documentElement.requestFullscreen) {
                var p = document.documentElement.requestFullscreen();
                if (p && p.catch) p.catch(function () {});
            }
        } catch (e) {}
    }

    function leaveKiosk() {
        try {
            if (document.fullscreenElement && document.exitFullscreen) document.exitFullscreen();
        } catch (e) {}
        window.location.href = "/home/";
    }

    function openExitModal() {
        els.exitStatus.className = "status-message";
        els.exitStatus.textContent = "";
        els.exitPin.value = "";
        els.exitModal.classList.remove("hidden");
        focusEl(els.exitPin);
    }

    function closeExitModal() {
        els.exitModal.classList.add("hidden");
        focusActiveInput();
    }

    function tryExit() {
        var pin = els.exitPin.value.trim();
        if (!pin) {
            els.exitStatus.className = "status-message error";
            els.exitStatus.textContent = "Vul de kiosk-PIN in.";
            return;
        }
        fetch("/api/kiosk/unlock", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({pin: pin})
        }).then(function (res) {
            return res.json().then(function (data) {
                if (!res.ok) {
                    els.exitStatus.className = "status-message error";
                    els.exitStatus.textContent = data.message || "Verkeerde PIN.";
                    els.exitPin.select();
                    return;
                }
                leaveKiosk();
            });
        }).catch(function () {
            els.exitStatus.className = "status-message error";
            els.exitStatus.textContent = "Geen verbinding met de server";
        });
    }

    /* ── Koppelen ── */

    document.getElementById("kioskStartBtn").addEventListener("click", function () {
        toggleFullscreen();
        showPanel("scan");
    });

    els.fsBtn.addEventListener("click", toggleFullscreen);
    document.addEventListener("fullscreenchange", function () {
        els.fsBtn.classList.toggle("hidden", !!document.fullscreenElement);
    });

    bindScanInput(els.code, handleBookScan);
    bindScanInput(els.memberCode, resolveMemberCode);

    els.clear.addEventListener("click", function () {
        basket = [];
        renderBasket();
        flash("Mandje geleegd", "ok");
    });

    els.toConfirm.addEventListener("click", function () { showPanel("confirm"); });
    els.back.addEventListener("click", function () { showPanel("scan"); });
    els.again.addEventListener("click", function () {
        clearTimeout(resetTimer);
        showPanel("scan");
    });

    els.basket.addEventListener("click", function (e) {
        var btn = e.target && e.target.closest ? e.target.closest(".kiosk-remove") : null;
        if (!btn) return;
        basket.splice(Number(btn.getAttribute("data-index")), 1);
        renderBasket();
        focusActiveInput();
    });

    els.memberSearch.addEventListener("input", function () {
        clearTimeout(searchTimer);
        var q = els.memberSearch.value.trim();
        if (!q) {
            els.memberResults.classList.remove("visible");
            return;
        }
        searchTimer = setTimeout(function () {
            fetch("/api/kiosk/members?q=" + encodeURIComponent(q))
                .then(function (res) { return res.json(); })
                .then(function (data) { renderMembers((data && data.members) || []); })
                .catch(function () {});
        }, 250);
    });

    els.memberResults.addEventListener("click", function (e) {
        var row = e.target && e.target.closest ? e.target.closest(".book-result[data-uuid]") : null;
        if (!row) return;
        var uuid = row.getAttribute("data-uuid");
        for (var i = 0; i < lastMembers.length; i++) {
            if (lastMembers[i].uuid === uuid) {
                els.memberResults.classList.remove("visible");
                els.memberSearch.value = "";
                confirmMember(lastMembers[i]);
                return;
            }
        }
    });

    els.exitBtn.addEventListener("click", openExitModal);
    els.exitCancel.addEventListener("click", closeExitModal);
    els.exitConfirm.addEventListener("click", tryExit);
    els.exitPin.addEventListener("keydown", function (e) {
        if (e.key === "Enter") {
            e.preventDefault();
            tryExit();
        } else if (e.key === "Escape") {
            closeExitModal();
        }
    });

    document.addEventListener("click", function (e) {
        if (e.target && e.target.closest && e.target.closest("input, button, a")) return;
        focusActiveInput();
    });

    renderBasket();
    showPanel("start");

    /* Gedeelde internals voor het zoekmenu (kiosk-search.js). */
    window.KioskHost = {
        els: els,
        esc: esc,
        flash: flash,
        fmtDate: fmtDate,
        addToBasket: addToBasket,
        showPanel: showPanel,
        fetchLoans: fetchLoans,
        scheduleReset: function (ms) {
            clearTimeout(resetTimer);
            resetTimer = setTimeout(function () { showPanel("scan"); }, ms);
        }
    };
})();
