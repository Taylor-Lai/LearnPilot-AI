<template>
  <main class="study-page studio">
    <header class="study-heading">
      <div>
        <h1>资源工作室</h1>
        <p>围绕一个学习主题，制作可阅读、练习和导出的课程资料。</p>
      </div>
      <button
        v-if="selected"
        class="primary-action"
        :disabled="!platform.multiAgentEnabled"
        @click="newTask"
      >
        <Plus :size="17" />
        新建任务
      </button>
    </header>
    <div class="studio-layout">
      <aside class="study-card task-library">
        <div class="card-heading">
          <h2>
            <History :size="19" />
            我的任务
          </h2>
          <button aria-label="刷新任务列表" :disabled="historyBusy" @click="loadHistory">
            <RefreshCw :size="16" />
          </button>
        </div>
        <p v-if="historyError" role="alert" class="notice">{{ historyError }}</p>
        <p v-else-if="historyBusy && !history.length" class="helper">读取任务中…</p>
        <p v-else-if="!history.length" class="helper">生成的资料会保存在这里。</p>
        <button
          v-for="item in history"
          :key="item.task_id"
          class="task-entry"
          :class="{ current: selected === item.task_id }"
          @click="selectTask(item.task_id)"
        >
          <strong>{{ item.topic }}</strong>
          <small>
            {{ statusLabel(item.status) }} · {{ item.course_name || '通用主题' }} ·
            {{ date(item.created_at) }}
          </small>
        </button>
      </aside>
      <section class="studio-main">
        <p v-if="!platform.multiAgentEnabled" class="notice" role="status">
          新任务生成已暂停。可从任务列表查看或导出已完成的资料。
        </p>
        <form v-if="!selected" class="study-card studio-form" @submit.prevent="generate">
          <div class="form-mark"><NotebookPen :size="28" :stroke-width="1.6" /></div>
          <h2>创建学习资料</h2>
          <label for="studio-course">课程范围</label>
          <select id="studio-course" v-model="courseKey">
            <option value="">通用主题</option>
            <option v-if="courseKey && !selectedCourse" :value="courseKey">
              {{ route.query.courseName || courseKey }}
            </option>
            <option v-for="item in availableCourses" :key="item.id" :value="String(item.id)">
              {{ item.name }}
            </option>
          </select>
          <p v-if="courseError" class="notice" role="alert">
            课程列表加载失败。
            <button type="button" @click="loadCourses">重新加载课程</button>
          </p>
          <p v-else-if="courseKey && !loadingCourses && !selectedCourse" class="notice" role="alert">
            未找到指定课程，请重新选择。
          </p>
          <label for="studio-topic">学习主题</label>
          <input
            id="studio-topic"
            ref="topicField"
            v-model.trim="topic"
            required
            maxlength="255"
            :placeholder="ideas.length ? '例如，' + ideas[0] : '输入想学习的主题'"
          />
          <label for="studio-brief">
            学习要求
            <span>选填</span>
          </label>
          <textarea
            id="studio-brief"
            v-model.trim="brief"
            maxlength="4000"
            rows="4"
            placeholder="描述学习基础、可用时间和希望解决的问题"
          ></textarea>
          <div class="presets">
            <button v-for="idea in ideas" :key="idea" type="button" @click="topic = idea">
              {{ idea }}
            </button>
          </div>
          <fieldset class="formats">
            <legend>生成内容</legend>
            <label v-for="item in artifactTypes" :key="item.key">
              <input v-model="formats" type="checkbox" :value="item.key" />
              {{ item.title }}
            </label>
          </fieldset>
          <div class="form-foot">
            <p>
              {{
                formats.length
                  ? '已选择 ' + formats.length + ' 类学习资料。'
                  : '请选择至少一类学习资料。'
              }}
            </p>
            <button
              class="primary-action"
              :disabled="
                creating ||
                !topic ||
                !formats.length ||
                (courseKey && !selectedCourse) ||
                !platform.multiAgentEnabled
              "
            >
              {{ creating ? '正在创建…' : '生成资料' }}
              <ArrowRight :size="17" />
            </button>
          </div>
        </form>
        <template v-else>
          <div class="study-card activity" aria-live="polite">
            <div>
              <span class="source-meta">任务状态 · {{ taskCourse || '通用主题' }}</span>
              <h2>{{ title || '读取任务' }}</h2>
            </div>
            <strong>{{ statusLabel(status) }}</strong>
            <template v-if="['pending', 'running'].includes(status)">
              <progress
                :value="progress"
                max="100"
                :aria-label="'生成进度 ' + progress + '%'"
              ></progress>
              <div class="activity-actions">
                <small>{{ progress }}%</small>
                <button :disabled="changing" @click="change('cancel')">取消任务</button>
              </div>
            </template>
            <div v-if="['failed', 'cancelled'].includes(status)" class="activity-actions">
              <button :disabled="changing || !platform.multiAgentEnabled" @click="change('retry')">
                重新生成
              </button>
            </div>
          </div>
          <StudioArtifacts v-if="result" :key="selected" :task-id="selected" :result="result" />
        </template>
        <div v-if="error" class="notice" role="alert">
          {{ error }}
          <button v-if="selected && !changing" @click="selectTask(selected)">刷新任务</button>
        </div>
      </section>
    </div>
  </main>
</template>
<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { catalogForCourse, courses as catalog, refreshCatalog } from '../stores/courseCatalog'
import { getCourses } from '../api/resource'
import { ArrowRight, History, NotebookPen, Plus, RefreshCw } from 'lucide-vue-next'
import {
  cancelTask,
  createTask,
  getTaskResult,
  getTaskStatus,
  listTasks,
  retryTask,
} from '../api/producer'
import {
  clearCurrentProducerTaskId,
  getCurrentProducerTaskId,
  setCurrentProducerTaskId,
} from '../utils/producerSession'
import StudioArtifacts from '../components/StudioArtifacts.vue'
import { platform } from '../stores/platform'
import { artifactTypes } from '../utils/studioArtifacts'

const route = useRoute()
const router = useRouter()
const courseKey = ref('')
const availableCourses = ref([])
const loadingCourses = ref(false)
const courseError = ref(false)
const selectedCourse = computed(() =>
  availableCourses.value.find((item) => String(item.id) === courseKey.value),
)
const ideas = computed(() => {
  const entries = courseKey.value
    ? [catalogForCourse(selectedCourse.value)].filter(Boolean)
    : catalog.value
  return entries.flatMap((entry) =>
    entry.chapters
      .slice(0, courseKey.value ? 4 : 1)
      .map((chapter) => chapter.points[0]?.name)
      .filter(Boolean),
  )
})
const taskCourse = ref('')
async function loadCourses() {
  void refreshCatalog()
  loadingCourses.value = true
  try {
    availableCourses.value = await getCourses()
    resolveLegacyCourse()
    courseError.value = false
  } catch {
    courseError.value = true
  } finally {
    loadingCourses.value = false
  }
}
const statuses = {
  pending: '排队中',
  running: '生成中',
  completed: '已完成',
  failed: '生成失败',
  cancelled: '已取消',
}
const statusLabel = (key) => statuses[key] || '读取中…'
const date = (value) => (value ? String(value).slice(0, 10) : '')
const topic = ref('')
const brief = ref('')
const formats = ref(['lecture', 'mind_map', 'exercise'])
const topicField = ref(null)
const selected = ref('')
const history = ref([])
const error = ref('')
const historyError = ref('')
const historyBusy = ref(false)
const creating = ref(false)
const changing = ref(false)
const status = ref('')
const progress = ref(0)
const title = ref('')
const result = ref(null)
let timer
let revision = 0
let historyRevision = 0
let disposed = false

async function loadHistory() {
  const version = ++historyRevision
  historyBusy.value = true
  historyError.value = ''
  try {
    const response = await listTasks({ limit: 100 })
    if (version === historyRevision) history.value = response.items || []
  } catch (cause) {
    if (version === historyRevision) historyError.value = cause.message
  } finally {
    if (version === historyRevision) historyBusy.value = false
  }
}

function newTask() {
  ++revision
  clearTimeout(timer)
  selected.value = ''
  result.value = null
  error.value = ''
  changing.value = false
  clearCurrentProducerTaskId()
  nextTick(() => topicField.value?.focus())
}

async function generate() {
  if (
    creating.value ||
    !topic.value ||
    !formats.value.length ||
    (courseKey.value && !selectedCourse.value) ||
    !platform.multiAgentEnabled
  )
    return
  const version = ++revision
  creating.value = true
  error.value = ''
  try {
    const task = await createTask({
      topic: topic.value,
      requirement: brief.value,
      types: [...formats.value],
      task_type: 'multi_agent_generation',
      course_id: selectedCourse.value?.id,
    })
    if (disposed) return
    loadHistory()
    if (version === revision) await selectTask(task.task_id, topic.value)
  } catch (cause) {
    if (version === revision) error.value = cause.message
  } finally {
    creating.value = false
  }
}

async function selectTask(id, name) {
  const version = ++revision
  clearTimeout(timer)
  selected.value = id
  setCurrentProducerTaskId(id)
  title.value = name || history.value.find((item) => item.task_id === id)?.topic || ''
  error.value = ''
  status.value = ''
  taskCourse.value = history.value.find((row) => row.task_id === id)?.course_name || ''
  progress.value = 0
  result.value = null
  changing.value = false
  if (route.query.course || route.query.courseName || route.query.topic) {
    const remaining = { ...route.query }
    delete remaining.course
    delete remaining.courseName
    delete remaining.topic
    await router.replace({ name: route.name, query: remaining })
  }
  if (version === revision) await inspect(id, version)
}

async function inspect(id, version) {
  try {
    const info = await getTaskStatus(id)
    if (version !== revision) return
    status.value = info.status
    taskCourse.value = info.course_name || ''
    progress.value = Number(info.progress) || 0
    const item = history.value.find((row) => row.task_id === id)
    if (item) Object.assign(item, { status: info.status, progress: progress.value })
    if (info.status === 'completed') {
      const response = await getTaskResult(id)
      if (version !== revision) return
      result.value = response.result
      title.value = result.value?.topic || title.value
    } else if (info.status === 'failed') {
      error.value = info.error_message || '生成失败，可重新生成。'
    } else if (['running', 'pending'].includes(info.status)) {
      timer = setTimeout(() => inspect(id, version), 2000)
    }
  } catch (cause) {
    if (version === revision) error.value = cause.message
  }
}

async function change(action) {
  if (changing.value || (action === 'retry' && !platform.multiAgentEnabled)) return
  const id = selected.value
  const version = ++revision
  clearTimeout(timer)
  changing.value = true
  error.value = ''
  try {
    if (action === 'cancel') await cancelTask(id)
    else await retryTask(id)
    if (version !== revision) return
    await inspect(id, version)
    loadHistory()
  } catch (cause) {
    if (version === revision) error.value = cause.message
  } finally {
    if (version === revision) changing.value = false
  }
}

function resolveLegacyCourse() {
  if (!route.query.course && route.query.courseName) {
    const item = availableCourses.value.find((entry) => entry.name === route.query.courseName)
    courseKey.value = item ? String(item.id) : String(route.query.courseName)
  }
}
function openFromCourse() {
  newTask()
  topic.value = typeof route.query.topic === 'string' ? route.query.topic : ''
  courseKey.value = String(route.query.course || '')
  resolveLegacyCourse()
}
watch(
  () => [route.query.course, route.query.courseName, route.query.topic],
  ([course, name, subject]) => {
    if (route.name === 'multiAgentResource' && (course || name || subject)) openFromCourse()
  },
)
onMounted(async () => {
  const saved = getCurrentProducerTaskId()
  const version = revision
  if (route.query.course || route.query.courseName || route.query.topic) openFromCourse()
  await Promise.all([loadHistory(), loadCourses()])
  if (!disposed && saved && version === revision) selectTask(saved)
})
onBeforeUnmount(() => {
  disposed = true
  ++revision
  ++historyRevision
  clearTimeout(timer)
})
</script>
<style scoped src="../styles/study-workspace.css"></style>
<style scoped>
.studio-layout {
  display: grid;
  grid-template-columns: minmax(190px, 25%) minmax(0, 1fr);
  gap: 22px;
  align-items: start;
}
.studio-main {
  display: grid;
  gap: 16px;
  min-width: 0;
}
.task-library {
  padding-bottom: 6px;
  max-height: 72vh;
  overflow: auto;
}
.task-library .card-heading {
  padding: 16px;
}
.task-library .card-heading button {
  border: 0;
  background: transparent;
  color: var(--pine);
}
.task-entry {
  display: grid;
  gap: 5px;
  text-align: left;
  width: 100%;
  padding: 13px 17px;
  border: 0;
  border-bottom: 1px solid var(--rule);
  background: transparent;
  color: var(--ink);
}
.task-entry.current {
  background: #eaf0e5;
  box-shadow: inset 3px 0 #567953;
}
.task-entry small,
.activity small,
.form-foot p {
  color: var(--muted);
  font-size: 0.86rem;
}
.task-library .helper {
  padding: 17px;
}
.studio-form {
  padding: clamp(20px, 3.5vw, 42px);
  display: grid;
  gap: 10px;
  background: linear-gradient(145deg, #f3f5e9, #fffefa 45%);
}
.form-mark {
  display: grid;
  place-items: center;
  width: 52px;
  height: 52px;
  border-radius: 12px;
  background: #e4ead7;
  color: var(--pine);
}
.studio-form h2 {
  margin: 2px 0 12px;
  font-size: 1.6rem;
}
.studio-form label {
  font-weight: 600;
}
.studio-form label span {
  color: var(--muted);
  font-size: 0.8rem;
  font-weight: 400;
}
.studio-form input,
.studio-form select,
.studio-form textarea {
  color: var(--ink);
  padding: 11px 14px;
  border: 1px solid #c5d0c1;
  border-radius: 8px;
  width: 100%;
  background: white;
}
.studio-form textarea {
  resize: vertical;
  line-height: 1.7;
}
.formats {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  min-width: 0;
  border: 0;
  padding: 8px 0;
}
.formats legend {
  font-weight: 600;
}
.formats label {
  display: flex;
  align-items: center;
  gap: 5px;
  border: 1px solid var(--rule);
  border-radius: 7px;
  background: white;
  padding: 6px 10px;
  cursor: pointer;
}
.formats input {
  width: auto;
  accent-color: var(--pine);
}
.presets,
.form-foot,
.activity-actions {
  display: flex;
  gap: 8px;
  align-items: center;
  flex-wrap: wrap;
}
.presets button,
.activity-actions button {
  color: var(--pine);
  border: 1px solid var(--rule);
  border-radius: 7px;
  background: #fffefb;
  padding: 6px 10px;
}
.form-foot {
  justify-content: space-between;
  border-top: 1px solid var(--rule);
  margin-top: 12px;
  padding-top: 16px;
}
.activity {
  display: grid;
  grid-template-columns: 1fr auto;
  gap: 12px;
  align-items: center;
  padding: 18px 22px;
}
.activity h2 {
  font-size: 1.26rem;
}
.activity > strong {
  font-size: 0.9rem;
  color: var(--pine);
}
.activity progress {
  width: 100%;
  accent-color: var(--pine);
}
.activity-actions {
  justify-content: end;
}
@media (max-width: 760px) {
  .studio-layout {
    grid-template-columns: 1fr;
  }
  .task-library {
    max-height: 190px;
  }
  .studio-main {
    grid-row: 1;
  }
}
</style>
