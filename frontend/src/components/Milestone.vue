<!-- A painted roadside milestone. The cap colour shows how far a scheme reaches. -->
<template>
  <svg viewBox="0 0 48 58" aria-hidden="true">
    <path d="M4 56V24a20 20 0 0 1 40 0v32z" fill="#fdfdfa" />
    <path d="M4 26v-2a20 20 0 0 1 40 0v2z" :fill="REACH[reach].cap" />
    <path d="M4 56V24a20 20 0 0 1 40 0v32z" fill="none" stroke="#7f8f86" stroke-width="1.5" />
    <path d="M1 56.5h46" stroke="#7f8f86" stroke-width="2.5" stroke-linecap="round" />
    <text x="24" :y="text.length > 3 ? 45 : 48.5" text-anchor="middle" fill="#14211b" font-weight="750"
      :font-size="text.length > 3 ? 11.5 : 19">{{ text }}</text>
  </svg>
</template>

<script setup>
import { REACH } from '../reach'

defineProps({ reach: { type: String, required: true }, text: { type: String, required: true } })
</script>
