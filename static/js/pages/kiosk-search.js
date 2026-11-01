/* Boekzoekmenu voor de kiosk (toestellen zonder barcode-scanner).
   Wordt geladen na kiosk.js en gebruikt window.KioskHost. */
(function () {
    "use strict";

    var host = window.KioskHost;
    if (!host) return;

    var els = host.els;
    if (!els.bookSearch || !els.bookResults) return;

    var lastBooks = [];
    var timer = null;

    function renderBooks(books) {
        lastBooks = books;
        if (!books.length) {
            els.bookResults.innerHTML = "<div class=\"book-result empty\">Geen boek gevonden</div>";
        } else {
            els.bookResults.innerHTML = books.map(function (b) {
                var sub = b.state === "loaned"
                    ? "uitgeleend door " + (b.borrower || "iemand")
                    : (b.state === "reserved" ? "gereserveerd" : (b.code || b.genre || "beschikbaar"));
                return "<div class=\"book-result\" data-uuid=\"" + host.esc(b.uuid) + "\">" +
                    "<span class=\"book-info\"><span class=\"book-title\">" + host.esc(b.name) + "</span>" +
                    "<span class=\"book-genre\">" + host.esc(sub) + "</span></span></div>";
            }).join("");
        }
        els.bookResults.classList.add("visible");
    }

    function pickBook(book) {
        if (book.state === "loaned") {
            host.flash("Uitgeleend door " + (book.borrower || "iemand") +
                (book.due_date ? " — inleveren voor " + host.fmtDate(book.due_date) : ""), "error");
            return;
        }
        if (book.state === "reserved") {
            host.flash("Dit boek is gereserveerd.", "error");
            return;
        }
        host.addToBasket(book);
    }

    els.bookSearch.addEventListener("input", function () {
        clearTimeout(timer);
        var q = els.bookSearch.value.trim();
        if (q.length < 2) {
            els.bookResults.classList.remove("visible");
            els.bookResults.innerHTML = "";
            return;
        }
        timer = setTimeout(function () {
            fetch("/api/kiosk/books?q=" + encodeURIComponent(q))
                .then(function (res) { return res.json(); })
                .then(function (data) { renderBooks((data && data.books) || []); })
                .catch(function () {});
        }, 250);
    });

    els.bookResults.addEventListener("click", function (e) {
        var row = e.target && e.target.closest ? e.target.closest(".book-result[data-uuid]") : null;
        if (!row) return;
        var uuid = row.getAttribute("data-uuid");
        for (var i = 0; i < lastBooks.length; i++) {
            if (lastBooks[i].uuid === uuid) {
                els.bookResults.classList.remove("visible");
                els.bookSearch.value = "";
                pickBook(lastBooks[i]);
                return;
            }
        }
    });

    /* ── Lid opzoeken zonder boeken: toon de openstaande leningen ── */

    function lookupMember(member) {
        return host.fetchLoans(member.uuid).then(function (loans) {
            renderLookup(member, loans);
            host.showPanel("result");
        });
    }

    function renderLookup(member, loans) {
        var active = (loans && loans.loans) || [];
        var overdue = active.filter(function (l) { return l.overdue; }).length;
        var avatar = member.avatar_url
            ? "<img class=\"kiosk-avatar kiosk-avatar-lg\" src=\"" + host.esc(member.avatar_url) + "\" alt=\"\">"
            : "<span class=\"kiosk-avatar kiosk-avatar-fallback kiosk-avatar-lg\">" + host.esc(String(member.name || "?").charAt(0)) + "</span>";

        var html = "<div class=\"kiosk-result-head\">" + avatar + "<div>" +
            "<h2>" + host.esc(member.name) + "</h2>" +
            "<p class=\"kiosk-hint\">" + (loans.count || 0) + " openstaande lening(en)" +
            (overdue ? " · <span class=\"kiosk-overdue\">" + overdue + " over tijd</span>" : "") + "</p>" +
            "</div></div>";

        if (active.length) {
            html += "<ul class=\"kiosk-basket kiosk-result-list\">" + active.map(function (l) {
                return "<li><span class=\"kiosk-basket-name\">" + host.esc(l.name) +
                    (l.due_date ? " — " + host.esc(host.fmtDate(l.due_date)) : "") + "</span></li>";
            }).join("") + "</ul>";
        } else {
            html += "<p class=\"kiosk-hint\">Geen openstaande leningen.</p>";
        }
        html += "<p class=\"kiosk-hint\">Om iets uit te lenen: ga terug en scan eerst je boeken.</p>";

        els.resultBody.innerHTML = html;
        els.again.textContent = "Terug naar scannen";
        host.scheduleReset(20000);
    }

    host.lookupMember = lookupMember;
})();
