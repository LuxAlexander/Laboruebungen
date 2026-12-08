/* shows only the filter fields that have an effect for the chosen period; without JavaScript all stay visible */
(() => {
  'use strict'

  const form = document.querySelector('#statistics-filter')
  if (!form) return
  const period = form.elements.period

  const update = () => {
    for (const field of form.querySelectorAll('[data-periods]')) {
      const relevant = field.dataset.periods.split(' ').includes(period.value)
      field.hidden = !relevant
      // disabled inputs are not sent, so the address stays short
      for (const input of field.querySelectorAll('input, select')) input.disabled = !relevant
    }
  }

  period.addEventListener('change', update)
  update()
})()
