function esc(str) {
    return String(str === undefined || str === null ? '' : str).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
}

function setupAutocomplete(input, resultsDiv, data, onSelect, onNoMatch) {
    let debounceTimer;
    input.addEventListener('input', () => {
        clearTimeout(debounceTimer);
        const q = input.value.toLowerCase().trim();
        if (q.length < 1) {
            resultsDiv.innerHTML = '';
            resultsDiv.classList.remove('visible');
            onSelect(null);
            return;
        }
        debounceTimer = setTimeout(() => {
            const matches = data.filter(d => (d.name || '').toLowerCase().includes(q) || (d.code || '').toLowerCase().includes(q));
            resultsDiv.innerHTML = '';
            if (matches.length === 0) {
                const extra = onNoMatch ? onNoMatch(input.value.trim()) : null;
                if (extra) {
                    resultsDiv.appendChild(extra);
                } else {
                    resultsDiv.innerHTML = '<div class="autocomplete-item empty">Geen resultaten</div>';
                }
            } else {
                resultsDiv.innerHTML = matches.map(m => {
                    const nameAttr = m.name !== undefined ? ` data-name="${esc(m.name).replace(/"/g, '&quot;')}"` : '';
                    const codePart = m.code ? ' (' + esc(m.code) + ')' : '';
                    const duePart = m.due ? ' (deadline: ' + esc(m.due) + ')' : '';
                    return `<div class="autocomplete-item" data-uuid="${esc(m.uuid)}"${nameAttr}${m.due !== undefined && m.due ? ` data-due="${esc(m.due)}"` : ''}>${esc(m.name)}${codePart}${duePart}</div>`;
                }).join('');
                resultsDiv.querySelectorAll('.autocomplete-item[data-uuid]').forEach(el => {
                    el.addEventListener('click', () => {
                        const nm = el.dataset.name !== undefined ? el.dataset.name : el.textContent;
                        input.value = nm;
                        resultsDiv.classList.remove('visible');
                        onSelect({uuid: el.dataset.uuid, name: nm});
                    });
                });
            }
            resultsDiv.classList.add('visible');
        }, 200);
    });
    input.addEventListener('focus', () => {
        if (input.value.trim().length >= 1) input.dispatchEvent(new Event('input'));
    });
    document.addEventListener('click', (e) => {
        if (!input.contains(e.target) && !resultsDiv.contains(e.target)) {
            resultsDiv.classList.remove('visible');
        }
    });
}
