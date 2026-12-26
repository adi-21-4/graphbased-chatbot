/** @type {import('tailwindcss').Config} */
const names = [
  'page', 'panel', 'sunken', 'ink', 'soft', 'line', 'edge', 'action', 'action-deep', 'on-action', 'tint',
  'accent', 'accent-ink', 'accent-soft', 'ok', 'ok-soft', 'warn', 'warn-soft', 'danger', 'danger-soft',
  'rail', 'rail-ink', 'rail-soft', 'rail-line', 'rail-hover', 'rail-active'
]

export default {
  // Touch screens keep :hover after a tap, so only use hover styles with a real pointer.
  future: { hoverOnlyWhenSupported: true },
  content: ['./index.html', './src/**/*.{vue,js}'],
  // Colours and shadows are CSS variables in src/style.css, so dark mode changes them in one place.
  theme: {
    extend: {
      colors: Object.fromEntries(names.map((name) => [name, `var(--${name})`])),
      boxShadow: { soft: 'var(--shadow-soft)', raised: 'var(--shadow-raised)', float: 'var(--shadow-float)' },
      fontFamily: {
        // Inter for English, Noto Sans Devanagari for Marathi.
        sans: ['"Inter Variable"', '"Noto Sans Devanagari Variable"', '"Segoe UI"', 'sans-serif'],
        // Headings. Anek is drawn for Latin and Devanagari together.
        display: ['"Anek Latin Variable"', '"Noto Sans Devanagari Variable"', '"Inter Variable"', 'sans-serif']
      }
    }
  },
  plugins: []
}
