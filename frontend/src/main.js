import { createApp } from 'vue'
import './style.css'
import App from './App.vue'

const root = document.querySelector('#app')
const app = createApp(App)

// If the app can't start, say so on the page: an empty screen explains nothing.
app.config.errorHandler = (error) => {
  console.error(error)
  // Wait for the page to finish drawing. If something is on screen, one broken part shouldn't replace it.
  setTimeout(() => {
    if (root.childElementCount) return
    const box = document.createElement('main')
    box.className = 'mx-auto max-w-2xl p-8'
    box.innerHTML = `<h1 class="display text-2xl">Scheme Assistant couldn't start</h1>
      <p class="mt-3 text-soft">Reload the page. If it stays like this, the details below say what went wrong.</p>
      <pre class="scroller mt-5 overflow-x-auto whitespace-pre-wrap rounded-xl border border-line bg-panel p-4 text-sm"></pre>`
    box.querySelector('pre').textContent = String(error?.stack || error)
    root.replaceChildren(box)
  })
}

app.mount('#app')
