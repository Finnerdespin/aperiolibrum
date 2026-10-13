/* otp-input.js - herbruikbare invoer voor eenmalige codes (OTP).
   Rendert per cijfer een cel met een zichtbaar teken (`.otp-input__char`) en
   een onzichtbaar <input class="otp-input__input"> waarop getypt wordt. Het
   teken in de cel komt uit de span (niet uit de input, want die is
   transparant); commit() houdt span-tekst en data-attributen bij.

   Gebruik:
       const otp = createOtpInput(document.getElementById('otpInput'), {
           length: 6,
           onComplete: (code) => { ... }
       });
       otp.value      // huidige code als string
       otp.setValue() // code programmatisch zetten
       otp.clear()    // leegmaken + focus
       otp.focus()    // focus op de eerste cel */
function createOtpInput(container, options) {
    'use strict';
    options = options || {};

    var length = options.length || 6;
    var onComplete = typeof options.onComplete === 'function' ? options.onComplete : null;

    container.classList.add('otp-input');
    container.innerHTML = '';

    var cells = [];
    var chars = [];
    var inputs = [];

    function currentValue() {
        var out = '';
        for (var i = 0; i < length; i++) {
            out += inputs[i].value;
        }
        return out;
    }

    function maybeComplete() {
        if (onComplete && currentValue().length === length) {
            onComplete(currentValue());
        }
    }

    function commit(i) {
        var input = inputs[i];
        var digit = input.value.replace(/\D/g, '').slice(-1);
        input.value = digit;

        var cell = cells[i];
        // Het zichtbare teken staat in de span; de input zelf is transparant.
        chars[i].textContent = digit;
        cell.setAttribute('data-char', digit);
        if (digit) {
            cell.setAttribute('data-filled', 'true');
        } else {
            cell.removeAttribute('data-filled');
        }
    }

    function focusIndex(i) {
        if (i < 0) {
            i = 0;
        } else if (i > length - 1) {
            i = length - 1;
        }
        inputs[i].focus();
        inputs[i].select();
    }

    function distribute(text, start) {
        var digits = (text || '').replace(/\D/g, '');
        if (!digits) {
            return;
        }
        var j = start;
        for (var k = 0; k < digits.length && j < length; k++, j++) {
            inputs[j].value = digits[k];
            commit(j);
        }
        focusIndex(j < length ? j : length - 1);
    }

    for (var i = 0; i < length; i++) {
        (function (idx) {
            var cell = document.createElement('div');
            cell.className = 'otp-input__cell';

            var char = document.createElement('span');
            char.className = 'otp-input__char';
            char.setAttribute('aria-hidden', 'true');

            var input = document.createElement('input');
            input.className = 'otp-input__input';
            input.type = 'text';
            input.inputMode = 'numeric';
            input.setAttribute('maxlength', '1');
            input.setAttribute('autocomplete', idx === 0 ? 'one-time-code' : 'off');
            input.setAttribute('aria-label', 'Cijfer ' + (idx + 1));

            cell.appendChild(char);
            cell.appendChild(input);
            container.appendChild(cell);

            cells.push(cell);
            chars.push(char);
            inputs.push(input);

            input.addEventListener('input', function () {
                commit(idx);
                var digits = input.value.replace(/\D/g, '');
                if (digits.length > 1) {
                    distribute(digits, idx);
                } else if (input.value) {
                    focusIndex(idx + 1);
                }
                maybeComplete();
            });

            input.addEventListener('keydown', function (event) {
                if (event.key === 'Backspace') {
                    if (!input.value && idx > 0) {
                        inputs[idx - 1].value = '';
                        commit(idx - 1);
                        focusIndex(idx - 1);
                        event.preventDefault();
                    } else {
                        input.value = '';
                        commit(idx);
                    }
                } else if (event.key === 'ArrowLeft') {
                    focusIndex(idx - 1);
                    event.preventDefault();
                } else if (event.key === 'ArrowRight') {
                    focusIndex(idx + 1);
                    event.preventDefault();
                } else if (event.key === 'Delete') {
                    input.value = '';
                    commit(idx);
                }
            });

            input.addEventListener('focus', function () {
                input.select();
                cell.classList.add('otp-input__cell--focus');
            });

            input.addEventListener('blur', function () {
                cell.classList.remove('otp-input__cell--focus');
            });

            input.addEventListener('paste', function (event) {
                var clipboard = event.clipboardData || window.clipboardData;
                var text = clipboard ? clipboard.getData('text') : '';
                if (!text) {
                    return;
                }
                event.preventDefault();
                distribute(text, idx);
                maybeComplete();
            });
        })(i);
    }

    return {
        get value() {
            return currentValue();
        },
        element: container,
        setValue: function (text) {
            for (var n = 0; n < length; n++) {
                inputs[n].value = '';
                commit(n);
            }
            distribute(text, 0);
            maybeComplete();
        },
        clear: function () {
            for (var n = 0; n < length; n++) {
                inputs[n].value = '';
                commit(n);
            }
            focusIndex(0);
        },
        focus: function () {
            focusIndex(0);
        }
    };
}
