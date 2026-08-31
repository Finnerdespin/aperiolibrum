(function () {
    var form = document.getElementById('bugReportForm');
    if (!form) return;

    var status = document.getElementById('bugStatus');

    form.addEventListener('submit', function (e) {
        e.preventDefault();

        var title = document.getElementById('bugTitle').value.trim();
        var body = document.getElementById('bugBody').value.trim();

        if (!title || !body) {
            status.className = 'status-message error';
            status.textContent = 'Vul zowel een titel als een beschrijving in.';
            return;
        }

        var submitBtn = form.querySelector('[type="submit"]');
        setButtonLoading(submitBtn, true);
        status.className = 'status-message';
        status.textContent = 'Je melding wordt verstuurd...';

        fetch('/webhook/create-issue', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ title: title, body: body })
        })
        .then(function (res) { return res.json().then(function (data) { return { ok: res.ok, data: data }; }); })
        .then(function (result) {
            setButtonLoading(submitBtn, false);
            if (result.ok && result.data.status === 'success') {
                status.className = 'status-message success';
                status.textContent = 'Bedankt! Je bug is gerapporteerd: ' + result.data.issue_url;
                showToast('Bug succesvol gerapporteerd', 'success');
                form.reset();
            } else {
                status.className = 'status-message error';
                status.textContent = 'Er ging iets mis: ' + (result.data.message || 'onbekende fout');
                showToast('Melding mislukt', 'error');
            }
        })
        .catch(function () {
            setButtonLoading(submitBtn, false);
            status.className = 'status-message error';
            status.textContent = 'Netwerkfout. Kon de server niet bereiken.';
            showToast('Netwerkfout', 'error');
        });
    });
})();
