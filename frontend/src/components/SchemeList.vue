<template>
  <div class="schemes">
    <div v-if="filters.length > 2" class="mb-4 flex flex-wrap gap-2" role="group" aria-label="Filter by where the scheme applies">
      <button v-for="filter in filters" :key="filter.key" type="button" :aria-pressed="filter.key === selected"
        class="press h-9 rounded-md border px-3 text-sm font-medium [@media(pointer:coarse)]:h-11"
        :class="filter.key === selected ? 'border-action bg-tint text-ink' : 'border-line bg-page text-soft hover:border-edge hover:text-ink'"
        @click="selected = filter.key">
        {{ filter.label }} <span class="ml-1 tabular-nums text-soft">{{ filter.count }}</span>
      </button>
    </div>

    <div class="scheme-row scheme-head border-b border-line pb-2 text-sm font-medium text-soft" aria-hidden="true">
      <span></span><span>Scheme</span><span>Applies in</span><span>Department</span>
    </div>
    <ol>
      <li v-for="scheme in shown" :key="scheme.position" class="scheme-row border-b border-line py-3.5">
        <span class="text-right tabular-nums leading-snug text-soft">{{ scheme.position }}</span>
        <div class="min-w-0">
          <button type="button" title="Ask about this scheme" :disabled="busy" @click="$emit('ask', `Tell me about ${scheme.name}`)"
            class="max-w-full text-left font-semibold leading-snug text-action [overflow-wrap:anywhere] hover:underline active:underline">
            {{ scheme.name }}
          </button>
          <p v-if="scheme.objective" class="mt-1 text-sm leading-normal text-soft">{{ scheme.objective }}</p>
        </div>
        <p class="detail mt-1.5 text-sm leading-normal [overflow-wrap:anywhere]"><span class="sr-only">Applies in: </span>{{ reachText(scheme.location) }}</p>
        <p class="detail text-sm leading-normal text-soft"><span class="sr-only">Department: </span>{{ scheme.department }}</p>
      </li>
    </ol>

    <button v-if="matching.length > FIRST" type="button" class="outline-button press mt-4" :aria-expanded="!!message.showAll"
      @click="message.showAll = !message.showAll">
      {{ message.showAll ? 'Show fewer' : `Show all ${matching.length}` }}
    </button>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { REACH, reachOf, reachText } from '../reach'

const FIRST = 5
const props = defineProps({ message: Object, busy: Boolean })
defineEmits(['ask'])

const selected = ref('all')
// Positions stay the same when filtered, because "the second one" refers to the full list.
const schemes = computed(() => props.message.schemes.map((s, i) => ({ ...s, position: i + 1 })))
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
