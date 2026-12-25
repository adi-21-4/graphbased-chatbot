<template>
  <div class="flex h-full">
    <ChatSidebar class="hidden w-72 flex-none md:flex" v-bind="sidebar" v-on="sidebarEvents" />
    <dialog ref="drawer" class="drawer" aria-label="Chats" @click.self="closeDrawer">
      <ChatSidebar v-bind="sidebar" v-on="sidebarEvents" />
    </dialog>

    <main class="flex min-w-0 flex-1 flex-col">
      <header class="flex items-center gap-2 border-b border-line pb-2 pl-2 pr-4 pt-[max(0.5rem,env(safe-area-inset-top))] md:pl-6">
        <button type="button" class="icon-button press hover:bg-panel md:hidden" aria-label="Open chat list" @click="drawer.showModal()">
          <Icon name="menu" />
        </button>
        <div class="flex min-w-0 flex-1 items-center">
          <RenameInput v-if="renaming === 'header'" class="max-w-md" :title="nameOf(active)"
            @save="renameChat(active.id, $event)" @cancel="renaming = null" />
          <template v-else>
            <h1 class="truncate text-lg font-bold">{{ nameOf(active) }}</h1>
            <button type="button" class="icon-button press text-soft hover:text-ink max-sm:hidden" aria-label="Rename this chat" title="Rename"
              @click="renaming = 'header'">
              <Icon name="pencil" class="!h-4 !w-4" />
            </button>
          </template>
        </div>
        <button type="button" class="icon-button press text-soft hover:bg-panel hover:text-ink" @click="toggleTheme"
          :aria-label="themeLabel" :title="themeLabel">
          <Icon :name="theme === 'dark' ? 'sun' : 'moon'" />
        </button>
        <select v-model="speechLang" aria-label="Question language"
          class="h-11 rounded-lg border border-line bg-page px-2 text-base">
          <option value="en-IN">English</option>
          <option value="mr-IN">मराठी</option>
        </select>
        <button type="button" :disabled="!active.messages.length || loadingId === active.id"
          class="outline-button press hidden sm:block" @click="endChat">
          End chat
        </button>
      </header>

      <div ref="chatWindow" class="scroller flex-1 overflow-y-auto [scrollbar-gutter:stable_both-edges]">
        <section v-if="!active.messages.length" class="mx-auto max-w-3xl px-5 py-10 sm:py-14">
          <h2 class="text-3xl font-bold leading-tight sm:text-4xl">What do you need help with?</h2>
          <p class="mt-3 max-w-[60ch] text-lg leading-relaxed text-soft">
            Say who you are, where you live or what you need. Each milestone shows how far a scheme reaches.
          </p>
          <ul class="mt-8">
            <li v-for="example in EXAMPLES" :key="example.question" class="border-b border-line first:border-t">
              <button type="button" :disabled="!!loadingId" @click="ask(example.question)"
                class="flex w-full items-center gap-5 px-2 py-4 text-left transition-colors duration-150 hover:bg-panel active:bg-panel disabled:opacity-50">
                <Milestone class="h-[87px] w-[72px] flex-none" :reach="example.reach" :text="example.place" />
                <span>
                  <span class="block text-lg font-bold text-action">{{ example.question }}</span>
                  <span class="text-soft">{{ example.hint }}</span>
                </span>
              </button>
            </li>
          </ul>
          <p class="mt-6 text-[15px] text-soft">This is sample data. Check with the department before you apply.</p>
        </section>

        <div v-else ref="messageList" class="mx-auto max-w-3xl space-y-8 px-5 py-8" aria-live="polite">
          <ChatMessage v-for="(message, i) in active.messages" :key="`${active.id}-${i}`" :message="message" :busy="!!loadingId"
            :fresh="message.sender === 'bot' && arrived === `${active.id}-${i}`"
            @ask="ask" @retry="retry" />
          <div v-if="loadingId === active.id" role="status">
            <p class="text-soft">{{ slow ? 'Still working. The first answer can take a minute or two.' : 'Searching the schemes…' }}</p>
            <div v-for="i in 3" :key="i" class="flex gap-4 border-b border-line py-4" aria-hidden="true">
              <div class="skeleton h-[58px] w-12 !rounded-t-full"></div>
              <div class="flex-1 space-y-2.5 pt-1">
                <div class="skeleton h-4 w-3/5"></div>
                <div class="skeleton h-3.5 w-4/5"></div>
                <div class="skeleton h-3.5 w-2/5"></div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <form class="relative mx-auto w-full max-w-3xl px-4 pb-[max(1rem,env(safe-area-inset-bottom))] pt-2" @submit.prevent="ask(question)">
        <!-- Floats over the chat, so nothing moves when it appears. -->
        <div role="status" class="pointer-events-none absolute inset-x-0 bottom-full flex justify-center">
          <Transition name="toast">
            <div v-if="deleted" class="pointer-events-auto flex items-center gap-2 rounded-lg bg-ink pl-4 pr-1 text-page shadow-lg">
              Chat deleted
              <button type="button" class="press h-11 px-3 font-semibold underline" @click="undoDelete">Undo</button>
            </div>
          </Transition>
        </div>
        <div class="flex items-end gap-1 rounded-xl border-2 border-line bg-page p-1 transition-colors duration-150 focus-within:border-action">
          <textarea id="question" ref="questionBox" v-model="question" rows="1" aria-label="Your question" enterkeyhint="send"
            :placeholder="listening ? 'Listening…' : 'Ask about a scheme'" @keydown.enter.exact="sendOnEnter"
            class="scroller max-h-36 min-w-0 flex-1 resize-none bg-transparent px-3 py-2.5 leading-6 outline-none placeholder:text-soft"></textarea>
          <button v-if="recognition" type="button" class="icon-button press" :disabled="!!loadingId" :aria-pressed="listening"
            :class="listening ? 'bg-danger text-page' : 'text-soft hover:bg-panel'"
            :aria-label="listening ? 'Stop listening' : 'Speak your question'" @click="toggleListening">
            <Icon name="mic" />
          </button>
          <button type="submit" class="icon-button press bg-action text-on-action hover:bg-action-deep" aria-label="Send"
            :disabled="!!loadingId || !question.trim()">
            <Icon name="send" />
          </button>
        </div>
      </form>
    </main>
  </div>
</template>

<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import axios from 'axios'
import ChatMessage from './ChatMessage.vue'
import ChatSidebar from './ChatSidebar.vue'
import Icon from './Icon.vue'
import Milestone from './Milestone.vue'
import RenameInput from './RenameInput.vue'
import { theme, toggleTheme } from '../theme'

const API_URL = import.meta.env.VITE_API_URL || 'http://127.0.0.1:5000'
const STORAGE_KEY = 'scheme_assistant_chats'
const EXAMPLES = [
  { reach: 'local', place: 'Patna', question: 'Schemes for farmers in Patna', hint: 'For one city or district' },
  { reach: 'state', place: 'Bihar', question: 'Compare farmer schemes in Bihar and Maharashtra', hint: 'For a whole state' },
  { reach: 'national', place: 'India', question: 'Central schemes for widows', hint: 'For the whole country' }
]

const chats = ref(loadChats())
const activeId = ref(chats.value.at(-1).id)
const active = computed(() => chats.value.find((c) => c.id === activeId.value))
const loadingId = ref(null) // the chat waiting for a reply
const renaming = ref(null) // a chat id in the sidebar, or 'header'
const deleted = ref(null)
const themeLabel = computed(() => `Switch to ${theme.value === 'dark' ? 'light' : 'dark'} mode`)
const drawer = ref(null)
const question = ref('')
const speechLang = ref('en-IN')
const chatWindow = ref(null)
const messageList = ref(null)
const arrived = ref(null) // key of the answer that just came in
const questionBox = ref(null)
const slow = ref(false) // the current reply is taking a while

// ---------- Chats ----------

function loadChats() {
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY))
    if (saved?.length) return saved
  } catch {
    // Unreadable data: start fresh.
  }
  return [emptyChat()]
}

function emptyChat() {
  return { id: Date.now(), title: '', messages: [] }
}

function saveChats() {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(chats.value))
}

// The user's own name for a chat, or else its first question.
function nameOf(chat) {
  const first = chat.messages.find((m) => m.sender === 'user')?.text.slice(0, 60) || 'New chat'
  return chat.title || first[0].toUpperCase() + first.slice(1)
}

function renameChat(id, title) {
  chats.value.find((c) => c.id === id).title = title.trim()
  renaming.value = null
  saveChats()
}

function openChat(id) {
  activeId.value = id
  renaming.value = null
  arrived.value = null
  closeDrawer()
}

function closeDrawer() {
  drawer.value.close()
}

function newChat() {
  let chat = chats.value.find((c) => !c.messages.length && !c.title)
  if (!chat) {
    chat = emptyChat()
    chats.value.push(chat)
    saveChats()
  }
  openChat(chat.id)
  // On a phone this would open the keyboard over the examples.
  if (matchMedia('(pointer: fine)').matches) questionBox.value.focus()
}

let undoTimer = null
function deleteChat(id) {
  const index = chats.value.findIndex((c) => c.id === id)
  const [chat] = chats.value.splice(index, 1)
  if (!chats.value.length) chats.value.push(emptyChat())
  if (activeId.value === id) activeId.value = chats.value[Math.min(index, chats.value.length - 1)].id
  saveChats()
  if (!chat.messages.length && !chat.title) return
  deleted.value = { chat, index }
  clearTimeout(undoTimer)
  undoTimer = setTimeout(() => (deleted.value = null), 8000)
}

function undoDelete() {
  const { chat, index } = deleted.value
  chats.value.splice(index, 0, chat)
  deleted.value = null
  openChat(chat.id)
  saveChats()
}

const sidebar = computed(() => ({
  chats: chats.value.map((c) => ({ id: c.id, name: nameOf(c) })).reverse(),
  activeId: activeId.value,
  renamingId: renaming.value === 'header' ? null : renaming.value
}))
const sidebarEvents = {
  new: newChat,
  select: openChat,
  delete: deleteChat,
  close: closeDrawer,
  rename: renameChat,
  'rename-start': (id) => (renaming.value = id),
  'rename-end': () => (renaming.value = null)
}

// ---------- Questions ----------

function addMessage(chat, message) {
  const time = new Date().toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })
  chat.messages.push({ type: 'text', time, ...message })
  saveChats()
}

// The last few question/answer pairs, so follow-ups like "the first one" work.
function recentHistory(messages) {
  const turns = []
  messages.forEach((msg, i) => {
    const reply = messages[i + 1]
    if (msg.sender === 'user' && reply?.sender === 'bot' && reply.type === 'text') {
      turns.push({
        question: msg.text,
        answer: reply.text,
        schemes: (reply.schemes || []).slice(0, 5).map((s) => s.name)
      })
    }
  })
  return turns.slice(-3)
}

async function ask(text, spoken = false) {
  if (!text.trim() || loadingId.value) return
  // Keep hold of this chat: the user may switch to another while waiting.
  const chat = active.value
  const history = recentHistory(chat.messages)
  addMessage(chat, { sender: 'user', text: text.trim() })
  question.value = ''
  loadingId.value = chat.id
  const slowTimer = setTimeout(() => (slow.value = true), 12000)

  try {
    const { data } = await axios.post(`${API_URL}/ask`, {
      question: text,
      history,
      speech_mode: spoken,
      speech_lang: speechLang.value
    })
    arrived.value = `${chat.id}-${chat.messages.length}`
    addMessage(chat, { sender: 'bot', text: data.answer, schemes: data.schemes || [], mode: data.mode, showAll: false })
  } catch (err) {
    const fallback = err.response ? 'Something went wrong. Please try again.' : "Can't reach the backend. Check that it's running, then try again."
    addMessage(chat, { sender: 'bot', type: 'error', text: err.response?.data?.error || fallback, question: text })
  } finally {
    clearTimeout(slowTimer)
    slow.value = false
    loadingId.value = null
  }
}

// Ask again, replacing the failed question and its error.
function retry(error) {
  const { messages } = active.value
  messages.splice(messages.indexOf(error) - 1, 2)
  ask(error.question)
}

function sendOnEnter(event) {
  // Enter also confirms a word while typing Marathi, so don't send then.
  if (event.isComposing || event.keyCode === 229) return
  event.preventDefault()
  ask(question.value)
}

// Grow the question box with its text.
watch(question, async () => {
  await nextTick()
  questionBox.value.style.height = 'auto'
  questionBox.value.style.height = `${questionBox.value.scrollHeight}px`
})

function endChat() {
  addMessage(active.value, { sender: 'bot', text: 'This chat has been ended.' })
}

// Start at the latest question, so a long answer is read from its beginning.
watch([activeId, () => active.value.messages.length, () => loadingId.value === activeId.value], async () => {
  await nextTick()
  const { messages } = active.value
  if (!messages.length) return (chatWindow.value.scrollTop = 0)
  const last = messages.length - 1
  const start = messageList.value.children[messages[last - 1]?.sender === 'user' ? last - 1 : last]
  chatWindow.value.scrollTop += start.getBoundingClientRect().top - chatWindow.value.getBoundingClientRect().top - 20
}, { immediate: true, flush: 'post' })

// ---------- Speech ----------

const listening = ref(false)
const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition
const recognition = SpeechRecognition ? new SpeechRecognition() : null
if (recognition) {
  recognition.onresult = (event) => ask(event.results[0][0].transcript, true)
  recognition.onstart = () => (listening.value = true)
  recognition.onend = () => (listening.value = false)
}

function toggleListening() {
  if (listening.value) return recognition.stop()
  recognition.lang = speechLang.value
  recognition.start()
}
</script>
