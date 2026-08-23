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
            const matches = data.filter(d => d.name.toLowerCase().includes(q));
            resultsDiv.innerHTML = '';
            if (matches.length === 0) {
                const extra = onNoMatch ? onNoMatch(input.value.trim()) : null;
                if (extra) {
                    resultsDiv.appendChild(extra);
                } else {
                    resultsDiv.innerHTML = '<div class="autocomplete-item empty">Geen resultaten</div>';
                }
            } else {
                resultsDiv.innerHTML = matches.map(m =>
                    `<div class="autocomplete-item" data-uuid="${m.uuid}"${m.due !== undefined && m.due ? ` data-due="${m.due}"` : ''}>${m.name}${m.due ? ' (deadline: ' + m.due + ')' : ''}</div>`
                ).join('');
                resultsDiv.querySelectorAll('.autocomplete-item[data-uuid]').forEach(el => {
                    el.addEventListener('click', () => {
                        input.value = el.textContent;
                        resultsDiv.classList.remove('visible');
                        onSelect({uuid: el.dataset.uuid, name: el.textContent});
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
