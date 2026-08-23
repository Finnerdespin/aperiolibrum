function getPasswordStrength(password) {
    let score = 0;
    if (password.length >= 8) score++;
    if (password.length >= 12) score++;
    if (/[A-Z]/.test(password)) score++;
    if (/[a-z]/.test(password)) score++;
    if (/[0-9]/.test(password)) score++;
    if (/[^A-Za-z0-9]/.test(password)) score++;
    return score;
}

function updateStrengthBar(password) {
    const fill = document.getElementById('strengthFill');
    const label = document.getElementById('strengthLabel');
    if (!fill || !label) return;

    if (!password) {
        fill.style.width = '0%';
        fill.className = 'strength-fill';
        label.textContent = '';
        return;
    }

    const score = getPasswordStrength(password);
    const levels = [
        { min: 0, width: '15%', class: 'weak', text: 'Zwak' },
        { min: 2, width: '35%', class: 'fair', text: 'Redelijk' },
        { min: 3, width: '55%', class: 'medium', text: 'Gemiddeld' },
        { min: 4, width: '75%', class: 'strong', text: 'Sterk' },
        { min: 5, width: '100%', class: 'very-strong', text: 'Zeer sterk' }
    ];

    let level = levels[0];
    for (const l of levels) {
        if (score >= l.min) level = l;
    }

    fill.style.width = level.width;
    fill.className = 'strength-fill ' + level.class;
    label.textContent = level.text;
}

['newPassword', 'changeNewPassword'].forEach(id => {
    const input = document.getElementById(id);
    if (input) {
        input.addEventListener('input', () => updateStrengthBar(input.value));
    }
});
