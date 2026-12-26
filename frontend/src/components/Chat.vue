<template>
  <div class="flex h-full">
    <ChatSidebar class="w-72 flex-none border-r border-rail-line max-lg:hidden" v-bind="sidebar" v-on="sidebarEvents" />
    <dialog ref="drawer" class="drawer" aria-label="Your chats" @click.self="closeDrawer">
      <ChatSidebar v-bind="sidebar" v-on="sidebarEvents">
        <!-- These are in the header on larger screens. -->
        <div class="flex gap-2">
          <button type="button" class="press h-11 flex-1 rounded-xl border border-rail-line bg-rail-hover font-medium text-rail-ink" @click="toggleTheme">{{ theme === 'dark' ? 'Light' : 'Dark' }} mode</button>
          <button type="button" class="press h-11 flex-1 rounded-xl border border-rail-line bg-rail-hover font-medium text-rail-ink disabled:opacity-50" :disabled="!canEnd" @click="endChat(); closeDrawer()">End chat</button>
        </div>
      </ChatSidebar>
    </dialog>

    <div class="flex min-w-0 flex-1 flex-col">
    <header class="flex min-h-16 flex-none items-center gap-1.5 border-b border-line px-2 pb-1.5 pt-[max(0.375rem,env(safe-area-inset-top))] lg:px-6">
      <button type="button" class="icon-button press text-soft hover:bg-sunken hover:text-ink lg:hidden" aria-label="Open chat list" @click="drawer.showModal()">
        <Icon name="menu" />
      </button>
      <div class="flex min-w-0 flex-1 items-center">
        <RenameInput v-if="renaming === 'header'" class="max-w-md" :title="nameOf(active)"
          @save="renameChat(active.id, $event)" @cancel="renaming = null" />
        <template v-else>
          <h1 class="truncate font-display text-[1.0625rem] font-semibold tracking-[-0.01em]">
            <template v-if="isEmpty && !active.title"><span class="lg:hidden">Scheme Assistant</span><span class="max-lg:hidden">New chat</span></template>
            <template v-else>{{ nameOf(active) }}</template>
          </h1>
          <button type="button" class="icon-button press text-soft hover:text-ink max-sm:hidden" aria-label="Rename this chat" title="Rename"
            @click="renaming = 'header'">
            <Icon name="pencil" class="!h-4 !w-4" />
          </button>
        </template>
      </div>
      <div class="segmented" role="group" aria-label="Question language">
        <span class="thumb" :style="{ transform: speechLang === 'mr-IN' ? 'translateX(100%)' : 'none' }" aria-hidden="true"></span>
        <button v-for="language in LANGUAGES" :key="language.code" type="button" :aria-pressed="speechLang === language.code"
          @click="speechLang = language.code">{{ language.name }}</button>
      </div>
      <button type="button" class="icon-button press text-soft hover:bg-sunken hover:text-ink max-sm:hidden" @click="toggleTheme" :aria-label="themeLabel" :title="themeLabel">
        <Icon :name="theme === 'dark' ? 'sun' : 'moon'" />
      </button>
      <button type="button" class="outline-button press max-sm:hidden" :disabled="!canEnd" @click="endChat">End chat</button>
      <button v-if="!isEmpty" type="button" class="icon-button press text-soft hover:bg-sunken hover:text-ink lg:hidden" aria-label="New chat" title="New chat" @click="newChat">
        <Icon name="plus" />
      </button>
    </header>

    <main class="relative min-h-0 flex-1">
      <!-- Floats over the page, so nothing moves when it appears. -->
      <div role="status" class="pointer-events-none absolute inset-x-0 top-3 z-10 flex justify-center">
        <Transition name="toast">
          <div v-if="deleted" class="pointer-events-auto flex items-center gap-1 rounded-full bg-ink pl-5 pr-1.5 text-page shadow-float">
            Chat deleted
            <button type="button" class="press h-11 rounded-full px-3 font-semibold underline" @click="undoDelete">Undo</button>
          </div>
        </Transition>
      </div>

      <div v-if="isEmpty" class="scroller h-full overflow-y-auto">
        <section class="mx-auto grid min-h-full w-full max-w-2xl content-start px-5 pb-10 pt-3 xl:max-w-6xl xl:grid-cols-[minmax(0,34rem)_minmax(0,1fr)] xl:content-center xl:items-center xl:gap-x-8 xl:px-10 xl:py-10">
          <SeedHead class="h-[clamp(10rem,30vh,16rem)] xl:order-2 xl:aspect-[5/4] xl:h-auto xl:max-h-[72vh] xl:w-full" :state="seedState" />

          <div class="xl:order-1">
            <h2 class="display text-[2rem] sm:text-[2.5rem]">What do you need help with?</h2>
            <p class="mt-3 text-lg text-soft">Say who you are, where you live or what you need.</p>
            <Composer ref="composer" v-model="question" class="mt-7" v-bind="composerState" @send="ask(question)" @speak="toggleListening" />

            <div class="mt-5 flex flex-col items-start justify-between gap-4 rounded-2xl bg-tint p-5 sm:flex-row sm:items-center">
              <div>
                <h3 class="font-semibold">Not sure what you can get?</h3>
                <p class="mt-0.5 text-sm text-soft">Answer up to 6 short questions and see the schemes that fit you.</p>
              </div>
              <button type="button" class="primary-button press" :disabled="!!loadingId" @click="startCheck()">Check my eligibility</button>
            </div>

            <h3 class="mt-9 text-sm font-medium text-soft">Examples</h3>
            <ul class="mt-2.5 divide-y divide-line overflow-hidden rounded-2xl border border-line bg-panel shadow-soft">
              <li v-for="example in EXAMPLES" :key="example.question">
                <button type="button" :disabled="!!loadingId" @click="ask(example.question)"
                  class="example flex min-h-12 w-full items-center gap-3 px-4 py-3 text-left transition-colors duration-150 hover:bg-sunken active:bg-sunken disabled:opacity-50">
                  <span class="flex min-w-0 flex-1 flex-col justify-between gap-x-6 sm:flex-row sm:items-center">
                    <span class="font-medium">{{ example.question }}</span>
                    <span class="text-sm text-soft sm:whitespace-nowrap">{{ example.hint }}</span>
                  </span>
                  <Icon name="right" class="!h-4 !w-4 text-edge" />
                </button>
              </li>
            </ul>
            <p class="mt-6 text-sm text-soft">
              Each point is one of the {{ SCHEME_COUNT.toLocaleString('en-IN') }} schemes. Collected in {{ COLLECTED }}. Check the official page before you apply.
            </p>
          </div>
        </section>
      </div>

      <div v-else class="flex h-full">
        <section class="flex min-w-0 flex-col" :class="hasBoard ? 'w-[40%] flex-none' : 'flex-1'" aria-label="Conversation">
          <div ref="chatWindow" class="scroller flex-1 overflow-y-auto">
            <div ref="messageList" class="mx-auto max-w-3xl space-y-8 px-4 py-7 sm:px-6" aria-live="polite">
              <ChatMessage v-for="(message, i) in active.messages" :key="`${active.id}-${i}`" :message="message" :busy="!!loadingId || !!active.ended"
                v-show="!(active.ended && message.type === 'form')"
                :wide="wide" :on-board="message === boardMessage"
                :latest="i === active.messages.length - 1"
                @ask="ask" @retry="retry" @show="boardIndex = i" @check="startCheck" @checked="checkEligibility" @changed="saveChats" />
              <div v-if="isLoading" role="status" class="rise-in">
                <p class="flex items-center gap-3">
                  <SeedHead small :count="300" state="searching" class="h-10 w-10 flex-none" />
                  <span class="shimmer">{{ slow ? 'Still working. The first answer can take a minute or two.' : 'Searching the schemes…' }}</span>
                </p>
                <Skeleton v-if="!wide" class="mt-4" />
              </div>
            </div>
          </div>
          <div v-if="active.ended" role="status" class="mx-auto flex w-full max-w-3xl flex-wrap items-center gap-2 border-t border-line px-4 pb-[max(0.75rem,env(safe-area-inset-bottom))] pt-3 sm:px-6 sm:pb-5">
            <p class="mr-auto text-soft">This chat has ended.</p>
            <button type="button" class="outline-button press" @click="continueChat">Continue it</button>
            <button type="button" class="primary-button press" @click="newChat">New chat</button>
          </div>
          <Composer v-else ref="composer" v-model="question" v-bind="composerState" @send="ask(question)" @speak="toggleListening"
            class="mx-auto w-full max-w-3xl px-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] pt-2 sm:px-5 sm:pb-5" />
        </section>

        <section v-if="hasBoard" ref="board" class="scroller min-w-0 flex-1 overflow-y-auto border-l border-line bg-panel px-8 py-7" aria-label="Schemes">
          <div class="max-w-4xl">
            <Skeleton v-if="isLoading" />
            <template v-else>
              <h2 class="display mb-5 text-2xl"><span class="tabular-nums">{{ boardMessage.schemes.length }}</span> {{ boardMessage.schemes.length === 1 ? 'scheme' : 'schemes' }}</h2>
              <SchemeList :key="`${active.id}-${active.messages.indexOf(boardMessage)}`" :message="boardMessage" :busy="!!loadingId || !!active.ended" @ask="ask" />
              <p class="mt-6 text-sm text-soft">Collected in {{ COLLECTED }}. Check the official page before you apply.</p>
            </template>
          </div>
        </section>
      </div>
    </main>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import axios from 'axios'
import ChatMessage from './ChatMessage.vue'
import ChatSidebar from './ChatSidebar.vue'
import Icon from './Icon.vue'
import Composer from './Composer.vue'
import RenameInput from './RenameInput.vue'
import SchemeList from './SchemeList.vue'
import SeedHead from './SeedHead.vue'
import Skeleton from './Skeleton.vue'
import { API_URL } from '../api'
import { COLLECTED, SCHEME_COUNT } from '../dataset'
import { theme, toggleTheme } from '../theme'

const STORAGE_KEY = 'scheme_assistant_chats'
const EXAMPLES = [
  { question: 'Schemes for farmers in Bihar', hint: 'For one state' },
  { question: 'Compare farmer schemes in Bihar and Maharashtra', hint: 'To compare states' },
  { question: 'Central schemes for widows', hint: 'For the whole country' }
]
const LANGUAGES = [
  { code: 'en-IN', name: 'English' },
  { code: 'mr-IN', name: 'मराठी' }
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
const composer = ref(null)
const board = ref(null)
const boardIndex = ref(null) // the answer picked for the scheme panel, or null for the latest
const isEmpty = computed(() => !active.value.messages.length)
const isLoading = computed(() => loadingId.value === activeId.value)
const canEnd = computed(() => !isEmpty.value && !isLoading.value && !active.value.ended)

// Wide screens show the schemes in a panel beside the chat. Phones show them in the chat.
const wideScreen = matchMedia('(min-width: 1280px)')
const wide = ref(wideScreen.matches)
wideScreen.addEventListener('change', () => (wide.value = wideScreen.matches))
const boardMessage = computed(() =>
  active.value.messages[boardIndex.value] ?? active.value.messages.findLast((m) => m.schemes?.length))
const hasBoard = computed(() => wide.value && (isLoading.value || !!boardMessage.value))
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
  boardIndex.value = null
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
  focusQuestion()
}

// On a phone this would open the keyboard over the page.
async function focusQuestion() {
  await nextTick()
  if (matchMedia('(pointer: fine)').matches) composer.value?.focus()
}

let undoTimer = null
function deleteChat(id) {
  const index = chats.value.findIndex((c) => c.id === id)
  if (index < 0) return // already deleted, e.g. by a double click
  const [chat] = chats.value.splice(index, 1)
  if (!chats.value.length) chats.value.push(emptyChat())
  if (activeId.value === id) activeId.value = chats.value[Math.min(index, chats.value.length - 1)].id
  saveChats()
  if (!chat.messages.length && !chat.title) return
  closeDrawer() // it would cover the undo bar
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
  if (!text.trim() || loadingId.value || active.value.ended) return
  // Keep hold of this chat: the user may switch to another while waiting.
  const chat = active.value
  const history = recentHistory(chat.messages)
  const first = !chat.messages.length
  boardIndex.value = null
  addMessage(chat, { sender: 'user', text: text.trim() })
  question.value = ''
  loadingId.value = chat.id
  if (first) focusQuestion() // the question box moves below the chat
  const slowTimer = setTimeout(() => (slow.value = true), 12000)

  try {
    const { data } = await axios.post(`${API_URL}/ask`, {
      question: text,
      history,
      speech_mode: spoken,
      speech_lang: speechLang.value
    })
    addMessage(chat, { sender: 'bot', text: data.answer, schemes: data.schemes || [], mode: data.mode, showAll: false })
    if (data.start_check) startCheck(data.check_answers, chat)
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
  error.answers ? checkEligibility(error.answers) : ask(error.question)
}

// ---------- Eligibility check ----------

// Adds the questions to the chat, filled in with any earlier answers. One set at a time.
function startCheck(answers = {}, chat = active.value) {
  chat.messages = chat.messages.filter((m) => m.type !== 'form')
  addMessage(chat, { sender: 'bot', type: 'form', step: 0, answers: { ...answers } })
}

function describe({ state, age, gender, category, income, groups }) {
  return ['Schemes I may be eligible for', state, age != null && `age ${age}`, gender?.toLowerCase(), category,
    income != null && `family income ₹${income.toLocaleString('en-IN')} a year`, ...(groups || []).map((g) => (g === 'Below poverty line' ? 'BPL' : g.toLowerCase()))]
    .filter(Boolean).join(', ').replace(',', ':')
}

async function checkEligibility(answers) {
  if (loadingId.value) return
  const chat = active.value
  chat.messages = chat.messages.filter((m) => m.type !== 'form')
  boardIndex.value = null
  addMessage(chat, { sender: 'user', text: describe(answers) })
  loadingId.value = chat.id
  try {
    const { data } = await axios.post(`${API_URL}/eligibility`, answers)
    addMessage(chat, { sender: 'bot', text: data.answer, schemes: data.schemes, answers, showAll: false })
  } catch (err) {
    const fallback = err.response ? 'Something went wrong. Please try again.' : "Can't reach the backend. Check that it's running, then try again."
    addMessage(chat, { sender: 'bot', type: 'error', text: err.response?.data?.error || fallback, answers })
  } finally {
    loadingId.value = null
  }
}

// An ended chat can be read but not added to, until it is continued.
function endChat() {
  if (listening.value) recognition.abort()
  active.value.ended = true
  saveChats()
}

function continueChat() {
  active.value.ended = false
  saveChats()
  focusQuestion()
}

// Start at the latest question, so a long answer is read from its beginning.
watch([activeId, () => active.value.messages.length, isLoading], async () => {
  await nextTick()
  if (board.value) board.value.scrollTop = 0
  const { messages } = active.value
  if (!messages.length) return
  const last = messages.length - 1
  const start = messageList.value.children[messages[last - 1]?.sender === 'user' ? last - 1 : last]
  chatWindow.value.scrollTop += start.getBoundingClientRect().top - chatWindow.value.getBoundingClientRect().top - 20
}, { immediate: true, flush: 'post' })

watch(boardIndex, () => board.value && (board.value.scrollTop = 0))

// ---------- Speech ----------

const listening = ref(false)
const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition
const recognition = SpeechRecognition ? new SpeechRecognition() : null
const composerState = computed(() => ({ busy: !!loadingId.value, listening: listening.value, canSpeak: !!recognition }))
// The seed head on the first screen stirs as a question is typed, and ripples while it listens.
const seedState = computed(() => (listening.value ? 'listening' : question.value.trim() ? 'typing' : 'idle'))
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
