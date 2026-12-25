/** @type {import('tailwindcss').Config} */
const names = ['page', 'panel', 'ink', 'soft', 'line', 'edge', 'action', 'action-deep', 'on-action', 'tint', 'danger']

export default {
  // Touch screens keep :hover after a tap, so only use hover styles with a real pointer.
  future: { hoverOnlyWhenSupported: true },
  content: ['./index.html', './src/**/*.{vue,js}'],
  // Colours are CSS variables in src/style.css, so dark mode changes them in one place.
  theme: {
    extend: {
      colors: Object.fromEntries(names.map((name) => [name, `var(--${name})`])),
      // Inter for English, Noto Sans Devanagari for Marathi.
      fontFamily: { sans: ['"Inter Variable"', '"Noto Sans Devanagari Variable"', '"Segoe UI"', 'sans-serif'] }
    }
  },
  plugins: []
}
