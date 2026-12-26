<template>
  <section class="max-w-xl rounded-lg border border-line p-4 sm:p-5" aria-label="Eligibility questions">
    <div v-if="!options" class="min-h-32">
      <p v-if="!failed" role="status" class="text-soft">Loading the questions…</p>
      <div v-else role="alert">
        <p class="text-danger">Couldn't load the questions. Check that the backend and Neo4j are running.</p>
        <button type="button" class="outline-button press mt-3" @click="load">Try again</button>
      </div>
    </div>

    <form v-else @submit.prevent="next">
      <p class="text-sm text-soft">Question {{ message.step + 1 }} of {{ STEPS.length }}</p>
      <h2 :id="headingId" ref="heading" tabindex="-1" class="mt-1 text-lg font-semibold outline-none">{{ step.question }}</h2>
      <p v-if="step.hint" :id="`${headingId}-hint`" class="mt-1 text-sm text-soft">{{ step.hint }}</p>

      <div class="mt-4">
        <select v-if="step.field === 'state'" ref="field" v-model="answers.state" :aria-labelledby="headingId" class="field">
          <option :value="undefined" disabled>Choose a state or territory</option>
          <option v-for="state in options.states" :key="state">{{ state }}</option>
        </select>

        <div v-else-if="step.number">
          <div class="flex items-center gap-2">
            <span v-if="step.field === 'income'" class="text-lg text-soft" aria-hidden="true">₹</span>
            <input ref="field" v-model="answers[step.field]" type="text" inputmode="numeric" autocomplete="off" maxlength="14"
              :aria-labelledby="headingId" :aria-describedby="`${headingId}-hint ${headingId}-error`" :aria-invalid="!!error" class="field" />
          </div>
          <p v-if="step.field === 'income' && number('income') >= 1000" class="mt-2 text-sm text-soft">₹{{ number('income').toLocaleString('en-IN') }} a year</p>
          <p :id="`${headingId}-error`" role="alert" class="text-sm text-danger" :class="{ 'mt-2': error }">{{ error }}</p>
        </div>

        <div v-else class="flex flex-wrap gap-2" role="group" :aria-labelledby="headingId">
          <button v-for="choice in choices" :key="choice" type="button" :aria-pressed="isPicked(choice)" @click="pick(choice)"
            class="press min-h-11 rounded-md border px-4 py-2 text-left font-medium"
            :class="isPicked(choice) ? 'border-action bg-tint' : 'border-edge hover:bg-panel'">
            <span v-if="isPicked(choice)" aria-hidden="true">✓ </span>{{ LABELS[choice] || choice }}
          </button>
        </div>
      </div>

      <div class="mt-6 flex flex-wrap items-center gap-2">
        <button v-if="message.step" type="button" class="outline-button press" @click="go(-1)">Back</button>
        <button type="submit" :disabled="busy || !canGoOn"
          class="press h-11 rounded-md bg-action px-5 font-medium text-on-action hover:bg-action-deep disabled:opacity-50">
          {{ isLast ? (picked.length ? 'See schemes' : 'None of these') : 'Next' }}
        </button>
        <button v-if="step.field !== 'state'" type="button" class="press h-11 px-3 text-soft underline hover:text-ink" :disabled="busy" @click="skip">Skip</button>
      </div>
    </form>
  </section>
</template>

<script setup>
import { computed, nextTick, onMounted, ref } from 'vue'
import axios from 'axios'
import { API_URL } from '../api'

const STEPS = [
  { field: 'state', question: 'Which state do you live in?', hint: 'If you are asking for someone else, answer for them.' },
  { field: 'age', question: 'How old are you?', number: true, highest: 120, problem: 'Enter an age from 0 to 120, in numbers.' },
  { field: 'gender', question: 'What is your gender?' },
  { field: 'category', question: 'Which social category do you belong to?', hint: 'If you have an EWS certificate, choose General.' },
  { field: 'income', question: 'What is your yearly family income?', hint: 'Add up what everyone in the household earns in a year, in rupees.',
    number: true, highest: 1e10, problem: 'Enter the amount in numbers, such as 150000.' },
  { field: 'groups', question: 'Which of these describe you?', hint: 'Choose all that apply.' }
]
const LABELS = {
  OBC: 'OBC (Other Backward Class)', SC: 'SC (Scheduled Caste)', ST: 'ST (Scheduled Tribe)', DNT: 'DNT (nomadic or denotified tribe)',
  Minority: 'Religious minority', Disabled: 'Person with a disability', 'Below poverty line': 'Below poverty line (BPL card)'
}
const ONLY_WOMEN = ['Widow', 'Pregnant or new mother']

// The answers and the step live in the message, so a half-finished form survives a reload.
const props = defineProps({ message: Object, busy: Boolean })
const emit = defineEmits(['done', 'changed'])
const answers = computed(() => props.message.answers)

const options = ref(null)
const failed = ref(false)
const error = ref('')
const heading = ref(null)
const field = ref(null)
const headingId = `question-${Math.random().toString(36).slice(2)}`

const step = computed(() => STEPS[props.message.step])
const isLast = computed(() => props.message.step === STEPS.length - 1)
const choices = computed(() => {
  if (step.value.field === 'gender') return options.value.genders
  if (step.value.field === 'category') return options.value.categories
  return options.value.groups.filter((g) => answers.value.gender !== 'Male' || !ONLY_WOMEN.includes(g))
})
const picked = computed(() => (answers.value.groups || []).filter((g) => choices.value.includes(g)))
const canGoOn = computed(() => isLast.value || !isBlank(answers.value[step.value.field]))

const isBlank = (value) => value == null || String(value).trim() === ''
const number = (name) => Number(String(answers.value[name] ?? '').replace(/[,\s₹]/g, ''))

async function load() {
  failed.value = false
  try {
    options.value = (await axios.get(`${API_URL}/eligibility`)).data
    if (matchMedia('(pointer: fine)').matches) focusStep()
  } catch {
    failed.value = true
  }
}
onMounted(load)

async function focusStep() {
  await nextTick()
  ;(field.value || heading.value)?.focus({ preventScroll: true })
}

function isPicked(choice) {
  return isLast.value ? picked.value.includes(choice) : answers.value[step.value.field] === choice
}

function pick(choice) {
  if (!isLast.value) {
    answers.value[step.value.field] = choice
    return go(1)
  }
  answers.value.groups = isPicked(choice) ? picked.value.filter((g) => g !== choice) : [...picked.value, choice]
  emit('changed')
}

function go(by) {
  error.value = ''
  props.message.step += by
  emit('changed')
  focusStep()
}

function next() {
  const { field: name, number: isNumber, highest, problem } = step.value
  if (!canGoOn.value) return
  if (isNumber) {
    const value = number(name)
    if (!Number.isInteger(value) || value < 0 || value > highest) {
      error.value = problem
      return
    }
  }
  if (!isLast.value) return go(1)
  answers.value.groups = picked.value
  finish()
}

function skip() {
  delete answers.value[step.value.field]
  isLast.value ? finish() : go(1)
}

function finish() {
  const given = { ...answers.value }
  for (const name of ['age', 'income']) {
    if (isBlank(given[name])) delete given[name]
    else given[name] = number(name)
  }
  emit('done', given)
}
</script>
