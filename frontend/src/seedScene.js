// The seed head: points set out like the seeds of a sunflower, one for each scheme.
// Loaded only when it is shown (see components/SeedHead.vue), so three.js stays out of the first download.
import { BufferAttribute, BufferGeometry, Group, PerspectiveCamera, Points, Scene, ShaderMaterial, WebGLRenderer } from 'three'

const GOLDEN_ANGLE = Math.PI * (3 - Math.sqrt(5))
const FOV = 28
const HALF_FOV_TAN = Math.tan((FOV * Math.PI) / 360)

const VERTEX = /* glsl */ `
  uniform float uTime;
  uniform float uListen;   // 0 to 1: how strongly it ripples
  uniform float uSearch;   // 0 to 1: a ring travels outwards
  uniform float uRingFrom; // when the rings started, so a click's first ring leaves from the centre
  uniform float uReveal;   // 0 to 1.15: grows from the centre when it first appears
  uniform float uScale;    // pixels per unit at a distance of 1
  uniform float uDot;      // width of a point
  uniform float uDistance; // how far away the camera is
  attribute vec2 aPolar;   // distance from the centre (0 to 1) and angle
  attribute vec2 aSeed;    // place in the spiral (0 to 1) and a random number
  varying float vWarm;
  varying float vAlpha;

  void main() {
    float r = aPolar.x;
    float angle = aPolar.y;

    // A shallow dome with eight soft petals.
    float y = 0.2 * (1.0 - r * r);
    y += 0.03 * r * cos(angle * 8.0 + r * 5.0 - uTime * 0.25);

    // Ripples from the centre. They grow while it listens.
    float ripple = sin(r * 9.0 - uTime * (1.1 + 2.6 * uListen));
    y += (0.012 + 0.055 * uListen) * ripple * (0.45 + 0.55 * r) * (1.0 - 0.45 * r * r);

    // While it searches, a ring moves out through the points.
    float ring = fract((uTime - uRingFrom) * 0.5) * 1.3 - 0.15;
    float band = smoothstep(0.17, 0.0, abs(r - ring)) * uSearch;
    y += 0.05 * band;

    vec4 seen = modelViewMatrix * vec4(r * cos(angle), y, r * sin(angle), 1.0);
    gl_Position = projectionMatrix * seen;

    float shown = smoothstep(0.0, 0.15, uReveal - aSeed.x);
    float lift = 1.0 + 0.9 * band + 0.3 * uListen * (0.5 + 0.5 * ripple);
    gl_PointSize = max(uDot * (0.8 + 0.4 * aSeed.y) * lift * shown * uScale / -seen.z, 1.0);

    // Marigold at the heart, on the ring and in the ripples. Indigo everywhere else.
    float heart = smoothstep(0.5, 0.05, r);
    vWarm = clamp(heart + band + uListen * (0.25 + 0.35 * ripple), 0.0, 1.0);
    vAlpha = shown * mix(0.5, 1.0, smoothstep(-0.9, 0.9, seen.z + uDistance));
  }
`

const FRAGMENT = /* glsl */ `
  uniform vec3 uBase;
  uniform vec3 uAccent;
  varying float vWarm;
  varying float vAlpha;

  void main() {
    float d = length(gl_PointCoord - 0.5);
    float inside = smoothstep(0.5, 0.36, d);
    if (inside < 0.01) discard;
    gl_FragColor = vec4(mix(uBase, uAccent, vWarm), inside * vAlpha * mix(0.72, 1.0, vWarm));
  }
`

function rgb(hex) {
  const n = parseInt(hex.trim().replace('#', ''), 16)
  return [(n >> 16) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255]
}

// A number from 0 to 1 that is always the same for the same point, so the picture doesn't change between visits.
const scatter = (i) => {
  const x = Math.sin(i * 12.9898) * 43758.5453
  return x - Math.floor(x)
}

/**
 * Draws the seed head on a canvas.
 * count: how many points. small: the little one shown while searching. still: draw single frames, never move.
 */
export function createSeed(canvas, { count, small = false, still = false }) {
  const renderer = new WebGLRenderer({ canvas, alpha: true, antialias: true, powerPreference: 'low-power' })
  renderer.setClearColor(0x000000, 0)

  const polar = new Float32Array(count * 2)
  const seed = new Float32Array(count * 2)
  for (let i = 0; i < count; i++) {
    polar[i * 2] = Math.sqrt((i + 0.5) / count)
    polar[i * 2 + 1] = (i * GOLDEN_ANGLE) % (Math.PI * 2)
    seed[i * 2] = i / count
    seed[i * 2 + 1] = scatter(i + 1)
  }
  const geometry = new BufferGeometry()
  geometry.setAttribute('position', new BufferAttribute(new Float32Array(count * 3), 3)) // the shader places the points
  geometry.setAttribute('aPolar', new BufferAttribute(polar, 2))
  geometry.setAttribute('aSeed', new BufferAttribute(seed, 2))

  const uniforms = {
    uTime: { value: 0 },
    uListen: { value: 0 },
    uSearch: { value: 0 },
    uRingFrom: { value: 0 },
    uReveal: { value: still ? 1.15 : 0 },
    uScale: { value: 1 },
    uDot: { value: Math.sqrt(Math.PI / count) * (small ? 0.74 : 0.6) },
    uDistance: { value: 3 },
    uBase: { value: [0, 0, 0] },
    uAccent: { value: [1, 1, 1] }
  }
  const material = new ShaderMaterial({
    uniforms,
    vertexShader: VERTEX,
    fragmentShader: FRAGMENT,
    transparent: true,
    depthTest: false,
    depthWrite: false
  })

  const points = new Points(geometry, material)
  points.frustumCulled = false
  const spin = new Group()
  const lean = new Group()
  spin.add(points)
  lean.add(spin)
  const scene = new Scene()
  scene.add(lean)

  // Looking down on it from a little way up, so the dome and the ripples show.
  const camera = new PerspectiveCamera(FOV, 1, 0.1, 30)
  const rise = ((small ? 58 : 36) * Math.PI) / 180

  const target = { listen: 0, search: 0 }
  const burst = { listen: 0, search: 0, until: 0 } // a short burst of another state, see pulse()
  const pointer = { x: 0, y: 0 }
  let time = 0
  let grown = still ? 1 : 0
  let last = 0

  function resize(width, height, pixelRatio) {
    renderer.setPixelRatio(pixelRatio)
    renderer.setSize(width, height, false)
    camera.aspect = width / height
    // Far enough back to fit the whole head, whichever side is tighter.
    const distance = Math.max(1.05 / (HALF_FOV_TAN * camera.aspect), (Math.sin(rise) + 0.26) / HALF_FOV_TAN)
    camera.position.set(0, distance * Math.sin(rise), distance * Math.cos(rise))
    camera.lookAt(0, -0.02, 0)
    camera.updateProjectionMatrix()
    uniforms.uDistance.value = distance
    uniforms.uScale.value = (height * pixelRatio) / (2 * HALF_FOV_TAN)
  }

  function draw() {
    spin.rotation.y = time * (small ? 0.5 : 0.06)
    renderer.render(scene, camera)
  }

  return {
    resize,
    setColors(base, accent) {
      uniforms.uBase.value = rgb(base)
      uniforms.uAccent.value = rgb(accent)
    },
    setState(listen, search) {
      target.listen = listen
      target.search = search
      if (still) {
        uniforms.uListen.value = listen
        uniforms.uSearch.value = search
      }
    },
    // Shows a state for one ring (or more), then goes back to the one it was in. The ring leaves from the centre.
    pulse(listen, search, rings = 1) {
      if (still) return
      burst.listen = listen
      burst.search = search
      // A ring takes two seconds. Stop just before the next one would set off.
      burst.until = time + rings * 2 - 0.35
      uniforms.uRingFrom.value = time
      uniforms.uSearch.value = Math.max(uniforms.uSearch.value, search)
    },
    setPointer(x, y) {
      pointer.x = x
      pointer.y = y
    },
    // One step of the animation. now is in milliseconds.
    frame(now) {
      const dt = Math.min((now - (last || now)) / 1000, 0.05)
      last = now
      time += dt
      uniforms.uTime.value = time
      const ease = 1 - Math.exp(-dt * 4.5)
      const state = time < burst.until ? burst : target
      uniforms.uListen.value += (Math.max(state.listen, target.listen) - uniforms.uListen.value) * ease
      uniforms.uSearch.value += (Math.max(state.search, target.search) - uniforms.uSearch.value) * ease
      grown = Math.min(1, grown + dt / 1.3)
      uniforms.uReveal.value = 1.15 * (1 - Math.pow(1 - grown, 3))
      // It leans a little towards the pointer, and takes its time getting there.
      const follow = 1 - Math.exp(-dt * 2.5)
      lean.rotation.x += (pointer.y * 0.1 - lean.rotation.x) * follow
      lean.rotation.z += (-pointer.x * 0.08 - lean.rotation.z) * follow
      draw()
    },
    // Forget how long it has been, so it doesn't jump after a pause.
    rest() {
      last = 0
    },
    draw,
    dispose() {
      geometry.dispose()
      material.dispose()
      renderer.dispose()
    }
  }
}
