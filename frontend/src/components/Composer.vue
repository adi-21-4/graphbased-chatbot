<template>
  <form @submit.prevent="$emit('send')">
    <div class="flex items-end gap-1 rounded-lg border border-edge bg-page p-1.5 shadow-sm text-ink transition-colors duration-150 focus-within:border-action">
      <textarea ref="box" v-model="question" rows="1" aria-label="Your question" enterkeyhint="send"
        :placeholder="listening ? 'Listening…' : 'Ask about a scheme'" @keydown.enter.exact="sendOnEnter"
        class="scroller max-h-36 min-w-0 flex-1 resize-none bg-transparent px-3 py-2.5 text-base leading-6 outline-none placeholder:text-soft"></textarea>
      <button v-if="canSpeak" type="button" class="icon-button press" :disabled="busy" :aria-pressed="listening"
        :class="listening ? 'bg-danger text-page' : 'text-soft hover:bg-panel hover:text-ink'"
        :aria-label="listening ? 'Stop listening' : 'Speak your question'" @click="$emit('speak')">
        <Icon name="mic" />
      </button>
      <button type="submit" class="icon-button press bg-action text-on-action hover:bg-action-deep disabled:opacity-50"
        aria-label="Send" :disabled="busy || !question.trim()">
        <Icon name="send" />
      </button>
    </div>
  </form>
</template>

<script setup>
import { nextTick, onMounted, ref, watch } from 'vue'
import Icon from './Icon.vue'

const question = defineModel({ type: String, required: true })
defineProps({ busy: Boolean, listening: Boolean, canSpeak: Boolean })
const emit = defineEmits(['send', 'speak'])
const box = ref(null)

function sendOnEnter(event) {
  // Enter also confirms a word while typing Marathi, so don't send then.
  if (event.isComposing || event.keyCode === 229) return
  event.preventDefault()
  emit('send')
}

// Grow the box with its text.
async function fit() {
  await nextTick()
  if (!box.value) return
  box.value.style.height = 'auto'
  box.value.style.height = `${box.value.scrollHeight}px`
}
watch(question, fit)
onMounted(fit)

defineExpose({ focus: () => box.value.focus() })
</script>
