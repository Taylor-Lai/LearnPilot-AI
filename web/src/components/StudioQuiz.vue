<template>
  <form @submit.prevent="grade">
    <p v-if="!questions.length">本次任务没有返回练习题。</p>
    <template v-else>
      <p class="helper">{{ subset.length ? '错题练习' : '本组练习' }} · {{ shown.length }} 题</p>
      <fieldset v-for="(q, i) in shown" :key="q.id" :disabled="submitted">
        <legend>练习 {{ i + 1 }}</legend>
        <div class="study-prose" v-html="renderMarkdown(q.question)"></div>
        <label v-for="option in q.options" :key="option.value"
          ><input
            v-model="answers[q.id]"
            type="radio"
            :name="'q' + q.id"
            :value="option.value"
            required
          />
          {{ option.value }}. {{ option.text }}</label
        >
        <textarea
          v-if="!q.options.length"
          v-model.trim="answers[q.id]"
          aria-label="写下解题思路"
          rows="3"
          required
        ></textarea>
        <div v-if="submitted" class="review">
          <strong>{{ q.gradable ? (correct(q) ? '回答正确' : '需要订正') : '对照解析自评' }}</strong>
          <p>参考答案 · {{ q.answer || '未提供' }}</p>
          <p>{{ q.analysis }}</p>
        </div>
      </fieldset>
      <button v-if="!submitted" class="primary-action">提交练习</button>
      <div v-else class="quiz-actions">
        <strong>{{
          scored.length
            ? '客观题答对 ' + scored.filter(correct).length + ' / ' + scored.length
            : '请对照解析复盘简答题。'
        }}</strong>
        <button v-if="wrong.length" type="button" @click="restart(wrong.map((q) => q.id))">
          重练错题（{{ wrong.length }}）</button
        ><button type="button" @click="restart([])">重练全部</button>
      </div>
    </template>
  </form>
</template>
<script setup>
import { computed, ref, watch } from 'vue'
import { renderMarkdown } from '../utils/contentPresentation'
import { getStoredUserId } from '../utils/user'

const props = defineProps({
  taskId: { type: String, required: true },
  questions: { type: Array, required: true },
})
const key = 'learnpilot.studio.quiz.' + getStoredUserId() + '.' + props.taskId
const signature = JSON.stringify(props.questions.map((q) => [q.id, q.question, q.answer]))
let saved = {}
try {
  const value = JSON.parse(localStorage.getItem(key))
  if (value?.signature === signature) saved = value
} catch {
  /* Fresh attempt. */
}
const answers = ref(saved.answers || {})
const submitted = ref(Boolean(saved.submitted))
const subset = ref(Array.isArray(saved.subset) ? saved.subset : [])
const shown = computed(() =>
  props.questions.filter((q) => !subset.value.length || subset.value.includes(q.id)),
)
const scored = computed(() => shown.value.filter((q) => q.gradable))
const wrong = computed(() => scored.value.filter((q) => !correct(q)))
function correct(q) {
  return (
    String(answers.value[q.id] || '')
      .trim()
      .toUpperCase() === String(q.answer).trim().toUpperCase()
  )
}
function grade() {
  submitted.value = true
}
function restart(ids) {
  answers.value = {}
  submitted.value = false
  subset.value = ids
}
watch(
  [answers, submitted, subset],
  () => {
    try {
      localStorage.setItem(
        key,
        JSON.stringify({
          signature,
          answers: answers.value,
          submitted: submitted.value,
          subset: subset.value,
        }),
      )
    } catch {
      /* Private browsing. */
    }
  },
  { deep: true, flush: 'sync' },
)
</script>
<style scoped src="../styles/study-workspace.css"></style>
<style scoped>
fieldset {
  min-width: 0;
  border: 1px solid #dbe1d6;
  border-radius: 9px;
  padding: 12px 16px;
  margin: 8px 0 14px;
}
legend {
  color: #165744;
  font-weight: 650;
}
label {
  display: block;
  margin: 8px 0;
}
textarea {
  width: 100%;
  padding: 10px;
  border: 1px solid #c6d1c4;
  border-radius: 6px;
}
.review {
  margin-top: 12px;
  padding: 12px;
  border-left: 3px solid #a9b584;
  background: #f2f5eb;
}
.quiz-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}
.quiz-actions button {
  border: 1px solid #c6d1c4;
  border-radius: 7px;
  background: white;
  color: #165744;
  padding: 7px 10px;
}
</style>
