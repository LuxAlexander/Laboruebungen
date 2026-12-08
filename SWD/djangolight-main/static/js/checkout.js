(() => {
  'use strict';

  // Counter checkout: show the fields of the chosen payment method and the change while the cash is typed in.
  // The server checks the amount again, this is only a help for the person at the counter.
  const cashFields = document.querySelector('#cash-fields');
  if (!cashFields) return;
  const form = cashFields.closest('form');
  const cardFields = form.querySelector('#card-fields');
  const cardInput = cardFields.querySelector('input');
  const input = cashFields.querySelector('input');
  const output = cashFields.querySelector('output');
  const keypad = cashFields.querySelector('#keypad');
  const total = Math.round(Number(cashFields.dataset.total) * 100);  // in cents, avoids rounding errors
  const maximum = Math.round(Number(cashFields.dataset.max) * 100);

  // only digits and one decimal separator with at most two decimals, so no minus sign can get in
  function clean(value) {
    const [whole, ...rest] = value.replace(/[^0-9,.]/g, '').replace(/\./g, ',').split(',');
    if (!rest.length) return whole.slice(0, input.maxLength);
    return `${whole || '0'},${rest.join('').slice(0, 2)}`.slice(0, input.maxLength);
  }

  function showChange() {
    const received = Math.round(Number(input.value.replace(',', '.')) * 100);
    const tooMuch = input.value !== '' && received > maximum;
    const limit = `At most ${(maximum / 100).toFixed(2)} € can be accepted`;
    input.setCustomValidity(tooMuch ? limit : '');  // blocks the submit button
    output.hidden = input.value === '';
    if (output.hidden) return;
    const difference = received - total;
    const amount = (Math.abs(difference) / 100).toFixed(2);
    if (tooMuch) output.textContent = limit;
    else output.textContent = difference < 0 ? `Still missing: ${amount} €` : `Change: ${amount} €`;
    output.classList.toggle('text-danger', tooMuch || difference < 0);
    output.classList.toggle('text-success', !tooMuch && difference >= 0);
  }

  function showFields() {
    const cash = form.elements.payment_method.value === 'cash';
    cashFields.hidden = !cash;
    cardFields.hidden = cash;
    cardInput.disabled = cash;
    input.required = cash;
    input.disabled = !cash;
    showChange();
  }

  input.addEventListener('input', () => {
    input.value = clean(input.value);
    showChange();
  });
  keypad.addEventListener('click', event => {
    const key = event.target.closest('button')?.dataset.key;
    if (!key) return;
    if (key === 'clear') input.value = '';
    else if (key === 'back') input.value = input.value.slice(0, -1);
    else input.value = clean(input.value + key);
    showChange();
  });
  keypad.hidden = false;
  form.addEventListener('change', event => {
    if (event.target.name === 'payment_method') showFields();
  });
  showFields();
})();
