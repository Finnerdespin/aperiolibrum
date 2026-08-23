const searchInput = document.getElementById("bookSearch");
const resultsDiv = document.getElementById("bookResults");
let debounceTimer;

function stateClass(state) {
    const s = (state || "").toLowerCase();
    if (s === "beschikbaar" || s === "available") return "badge-available";
    if (s === "uitgeleend" || s === "loaned") return "badge-loaned";
    return "badge-reserved";
}

searchInput.addEventListener("input", () => {
    clearTimeout(debounceTimer);
    const q = searchInput.value.trim();
    if (q.length < 1) {
        resultsDiv.innerHTML = "";
        resultsDiv.classList.remove("visible");
        return;
    }
    debounceTimer = setTimeout(async () => {
        try {
            const res = await fetch(`/api/demo/books?q=${encodeURIComponent(q)}`);
            const data = await res.json();
            const books = data.books || [];
            if (books.length === 0) {
                resultsDiv.innerHTML = '<div class="book-result empty">Geen boeken gevonden...</div>';
            } else {
                resultsDiv.innerHTML = books.map(b =>
                    `<div class="book-result">
                        <div class="book-info"><span class="book-title">${b.name}</span><span class="book-genre">${b.genre || ""}</span></div>
                        <span class="badge ${stateClass(b.state)}">${b.state || ""}</span>
                    </div>`
                ).join("");
            }
            resultsDiv.classList.add("visible");
        } catch (e) {
            resultsDiv.innerHTML = '<div class="book-result empty">Fout bij het zoeken...</div>';
            resultsDiv.classList.add("visible");
        }
    }, 250);
});
