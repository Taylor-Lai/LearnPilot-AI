<template>
  <main class="study-page tutor-page">
    <header class="study-heading">
      <div>
        <h1>课程辅导</h1>
        <p>带着课上的疑问来，沿着讲解和原文继续学。</p>
      </div>
      <label class="course-picker">
        讨论范围
        <select v-model="scope" :disabled="loadingCourses || clearing">
          <option value="">全部课程</option>
          <option v-for="course in courses" :key="course.id" :value="String(course.id)">
            {{ course.name }}
          </option>
        </select>
      </label>
    </header>
    <div v-if="courseError" class="notice" role="status">
      课程目录加载失败。
      <button @click="loadCourses">重新加载</button>
    </div>
    <div class="study-grid">
      <section class="study-card conversation">
        <div class="card-heading">
          <h2>
            <MessagesSquare :size="21" />
            学习对话
          </h2>
          <button
            v-if="turns.length || cached.length || oldMessages.length"
            :disabled="busy || historyLoading || clearing"
            class="text-action"
            @click="clearConversation"
          >
            清空对话
          </button>
        </div>
        <p v-if="pinnedResource" class="notice">
          讨论资料 · {{ route.query.materialTitle || '当前章节资料' }}
          <button type="button" @click="materialSelected = false">改问整门课</button>
        </p>
        <p v-if="historyLoading" role="status">正在读取学习记录…</p>
        <p v-else-if="historyError" class="notice" role="alert">
          {{ historyError }}
          <button @click="restore">重新加载</button>
        </p>
        <details v-if="cached.length || oldMessages.length" class="turn">
          <summary>旧版学习记录</summary>
          <template v-if="cached.length">
            <p class="helper">本浏览器保存的旧版课程对话</p>
            <article v-for="(turn, index) in cached" :key="index">
              <h3>{{ turn.question }}</h3>
              <div class="study-prose" v-html="renderMarkdown(turn.answer)"></div>
              <button v-if="turn.evidence?.length" @click="showCached(turn)">
                参考资料 ({{ turn.evidence.length }})
              </button>
            </article>
          </template>
          <template v-if="oldMessages.length">
            <p class="helper">早期服务器记录未保存课程和引用，按发送顺序列出。</p>
            <div v-for="message in oldMessages" :key="message.id">
              <strong>{{ message.role === 'user' ? '你的问题' : '导师回复' }}</strong>
              <div class="study-prose" v-html="renderMarkdown(message.content)"></div>
            </div>
          </template>
        </details>
        <div v-if="!turns.length && !historyLoading && !historyError" class="tutor-welcome">
          <div class="welcome-mark"><BookOpenText :size="34" :stroke-width="1.5" /></div>
          <h3>今天想弄懂什么？</h3>
          <p>可以贴入题目、描述卡住的步骤，或从一个问题开始。</p>
          <div class="suggestions">
            <button v-for="prompt in examples" :key="prompt" @click="draftSuggestion(prompt)">
              {{ prompt }}
              <ArrowUpRight :size="15" />
            </button>
          </div>
        </div>
        <div v-if="turns.length" class="turn-list">
          <article
            v-for="(turn, i) in turns"
            :key="turn.id"
            class="turn"
            :class="{ selected: active === i }"
          >
            <h3>{{ turn.question }}</h3>
            <p v-if="turn.fallback" class="helper">
              {{
                turn.evidence.length
                  ? '本次使用本地模式，以下为检索到的原文摘录。'
                  : '本次使用本地模式生成学习提示。'
              }}
            </p>
            <div class="study-prose" v-html="renderMarkdown(turn.answer)"></div>
            <details v-if="turn.visual?.nodes?.length || turn.hints?.length || turn.next">
              <summary>学习提示与下一步</summary>
              <ol v-if="turn.visual?.nodes?.length">
                <li v-for="node in turn.visual.nodes" :key="node.label">
                  <strong>{{ node.label }}</strong>
                  · {{ node.detail }}
                </li>
              </ol>
              <ul v-if="turn.hints?.length">
                <li v-for="hint in turn.hints" :key="hint">{{ hint }}</li>
              </ul>
              <p v-if="turn.next">{{ turn.next }}</p>
            </details>
            <div class="turn-tools">
              <button @click="selectTurn(i)">
                <BookOpen :size="15" />
                参考资料 ({{ turn.evidence.length }})
              </button>
              <button @click="speak(turn)">
                <Volume2 :size="15" />
                {{ spoken === turn.id ? '停止朗读' : '朗读' }}
              </button>
              <button @click="copy(turn.answer)">
                <Copy :size="15" />
                复制
              </button>
              <button
                v-if="i === turns.length - 1"
                :disabled="!canSend"
                @click="send(turn.question, true)"
              >
                <RotateCcw :size="15" />
                重新回答
              </button>
            </div>
          </article>
        </div>
        <div ref="composer" class="composer">
          <div v-if="busy" class="turn">
            <h3>{{ pendingQuestion }}</h3>
            <p role="status">{{ streamStatus }}</p>
            <div v-if="draftAnswer" class="study-prose" v-html="renderMarkdown(draftAnswer)"></div>
            <button type="button" class="text-action" @click="controller?.abort()">停止回答</button>
          </div>
          <p v-if="!platform.aiTutorEnabled" class="notice" role="status">
            辅导提问已暂停，仍可查看本次会话的讲解与引用。
          </p>
          <p v-if="error" class="notice" role="alert">
            {{ error }}
            <button @click="restore">重新加载学习记录</button>
          </p>
          <p v-if="feedback" class="helper" role="status">{{ feedback }}</p>
          <form @submit.prevent="send(input)">
            <label for="tutor-input">{{ turns.length ? '继续追问' : '你的问题' }}</label>
            <textarea
              id="tutor-input"
              ref="questionBox"
              v-model="input"
              @input="editDraft($event.target.value)"
              rows="3"
              maxlength="4000"
              placeholder="例如，为什么卷积核能识别边缘？"
              @keydown.ctrl.enter.prevent="send(input)"
              @keydown.meta.enter.prevent="send(input)"
            ></textarea>
            <div class="compose-actions">
              <span>Ctrl / ⌘ + Enter 发送</span>
              <button class="primary-action" :disabled="!canSend || !input.trim()">
                <Send :size="16" />
                发送
              </button>
            </div>
          </form>
        </div>
      </section>
      <aside class="study-card source-panel">
        <div class="card-heading">
          <h2>
            <LibraryBig :size="20" />
            参考资料
          </h2>
        </div>
        <template v-if="selected">
          <p class="context-question">{{ selected.question }}</p>
          <p v-if="selected.fallback" class="helper">本次使用内置教学讲解。</p>
          <p v-if="!selected.evidence.length" class="source-empty">
            此回答没有匹配到课程来源，可用教材中的术语继续追问。
          </p>
          <article
            v-for="(item, index) in selected.evidence"
            :key="[item.chunk_id, item.quote_start, index].join('-')"
            class="source-item"
          >
            <span class="source-meta">
              [{{ item.citation_id || index + 1 }}] {{ item.source }} {{ item.location }}
            </span>
            <h3>{{ item.title }}</h3>
            <blockquote v-if="item.snippet">{{ item.snippet }}</blockquote>
            <a
              v-if="externalSource(item.source_url)"
              :href="externalSource(item.source_url)"
              target="_blank"
              rel="noopener noreferrer"
            >
              查看原文
              <ArrowUpRight :size="15" />
            </a>
            <RouterLink
              v-else-if="['course', 'catalog'].includes(item.source_kind)"
              :to="{
                path: '/resources',
                query: {
                  open: item.resource_id,
                  course: item.course_id || undefined,
                  start: item.quote_start,
                  end: item.quote_end,
                  turn: item.citation_id ? selected.id : undefined,
                  cite: item.citation_id,
                },
              }"
            >
              查看资料
              <ArrowRight :size="15" />
            </RouterLink>
          </article>
        </template>
        <p v-else class="source-empty">提问后，在这里核对讲解所引用的课程、章节和原文摘录。</p>
        <RouterLink class="library-link" to="/resources">
          浏览学习资料
          <ArrowRight :size="16" />
        </RouterLink>
      </aside>
    </div>
  </main>
</template>

<script setup>
import { catalogForCourse, courses as catalogEntries, refreshCatalog } from '../stores/courseCatalog'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import {
  ArrowRight,
  ArrowUpRight,
  BookOpen,
  BookOpenText,
  Copy,
  LibraryBig,
  MessagesSquare,
  RotateCcw,
  Send,
  Volume2,
} from 'lucide-vue-next'
import { streamTutor, getTutorCourses, getTutorHistory, clearTutorHistory } from '../api/tutor'
import { getCurrentProfile } from '../api/path'
import { renderMarkdown } from '../utils/contentPresentation'
import { getStoredUserId } from '../utils/user'
import { platform } from '../stores/platform'
import {
  conversationContext,
  externalSource,
  persistConversation,
  restoreConversation,
} from '../utils/tutorNotebook'

const route = useRoute()
const user = getStoredUserId()
const scope = ref('')
const materialSelected = ref(true)
const pinnedResource = computed(() =>
  materialSelected.value && scope.value && String(route.query.course) === scope.value
    ? Number(route.query.resource_id) || undefined
    : undefined,
)
watch(
  () => route.query.resource_id,
  () => {
    materialSelected.value = true
  },
)
const courses = ref([])
const loadingCourses = ref(false)
const courseError = ref(false)
const profile = ref(null)
const input = ref('')
const turns = ref([])
const active = ref(-1)
const cached = ref([])
const oldMessages = ref([])
const selectedCache = ref(null)
const historyLoading = ref(false)
const historyError = ref('')
const clearing = ref(false)
let revision = ''
let historyController
const busy = ref(false)
const error = ref('')
const feedback = ref('')
const spoken = ref(null)
const questionBox = ref(null)
const composer = ref(null)
let controller
const streamStatus = ref('')
const pendingQuestion = ref('')
const draftAnswer = ref('')
function updateStream(event) {
  if (event.type === 'delta') draftAnswer.value += event.text
  if (event.type === 'status') {
    streamStatus.value =
      {
        retrieving: '正在查找课程资料…',
        retrieved: `已找到 ${event.count || 0} 条课程依据。`,
        generating: '正在生成讲解…',
        local: '正在整理内置讲解…',
      }[event.stage] || ''
  }
}
let utterance
let mounted = true
let pendingRouteDraft = null
const hasRouteContext = computed(() =>
  Boolean(route.query.course || route.query.courseName || route.query.question || route.query.topic),
)
const selected = computed(() => selectedCache.value || turns.value[active.value])
const canSend = computed(
  () =>
    !busy.value &&
    !clearing.value &&
    !historyLoading.value &&
    !historyError.value &&
    !loadingCourses.value &&
    !(courseError.value && hasRouteContext.value) &&
    platform.aiTutorEnabled,
)

function selectTurn(index) {
  selectedCache.value = null
  active.value = index
}

function showCached(turn) {
  selectedCache.value = turn
  active.value = -1
}
const examples = computed(() => {
  if (pinnedResource.value)
    return ['概括这份资料的主要观点', '请用一个例子说明文中的概念', '我可以怎样检验自己的理解？']
  const selected = courses.value.find((entry) => String(entry.id) === scope.value)
  const entry = catalogForCourse(selected)
  const topics = entry?.chapters.flatMap((chapter) => chapter.points.slice(0, 1)).slice(0, 3) || []
  return topics.length
    ? topics.map((point) => '请用例子讲解' + point.name)
    : ['如何开始学习这门课？', '可以帮我梳理一个概念吗？', '怎样检查我是否掌握了它？']
})

function draftKey() {
  return `learnpilot.tutor.draft.${user}.${scope.value || 'all'}`
}

function rememberDraft(value) {
  try {
    if (value) sessionStorage.setItem(draftKey(), value)
    else sessionStorage.removeItem(draftKey())
  } catch {
    /* Private browsing may disable storage. */
  }
}

function editDraft(value) {
  if (hasRouteContext.value && (loadingCourses.value || courseError.value)) {
    // The route's course is unresolved. Saving now would overwrite another scope's draft.
    pendingRouteDraft = { path: route.fullPath, value }
  } else {
    rememberDraft(value)
  }
}

function draftSuggestion(prompt) {
  input.value = prompt
  editDraft(prompt)
  questionBox.value?.focus()
}

function displayTurn(id, question, result) {
  return {
    id,
    question,
    answer: result.answer.replace(/\n#{2,3}\s*参考资料\s*\n[\s\S]*$/i, '').trim() || result.answer,
    evidence: result.evidence || [],
    hints: result.hints,
    next: result.next_action,
    visual: result.visual_aid,
    fallback: result.generation_meta?.fallback_used,
  }
}

function clearCache(course) {
  for (const storage of [sessionStorage, localStorage]) persistConversation(storage, user, course, [])
}

async function restore() {
  controller?.abort()
  controller = null
  busy.value = false
  historyController?.abort()
  const loading = new AbortController()
  historyController = loading
  const course = scope.value
  stopSpeech()
  turns.value = []
  cached.value = []
  oldMessages.value = []
  selectTurn(-1)
  error.value = ''
  feedback.value = ''
  historyError.value = ''
  revision = ''
  historyLoading.value = true
  try {
    const data = await getTutorHistory(course, loading.signal)
    if (!mounted || loading.signal.aborted || course !== scope.value || getStoredUserId() !== user)
      return
    if (data.user_id !== user) throw new Error('登录信息已变化，请重新登录。')
    turns.value = data.items.map((item) => displayTurn(item.id, item.question, item.result))
    revision = data.revision
    if (revision) clearCache(course)
    else {
      const known = new Set(turns.value.map((t) => JSON.stringify([t.question, t.answer])))
      for (const storage of [sessionStorage, localStorage]) {
        for (const turn of restoreConversation(storage, user, course)) {
          const key = JSON.stringify([turn.question, turn.answer])
          if (!known.has(key)) cached.value.push(turn)
          known.add(key)
        }
      }
    }
    oldMessages.value = data.legacy_messages
    selectTurn(turns.value.length - 1)
  } catch (cause) {
    if (!loading.signal.aborted && mounted) historyError.value = cause.message || '学习记录加载失败。'
  } finally {
    if (historyController === loading) historyLoading.value = false
  }
}

function routeQuestion() {
  const { question, topic } = route.query
  if (typeof question === 'string') return question.slice(0, 4000)
  if (typeof topic === 'string' && topic.trim()) return `请用例子讲解“${topic.slice(0, 220)}”。`
  return ''
}

function restoreDraft() {
  try {
    input.value = sessionStorage.getItem(draftKey()) || ''
  } catch {
    input.value = ''
  }
}

watch(
  scope,
  () => {
    restoreDraft()
    restore()
  },
  { immediate: true, flush: 'sync' },
)
function selectRouteCourse() {
  const requested = String(route.query.course || '')
  const topic = String(route.query.topic || '')
  const matchingCatalogs = catalogEntries.value.filter((entry) =>
    entry.chapters.some((chapter) => chapter.points.some((point) => point.name === topic)),
  )
  const name =
    route.query.courseName || (matchingCatalogs.length === 1 ? matchingCatalogs[0].course.name : '')
  const match =
    courses.value.find((course) => String(course.id) === requested) ||
    courses.value.find((course) => course.name === name)
  if (requested || name || topic) scope.value = match ? String(match.id) : ''
  const edited = pendingRouteDraft?.path === route.fullPath
  const value = edited ? pendingRouteDraft.value : routeQuestion()
  pendingRouteDraft = null
  if (edited || value) {
    input.value = value
    rememberDraft(value)
    if (!edited) questionBox.value?.focus()
  }
}
watch(
  () => [route.query.course, route.query.courseName, route.query.question, route.query.topic],
  () => {
    if (!loadingCourses.value) selectRouteCourse()
  },
)
async function loadCourses() {
  void refreshCatalog()
  loadingCourses.value = true
  courseError.value = false
  try {
    courses.value = await getTutorCourses()
    selectRouteCourse()
  } catch {
    courseError.value = true
  } finally {
    loadingCourses.value = false
  }
}
onMounted(() => {
  loadCourses()
  getCurrentProfile()
    .then((result) => {
      profile.value = result.profile
    })
    .catch(() => {})
})

async function send(value, replace = false) {
  const question = value.trim()
  if (!canSend.value || !question || user !== getStoredUserId()) return
  const course = Number(scope.value) || null
  const preceding = replace ? turns.value.slice(0, -1) : turns.value
  busy.value = true
  const sending = new AbortController()
  controller = sending
  streamStatus.value = '正在提交问题…'
  pendingQuestion.value = question
  draftAnswer.value = ''
  error.value = ''
  feedback.value = ''
  stopSpeech()
  try {
    const name = courses.value.find((item) => item.id === course)?.name
    const response = await streamTutor(
      {
        question,
        courseId: course,
        resourceId: pinnedResource.value,
        replaceTurnId: replace ? turns.value.at(-1).id : undefined,
        historyRevision: revision,
        history: conversationContext(preceding),
        profile: name ? { ...profile.value, course: name } : profile.value,
      },
      sending.signal,
      (event) => {
        if (controller === sending && !sending.signal.aborted) updateStream(event)
      },
    )
    if (!mounted || sending.signal.aborted || controller !== sending || getStoredUserId() !== user)
      return
    turns.value = [...preceding, displayTurn(response.turn_id, question, response)].slice(-20)
    selectTurn(turns.value.length - 1)
    if (!replace && input.value.trim() === question) {
      input.value = ''
      rememberDraft('')
    }
    await nextTick()
    composer.value?.previousElementSibling?.lastElementChild?.scrollIntoView({
      block: 'start',
      behavior: 'smooth',
    })
  } catch (cause) {
    if (!mounted || controller !== sending) return
    if (sending.signal.aborted) feedback.value = '已停止回答。'
    else error.value = cause.message || '请求失败，可以重新发送。'
  } finally {
    if (controller === sending) {
      busy.value = false
      controller = null
      draftAnswer.value = ''
    }
  }
}

function stopSpeech() {
  if (utterance) {
    utterance.onend = null
    utterance.onerror = null
    window.speechSynthesis?.cancel()
    utterance = null
  }
  spoken.value = null
}
function speak(turn) {
  if (spoken.value === turn.id) {
    stopSpeech()
    return
  }
  stopSpeech()
  if (!window.speechSynthesis || !window.SpeechSynthesisUtterance) {
    feedback.value = '当前浏览器不支持语音朗读，可复制讲解使用系统朗读功能。'
    return
  }
  utterance = new SpeechSynthesisUtterance(turn.answer.replace(/[#*_`]/g, ''))
  utterance.lang = 'zh-CN'
  utterance.onend = () => {
    spoken.value = null
  }
  utterance.onerror = () => {
    spoken.value = null
    feedback.value = '浏览器无法朗读此回复，请检查系统语音。'
  }
  spoken.value = turn.id
  feedback.value = ''
  window.speechSynthesis.speak(utterance)
}
async function copy(answer) {
  try {
    await navigator.clipboard.writeText(answer)
    feedback.value = '已复制讲解。'
  } catch {
    feedback.value = '浏览器未允许复制，请选中讲解文字后手动复制。'
  }
}
async function clearConversation() {
  if (
    clearing.value ||
    busy.value ||
    !window.confirm('清空当前讨论范围的学习对话？此操作会同步到你的其他设备。')
  )
    return
  stopSpeech()
  clearing.value = true
  const course = scope.value
  try {
    const data = await clearTutorHistory(course)
    clearCache(course)
    if (mounted && course === scope.value) {
      revision = data.revision
      turns.value = []
      oldMessages.value = []
      cached.value = []
      selectTurn(-1)
      feedback.value = '对话已清空。'
      error.value = ''
    }
  } catch (cause) {
    if (mounted && course === scope.value) error.value = cause.message || '对话清空失败。'
  } finally {
    clearing.value = false
  }
}
onBeforeUnmount(() => {
  mounted = false
  historyController?.abort()
  controller?.abort()
  stopSpeech()
})
</script>
<style scoped src="../styles/study-workspace.css"></style>
