<template>
  <div v-if="message.sender === 'user'" class="flex flex-col items-end">
    <p class="max-w-[88%] whitespace-pre-wrap rounded-lg bg-tint px-4 py-2.5 [overflow-wrap:anywhere]">{{ message.text }}</p>
    <time class="mt-1 text-xs text-soft">{{ message.time }}</time>
  </div>

  <div v-else-if="message.type === 'error'" role="alert" class="rounded-lg border border-danger p-4">
    <p class="text-danger">{{ message.text }}</p>
    <button v-if="message.question || message.answers" type="button" class="outline-button press mt-3" :disabled="busy" @click="$emit('retry', message)">
      Try again
    </button>
  </div>

  <EligibilityForm v-else-if="message.type === 'form'" :message="message" :busy="busy"
    @done="$emit('checked', $event)" @changed="$emit('changed')" />

  <div v-else>
    <p class="max-w-[65ch] whitespace-pre-wrap leading-relaxed [overflow-wrap:anywhere]"><template v-for="(part, i) in parts" :key="i"><a
      v-if="i % 2" :href="part" target="_blank" rel="noopener noreferrer" class="text-action underline">{{ part }}</a><template v-else>{{ part }}</template></template></p>
    <p v-if="message.mode === 'basic'" class="mt-2 text-sm text-soft">Basic search: the AI model is still loading or isn't available.</p>

    <template v-if="message.schemes?.length">
      <!-- On wide screens the schemes are in a panel beside the chat. -->
      <button v-if="wide" type="button" :aria-pressed="onBoard" @click="$emit('show')"
        class="press mr-2 mt-3 h-9 rounded-md border px-3 text-sm font-medium"
        :class="onBoard ? 'border-action bg-tint' : 'border-line hover:border-edge'">
        {{ onBoard ? 'Showing' : 'Show' }} {{ message.schemes.length }} {{ message.schemes.length === 1 ? 'scheme' : 'schemes' }}
      </button>
      <SchemeList v-else class="mt-5" :message="message" :busy="busy" @ask="$emit('ask', $event)" />
    </template>
    <button v-if="message.answers" type="button" class="outline-button press mt-4" :disabled="busy" @click="$emit('check', message.answers)">
      Change my answers
    </button>
    <button v-else-if="latest && message.schemes?.length > 1" type="button" class="outline-button press mt-4" :disabled="busy" @click="$emit('check', {})">
      Check my eligibility
    </button>
    <time class="mt-2 block text-xs text-soft">{{ message.time }}</time>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import EligibilityForm from './EligibilityForm.vue'
import SchemeList from './SchemeList.vue'

const props = defineProps({ message: Object, busy: Boolean, wide: Boolean, onBoard: Boolean, latest: Boolean })
defineEmits(['ask', 'retry', 'show', 'check', 'checked', 'changed'])

// Splitting on a captured group puts the links at the odd positions.
const parts = computed(() => (props.message.text || '').split(/(https?:\/\/\S+)/))
</script>
