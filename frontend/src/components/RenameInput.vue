<template>
  <input
    ref="field"
    v-model="text"
    type="text"
    maxlength="60"
    aria-label="Chat name"
    class="h-11 w-full min-w-0 rounded-xl border-2 border-action bg-panel px-3 text-base text-ink outline-none"
    @keydown.enter.prevent="finish(true)"
    @keydown.esc.prevent.stop="finish(false)"
    @blur="finish(true)"
  />
</template>

<script setup>
import { onMounted, ref } from 'vue'

const props = defineProps({ title: { type: String, required: true } })
const emit = defineEmits(['save', 'cancel'])

const field = ref(null)
const text = ref(props.title)
let finished = false // Enter and Esc remove the field, which can also fire blur.

function finish(keep) {
  if (finished) return
  finished = true
  if (keep && text.value !== props.title) emit('save', text.value)
  else emit('cancel')
}

onMounted(() => field.value.select())
</script>
