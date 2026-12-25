<template>
  <div class="flex h-screen bg-gray-50 text-slate-800">
    <!-- Sidebar -->
    <div class="w-72 bg-navy-900 text-navy-100 flex flex-col border-r border-navy-800">
      <div class="px-5 py-5 border-b border-navy-700">
        <div class="text-white font-semibold text-lg tracking-wide">Scheme Assistant</div>
        <div class="text-navy-300 text-xs mt-0.5">Government Schemes Chatbot</div>
      </div>

      <!-- Chat history -->
      <div class="flex-1 overflow-y-auto custom-scroll py-2">
        <div
          v-for="(chat, index) in chats"
          :key="chat.id"
          class="group flex items-center justify-between px-4 py-2.5 mx-2 my-0.5 rounded cursor-pointer transition-colors"
          :class="activeChatIndex === index ? 'bg-navy-700 text-white' : 'text-navy-200 hover:bg-navy-800'"
        >
          <div @click="switchChat(index)" class="flex items-center gap-2.5 flex-1 truncate">
            <svg class="w-4 h-4 flex-shrink-0 opacity-70" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
              <path d="M21 11.5a8.38 8.38 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.38 8.38 0 0 1-3.8-.9L3 21l1.9-5.7a8.38 8.38 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.38 8.38 0 0 1 3.8-.9h.5a8.48 8.48 0 0 1 8 8v.5z" stroke-linecap="round" stroke-linejoin="round"/>
            </svg>
            <span class="truncate text-sm">Session {{ index + 1 }}</span>
          </div>
          <button
            @click.stop="deleteChat(index)"
            class="ml-2 text-navy-400 hover:text-red-300 transition opacity-0 group-hover:opacity-100"
            title="Delete chat"
          >
            <svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
              <path d="M3 6h18M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2m3 0-1 14a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1L5 6h14Z" stroke-linecap="round" stroke-linejoin="round"/>
            </svg>
          </button>
        </div>
      </div>

      <!-- New chat -->
      <div class="p-4 border-t border-navy-700">
        <button
          @click="newChat"
          class="w-full py-2.5 rounded font-medium text-sm tracking-wide transition-colors bg-navy-700 hover:bg-navy-600 text-white flex items-center justify-center gap-2"
        >
          <svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M12 5v14M5 12h14" stroke-linecap="round"/>
          </svg>
          New Conversation
        </button>
      </div>
    </div>

    <!-- Main Chat Window -->
    <div class="flex-1 flex flex-col">
      <!-- Header -->
      <div class="px-6 py-4 bg-white border-b border-gray-200 flex justify-between items-center shadow-sm sticky top-0 z-10">
        <div>
          <h1 class="font-semibold text-base text-navy-900">Session {{ activeChatIndex + 1 }}</h1>
          <p class="text-xs text-gray-400 mt-0.5">Ask about government schemes, eligibility, or benefits</p>
        </div>
        <div class="flex items-center gap-3">
          <label class="text-xs text-gray-500 hidden sm:inline">Language</label>
          <select
            v-model="speechLang"
            class="text-sm text-navy-800 border border-gray-300 rounded px-2 py-1.5 bg-white focus:outline-none focus:ring-2 focus:ring-navy-500"
          >
            <option value="en-IN">English</option>
            <option value="mr-IN">Marathi</option>
          </select>
          <button
            @click="endChat"
            class="px-3.5 py-1.5 rounded text-sm font-medium border border-gray-300 text-gray-600 hover:bg-gray-100 transition-colors"
          >
            End Chat
          </button>
        </div>
      </div>

      <!-- Messages -->
      <div ref="chatWindow" class="flex-1 overflow-y-auto p-6 space-y-4 bg-gray-50 custom-scroll">
        <div
          v-if="!(chats[activeChatIndex]?.messages || []).length"
          class="h-full flex flex-col items-center justify-center text-center text-gray-400"
        >
          <svg class="w-10 h-10 mb-3 text-navy-200" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
            <path d="M21 11.5a8.38 8.38 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.38 8.38 0 0 1-3.8-.9L3 21l1.9-5.7a8.38 8.38 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.38 8.38 0 0 1 3.8-.9h.5a8.48 8.48 0 0 1 8 8v.5z" stroke-linecap="round" stroke-linejoin="round"/>
          </svg>
          <p class="text-sm">Ask a question to begin, e.g. "schemes for farmers in Patna"</p>
        </div>

        <div
          v-for="(msg, idx) in chats[activeChatIndex]?.messages || []"
          :key="idx"
          class="flex items-end gap-2.5 animate-message-in"
          :class="msg.sender === 'user' ? 'flex-row-reverse' : ''"
        >
          <div
            class="w-7 h-7 rounded-full flex items-center justify-center text-[11px] font-semibold flex-shrink-0"
            :class="msg.sender === 'user' ? 'bg-navy-700 text-white' : 'bg-navy-100 text-navy-700'"
          >
            {{ msg.sender === 'user' ? 'You' : 'AI' }}
          </div>
          <div class="max-w-xs md:max-w-md lg:max-w-lg">
            <div
              class="px-4 py-2.5 rounded-lg text-sm md:text-base shadow-sm"
              :class="[
                msg.sender === 'user'
                  ? 'bg-navy-700 text-white rounded-br-sm'
                  : msg.type === 'error'
                    ? 'bg-red-50 text-red-700 border border-red-200 rounded-bl-sm'
                    : 'bg-white text-slate-800 border border-gray-200 rounded-bl-sm'
              ]"
            >
              <template v-if="msg.type === 'list'">
                <ul class="list-disc pl-5 space-y-1">
                  <li v-for="(item, i) in Array.isArray(msg.text) ? msg.text : JSON.parse(msg.text)" :key="i">
                    {{ item }}
                  </li>
                </ul>
              </template>
              <template v-else>
                <p class="whitespace-pre-wrap">{{ msg.text }}</p>
              </template>
            </div>
            <div
              class="text-xs text-gray-400 mt-1"
              :class="msg.sender === 'user' ? 'text-right' : 'text-left'"
            >
              {{ msg.time }}
            </div>
          </div>
        </div>

        <!-- Typing indicator -->
        <div v-if="loading" class="flex items-end gap-2.5">
          <div class="w-7 h-7 rounded-full flex items-center justify-center text-[11px] font-semibold bg-navy-100 text-navy-700 flex-shrink-0">
            AI
          </div>
          <div class="px-4 py-3 rounded-lg bg-white border border-gray-200 shadow-sm rounded-bl-sm flex items-center gap-1">
            <span class="w-1.5 h-1.5 rounded-full bg-navy-400 typing-dot" style="animation-delay: 0ms"></span>
            <span class="w-1.5 h-1.5 rounded-full bg-navy-400 typing-dot" style="animation-delay: 150ms"></span>
            <span class="w-1.5 h-1.5 rounded-full bg-navy-400 typing-dot" style="animation-delay: 300ms"></span>
          </div>
        </div>
      </div>

      <!-- Input -->
      <form @submit.prevent="sendQuestion" class="p-4 border-t border-gray-200 bg-white sticky bottom-0">
        <div class="flex items-center gap-2">
          <input
            v-model="question"
            type="text"
            :disabled="loading"
            placeholder="Type or speak your question..."
            class="flex-1 border border-gray-300 rounded-lg px-4 py-2.5 text-sm focus:ring-2 focus:ring-navy-500 focus:border-navy-500 focus:outline-none disabled:bg-gray-50 disabled:text-gray-400"
          />
          <button
            type="button"
            @click="toggleListening"
            :disabled="loading"
            class="p-2.5 rounded-lg border transition-colors disabled:opacity-50"
            :class="listening ? 'bg-red-50 border-red-300 text-red-600' : 'border-gray-300 text-navy-700 hover:bg-gray-100'"
            :title="listening ? 'Stop Listening' : 'Start Listening'"
          >
            <span v-if="listening" class="relative flex w-5 h-5 items-center justify-center">
              <span class="absolute inline-flex h-full w-full rounded-full bg-red-400 opacity-60 animate-ping"></span>
              <svg class="relative w-4 h-4" viewBox="0 0 24 24" fill="currentColor">
                <rect x="9" y="2" width="6" height="12" rx="3"/>
                <path d="M5 11a7 7 0 0 0 14 0M12 18v3" stroke="currentColor" stroke-width="2" fill="none" stroke-linecap="round"/>
              </svg>
            </span>
            <svg v-else class="w-5 h-5" viewBox="0 0 24 24" fill="currentColor">
              <rect x="9" y="2" width="6" height="12" rx="3"/>
              <path d="M5 11a7 7 0 0 0 14 0M12 18v3" stroke="currentColor" stroke-width="2" fill="none" stroke-linecap="round"/>
            </svg>
          </button>
          <button
            type="submit"
            :disabled="loading"
            class="px-5 py-2.5 rounded-lg font-medium text-sm transition-colors bg-navy-700 hover:bg-navy-600 disabled:bg-navy-300 text-white flex items-center gap-2"
          >
            Send
            <svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M5 12h14M13 6l6 6-6 6" stroke-linecap="round" stroke-linejoin="round"/>
            </svg>
          </button>
        </div>
        <p v-if="listening" class="text-xs text-red-500 mt-1.5 flex items-center gap-1">
          <span class="w-1.5 h-1.5 rounded-full bg-red-500"></span>
          Listening…
        </p>
      </form>
    </div>
  </div>
</template>

<script setup>
import { ref, watch, nextTick } from 'vue'
import axios from 'axios'

const question = ref('')
const speechLang = ref('en-IN')
const listening = ref(false)
const isSpeechInput = ref(false)
const loading = ref(false)

const API_URL = import.meta.env.VITE_API_URL || 'http://127.0.0.1:5000'

const chats = ref([{ id: Date.now(), messages: [] }])
const activeChatIndex = ref(0)

let recognition = null
const chatWindow = ref(null)

watch(
  [() => chats.value[activeChatIndex.value]?.messages, loading],
  async () => {
    await nextTick()
    if (chatWindow.value) {
      chatWindow.value.scrollTop = chatWindow.value.scrollHeight
    }
  }
)

// Speech recognition
if ('webkitSpeechRecognition' in window || 'SpeechRecognition' in window) {
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition
  recognition = new SpeechRecognition()
  recognition.interimResults = false
  recognition.maxAlternatives = 1

  recognition.onresult = (event) => {
    question.value = event.results[0][0].transcript
    listening.value = false
    isSpeechInput.value = true
    sendQuestion()
  }
  recognition.onerror = () => (listening.value = false)
  recognition.onend = () => (listening.value = false)
}

function toggleListening() {
  if (!recognition) return alert('Speech recognition not supported')

  if (listening.value) {
    recognition.stop()
  } else {
    recognition.lang = speechLang.value
    recognition.start()
  }

  listening.value = !listening.value
}
async function sendQuestion() {
  if (!question.value.trim() || loading.value) return
  const userMessage = question.value
  chats.value[activeChatIndex.value].messages.push({
    sender: 'user',
    text: userMessage,
    type: 'text',
    time: new Date().toLocaleTimeString()
  })
  question.value = ''
  loading.value = true

  try {
    const res = await axios.post(`${API_URL}/ask`, {
      question: userMessage,
      speech_mode: isSpeechInput.value,
      speech_lang: speechLang.value
    })
    const answer = res.data.answer
    chats.value[activeChatIndex.value].messages.push({
      sender: 'bot',
      text: answer,
      type: res.data.type || 'text',
      time: new Date().toLocaleTimeString()
    })
    saveChats()
  } catch (err) {
    chats.value[activeChatIndex.value].messages.push({
      sender: 'bot',
      text: err.response?.data?.error || 'Something went wrong',
      type: 'error',
      time: new Date().toLocaleTimeString()
    })
  } finally {
    isSpeechInput.value = false
    loading.value = false
  }
}

function newChat() {
  chats.value.push({ id: Date.now(), messages: [] })
  activeChatIndex.value = chats.value.length - 1
  saveChats()
}
function switchChat(index) {
  activeChatIndex.value = index
}
function endChat() {
  chats.value[activeChatIndex.value].messages.push({
    sender: 'bot',
    text: 'This chat has been ended.',
    type: 'text',
    time: new Date().toLocaleTimeString()
  })
  saveChats()
}
function deleteChat(index) {
  chats.value.splice(index, 1)
  if (activeChatIndex.value >= chats.value.length) activeChatIndex.value = chats.value.length - 1
  if (chats.value.length === 0) newChat()
  saveChats()
}

// LocalStorage persistence
function saveChats() {
  localStorage.setItem('scheme_assistant_chats', JSON.stringify(chats.value))
}
function loadChats() {
  const saved = localStorage.getItem('scheme_assistant_chats')
  if (saved) chats.value = JSON.parse(saved)
}
loadChats()
</script>
