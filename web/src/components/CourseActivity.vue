<template>
  <LossLandscape v-if="entry.slug === 'ai-foundations'" />
  <section
    v-else-if="entry.slug === 'statistics-foundations'"
    class="activity"
    aria-labelledby="statistics-activity"
  >
    <h3 id="statistics-activity">一个极端值，会改变什么？</h3>
    <p>前四次测量为 4、5、6、7。拖动最后一个值，比较均值与中位数。</p>
    <div class="bars" aria-hidden="true">
      <i v-for="(value, index) in values" :key="index" :style="{ height: (value / 30) * 100 + '%' }"></i>
    </div>
    <label class="measure">
      第五次测量
      <output>{{ finalValue }}</output>
      <input
        v-model.number="finalValue"
        aria-label="第五次测量"
        type="range"
        min="1"
        max="30"
        step="1"
      />
    </label>
    <div class="numbers" aria-live="polite">
      <span>
        均值
        <strong>{{ mean }}</strong>
      </span>
      <span>
        中位数
        <strong>{{ median }}</strong>
      </span>
    </div>
  </section>
  <section
    v-else-if="entry.slug === 'critical-reading'"
    class="activity"
    aria-labelledby="reading-activity"
  >
    <h3 id="reading-activity">哪条证据更能支持结论？</h3>
    <p>待检验的结论是「延长开放时间后，更多学生使用了图书馆」。</p>
    <div class="choices">
      <button
        v-for="(choice, i) in evidence"
        :key="choice.label"
        type="button"
        :aria-pressed="answer === i"
        @click="answer = i"
      >
        {{ choice.label }}
      </button>
    </div>
    <p v-if="answer !== null" class="response" role="status">{{ evidence[answer].reason }}</p>
  </section>
  <section v-else class="activity">
    <h3>{{ entry.course.learning_outcomes?.length ? '学习目标' : '课程知识点' }}</h3>
    <ul>
      <li v-for="objective in highlights" :key="objective">{{ objective }}</li>
    </ul>
  </section>
</template>
<script setup>
import { computed, ref } from 'vue'
import LossLandscape from './LossLandscape.vue'
const props = defineProps({ entry: { type: Object, required: true } })
const highlights = computed(() => {
  const entry = props.entry
  if (entry.course.learning_outcomes?.length) return entry.course.learning_outcomes
  return [...new Set(entry.chapters.flatMap((ch) => ch.points.map((point) => point.name)))].slice(0, 4)
})
const finalValue = ref(8)
const values = computed(() => [4, 5, 6, 7, finalValue.value])
const mean = computed(() =>
  (values.value.reduce((sum, v) => sum + v, 0) / values.value.length).toFixed(1),
)
const median = computed(() => [...values.value].sort((a, b) => a - b)[2])
const answer = ref(null)
const evidence = [
  {
    label: '馆员说晚间更热闹了',
    reason: '馆员的观察提供线索，但缺少统计口径，也没有给出延时前的对照。',
  },
  {
    label: '对比延时前后同类教学周的去重入馆人数',
    reason: '这组记录直接衡量使用人数，也提供了可比时段。要判断原因，还需要排查考试安排等同期变化。',
  },
]
</script>
<style scoped>
.activity {
  background: rgb(0 0 0 / 12%);
  border: 1px solid rgb(255 255 255 / 24%);
  border-radius: 12px;
  padding: clamp(14px, 2vw, 25px);
  color: white;
}
.activity h3 {
  font-size: 1.14rem;
  margin: 0 0 5px;
}
.activity p {
  font-size: 0.89rem;
  color: #e4eee8;
  margin: 0 0 12px;
}
.bars {
  height: 66px;
  display: flex;
  align-items: end;
  gap: 8px;
  border-bottom: 1px solid rgb(255 255 255 / 42%);
  margin: 10px 0;
}
.bars i {
  flex: 1;
  background: #bbdcd1;
  border-radius: 5px 5px 0 0;
}
.bars i:last-child {
  background: #edc778;
}
.measure {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  font-size: 0.86rem;
}
.measure input {
  flex: 1;
  min-width: 70px;
  accent-color: #edc778;
}
.measure output {
  font: 600 0.9rem var(--font-mono);
}
.numbers {
  display: flex;
  gap: 20px;
  margin-top: 6px;
  font-size: 0.85rem;
}
.numbers strong {
  font: 600 0.95rem var(--font-mono);
}
.choices {
  display: grid;
  gap: 7px;
}
.choices button {
  text-align: start;
  border: 1px solid #a6b9ae;
  color: white;
  border-radius: 6px;
  padding: 6px 10px;
  background: transparent;
  font-size: 0.86rem;
}
.choices button[aria-pressed='true'] {
  background: #f7e4be;
  color: #392c18;
  border-color: #f7e4be;
}
.activity .response {
  margin: 9px 0 0;
}
</style>
