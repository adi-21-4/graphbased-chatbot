<template>
  <div v-if="message.sender === 'user'" class="rise-in flex flex-col items-end">
    <p class="max-w-[88%] whitespace-pre-wrap rounded-2xl rounded-br-md bg-tint px-4 py-2.5 [overflow-wrap:anywhere]">{{ message.text }}</p>
    <time class="mt-1.5 text-xs tabular-nums text-soft">{{ message.time }}</time>
  </div>

  <div v-else-if="message.type === 'error'" role="alert" class="rise-in flex gap-3 rounded-2xl border border-danger bg-danger-soft p-4">
    <Icon name="alert" class="mt-0.5 text-danger" />
    <div class="min-w-0">
      <p class="text-danger">{{ message.text }}</p>
      <button v-if="message.question || message.answers" type="button" class="outline-button press mt-3" :disabled="busy" @click="$emit('retry', message)">
        Try again
      </button>
    </div>
  </div>

  <EligibilityForm v-else-if="message.type === 'form'" class="rise-in" :message="message" :busy="busy"
    @done="$emit('checked', $event)" @changed="$emit('changed')" />

  <div v-else class="rise-in">
    <p class="max-w-[65ch] whitespace-pre-wrap leading-relaxed [overflow-wrap:anywhere]"><template v-for="(part, i) in parts" :key="i"><a
      v-if="i % 2" :href="part" target="_blank" rel="noopener noreferrer" class="font-medium text-action underline hover:text-action-deep">{{ part }}</a><template v-else>{{ part }}</template></template></p>
    <p v-if="message.mode === 'basic'" class="mt-3 inline-flex items-start gap-1.5 rounded-lg bg-warn-soft px-2.5 py-1.5 text-sm text-warn">
      <Icon name="info" class="mt-0.5 !h-4 !w-4" /> Basic search: the AI model is still loading or isn't available.
    </p>

    <template v-if="message.schemes?.length">
      <!-- On wide screens the schemes are in a panel beside the chat. -->
      <button v-if="wide" type="button" :aria-pressed="onBoard" @click="$emit('show')"
        class="press mr-2 mt-4 inline-flex h-9 items-center gap-2 rounded-full border px-3.5 text-sm font-medium"
        :class="onBoard ? 'border-action bg-tint' : 'border-line bg-panel shadow-soft hover:border-edge'">
        <span class="h-1.5 w-1.5 rounded-full" :class="onBoard ? 'bg-accent' : 'bg-edge'" aria-hidden="true"></span>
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
    <time class="mt-2.5 block text-xs tabular-nums text-soft">{{ message.time }}</time>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import EligibilityForm from './EligibilityForm.vue'
import Icon from './Icon.vue'
import SchemeList from './SchemeList.vue'

const props = defineProps({ message: Object, busy: Boolean, wide: Boolean, onBoard: Boolean, latest: Boolean })
defineEmits(['ask', 'retry', 'show', 'check', 'checked', 'changed'])

// Splitting on a captured group puts the links at the odd positions.
const parts = computed(() => (props.message.text || '').split(/(https?:\/\/\S+)/))
</script>
