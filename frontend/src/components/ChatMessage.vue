<template>
  <div v-if="message.sender === 'user'" class="flex flex-col items-end">
    <p class="max-w-[85%] whitespace-pre-wrap break-words rounded-xl bg-tint px-4 py-2.5">{{ message.text }}</p>
    <time class="mt-1 text-sm text-soft">{{ message.time }}</time>
  </div>

  <div v-else-if="message.type === 'error'" role="alert" class="rounded-xl border border-danger p-4">
    <p class="text-danger">{{ message.text }}</p>
    <button v-if="message.question" type="button" class="outline-button press mt-3" :disabled="busy" @click="$emit('retry', message)">
      Try again
    </button>
  </div>

  <div v-else>
    <p class="max-w-[68ch] whitespace-pre-wrap break-words">{{ message.text }}</p>

    <template v-if="message.schemes?.length">
      <div v-if="filters.length > 2" class="mt-5 flex flex-wrap gap-2" role="group" aria-label="Filter by where the scheme applies">
        <button v-for="filter in filters" :key="filter.key" type="button" :aria-pressed="filter.key === selected"
          class="press flex h-11 items-center gap-2 rounded-lg border px-3"
          :class="filter.key === selected ? 'border-action bg-tint font-bold' : 'border-line hover:bg-panel'"
          @click="selected = filter.key">
          <span v-if="filter.cap" class="h-3 w-4 rounded-t-full" :style="{ background: filter.cap }"></span>
          {{ filter.label }} <span class="tabular-nums text-soft">{{ filter.count }}</span>
        </button>
      </div>

      <ol class="mt-3">
        <li v-for="(scheme, i) in shown" :key="scheme.name" class="flex gap-4 border-b border-line py-4 first:border-t">
          <div class="h-[58px] w-12 flex-none" :class="{ rise: rising }" :style="{ '--i': i }">
            <Milestone class="h-full w-full" :reach="reachOf(scheme.location)" :text="String(scheme.position)" />
          </div>
          <div class="min-w-0">
            <button type="button" class="max-w-full text-left text-[17px] font-bold leading-snug text-action [overflow-wrap:anywhere] hover:underline active:underline disabled:no-underline"
              title="Ask about this scheme" :disabled="busy" @click="$emit('ask', `Tell me about ${scheme.name}`)">
              {{ scheme.name }}
            </button>
            <p v-if="scheme.objective" class="mt-1 leading-snug">{{ scheme.objective }}</p>
            <p class="mt-1 text-[15px] leading-snug text-soft">{{ reachText(scheme.location) }}. {{ scheme.department }}</p>
          </div>
        </li>
      </ol>
      <button v-if="matching.length > FIRST" type="button" class="outline-button press mt-4" :aria-expanded="message.showAll"
        @click="message.showAll = !message.showAll">
        {{ message.showAll ? 'Show fewer' : `Show all ${matching.length}` }}
      </button>
    </template>

    <p v-if="message.mode === 'basic'" class="mt-3 text-[15px] text-soft">
      Basic search: the AI model is still loading or isn't available.
    </p>
    <time class="mt-2 block text-sm text-soft">{{ message.time }}</time>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import Milestone from './Milestone.vue'
import { REACH, reachOf, reachText } from '../reach'

const FIRST = 5
const props = defineProps({ message: Object, busy: Boolean, fresh: Boolean })
defineEmits(['ask', 'retry'])

// Only a new answer animates, not old chats or a change of filter.
const rising = ref(props.fresh)
onMounted(() => setTimeout(() => (rising.value = false), 800))

const selected = ref('all')
// Positions stay the same when filtered, because "the second one" refers to the full list.
const schemes = computed(() => (props.message.schemes || []).map((s, i) => ({ ...s, position: i + 1 })))
const filters = computed(() => [
  { key: 'all', label: 'All', count: schemes.value.length },
  ...Object.entries(REACH)
    .map(([key, reach]) => ({ key, ...reach, count: schemes.value.filter((s) => reachOf(s.location) === key).length }))
    .filter((f) => f.count)
])
const matching = computed(() =>
  selected.value === 'all' ? schemes.value : schemes.value.filter((s) => reachOf(s.location) === selected.value))
const shown = computed(() => (props.message.showAll ? matching.value : matching.value.slice(0, FIRST)))
</script>
