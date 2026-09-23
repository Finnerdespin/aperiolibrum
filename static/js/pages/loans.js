const exportModal = document.getElementById('exportModal');
if (exportModal) {
    document.getElementById('exportBtn').addEventListener('click', () => {
        exportModal.classList.remove('hidden');
    });
    document.getElementById('exportCancel').addEventListener('click', () => exportModal.classList.add('hidden'));
    exportModal.addEventListener('click', (e) => { if (e.target === exportModal) exportModal.classList.add('hidden'); });

    function buildExportUrl(fmt) {
        const params = new URLSearchParams();
        document.querySelectorAll('.export-columns input:checked').forEach(cb => params.append('columns', cb.value));
        const from = document.getElementById('exportDateFrom').value;
        const to = document.getElementById('exportDateTo').value;
        if (from) params.set('from', from);
        if (to) params.set('to', to);
        return `/export/loans.${fmt}?${params.toString()}`;
    }
    document.getElementById('exportCsvBtn').addEventListener('click', () => { window.location.href = buildExportUrl('csv'); exportModal.classList.add('hidden'); });
    document.getElementById('exportPdfBtn').addEventListener('click', () => { window.location.href = buildExportUrl('pdf'); exportModal.classList.add('hidden'); });
}
