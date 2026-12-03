<template>
  <figure class="experiment">
    <canvas
      ref="canvas"
      width="480"
      height="212"
      role="img"
      :aria-label="'梯度下降曲面，第 ' + step + ' 步的损失为 ' + lossValue"
    ></canvas>
    <figcaption>
      <div>
        <strong>梯度下降</strong>
        <span aria-live="polite">第 {{ step }} 步 · 损失 {{ lossValue }}</span>
      </div>
      <button type="button" @click="advance">
        {{ step === 9 ? '重新实验' : '迭代一步' }}
        <RotateCcw v-if="step === 9" :size="14" />
        <StepForward v-else :size="14" />
      </button>
    </figcaption>
  </figure>
</template>
<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RotateCcw, StepForward } from 'lucide-vue-next'
const canvas = ref(null)
const step = ref(0)
const surface = (x, y) => 0.23 * (x * x + y * y) + 0.6 * (1 - Math.cos(1.4 * x - 0.6 * y))
const points = [{ x: -1.95, y: 1.95 }]
for (let i = 0; i < 9; i++) {
  const { x, y } = points[i]
  const slope = Math.sin(1.4 * x - 0.6 * y)
  points.push({ x: x - 0.4 * (0.46 * x + 0.84 * slope), y: y - 0.4 * (0.46 * y - 0.36 * slope) })
}
const lossValue = computed(() => surface(points[step.value].x, points[step.value].y).toFixed(3))
function advance() {
  step.value = (step.value + 1) % points.length
}
function draw() {
  const el = canvas.value
  if (!el || !el.clientWidth) return
  const ctx = el.getContext('2d')
  if (!ctx) return
  const w = el.clientWidth,
    h = el.clientHeight,
    ratio = window.devicePixelRatio || 1
  el.width = Math.round(w * ratio)
  el.height = Math.round(h * ratio)
  ctx.scale(ratio, ratio)
  const scale = Math.min(w / 440, h / 210)
  function project(x, y, z = surface(x, y)) {
    return [w / 2 + (x - y) * 44 * scale, h * 0.68 + (x + y) * 13 * scale - z * 28 * scale]
  }
  function line(coords, color, width = 1) {
    ctx.beginPath()
    coords.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)))
    ctx.strokeStyle = color
    ctx.lineWidth = width
    ctx.stroke()
  }
  // Painter's order hides the far side of the surface and keeps its mesh legible.
  const count = 30,
    lo = -2.4,
    pitch = 4.8 / count
  for (let row = 0; row < count; row++) {
    for (let col = 0; col < count; col++) {
      const x = lo + row * pitch,
        y = lo + col * pitch
      const quad = [
        project(x, y),
        project(x + pitch, y),
        project(x + pitch, y + pitch),
        project(x, y + pitch),
      ]
      const shade = Math.min(1, surface(x, y) / 3.4)
      ctx.beginPath()
      quad.forEach(([px, py], i) => (i ? ctx.lineTo(px, py) : ctx.moveTo(px, py)))
      ctx.closePath()
      ctx.fillStyle =
        'rgb(' +
        Math.round(22 + shade * 22) +
        ' ' +
        Math.round(79 + shade * 28) +
        ' ' +
        Math.round(69 + shade * 27) +
        ')'
      ctx.fill()
      ctx.strokeStyle = 'rgba(171,229,192,' + (0.25 + shade * 0.44) + ')'
      ctx.lineWidth = 0.65 * scale
      ctx.stroke()
    }
  }
  const trail = points.slice(0, step.value + 1).map((p) => project(p.x, p.y))
  line(trail, '#ffcf74', 2.5)
  const [x, y] = trail.at(-1)
  ctx.beginPath()
  ctx.arc(x, y, 11 * scale, 0, Math.PI * 2)
  ctx.fillStyle = '#ffc76635'
  ctx.fill()
  ctx.beginPath()
  ctx.arc(x, y, 4.8 * scale, 0, Math.PI * 2)
  ctx.fillStyle = '#ffcd68'
  ctx.fill()
}
let resize
onMounted(() => {
  resize = new ResizeObserver(draw)
  resize.observe(canvas.value)
  draw()
})
onBeforeUnmount(() => resize?.disconnect())
watch(step, draw)
</script>
<style scoped>
.experiment {
  margin: 0;
  display: flex;
  flex-direction: column;
  justify-content: center;
  min-width: 0;
  align-self: stretch;
  position: relative;
}
canvas {
  width: 100%;
  height: clamp(150px, 15vw, 205px);
  display: block;
}
figcaption {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 0 0;
  margin: 0 8% 0;
  border-top: 1px solid #78ad963d;
  font-size: 0.8rem;
}
figcaption div {
  display: flex;
  flex-wrap: wrap;
  gap: 3px 9px;
  align-items: baseline;
}
figcaption strong {
  color: #deebd9;
  font-weight: 600;
}
figcaption span {
  color: #b3ccbd;
  font: 0.73rem var(--font-mono);
}
button {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: #fae4a9;
  background: transparent;
  border: 0;
  font-size: 0.78rem;
  padding: 5px 0 5px 6px;
  white-space: nowrap;
}
button:hover {
  color: #fff;
}
</style>
