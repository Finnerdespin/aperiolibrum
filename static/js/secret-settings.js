const PAGE = document.currentScript;
const MODE = PAGE ? PAGE.dataset.mode : null;

if (MODE === "verify") {
    const form = document.getElementById("verifyForm");
    // Bij een verlopen/gebruikte/ongeldige link toont de pagina alleen een melding en geen formulier.
    if (form) {
        form.addEventListener("submit", async e => {
            e.preventDefault();
            const token = document.getElementById("verifyToken").value;
            const email = document.getElementById("email_input").value.trim();
            const password = document.getElementById("password_user").value;

            if (!email || !password) {
                showToast("Vul alle velden in.", "fail");
                return;
            }

            try {
                const resp = await fetch("/api/secret/verify-login", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    credentials: "same-origin",
                    body: JSON.stringify({ token, email, password })
                });
                const data = await resp.json().catch(() => ({}));
                if (!resp.ok) {
                    showToast(data.message || "Inloggen mislukt. Check de inloggegevens.", "fail");
                    return;
                }
                location.href = "/start/";
            } catch (err) {
                showToast("Er ging iets mis. Probeer het opnieuw.", "fail");
            }
        });
    }
}
