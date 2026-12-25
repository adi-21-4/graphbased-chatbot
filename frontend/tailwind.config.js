/** @type {import('tailwindcss').Config} */
const names = ['page', 'panel', 'ink', 'soft', 'line', 'shell', 'shell-deep', 'action', 'action-deep', 'on-action', 'tint', 'danger']

export default {
  // Touch screens keep :hover after a tap, so only use hover styles with a real pointer.
  future: { hoverOnlyWhenSupported: true },
  content: ['./index.html', './src/**/*.{vue,js}'],
  // Colours are CSS variables in src/style.css, so dark mode changes them in one place.
  theme: {
    extend: {
      colors: Object.fromEntries(names.map((name) => [name, `var(--${name})`])),
      // Atkinson Hyperlegible for English, Mukta for Marathi.
      fontFamily: { sans: ['"Atkinson Hyperlegible Next Variable"', 'Mukta', '"Segoe UI"', 'sans-serif'] }
    }
  },
  plugins: []
}
