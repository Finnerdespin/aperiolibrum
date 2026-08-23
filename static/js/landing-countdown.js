(function() {
    const target = new Date(2026, 7, 24, 8, 0, 0);
    const daysEl = document.getElementById("cd-days");
    const hoursEl = document.getElementById("cd-hours");
    const minutesEl = document.getElementById("cd-minutes");
    const secondsEl = document.getElementById("cd-seconds");
    const noteEl = document.getElementById("countdownNote");
    let finished = false;

    function pad(n) {
        return String(n).padStart(2, "0");
    }

    function tick() {
        const now = new Date();
        let diff = Math.max(0, target - now);

        if (diff === 0 && !finished) {
            finished = true;
            noteEl.textContent = "AperioLibrum is nu live!";
            document.getElementById("countdown").classList.add("done");
        }

        const days = Math.floor(diff / 86400000);
        const hours = Math.floor(diff / 3600000) % 24;
        const minutes = Math.floor(diff / 60000) % 60;
        const seconds = Math.floor(diff / 1000) % 60;

        daysEl.textContent = String(days);
        hoursEl.textContent = pad(hours);
        minutesEl.textContent = pad(minutes);
        secondsEl.textContent = pad(seconds);
    }

    tick();
    setInterval(tick, 1000);
})();
