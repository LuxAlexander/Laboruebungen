/*
 * Bootstrap 5.3 color modes: light, dark or auto (follows the operating system).
 * In December there is also christmas: the light mode plus <html data-season="christmas"> (css/christmas.css).
 * Adapted from the snippet in the Bootstrap docs. The choice is kept in localStorage and
 * applied to <html data-bs-theme="..."> before the page renders to avoid a flash.
 */
(() => {
  'use strict'

  const STORAGE_KEY = 'theme'
  // The Django admin shares STORAGE_KEY and resets every value it does not know to auto,
  // so the christmas choice is kept under its own key.
  const SEASON_KEY = 'season-theme'

  const getStoredTheme = () => localStorage.getItem(SEASON_KEY) || localStorage.getItem(STORAGE_KEY)
  const setStoredTheme = theme => {
    if (theme === 'christmas') {
      localStorage.setItem(SEASON_KEY, theme)
    } else {
      localStorage.removeItem(SEASON_KEY)
      localStorage.setItem(STORAGE_KEY, theme)
    }
  }

  const systemTheme = () =>
    window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'

  // set by the server in December; outside of it a stored christmas choice is ignored
  const christmasAvailable = () => document.documentElement.hasAttribute('data-christmas-season')

  const getPreferredTheme = () => {
    const theme = getStoredTheme() || 'auto'
    return theme === 'christmas' && !christmasAvailable() ? localStorage.getItem(STORAGE_KEY) || 'auto' : theme
  }

  const applyTheme = theme => {
    const christmas = theme === 'christmas'
    document.documentElement.toggleAttribute('data-season', christmas)
    if (christmas) {
      document.documentElement.setAttribute('data-season', 'christmas')
    }
    const mode = christmas ? 'light' : theme === 'auto' ? systemTheme() : theme
    document.documentElement.setAttribute('data-bs-theme', mode)
  }

  const showActiveTheme = theme => {
    const activeIcon = document.querySelector('[data-bs-theme-icon]')
    const activeButton = document.querySelector(`[data-bs-theme-value="${theme}"]`)
    if (!activeButton) {
      return
    }
    document.querySelectorAll('[data-bs-theme-value]').forEach(button => {
      button.classList.remove('active')
      button.setAttribute('aria-pressed', 'false')
    })
    activeButton.classList.add('active')
    activeButton.setAttribute('aria-pressed', 'true')
    if (activeIcon) {
      activeIcon.className = activeButton.querySelector('i').className + ' me-1'
    }
  }

  applyTheme(getPreferredTheme())

  window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => {
    if (getPreferredTheme() === 'auto') {
      applyTheme('auto')
    }
  })

  window.addEventListener('DOMContentLoaded', () => {
    showActiveTheme(getPreferredTheme())
    document.querySelectorAll('[data-bs-theme-value]').forEach(button => {
      button.addEventListener('click', () => {
        const theme = button.getAttribute('data-bs-theme-value')
        setStoredTheme(theme)
        applyTheme(theme)
        showActiveTheme(theme)
      })
    })
  })
})()
