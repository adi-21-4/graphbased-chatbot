import { ref } from 'vue'

// index.html sets the first theme before the page draws, so it doesn't flash.
const KEY = 'scheme_assistant_theme'
const system = matchMedia('(prefers-color-scheme: dark)')

export const theme = ref(document.documentElement.dataset.theme)

function show(name) {
  theme.value = name
  document.documentElement.dataset.theme = name
  matchBrowserBar()
}

// Colour the phone's browser bar like the page.
function matchBrowserBar() {
  document.querySelector('meta[name="theme-color"]').content = getComputedStyle(document.documentElement).getPropertyValue('--page').trim()
}
matchBrowserBar()

export function toggleTheme() {
  show(theme.value === 'dark' ? 'light' : 'dark')
  localStorage.setItem(KEY, theme.value)
}

// Follow the computer's setting until the user picks a theme.
system.addEventListener('change', () => {
  if (!localStorage.getItem(KEY)) show(system.matches ? 'dark' : 'light')
})
