<!-- The seed head: one point for each scheme, set out like the seeds of a sunflower.
     It ripples while listening and sends out a ring while searching, or when the big one is clicked. -->
<template>
  <div ref="host" class="seed" :class="{ ready, 'cursor-pointer': !small && !flat }" @click="stir" :role="small ? undefined : 'img'" :aria-hidden="small ? 'true' : undefined"
    :aria-label="small ? undefined : `${count.toLocaleString('en-IN')} points, one for each scheme`">
    <!-- Shown if the browser can't draw in 3D. -->
    <svg v-if="flat" viewBox="-1.08 -0.72 2.16 1.44" aria-hidden="true">
      <circle v-for="(dot, i) in FLAT_DOTS" :key="i" :cx="dot.x" :cy="dot.y" :r="dot.r"
        :fill="dot.warm ? 'var(--seed-accent)' : 'var(--seed-base)'" :opacity="dot.warm ? 1 : 0.7" />
    </svg>
    <canvas v-else ref="canvas"></canvas>
  </div>
</template>

<script setup>
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { theme } from '../theme'

const props = defineProps({
  state: { type: String, default: 'idle' }, // idle, typing, listening or searching
  count: { type: Number, default: 4687 },
  small: Boolean
})

// How much it ripples, and whether the ring is out, in each state.
const STATES = { idle: [0, 0], typing: [0.2, 0], listening: [1, 0], searching: [0.12, 1] }

const GOLDEN_ANGLE = Math.PI * (3 - Math.sqrt(5))
const FLAT_DOTS = Array.from({ length: 700 }, (_, i) => {
  const r = Math.sqrt((i + 0.5) / 700)
  return { x: r * Math.cos(i * GOLDEN_ANGLE), y: r * Math.sin(i * GOLDEN_ANGLE) * 0.64, r: 0.011 + 0.004 * r, warm: r < 0.3 }
})

const host = ref(null)
const canvas = ref(null)
const ready = ref(false)
const flat = ref(false)

const calm = matchMedia('(prefers-reduced-motion: reduce)')
let seed = null
let frameId = 0
let onScreen = true
let gone = false
let sizes = null
let watcher = null

function colour() {
  const style = getComputedStyle(document.documentElement)
  seed.setColors(style.getPropertyValue('--seed-base'), style.getPropertyValue('--seed-accent'))
}

function fit() {
  const { clientWidth: width, clientHeight: height } = host.value
  if (width && height) seed.resize(width, height, Math.min(devicePixelRatio || 1, 2))
}

// Only draw while it can be seen, and only keep moving if the user is happy with motion.
function tick(now) {
  frameId = 0
  seed.frame(now)
  run()
}

function run() {
  if (!seed || frameId) return
  if (calm.matches) return seed.draw()
  if (onScreen && !document.hidden) frameId = requestAnimationFrame(tick)
  else seed.rest()
}

// A click on the big one plays what searching looks like, for a moment.
function stir() {
  if (props.small || !seed || calm.matches) return
  seed.pulse(...STATES.searching)
  run()
}

function follow(event) {
  seed?.setPointer((event.clientX / innerWidth) * 2 - 1, (event.clientY / innerHeight) * 2 - 1)
}

onMounted(async () => {
  try {
    const { createSeed } = await import('../seedScene')
    if (gone) return
    seed = createSeed(canvas.value, { count: props.count, small: props.small, still: calm.matches })
  } catch {
    flat.value = true // no WebGL, or the file didn't arrive
    ready.value = true
    return
  }
  colour()
  fit()
  seed.setState(...STATES[props.state])

  sizes = new ResizeObserver(() => {
    fit()
    seed.draw()
  })
  sizes.observe(host.value)
  watcher = new IntersectionObserver(([entry]) => {
    onScreen = entry.isIntersecting
    run()
  })
  watcher.observe(host.value)
  document.addEventListener('visibilitychange', run)
  calm.addEventListener('change', run)
  if (!props.small && matchMedia('(pointer: fine)').matches) addEventListener('pointermove', follow, { passive: true })

  run()
  ready.value = true
})

watch(() => props.state, (state) => {
  seed?.setState(...STATES[state])
  run()
})

watch(theme, async () => {
  await nextTick()
  if (!seed) return
  colour()
  run()
})

onBeforeUnmount(() => {
  gone = true
  cancelAnimationFrame(frameId)
  sizes?.disconnect()
  watcher?.disconnect()
  document.removeEventListener('visibilitychange', run)
  calm.removeEventListener('change', run)
  removeEventListener('pointermove', follow)
  seed?.dispose()
})
</script>
