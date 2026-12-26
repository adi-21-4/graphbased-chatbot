<template>
  <div class="schemes">
    <div v-if="filters.length > 2" class="mb-4 flex flex-wrap gap-2" role="group" :aria-label="isMatch ? 'Filter by how well the scheme fits' : 'Filter by where the scheme applies'">
      <button v-for="filter in filters" :key="filter.key" type="button" :aria-pressed="filter.key === selected"
        class="press inline-flex h-9 items-center gap-2 rounded-full border pl-3.5 pr-2 text-sm font-medium [@media(pointer:coarse)]:h-11"
        :class="filter.key === selected ? 'border-action bg-tint text-ink' : 'border-line bg-panel text-soft hover:border-edge hover:text-ink'"
        @click="selected = filter.key">
        {{ filter.label }}
        <span class="min-w-6 rounded-full px-1.5 py-0.5 text-center text-xs tabular-nums"
          :class="filter.key === selected ? 'bg-action text-on-action' : 'bg-sunken text-soft'">{{ filter.count }}</span>
      </button>
    </div>

    <div class="scheme-row scheme-head border-b border-line px-2 pb-2 text-[0.8125rem] font-medium text-soft" aria-hidden="true">
      <span></span><span>Scheme</span><span>Applies in</span><span>Department</span>
    </div>
    <ol :class="{ fresh }">
      <li v-for="(scheme, i) in shown" :key="scheme.position" :style="{ '--i': Math.min(i, 7) }"
        class="scheme-row border-b border-line px-2 py-4 transition-colors duration-150 hover:bg-sunken">
        <span class="pt-0.5 text-right text-sm tabular-nums leading-snug text-soft">{{ scheme.position }}</span>
        <div class="min-w-0">
          <button type="button" title="Ask about this scheme" :disabled="busy" @click="$emit('ask', `Tell me about ${scheme.name}`)"
            class="scheme-name max-w-full text-left font-semibold leading-snug text-action [overflow-wrap:anywhere] hover:text-action-deep hover:underline active:underline">
            {{ scheme.name }}<Icon name="arrow" class="arrow ml-1 inline !h-4 !w-4 align-[-0.15em]" />
          </button>
          <p v-if="scheme.objective" class="mt-1 text-sm leading-normal text-soft">{{ scheme.objective }}</p>
          <div v-if="scheme.fit" class="mt-2.5 space-y-1.5 text-sm leading-normal">
            <p class="pill" :class="scheme.fit === 'likely' ? 'bg-ok-soft text-ok' : 'bg-warn-soft text-warn'">
              <Icon :name="scheme.fit === 'likely' ? 'check' : 'info'" class="!h-3.5 !w-3.5" />{{ scheme.fit === 'likely' ? 'Best match' : 'Needs checking' }}
            </p>
            <p v-if="scheme.matches.length"><span class="font-medium">Fits you:</span> {{ scheme.matches.join(', ') }}</p>
            <p v-if="scheme.to_check.length"><span class="font-medium">To check:</span> {{ scheme.to_check.join(', ') }}</p>
            <template v-if="scheme.conditions.length">
              <p class="font-medium">Also in the rules:</p>
              <ul class="list-disc space-y-0.5 pl-5 text-soft marker:text-edge">
                <li v-for="condition in scheme.conditions" :key="condition" class="[overflow-wrap:anywhere]">{{ condition }}</li>
                <li v-if="scheme.more_conditions">{{ scheme.more_conditions }} more on the official page</li>
              </ul>
            </template>
          </div>
        </div>
        <!-- One line under the scheme where the list is narrow, two columns of the table where it is wide. -->
        <div class="scheme-meta text-sm leading-normal">
          <p class="flex items-start gap-1.5 [overflow-wrap:anywhere]">
            <span class="sr-only">Applies in: </span><Icon :name="reachOf(scheme.location)" class="mt-0.5 !h-4 !w-4 text-soft" />{{ reachText(scheme.location) }}
          </p>
          <p class="flex items-start gap-1.5 text-soft [overflow-wrap:anywhere]">
            <span class="sr-only">Department: </span><Icon name="office" class="narrow-only mt-0.5 !h-4 !w-4" />{{ scheme.department }}
          </p>
        </div>
      </li>
    </ol>

    <button v-if="matching.length > FIRST" type="button" class="outline-button press mt-5" :aria-expanded="!!message.showAll"
      @click="message.showAll = !message.showAll">
      {{ message.showAll ? 'Show fewer' : `Show all ${matching.length}` }}
    </button>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import Icon from './Icon.vue'
import { REACH, reachOf, reachText } from '../reach'

const FIRST = 5
// Rows arrive one after another when the list first appears, not when it is filtered or opened up.
const fresh = ref(true)
onMounted(() => setTimeout(() => (fresh.value = false), 900))
const props = defineProps({ message: Object, busy: Boolean })
defineEmits(['ask'])

const FITS = { likely: 'Best matches', check: 'Need checking' }
const isMatch = computed(() => !!props.message.schemes[0]?.fit)
const selected = ref(props.message.schemes[0]?.fit === 'likely' ? 'likely' : 'all')
// Positions stay the same when filtered, because "the second one" refers to the full list.
const schemes = computed(() => props.message.schemes.map((s, i) => ({ ...s, position: i + 1 })))
const kindOf = (scheme) => scheme.fit || reachOf(scheme.location)
const filters = computed(() => [
  { key: 'all', label: 'All', count: schemes.value.length },
  ...Object.entries(isMatch.value ? FITS : REACH)
    .map(([key, kind]) => ({ key, label: kind.label || kind, count: schemes.value.filter((s) => kindOf(s) === key).length }))
    .filter((f) => f.count)
])
const matching = computed(() =>
  selected.value === 'all' ? schemes.value : schemes.value.filter((s) => kindOf(s) === selected.value))
const shown = computed(() => (props.message.showAll ? matching.value : matching.value.slice(0, FIRST)))
</script>
