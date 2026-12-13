/* Tactile highlight — vanilla port van 21st.dev `TactileHighlight`.
 *
 * Markup:
 *   <span class="tactile" data-tactile data-direction="left" data-delay="200">
 *     <span class="tactile__block" aria-hidden="true"></span>
 *     <span class="tactile__text">simpel</span>
 *   </span>
 *
 * Attributen (allemaal optioneel):
 *   data-direction  left | right | top | bottom   (default: left)
 *   data-delay      vertraging in ms              (default: 100)
 *   data-trigger    inView | auto | hover         (default: inView)
 *
 * `inView` animeert bij binnenkomst en opnieuw bij terugscrollen (zoals de
 * originele `useInView({ once: false })`). `auto` toont het blok direct,
 * `hover` toont het alleen bij hover. De animatie zelf zit in landing.css.
 */
(function () {
    var nodes = Array.prototype.slice.call(
        document.querySelectorAll("[data-tactile]")
    );
    if (!nodes.length) return;

    var reduceMotion =
        window.matchMedia &&
        window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    nodes.forEach(function (el) {
        var delay = parseFloat(el.getAttribute("data-delay"));
        if (!isNaN(delay) && delay > 0) {
            el.style.setProperty("--tactile-delay", delay / 1000 + "s");
        }

        var trigger = el.getAttribute("data-trigger") || "inView";

        // Hover wordt puur door CSS (:hover) afgehandeld — geen observer nodig.
        if (trigger === "hover") return;

        // Reduced motion, `auto` of geen IntersectionObserver: meteen tonen.
        if (trigger === "auto" || reduceMotion || !("IntersectionObserver" in window)) {
            el.classList.add("is-visible");
            return;
        }

        // once: false — het blok verdwijnt weer als het uit beeld scrollt, zodat
        // de animatie opnieuw afspeelt wanneer de bezoeker terugscrolt.
        var observer = new IntersectionObserver(function (entries) {
            entries.forEach(function (entry) {
                el.classList.toggle("is-visible", entry.isIntersecting);
            });
        }, { threshold: 0.6, rootMargin: "-10% 0px -10% 0px" });

        observer.observe(el);
    });
})();
