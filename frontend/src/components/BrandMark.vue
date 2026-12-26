<!-- The app's mark: a small seed head, like the large one on the first screen. -->
<template>
  <svg viewBox="0 0 24 24" class="h-6 w-6 flex-none" aria-hidden="true">
    <circle v-for="(dot, i) in DOTS" :key="i" :cx="dot.x" :cy="dot.y" :r="dot.r" :fill="dot.warm ? 'var(--accent)' : 'currentColor'" />
  </svg>
</template>

<script setup>
const COUNT = 34
const GOLDEN_ANGLE = Math.PI * (3 - Math.sqrt(5))
const DOTS = Array.from({ length: COUNT }, (_, i) => {
  const r = Math.sqrt((i + 0.5) / COUNT) * 10.4
  return {
    x: +(12 + r * Math.cos(i * GOLDEN_ANGLE)).toFixed(2),
    y: +(12 + r * Math.sin(i * GOLDEN_ANGLE)).toFixed(2),
    r: +(0.75 + 0.6 * (i / COUNT)).toFixed(2),
    warm: i < 9
  }
})
</script>
