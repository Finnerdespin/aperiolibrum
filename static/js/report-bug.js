(function () {
    var form = document.getElementById('bugReportForm');
    if (!form) return;

    var status = document.getElementById('bugStatus');
    var stepsList = document.getElementById('bugSteps');
    var addStepBtn = document.getElementById('bugAddStep');
    var MAX_STEPS = 12;
    var INITIAL_STEPS = 3;

    function renderContext() {
        var values = {
            browser: navigator.userAgent || 'onbekend',
            screen: (window.screen ? window.screen.width + ' × ' + window.screen.height + ' px' : 'onbekend'),
            language: navigator.language || 'onbekend',
            page: window.location.pathname,
            time: new Date().toLocaleString('nl-NL')
        };
        Object.keys(values).forEach(function (key) {
            var el = document.querySelector('[data-bug-context="' + key + '"]');
            if (el) el.textContent = values[key];
        });
    }

    function stepRow(value) {
        var li = document.createElement('li');
        li.className = 'bug-step';

        var num = document.createElement('span');
        num.className = 'bug-step-num';

        var input = document.createElement('input');
        input.type = 'text';
        input.className = 'bug-step-input';
        input.maxLength = 500;
        input.placeholder = 'Bv. Klik op Uitlenen bij het boek';
        input.value = value || '';
        input.setAttribute('aria-label', 'Stap');

        var remove = document.createElement('button');
        remove.type = 'button';
        remove.className = 'bug-step-remove';
        remove.innerHTML = '&times;';
        remove.setAttribute('aria-label', 'Stap verwijderen');
        remove.addEventListener('click', function () {
            li.remove();
            renumberSteps();
        });

        input.addEventListener('keydown', function (e) {
            if (e.key === 'Enter') {
                e.preventDefault();
                addStep();
                var rows = stepsList.querySelectorAll('.bug-step-input');
                rows[rows.length - 1].focus();
            }
        });

        li.appendChild(num);
        li.appendChild(input);
        li.appendChild(remove);
        return li;
    }

    function renumberSteps() {
        var rows = stepsList.querySelectorAll('.bug-step');
        rows.forEach(function (row, index) {
            row.querySelector('.bug-step-num').textContent = String(index + 1);
        });
        if (addStepBtn) addStepBtn.disabled = rows.length >= MAX_STEPS;
    }

    function addStep(value) {
        if (stepsList.querySelectorAll('.bug-step').length >= MAX_STEPS) return;
        stepsList.appendChild(stepRow(value));
        renumberSteps();
    }

    function collectSteps() {
        return Array.prototype.map
            .call(stepsList.querySelectorAll('.bug-step-input'), function (input) { return input.value.trim(); })
            .filter(function (value) { return value !== ''; });
    }

    function collectLabels() {
        return Array.prototype.map
            .call(form.querySelectorAll('input[name="bugLabel"]:checked'), function (input) { return input.value; });
    }

    function selectedValue(name) {
        var checked = form.querySelector('input[name="' + name + '"]:checked');
        return checked ? checked.value : '';
    }

    if (stepsList && addStepBtn) {
        addStepBtn.addEventListener('click', function () { addStep(); });
        for (var i = 0; i < INITIAL_STEPS; i++) addStep();
    }

    renderContext();

    form.addEventListener('submit', function (e) {
        e.preventDefault();

        var title = document.getElementById('bugTitle').value.trim();
        var actual = document.getElementById('bugActual').value.trim();

        if (!title || !actual) {
            status.className = 'status-message error';
            status.textContent = 'Vul in ieder geval een titel in en beschrijf wat er is gebeurd.';
            return;
        }

        var payload = {
            kind: selectedValue('bugKind'),
            title: title,
            component: document.getElementById('bugComponent').value,
            actual: actual,
            expected: document.getElementById('bugExpected').value.trim(),
            steps: collectSteps(),
            severity: selectedValue('bugSeverity'),
            labels: collectLabels(),
            browser: (navigator.userAgent || '').slice(0, 400),
            contact_ok: document.getElementById('bugContactOk').checked
        };

        var submitBtn = document.getElementById('bugSubmit');
        setButtonLoading(submitBtn, true);
        status.className = 'status-message';
        status.textContent = 'Je melding wordt verstuurd...';

        fetch('/webhook/create-issue', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        })
        .then(function (res) { return res.json().then(function (data) { return { ok: res.ok, data: data }; }); })
        .then(function (result) {
            setButtonLoading(submitBtn, false);
            if (result.ok && result.data.status === 'success') {
                status.className = 'status-message success';
                status.textContent = 'Bedankt! Je melding is ontvangen.';
                if (result.data.issue_url) {
                    var link = document.createElement('a');
                    link.href = result.data.issue_url;
                    link.target = '_blank';
                    link.rel = 'noopener';
                    link.textContent = 'Bekijk je melding op GitHub';
                    status.appendChild(document.createTextNode(' '));
                    status.appendChild(link);
                }
                showToast('Melding ontvangen', 'success');
                form.reset();
                stepsList.innerHTML = '';
                for (var i = 0; i < INITIAL_STEPS; i++) addStep();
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