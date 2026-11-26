/* barcode_receiver.js — haalt gescande barcodes van de barcode-bridge op en
 * 'typt' ze in data-target (of anders het gefocuste invoerveld), inclusief
 * input- en change-events. Met data-barcode-enter="true" wordt ook een
 * Enter-keydown gestuurd; zonder die instelling wordt nooit automatisch
 * verzonden. */
(function () {
    "use strict";

    var SCRIPT = document.currentScript;
    var DATA = SCRIPT ? SCRIPT.dataset : {};
    var ENABLED = DATA.enabled === "true";
    var BARCODE_ENTER = DATA.barcodeEnter === "true";
    var TARGET = DATA.target || "";
    var CALLBACK = DATA.callback || "";
    var POLL_MS = 1000;
    var inFlight = false;

    function isTextInput(el) {
        if (!el || typeof el.focus !== "function") return false;
        if (el.disabled || el.readOnly) return false;
        if (el instanceof HTMLInputElement) {
            return !["checkbox", "radio", "button", "submit", "file", "hidden"].includes(el.type);
        }
        return el instanceof HTMLTextAreaElement;
    }

    function chooseInput() {
        // Een expliciet data-target wint van de focus: op /books/ mag een scan
        // niet in het zoekveld belanden en op /kiosk/ hoort hij in de codevelden.
        if (TARGET) {
            try {
                var el = document.querySelector(TARGET);
                if (isTextInput(el)) return el;
            } catch (e) {}
        }
        var active = document.activeElement;
        return isTextInput(active) ? active : null;
    }

    function setValue(el, value) {
        var proto = el instanceof HTMLTextAreaElement
            ? HTMLTextAreaElement.prototype
            : HTMLInputElement.prototype;
        var setter = Object.getOwnPropertyDescriptor(proto, "value");
        if (setter && typeof setter.set === "function") setter.set.call(el, value);
        else el.value = value;
        el.dispatchEvent(new Event("input", { bubbles: true }));
        el.dispatchEvent(new Event("change", { bubbles: true }));
    }

    function deliver(text) {
        var value = String(text == null ? "" : text).trim();
        if (!value) return;
        var el = chooseInput();
        if (el) {
            var limited = el.maxLength > 0 ? value.slice(0, el.maxLength) : value;
            el.focus();
            setValue(el, limited);
            if (BARCODE_ENTER) {
                el.dispatchEvent(new KeyboardEvent("keydown", {
                    key: "Enter", code: "Enter", keyCode: 13, which: 13,
                    bubbles: true, cancelable: true
                }));
            }
        }
        document.dispatchEvent(new CustomEvent("aperio-barcode-scan", { detail: { text: value } }));
        if (CALLBACK) {
            var fn = window[CALLBACK];
            if (typeof fn === "function") {
                try { fn(value); } catch (e) {}
            }
        }
    }

    async function poll() {
        if (inFlight) return;
        inFlight = true;
        try {
            var response = await fetch("/api/barcode/pending", { cache: "no-store" });
            if (!response.ok) return;
            var data = await response.json();
            if (!data || data.status !== "success") return;
            var scans = data.scans || [];
            for (var i = 0; i < scans.length; i++) deliver(scans[i].text);
        } catch (e) {
            /* Tijdelijke netwerkfout: de scan blijft server-side staan tot een
               volgende poll hem ophaalt. */
        } finally {
            inFlight = false;
        }
    }

    window.AperioBarcodeReceiver = { inject: deliver, poll: poll };
    if (!ENABLED) return;
    setInterval(poll, POLL_MS);
    poll();
})();
