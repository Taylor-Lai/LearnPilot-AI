<template>
  <main class="practice">
    <header class="page-intro">
      <div>
        <p class="section-label">学习工作台 / 测评</p>
        <h1>阶段测评</h1>
        <p>用几道题检查掌握程度，再决定下一步学什么。</p>
      </div>
      <a href="#practice-history">
        测评记录
        <span aria-hidden="true">↓</span>
      </a>
    </header>

    <p v-if="error" class="notice error" role="alert">{{ error }}</p>
    <section v-if="!quiz && !result" class="launch">
      <div class="launch-body">
        <h2>开始一组练习</h2>
        <p>优先练习近期错题、薄弱知识点和路径中待学的内容。</p>
        <p v-if="loading" role="status">正在读取课程与路径…</p>
        <form v-else @submit.prevent="start()">
          <label>
            学习路径
            <select v-model="pathId">
              <option :value="null">按课程练习</option>
              <option v-for="path in paths" :key="path.id" :value="path.id">{{ path.title }}</option>
            </select>
          </label>
          <label>
            测评课程
            <select v-model="courseId" :disabled="Boolean(selectedPath?.course_id)">
              <option v-for="course in courses" :key="course.id" :value="course.id">
                {{ course.name }}
              </option>
            </select>
          </label>
          <label v-if="route.query.chapter && Number(route.query.course) === courseId">
            练习范围
            <select v-model="chapterScope">
              <option :value="String(route.query.chapter)">
                {{ route.query.chapterTitle || '本章练习' }}
              </option>
              <option value="">整门课程</option>
            </select>
          </label>
          <label>
            练习方式
            <select v-model="mode">
              <option value="graded">客观题测评</option>
              <option value="reference">简答自评</option>
            </select>
          </label>
          <p v-if="mode === 'reference'" class="muted">
            用自己的话作答，提交后对照参考要点。掌握度只依据客观题更新。
          </p>
          <fieldset>
            <legend>题量</legend>
            <label v-for="count in [3, 5, 10]" :key="count" class="choice-chip">
              <input v-model="limit" type="radio" :value="count" name="limit" />
              <span>{{ count }} 题</span>
            </label>
          </fieldset>
          <button class="primary" :disabled="busy || !courseId">
            {{ busy ? '正在选题…' : mode === 'reference' ? '开始简答自评 →' : '开始测评 →' }}
          </button>
          <p v-if="!courses.length" class="muted">暂无可用课程，请先导入课程题库。</p>
        </form>
      </div>
      <aside class="focus-panel">
        <p class="section-label">本轮重点</p>
        <h3>
          {{ selectedPath?.title || courses.find((item) => item.id === courseId)?.name || '课程练习' }}
        </h3>
        <template v-if="selectedPath">
          <div class="progress-label">
            <span>路径进度</span>
            <strong>{{ Math.round(selectedPath.progress || 0) }}%</strong>
          </div>
          <progress :value="selectedPath.progress || 0" max="100" aria-label="路径进度"></progress>
        </template>
        <div v-if="weakPoints.length" class="tags">
          <span v-for="point in weakPoints" :key="point">{{ point }}</span>
        </div>
        <p v-else>完成练习后，这里会显示需要巩固的知识点。</p>
      </aside>
    </section>

    <section
      v-if="quiz && question"
      class="card question"
      tabindex="-1"
      aria-labelledby="question-title"
    >
      <div class="section-top">
        <p class="section-label">{{ quiz.title }}</p>
        <strong aria-live="polite">{{ index + 1 }} / {{ quiz.questions.length }}</strong>
      </div>
      <progress :value="answeredCount" :max="quiz.questions.length" aria-label="已答题数"></progress>
      <div class="tags">
        <span>{{ typeName(question.type) }}</span>
        <span v-if="question.knowledge_point">{{ question.knowledge_point }}</span>
      </div>
      <h2 id="question-title">{{ question.stem }}</h2>
      <fieldset v-if="question.options.length" class="options">
        <legend class="sr-only">请选择答案</legend>
        <label
          v-for="option in question.options"
          :key="option.value"
          :class="{
            checked:
              question.type === 'multiple_choice'
                ? answers[question.id]?.includes(option.value)
                : answers[question.id] === option.value,
          }"
        >
          <input
            v-if="question.type === 'multiple_choice'"
            v-model="answers[question.id]"
            type="checkbox"
            :value="option.value"
            :disabled="busy"
          />
          <input
            v-else
            v-model="answers[question.id]"
            type="radio"
            :name="'question-' + question.id"
            :value="option.value"
            :disabled="busy"
          />
          <span>{{ option.text }}</span>
        </label>
      </fieldset>
      <label v-else class="answer-field">
        你的回答
        <textarea
          v-model="answers[question.id]"
          rows="4"
          placeholder="写下你的思路或答案"
          :disabled="busy"
        ></textarea>
      </label>
      <div class="actions">
        <button class="secondary" :disabled="busy || index === 0" @click="go(index - 1)">上一题</button>
        <button
          v-if="index + 1 < quiz.questions.length"
          class="primary"
          :disabled="busy"
          @click="go(index + 1)"
        >
          下一题 →
        </button>
        <button v-else class="primary" :disabled="busy" @click="submit">
          {{ busy ? '正在提交…' : quiz.mode === 'reference' ? '保存并对照要点' : '提交测评' }}
        </button>
      </div>
    </section>

    <section v-if="result" class="card result" tabindex="-1" aria-labelledby="result-title">
      <div class="section-top">
        <div>
          <p class="section-label">测评反馈</p>
          <h2 id="result-title">
            {{ advice?.strategy_label || (result.total_count === 0 ? '简答自评结果' : '本次练习结果') }}
          </h2>
        </div>
        <button class="secondary" @click="resetResult">返回练习</button>
      </div>
      <div v-if="result.total_count !== 0" class="metrics">
        <div>
          <strong>{{ percent(result.accuracy) }}</strong>
          <span>答题正确率</span>
        </div>
        <div>
          <strong>{{ result.correct_count ?? '—' }} / {{ result.total_count ?? '—' }}</strong>
          <span>答对题数</span>
        </div>
        <div>
          <strong>{{ percent(result.mastery_score) }}</strong>
          <span>综合掌握度</span>
        </div>
      </div>
      <p>{{ advice?.reason || result.feedback }}</p>
      <AssessmentReferences
        v-if="result.reference_items?.length"
        title="对照参考要点"
        :items="result.reference_items"
      />
      <section v-if="changes.length">
        <h3>知识点变化</h3>
        <ul class="change-list">
          <li v-for="item in changes" :key="item.point">
            <span>{{ item.point }}</span>
            <strong>{{ percent(item.before) }} → {{ percent(item.after) }}</strong>
          </li>
        </ul>
      </section>
      <section v-if="result.wrong_items?.length">
        <h3>订正错题</h3>
        <details v-for="item in result.wrong_items" :key="item.question_id" class="review">
          <summary>{{ item.stem }}</summary>
          <p>你的答案 · {{ item.user_answer || '未作答' }}</p>
          <p>参考答案 · {{ item.correct_answer }}</p>
          <p v-if="item.explanation">{{ item.explanation }}</p>
          <button v-if="resultCourseId" class="secondary" :disabled="busy" @click="start(item)">
            练习这个知识点 →
          </button>
        </details>
      </section>
      <section v-if="advice?.revised_steps?.length && advice.path_id">
        <h3>{{ advice.applied ? '已应用的路径安排' : '建议的后续安排' }}</h3>
        <ol class="steps">
          <li v-for="step in advice.revised_steps" :key="step.order">
            <span>{{ step.title }}</span>
            <small>{{ step.estimated_minutes }} 分钟</small>
          </li>
        </ol>
        <div class="actions">
          <button v-if="!advice.applied" class="primary" :disabled="busy" @click="apply">
            {{ busy ? '处理中…' : '应用到我的路径' }}
          </button>
          <RouterLink
            :to="{ name: 'learningPath', query: { path_id: advice.path_id } }"
            class="secondary"
            @click="setCurrentPathId(advice.path_id)"
          >
            查看学习路径 →
          </RouterLink>
        </div>
      </section>
      <section v-if="materials.length">
        <h3>推荐复习材料</h3>
        <button v-for="item in materials" :key="item.resource_id" class="material" @click="read(item)">
          <span>{{ item.title }}</span>
          <small>阅读 ↗</small>
        </button>
        <div v-if="reading" class="reading" aria-live="polite">
          <div class="section-top">
            <strong>{{ reading.title }}</strong>
            <button class="secondary" @click="closeReading">收起</button>
          </div>
          <p v-if="!reading.content">{{ reading.message }}</p>
          <div v-else class="study-prose" v-html="renderMarkdown(reading.content)"></div>
        </div>
      </section>
    </section>

    <section id="practice-history" class="card history">
      <div class="section-top">
        <h2>测评记录</h2>
        <span class="muted">最近 {{ records.length }} 次</span>
      </div>
      <p v-if="!records.length" class="muted">
        {{ loading ? '正在读取记录…' : '完成第一组练习后，可在这里回顾错题和建议。' }}
      </p>
      <button
        v-for="row in records"
        :key="row.evaluation_id"
        class="record"
        :disabled="!!quiz || busy"
        @click="openRecord(row.evaluation_id)"
      >
        <span>
          <strong>{{ row.profile_update?.adaptation?.strategy_label || '阶段测评' }}</strong>
          <small>{{ dateLabel(row.created_at) }}</small>
        </span>
        <span>
          {{ percent(row.accuracy) }}
          <span aria-hidden="true">→</span>
        </span>
      </button>
      <AssessmentReferences
        v-if="references.length && !quiz && !result"
        title="最近的简答自评"
        :items="references"
      />
    </section>
  </main>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import AssessmentReferences from '@/components/AssessmentReferences.vue'
import { getCurrentProfile, getUserPathList } from '@/api/path'
import {
  applyEvaluation,
  getEvaluationDetail,
  getEvaluationHistory,
  readCourseResource,
  startEvaluation,
  submitEvaluation,
} from '@/api/evaluation'
import { getCourses } from '@/api/resource'
import { getCurrentEvaluationId, clearCurrentEvaluationId } from '@/utils/evaluationSession'
import { getCurrentPathId, setCurrentPathId } from '@/utils/pathSession'
import { normalizeProfileResult } from '@/utils/profile'
import { renderMarkdown } from '@/utils/contentPresentation'

const route = useRoute()
const courses = ref([]),
  paths = ref([]),
  records = ref([]),
  references = ref([]),
  weakPoints = ref([])
const mode = ref(route.query.mode === 'reference' ? 'reference' : 'graded')
const chapterScope = ref(String(route.query.chapter || ''))
const pathId = ref(null),
  courseId = ref(null),
  limit = ref(5)
const loading = ref(true),
  busy = ref(false),
  error = ref('')
const quiz = ref(null),
  result = ref(null),
  reading = ref(null),
  answers = ref({}),
  index = ref(0)
const selectedPath = computed(() => paths.value.find((path) => path.id === pathId.value))
const question = computed(() => quiz.value?.questions[index.value])
const answeredCount = computed(
  () => Object.values(answers.value).filter((answer) => String(answer).trim()).length,
)
const advice = computed(() => result.value?.adaptation || result.value?.profile_update?.adaptation)
const resultCourseId = computed(
  () =>
    result.value?.course_id ||
    result.value?.profile_update?.assessment?.course_id ||
    paths.value.find((path) => path.id === (result.value?.path_id || advice.value?.path_id))?.course_id,
)
const materials = computed(() =>
  (advice.value?.recommended_resources || []).filter((item) => item.course_id || resultCourseId.value),
)
const changes = computed(() =>
  Object.entries(advice.value?.mastery_delta || {})
    .filter(([, delta]) => Number(delta) !== 0)
    .sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]))
    .map(([point]) => ({
      point,
      before: advice.value.before_mastery?.[point],
      after: advice.value.after_mastery?.[point],
    })),
)
let elapsed = {},
  since = null,
  readVersion = 0

watch(
  selectedPath,
  (path) => {
    if (path?.course_id) courseId.value = path.course_id
  },
  { flush: 'sync' },
)
function percent(value) {
  return value == null ? '—' : Math.round(value * 100) + '%'
}
function typeName(type) {
  return (
    { true_false: '判断题', short_answer: '简答题', single_choice: '单选题', multiple_choice: '多选题' }[
      type
    ] || '练习题'
  )
}
function dateLabel(value) {
  return value ? new Date(value).toLocaleString('zh-CN', { hour12: false }) : ''
}
function settleClock() {
  if (since != null && question.value) {
    const id = question.value.id
    elapsed[id] = (elapsed[id] || 0) + performance.now() - since
  }
  since = null
}
function resumeClock() {
  if (quiz.value && !busy.value && !document.hidden && since == null) since = performance.now()
}
function onVisibility() {
  if (document.hidden) settleClock()
  else resumeClock()
}
function go(position) {
  settleClock()
  index.value = position
  error.value = ''
  resumeClock()
  focusPanel('.question')
}
function focusPanel(selector) {
  nextTick(() => {
    const panel = document.querySelector(selector)
    if (panel?.hasAttribute('tabindex')) panel.focus({ preventScroll: true })
    panel?.scrollIntoView({ block: 'start' })
  })
}
function closeReading() {
  readVersion++
  reading.value = null
}
function resetResult() {
  closeReading()
  result.value = null
  error.value = ''
  focusPanel('.practice')
}

async function start(mistake = null) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    const target = mistake ? resultCourseId.value : courseId.value
    const path = mistake ? result.value?.path_id || advice.value?.path_id : pathId.value
    const practiceMode = mistake ? 'graded' : mode.value
    const response = await startEvaluation({
      mode: practiceMode,
      chapter: !mistake && target === Number(route.query.course) ? chapterScope.value : undefined,
      course_id: target,
      path_id: path,
      limit: mistake ? 3 : limit.value,
      retry_question_id: mistake?.question_id,
    })
    if (!response.questions.length) {
      error.value =
        practiceMode === 'reference'
          ? '当前课程还没有简答练习。'
          : '当前范围还没有客观题，可以选择简答自评或其他课程。'
      return
    }
    closeReading()
    result.value = null
    quiz.value = {
      ...response,
      mode: practiceMode,
      title: mistake ? '错题专项练习' : practiceMode === 'reference' ? '简答自评' : '阶段测评',
    }
    answers.value = Object.fromEntries(
      response.questions.map((q) => [q.id, q.type === 'multiple_choice' && q.options.length ? [] : '']),
    )
    index.value = 0
    elapsed = {}
    since = null
    focusPanel('.question')
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
    resumeClock()
  }
}

async function submit() {
  if (busy.value || !quiz.value) return
  const missing = quiz.value.questions.findIndex((q) => !String(answers.value[q.id] || '').trim())
  if (missing !== -1) {
    go(missing)
    error.value = '这道题还没有作答。'
    return
  }
  busy.value = true
  settleClock()
  error.value = ''
  try {
    const items = quiz.value.questions.map((q) => ({
      question_id: q.id,
      answer: String(answers.value[q.id]).trim(),
      elapsed_seconds: Math.round((elapsed[q.id] || 0) / 1000),
    }))
    const response = await submitEvaluation({
      course_id: quiz.value.course_id,
      path_id: quiz.value.path_id,
      answers: items,
      study_minutes: Math.round(items.reduce((sum, item) => sum + item.elapsed_seconds, 0) / 60),
    })
    result.value = { ...response, course_id: quiz.value.course_id, path_id: quiz.value.path_id }
    if (response.total_count > 0) weakPoints.value = response.weak_points
    quiz.value = null
    focusPanel('.result')
    await loadHistory()
  } catch (e) {
    error.value = e.message
    if (e.status === 409) {
      quiz.value = null
      focusPanel('.launch')
    }
  } finally {
    busy.value = false
    resumeClock()
  }
}

async function loadHistory() {
  const history = await getEvaluationHistory()
  records.value = history.items || []
  references.value = history.reference_items || []
}
async function openRecord(id) {
  if (busy.value || quiz.value) return
  busy.value = true
  error.value = ''
  try {
    closeReading()
    result.value = await getEvaluationDetail(id)
    focusPanel('.result')
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}
async function apply() {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    result.value.adaptation = await applyEvaluation(result.value.evaluation_id)
    await loadHistory()
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}
async function read(item) {
  const version = ++readVersion
  reading.value = { title: item.title, message: '正在读取材料…' }
  focusPanel('.reading')
  try {
    const data = await readCourseResource(item.course_id || resultCourseId.value, item.resource_id)
    if (version === readVersion)
      reading.value = { title: data.title, content: data.content, message: '暂无正文' }
  } catch (e) {
    if (version === readVersion) reading.value = { title: item.title, message: e.message }
  }
}

onMounted(async () => {
  document.addEventListener('visibilitychange', onVisibility)
  const responses = await Promise.allSettled([
    getCourses(),
    getUserPathList(),
    getCurrentProfile(),
    loadHistory(),
  ])
  const [catalog, list, profile] = responses
  if (catalog.status === 'fulfilled') courses.value = catalog.value
  if (list.status === 'fulfilled') {
    paths.value = (list.value.items || []).map((path) => ({
      ...path,
      id: Number(path.path_id || path.pathId),
    }))
  }
  const requestedName = route.query.courseName
  const requestedCourseId = route.query.course
  const hasCourse = Boolean(requestedCourseId || requestedName)
  const requestedId = route.query.path_id
  const requestedPath = paths.value.find((path) => path.id === Number(requestedId))
  const requestedCourse = courses.value.find((course) =>
    requestedCourseId ? course.id === Number(requestedCourseId) : course.name === requestedName,
  )
  const defaultPath =
    hasCourse || requestedId
      ? null
      : paths.value.find((path) => path.id === getCurrentPathId()) ||
        paths.value.find((path) => path.status === 'active')
  const active = requestedPath || defaultPath
  courseId.value =
    active?.course_id || requestedCourse?.id || (hasCourse ? null : courses.value[0]?.id) || null
  pathId.value = active?.id ?? null
  if (hasCourse && !requestedCourse && !active?.course_id) error.value = '找不到指定的课程，请重新选择。'
  if (profile.status === 'fulfilled') {
    const normalized = normalizeProfileResult(profile.value)
    weakPoints.value = normalized.weak_points || normalized.weakPoints || []
  }
  const failed = responses.find((item) => item.status === 'rejected')
  if (failed) error.value = failed.reason.message
  loading.value = false
  const saved = getCurrentEvaluationId()
  if (saved) {
    clearCurrentEvaluationId()
    if (!hasCourse && !requestedId) await openRecord(saved)
  }
})
onBeforeUnmount(() => {
  document.removeEventListener('visibilitychange', onVisibility)
  settleClock()
})
</script>

<style scoped>
.practice {
  --ink: #193e39;
  --muted: #576a63;
  --line: #d6ddd3;
  --paper: #fffef9;
  --green: #174f47;
  color: var(--ink);
  width: min(1020px, 100%);
  margin: 0 auto;
  padding: clamp(24px, 5vw, 62px) clamp(14px, 3vw, 32px) 80px;
}
.page-intro,
.section-top,
.progress-label,
.actions,
.record,
.material,
.change-list li {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}
.page-intro {
  margin-bottom: 32px;
  align-items: end;
}
.practice h1,
.practice h2,
.practice h3,
.practice p {
  margin: 0;
}
.practice h1 {
  font-size: clamp(34px, 5vw, 52px);
  font-weight: 650;
  letter-spacing: -0.045em;
  line-height: 1.15;
}
.practice h2 {
  font-size: clamp(22px, 3vw, 30px);
  letter-spacing: -0.035em;
  line-height: 1.4;
}
.practice h3 {
  font-size: 18px;
  line-height: 1.55;
}
.practice p {
  color: var(--muted);
  line-height: 1.75;
}
.practice .section-label {
  font-size: 12px;
  font-weight: 650;
  color: #596a61;
  letter-spacing: 0.08em;
  margin-bottom: 10px;
}
.page-intro > div > p:last-child,
.launch-body > p,
.focus-panel > p:last-child {
  margin-top: 10px;
}
.page-intro a {
  color: var(--green);
  white-space: nowrap;
  font-size: 14px;
}
.launch,
.card {
  background: var(--paper);
  border: 1px solid var(--line);
  border-radius: 18px;
  margin-bottom: 22px;
}
.launch {
  display: grid;
  grid-template-columns: minmax(0, 1.7fr) minmax(0, 1fr);
  overflow: hidden;
}
.launch-body,
.focus-panel,
.card {
  padding: clamp(20px, 4vw, 39px);
}
.launch form {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 18px;
  margin-top: 25px;
}
.launch form > label,
.answer-field {
  display: grid;
  gap: 8px;
  font-size: 14px;
  font-weight: 620;
}
.practice select,
.practice textarea {
  width: 100%;
  font: inherit;
  background: #fff;
  border: 1px solid #bfcac1;
  color: var(--ink);
  border-radius: 9px;
  padding: 11px;
}
.practice select:disabled {
  background: #f2f3ec;
  color: #5a665d;
  opacity: 1;
}
.practice textarea {
  resize: vertical;
  line-height: 1.65;
}
.practice fieldset {
  border: 0;
  margin: 0;
  padding: 0;
}
.launch fieldset {
  grid-column: 1/-1;
}
.practice legend {
  color: var(--ink);
  font-size: 14px;
  font-weight: 620;
  margin-bottom: 8px;
}
.choice-chip {
  cursor: pointer;
  display: inline-block;
  margin-right: 8px;
  position: relative;
}
.choice-chip input {
  position: absolute;
  opacity: 0;
  width: 1px;
  height: 1px;
}
.choice-chip span {
  display: block;
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 7px 15px;
  font-size: 14px;
}
.choice-chip input:checked + span {
  background: #e4eee5;
  border-color: #55836f;
  color: #184b3f;
}
.practice :focus-visible,
.choice-chip input:focus-visible + span {
  outline: 3px solid #bd881b;
  outline-offset: 3px;
}
.practice button,
.practice a {
  touch-action: manipulation;
}
.practice button {
  cursor: pointer;
  font: inherit;
}
.practice button:disabled {
  opacity: 0.5;
  cursor: default;
}
.primary,
.secondary {
  width: fit-content;
  display: inline-flex;
  justify-content: center;
  align-items: center;
  border-radius: 8px;
  padding: 10px 16px;
  text-decoration: none;
  line-height: 1.4;
}
.primary {
  background: var(--green);
  color: white;
  border: 1px solid var(--green);
  font-weight: 620;
}
.secondary {
  background: var(--paper);
  color: var(--green);
  border: 1px solid #b8c7bd;
}
.focus-panel {
  background: #eaf0e7;
  border-left: 1px solid var(--line);
}
.focus-panel h3 {
  font-size: clamp(22px, 3vw, 30px);
  line-height: 1.5;
}
.progress-label {
  margin-top: 22px;
  font-size: 13px;
}
.practice progress {
  display: block;
  width: 100%;
  height: 6px;
  border: 0;
  background: #d5dfd2;
  border-radius: 100px;
  overflow: hidden;
  accent-color: var(--green);
  margin: 10px 0 18px;
}
.practice progress::-webkit-progress-bar {
  background: #d5dfd2;
}
.practice progress::-webkit-progress-value {
  background: var(--green);
}
.tags {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
  margin: 16px 0;
}
.tags span {
  background: #eee7cc;
  color: #695221;
  border-radius: 20px;
  padding: 4px 10px;
  font-size: 12px;
}
.options {
  display: grid;
  gap: 8px;
}
.options label {
  display: flex;
  align-items: center;
  gap: 12px;
  border: 1px solid var(--line);
  padding: 14px;
  border-radius: 9px;
  cursor: pointer;
}
.options label.checked {
  border-color: var(--green);
  background: #eef3eb;
}
.options input {
  accent-color: var(--green);
}
.question h2 {
  margin: 20px 0;
}
.question,
.result,
.reading,
.history {
  scroll-margin-top: 88px;
}
.actions {
  justify-content: flex-start;
  flex-wrap: wrap;
  margin-top: 22px;
}
.metrics {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  background: #f1f3e9;
  border-radius: 12px;
  padding: 20px;
  margin: 20px 0 12px;
}
.metrics div,
.record > span:first-child {
  display: grid;
  gap: 4px;
}
.metrics strong {
  font-size: clamp(23px, 4vw, 38px);
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}
.metrics span,
.practice small,
.muted {
  color: var(--muted);
  font-size: 13px;
}
.result > section {
  border-top: 1px solid var(--line);
  margin-top: 22px;
  padding-top: 20px;
}
.result > section h3 {
  margin-bottom: 12px;
}
.change-list,
.steps {
  margin: 0;
  padding: 0;
}
.change-list {
  list-style: none;
}
.change-list li {
  padding: 6px 0;
  font-size: 14px;
}
.steps {
  list-style: decimal inside;
}
.steps li {
  padding: 6px 0;
  line-height: 1.5;
}
.steps small {
  margin-left: 8px;
  white-space: nowrap;
}
.review {
  border-bottom: 1px solid var(--line);
  padding: 12px 0;
}
.review summary {
  cursor: pointer;
  font-weight: 600;
}
.review[open] p {
  margin: 8px 0;
}
.material,
.record {
  color: var(--ink);
  background: transparent;
  text-align: left;
  border: 0;
  border-bottom: 1px solid var(--line);
  width: 100%;
  padding: 15px 0;
}
.material:hover,
.record:hover,
.page-intro a:hover {
  color: #896524;
}
.material small {
  white-space: nowrap;
}
.record:last-child,
.material:last-child {
  border: 0;
}
.reading {
  background: #f6f6ed;
  padding: 18px;
  border-radius: 10px;
  margin-top: 12px;
}
.study-prose {
  line-height: 1.8;
  margin-top: 12px;
  overflow-wrap: anywhere;
}
.study-prose :deep(h1),
.study-prose :deep(h2),
.study-prose :deep(h3) {
  margin: 1em 0 0.3em;
  font-size: 1.15rem;
}
.study-prose :deep(pre) {
  overflow: auto;
  padding: 12px;
  background: white;
  border-radius: 8px;
}
.history > p {
  margin-top: 12px;
}
.practice .notice {
  padding: 12px 16px;
  font-size: 14px;
  margin-bottom: 14px;
  border-radius: 8px;
  background: #fff0df;
  color: #794512;
}
.sr-only {
  position: absolute;
  clip-path: inset(50%);
  width: 1px;
  height: 1px;
  overflow: hidden;
}
@media (max-width: 680px) {
  .launch {
    grid-template-columns: 1fr;
  }
  .focus-panel {
    border: 0;
    border-top: 1px solid var(--line);
  }
  .page-intro {
    align-items: start;
  }
  .page-intro a {
    font-size: 12px;
    margin-top: 5px;
  }
  .launch form {
    grid-template-columns: 1fr;
  }
  .metrics {
    gap: 8px;
    padding: 15px 12px;
  }
  .section-top {
    align-items: flex-start;
  }
}
</style>
