<template>
  <main class="route-page">
    <header class="heading">
      <div>
        <h1>学习路径</h1>
        <p>从当前节点继续学习，按自己的节奏记录进度。</p>
      </div>
      <button class="primary" :disabled="busy || !platform.learningPathEnabled" @click="showPlanner">
        <Plus :size="16" />
        新建路径
      </button>
    </header>
    <p v-if="error" class="notice" role="alert">{{ error }}</p>
    <p v-if="!platform.learningPathEnabled" class="notice" role="status">
      路径生成已暂停，已有路径仍可继续学习。
    </p>

    <section v-if="planner" class="panel planner">
      <div class="row">
        <h2>规划新的学习目标</h2>
        <button class="text" @click="planner = false">收起</button>
      </div>
      <form @submit.prevent="generate">
        <label>
          学习课程
          <select v-model="draftCourse" :disabled="planning || busy">
            <option value="">使用当前画像的课程</option>
            <option v-for="course in courses" :key="course.id" :value="course.id">
              {{ course.name }}
            </option>
          </select>
        </label>
        <label>
          学习目标
          <textarea
            ref="goalField"
            v-model="draftGoal"
            rows="3"
            maxlength="4000"
            placeholder="例如，学会用卷积网络识别图像，并能解释模型的预测结果。"
            required
          />
        </label>
        <div class="profile-context">
          <Link2 :size="15" />
          <span>{{ planning ? '正在读取学习画像…' : profile?.course || '学习画像' }}</span>
          <span v-if="profile?.knowledge_level">· {{ levelLabel(profile.knowledge_level) }}</span>
          <RouterLink to="/profile-builder">更新画像</RouterLink>
          <button v-if="planningError" type="button" class="text" @click="loadPlanner">重试</button>
        </div>
        <p v-if="planningError" class="notice" role="alert">{{ planningError }}</p>
        <div class="actions">
          <button
            class="primary"
            :disabled="
              busy || planning || !profile || !draftGoal.trim() || !platform.learningPathEnabled
            "
          >
            {{ busy ? '正在生成…' : '生成学习路径' }}
            <ArrowRight :size="15" />
          </button>
          <button
            v-if="recommendations.length && platform.resourceRecommendEnabled"
            type="button"
            class="secondary"
            @click="showIdeas = !showIdeas"
          >
            推荐目标
          </button>
        </div>
        <div v-if="showIdeas && platform.resourceRecommendEnabled" class="ideas">
          <button v-for="item in recommendations" :key="item.title" type="button" @click="useIdea(item)">
            <strong>{{ item.title }}</strong>
            <span>{{ item.description }}</span>
            <small>使用此目标 →</small>
          </button>
        </div>
      </form>
    </section>

    <p v-if="loading" class="loading" role="status">正在读取学习路径…</p>
    <div v-else-if="path" class="layout">
      <div class="main-column">
        <section class="panel route-summary">
          <div class="row">
            <span class="course">
              <BookOpen :size="15" />
              {{ courseName || '个人学习路径' }}
            </span>
            <button class="text" :disabled="busy" @click="toggleEdit">
              <PencilLine :size="14" />
              编辑
            </button>
          </div>
          <form v-if="editing" class="edit" @submit.prevent="saveEdit">
            <label>
              路径名称
              <input v-model="editTitle" maxlength="200" required />
            </label>
            <label>
              学习目标
              <textarea v-model="editGoal" rows="2" maxlength="4000" required />
            </label>
            <div class="actions">
              <button class="primary" :disabled="busy || !editTitle.trim() || !editGoal.trim()">
                保存
              </button>
              <button class="secondary" type="button" @click="editing = false">取消</button>
            </div>
          </form>
          <template v-else>
            <h2>{{ path.title }}</h2>
            <p v-if="path.goal">{{ path.goal }}</p>
          </template>
          <div class="progress-top">
            <strong>{{ percent }}%</strong>
            <span>{{ completedCount }} / {{ path.steps.length }} 个节点已完成</span>
          </div>
          <progress :value="percent" max="100" aria-label="路径完成度"></progress>
          <div class="summary-note">
            <Clock3 :size="14" />
            <span>{{ path.duration || '时长待定' }}</span>
            <span v-if="nextStep">下一步 · {{ nextStep.title }}</span>
            <span v-else-if="path.steps.length">所有节点已完成</span>
          </div>
        </section>
        <section class="panel timeline-panel">
          <div class="row">
            <h2>学习节点</h2>
            <span v-if="path.steps.length" class="muted">按学习顺序排列</span>
          </div>
          <p v-if="!path.steps.length" class="muted">这条路径还没有节点，可以新建学习路径。</p>
          <ol v-else class="timeline">
            <li
              v-for="(step, i) in path.steps"
              :key="step.id"
              :class="{ selected: step.id === selectedId, done: step.status === 'completed' }"
            >
              <button class="node" :aria-expanded="step.id === selectedId" @click="selectNode(step)">
                <span class="marker">
                  <Check v-if="step.status === 'completed'" :size="15" />
                  <template v-else>{{ i + 1 }}</template>
                </span>
                <span class="node-name">
                  <strong>{{ step.title }}</strong>
                  <small>{{ step.duration || '时长待定' }} · {{ step.statusLabel }}</small>
                </span>
                <ChevronDown class="chevron" :size="17" />
              </button>
              <div v-if="step.id === selectedId" class="node-content">
                <p v-if="step.description">{{ step.description }}</p>
                <p v-if="step.short && step.short !== step.description" class="node-goal">
                  {{ step.short }}
                </p>
                <div class="actions">
                  <button
                    v-if="step.status !== 'completed'"
                    class="primary"
                    :disabled="busy"
                    @click="updateStep(step, step.status === 'in_progress')"
                  >
                    <Check v-if="step.status === 'in_progress'" :size="16" />
                    <Play v-else :size="15" />
                    {{ busy ? '保存中…' : step.status === 'in_progress' ? '标记完成' : '开始学习' }}
                  </button>
                  <button v-else class="secondary" :disabled="busy" @click="updateStep(step, false)">
                    重新学习
                  </button>
                  <button
                    v-if="platform.resourceRecommendEnabled"
                    class="secondary"
                    @click="openMaterials(step)"
                  >
                    <LibraryBig :size="15" />
                    学习资料
                  </button>
                  <RouterLink
                    v-else
                    class="secondary"
                    :to="{ name: 'resources', query: { course: path.courseId || undefined } }"
                  >
                    <LibraryBig :size="15" />
                    浏览资料库
                  </RouterLink>
                  <RouterLink
                    v-if="platform.aiTutorEnabled"
                    class="secondary"
                    :to="{
                      name: 'aiTutor',
                      query: { topic: step.title, course: path.courseId || undefined },
                    }"
                  >
                    <MessagesSquare :size="15" />
                    向导师提问
                  </RouterLink>
                </div>
                <div
                  v-if="materialNode === step.id && platform.resourceRecommendEnabled"
                  class="materials"
                >
                  <p v-if="resourceStates[step.id]?.loading" role="status">正在查找资料…</p>
                  <p v-else-if="resourceStates[step.id]?.error" class="notice" role="alert">
                    {{ resourceStates[step.id].error }}
                    <button class="text" @click="openMaterials(step, true)">重试</button>
                  </p>
                  <template v-else>
                    <a
                      v-for="item in resourceRows(step)"
                      :key="item.id || item.title"
                      :href="materialUrl(item)"
                      :target="isExternal(item) ? '_blank' : undefined"
                      rel="noopener noreferrer"
                      @click="openMaterial($event, item)"
                    >
                      <span>{{ item.title }}</span>
                      <small>{{ typeLabel(item.type || item.resource_type) }} ↗</small>
                    </a>
                    <p v-if="!resourceRows(step).length">该节点暂时没有配套资料。</p>
                    <RouterLink
                      :to="{
                        name: 'resources',
                        query: { keyword: step.title, course: path.courseId || undefined },
                      }"
                    >
                      进入资源库 →
                    </RouterLink>
                  </template>
                </div>
              </div>
            </li>
          </ol>
        </section>
      </div>
      <aside class="side">
        <section class="checkpoint">
          <span class="emblem"><ListChecks :size="25" :stroke-width="1.6" /></span>
          <h2>阶段测评</h2>
          <p>根据这条路径练习，查看错题与知识点变化。</p>
          <RouterLink
            class="checkpoint-link"
            :to="{ name: 'evaluation', query: { path_id: path.pathId } }"
            @click="setCurrentPathId(path.pathId)"
          >
            进入测评
            <ArrowRight :size="16" />
          </RouterLink>
        </section>
        <section class="panel feedback">
          <h3>路径反馈</h3>
          <p v-if="feedbackSent" role="status">反馈已提交。</p>
          <form v-else @submit.prevent="sendFeedback">
            <fieldset>
              <legend>这条路径适合你吗？</legend>
              <label v-for="n in 5" :key="n" class="rating">
                <input v-model="rating" type="radio" name="rating" :value="n" :aria-label="n + '分'" />
                <span>{{ n }}</span>
              </label>
            </fieldset>
            <label>
              补充建议（选填）
              <textarea v-model="comment" rows="2" />
            </label>
            <button class="secondary" :disabled="!rating || busy">提交反馈</button>
          </form>
        </section>
      </aside>
    </div>
    <div v-else-if="!planner && !loading" class="panel empty">
      <Route :size="28" :stroke-width="1.5" />
      <h2>{{ history.length ? '选择学习路径' : '还没有学习路径' }}</h2>
      <p>
        {{
          history.length
            ? '从历史记录中打开一条路径，继续上次的进度。'
            : '从一门课程和一个目标开始规划。'
        }}
      </p>
      <button
        v-if="!history.length && platform.learningPathEnabled"
        class="primary"
        @click="showPlanner"
      >
        新建路径
      </button>
    </div>

    <section class="panel archive">
      <div class="row">
        <h2>路径记录</h2>
        <small>{{ history.length }} 条</small>
      </div>
      <p v-if="!loading && !history.length" class="muted">生成后的路径会保存在这里。</p>
      <div v-for="item in history" :key="item.pathId" class="history-item">
        <button class="history-open" :disabled="busy || loading" @click="openPath(item.pathId)">
          <strong>{{ item.title }}</strong>
          <small>
            {{ [item.course, item.statusLabel, item.progress + '%'].filter(Boolean).join(' · ') }}
          </small>
        </button>
        <span v-if="String(path?.pathId) === item.pathId" class="current">当前</span>
        <button
          class="icon"
          :disabled="busy || loading"
          :aria-label="'删除路径 ' + item.title"
          @click="remove(item)"
        >
          <Trash2 :size="16" />
        </button>
      </div>
      <button v-if="listError" class="secondary" @click="initialize">重试读取记录</button>
    </section>
  </main>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import {
  ArrowRight,
  BookOpen,
  Check,
  ChevronDown,
  Clock3,
  LibraryBig,
  Link2,
  ListChecks,
  MessagesSquare,
  PencilLine,
  Play,
  Plus,
  Route,
  Trash2,
} from 'lucide-vue-next'
import {
  getCurrentProfile,
  getUserPathList,
  getLearningPathDetail,
  generateLearningPath,
  updatePathProgress,
  deleteLearningPath,
  getNodeResources,
  submitPathFeedback,
  getRecommendedPaths,
  editLearningPath,
} from '@/api/path'
import { getCourses } from '@/api/resource'
import { adaptPathResponse, adaptPathListResponse, normalizePathStatus } from '@/utils/path'
import { normalizeProfileResult } from '@/utils/profile'
import { getCurrentPathId, setCurrentPathId, clearCurrentPathId } from '@/utils/pathSession'
import { platform } from '@/stores/platform'

const router = useRouter()
const route = useRoute()
let disposed = false
onBeforeUnmount(() => {
  disposed = true
})
const history = ref([]),
  path = ref(null),
  selectedId = ref(null),
  error = ref(''),
  listError = ref(false)
const loading = ref(true),
  busy = ref(false),
  planner = ref(false),
  planning = ref(false),
  planningError = ref('')
const profile = ref(null),
  courses = ref([]),
  recommendations = ref([]),
  showIdeas = ref(false),
  goalField = ref(null)
const draftGoal = ref(''),
  draftCourse = ref(''),
  editing = ref(false),
  editTitle = ref(''),
  editGoal = ref('')
const materialNode = ref(null),
  resourceStates = ref({}),
  rating = ref(0),
  comment = ref(''),
  feedbackSent = ref(false)
const current = computed(() => history.value.find((item) => item.pathId === String(path.value?.pathId)))
const courseName = computed(() => current.value?.course || '')
const completedCount = computed(
  () => path.value?.steps.filter((step) => step.status === 'completed').length || 0,
)
const percent = computed(() =>
  path.value?.steps.length ? Math.round((completedCount.value * 100) / path.value.steps.length) : 0,
)
const nextStep = computed(
  () =>
    path.value?.steps.find((step) => step.status === 'in_progress') ||
    path.value?.steps.find((step) => step.status !== 'completed'),
)
const levelLabel = (value) =>
  ({ beginner: '入门', foundation: '基础', intermediate: '进阶', advanced: '高级' })[value] || value
const typeLabel = (value) =>
  ({
    document: '文档',
    text: '阅读',
    lecture: '讲义',
    exercise: '练习',
    video: '视频',
    link: '链接',
    code: '代码',
    lab: '实验',
  })[value] ||
  value ||
  '资料'

function install(data) {
  path.value = adaptPathResponse(data)
  path.value.courseId ||= current.value?.courseId
  selectedId.value = nextStep.value?.id || path.value.steps[0]?.id
  editing.value = false
  materialNode.value = null
  rating.value = 0
  comment.value = ''
  feedbackSent.value = false
  setCurrentPathId(path.value.pathId)
}
async function openPath(id) {
  if (busy.value) return
  if (String(path.value?.pathId) === String(id)) {
    document.querySelector('.route-summary')?.scrollIntoView({ block: 'start' })
    return
  }
  loading.value = true
  error.value = ''
  try {
    const detail = await getLearningPathDetail({ pathId: id })
    if (disposed) return
    install(detail)
    planner.value = false
  } catch (cause) {
    error.value = cause.message
  } finally {
    loading.value = false
  }
}
async function initialize() {
  loading.value = true
  error.value = ''
  listError.value = false
  try {
    const listing = await getUserPathList()
    if (disposed) return
    history.value = adaptPathListResponse(listing).items
    const requestedCourse = String(route.query.courseName || '')
    const requestedId = Number(route.query.course)
    const candidates = requestedId
      ? history.value.filter((item) => Number(item.courseId) === requestedId)
      : requestedCourse
        ? history.value.filter((item) => item.course === requestedCourse)
        : history.value
    const active =
      candidates.find((item) => item.pathId === String(route.query.path_id)) ||
      candidates.find((item) => item.pathId === String(getCurrentPathId())) ||
      candidates.find((item) => item.status === 'active') ||
      candidates[0]
    if (active) await openPath(active.pathId)
    else if (platform.learningPathEnabled) await showPlanner()
  } catch (cause) {
    error.value = cause.message
    listError.value = true
  } finally {
    loading.value = false
  }
}
async function loadPlanner() {
  planning.value = true
  planningError.value = ''
  const [user, catalog, ideas] = await Promise.allSettled([
    getCurrentProfile(),
    getCourses(),
    platform.resourceRecommendEnabled ? getRecommendedPaths() : Promise.resolve({ items: [] }),
  ])
  if (user.status === 'fulfilled') profile.value = normalizeProfileResult(user.value)
  if (catalog.status === 'fulfilled') courses.value = catalog.value
  if (ideas.status === 'fulfilled') recommendations.value = ideas.value.items || []
  const failed = [user, catalog, ideas].find((item) => item.status === 'rejected')
  if (failed) planningError.value = failed.reason.message
  const requested = courses.value.find((c) =>
    route.query.course ? c.id === Number(route.query.course) : c.name === route.query.courseName,
  )
  if (requested) draftCourse.value = requested.id
  else if (!draftCourse.value)
    draftCourse.value = courses.value.find((c) => c.name === profile.value?.course)?.id || ''
  if (!draftGoal.value && (!requested || requested.name === profile.value?.course)) {
    draftGoal.value = profile.value?.goalText || ''
  }
  planning.value = false
}
async function showPlanner() {
  planner.value = true
  error.value = ''
  if (!planning.value && (!profile.value || planningError.value)) await loadPlanner()
  await nextTick()
  goalField.value?.focus()
}
function useIdea(item) {
  draftGoal.value = item.description || item.title
  const course = courses.value.find((entry) => entry.name === item.course)
  if (course) draftCourse.value = course.id
  showIdeas.value = false
  goalField.value?.focus()
}
async function generate() {
  if (busy.value || !platform.learningPathEnabled || !profile.value || !draftGoal.value.trim()) return
  busy.value = true
  error.value = ''
  try {
    const selected = courses.value.find((entry) => entry.id === draftCourse.value)
    const course = selected?.name || profile.value.course
    const response = await generateLearningPath(
      draftGoal.value.trim(),
      { ...profile.value, course },
      selected?.id,
    )
    if (disposed) return
    install(response)
    history.value.unshift({
      pathId: String(path.value.pathId),
      course,
      courseId: path.value.courseId,
      title: path.value.title,
      goal: path.value.goal,
      status: 'active',
      statusLabel: '学习中',
      progress: 0,
    })
    planner.value = false
  } catch (cause) {
    error.value = cause.message
  } finally {
    busy.value = false
  }
}
function selectNode(step) {
  selectedId.value = step.id
  materialNode.value = null
}
async function updateStep(step, completed) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    const data = await updatePathProgress({ pathId: path.value.pathId, nodeId: step.id, completed })
    const status = normalizePathStatus(data.completed ? 'completed' : 'in_progress')
    step.status = status.value
    step.statusLabel = status.label
    if (current.value)
      Object.assign(current.value, {
        progress: data.progress,
        status: data.progress === 100 ? 'completed' : 'active',
        statusLabel: data.progress === 100 ? '已完成' : '学习中',
      })
    if (completed && nextStep.value) selectNode(nextStep.value)
  } catch (cause) {
    error.value = cause.message
  } finally {
    busy.value = false
  }
}
function toggleEdit() {
  editTitle.value = path.value.title
  editGoal.value = path.value.goal
  editing.value = !editing.value
}
async function saveEdit() {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    const saved = await editLearningPath(path.value.pathId, {
      title: editTitle.value,
      goal: editGoal.value,
    })
    Object.assign(path.value, { title: saved.title, goal: saved.goal })
    if (current.value) Object.assign(current.value, { title: saved.title, goal: saved.goal })
    editing.value = false
  } catch (cause) {
    error.value = cause.message
  } finally {
    busy.value = false
  }
}
async function remove(item) {
  if (busy.value || !window.confirm('删除“' + item.title + '”及其学习记录入口？')) return
  busy.value = true
  error.value = ''
  let nextId
  try {
    await deleteLearningPath({ pathId: item.pathId })
    history.value = history.value.filter((row) => row.pathId !== item.pathId)
    if (String(path.value?.pathId) === item.pathId) {
      path.value = null
      clearCurrentPathId()
      nextId = history.value.find((row) => row.status === 'active')?.pathId || history.value[0]?.pathId
    }
  } catch (cause) {
    error.value = cause.message
  } finally {
    busy.value = false
  }
  if (nextId) await openPath(nextId)
}
async function sendFeedback() {
  if (busy.value || !rating.value) return
  busy.value = true
  error.value = ''
  try {
    await submitPathFeedback({
      pathId: path.value.pathId,
      rating: rating.value,
      comment: comment.value.trim(),
    })
    feedbackSent.value = true
  } catch (cause) {
    error.value = cause.message
  } finally {
    busy.value = false
  }
}
async function openMaterials(step, retry = false) {
  if (materialNode.value === step.id && !retry) {
    materialNode.value = null
    return
  }
  materialNode.value = step.id
  if (resourceStates.value[step.id] && !retry) return
  resourceStates.value[step.id] = { loading: true }
  try {
    resourceStates.value[step.id] = { items: (await getNodeResources({ nodeId: step.id })).items || [] }
  } catch (cause) {
    resourceStates.value[step.id] = { error: cause.message }
  }
}
function resourceRows(step) {
  const rows = [...(step.stepResources || []), ...(resourceStates.value[step.id]?.items || [])]
  return [...new Map(rows.map((row) => [row.url || row.title, row])).values()]
}
function isExternal(item) {
  return /^https?:\/\//i.test(item.url || '')
}
function materialRoute(item) {
  const id = String(item.url || '').match(/^\/resources\/(\d+)/)?.[1] || item.id
  const query = Number(id) > 0 ? { open: id } : { keyword: item.title }
  if (item.course_id) query.course = item.course_id
  return { name: 'resources', query }
}
function materialUrl(item) {
  return isExternal(item) ? item.url : router.resolve(materialRoute(item)).href
}
function openMaterial(event, item) {
  if (isExternal(item) || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return
  event.preventDefault()
  router.push(materialRoute(item))
}
onMounted(initialize)
</script>

<style scoped>
.route-page {
  max-width: 1200px;
  margin: 0 auto;
  padding: clamp(26px, 5vw, 60px) clamp(16px, 4vw, 48px) 70px;
  color: var(--text-primary);
}
.heading,
.row,
.node,
.progress-top,
.summary-note,
.actions,
.course,
.profile-context,
.history-item,
.checkpoint-link {
  display: flex;
  align-items: center;
  gap: 10px;
}
.heading,
.row,
.progress-top,
.checkpoint-link {
  justify-content: space-between;
}
.heading {
  align-items: end;
  padding-bottom: 24px;
  margin-bottom: 24px;
  border-bottom: 1px solid var(--border-default);
}
.route-page h1,
.route-page h2,
.route-page h3,
.route-page p {
  margin: 0;
}
.route-page h1 {
  font: 650 clamp(34px, 4.5vw, 52px)/1.18 var(--font-display);
  letter-spacing: -0.045em;
}
.route-page h2 {
  font-size: clamp(20px, 2.5vw, 28px);
  line-height: 1.45;
  font-weight: 650;
  letter-spacing: -0.025em;
}
.route-page h3 {
  font-size: 18px;
}
.route-page p {
  line-height: 1.75;
  color: var(--text-secondary);
}
.heading p,
.empty p {
  margin-top: 8px;
}
.route-page button,
.route-page input,
.route-page textarea,
.route-page select {
  font: inherit;
}
.route-page button {
  cursor: pointer;
}
.route-page button:disabled {
  opacity: 0.5;
  cursor: default;
}
.route-page :focus-visible,
.rating input:focus-visible + span {
  outline: 3px solid #bd881b;
  outline-offset: 3px;
}
.primary,
.secondary,
.text,
.checkpoint-link,
.icon {
  display: inline-flex;
  justify-content: center;
  align-items: center;
  gap: 7px;
  font-size: 14px;
  line-height: 1.5;
  text-decoration: none;
}
.primary,
.secondary {
  padding: 9px 14px;
  border-radius: 8px;
  width: fit-content;
}
.primary {
  background: var(--accent-hover);
  color: #fff;
  border: 1px solid var(--accent-hover);
}
.secondary,
.icon {
  background: #fffefa;
  border: 1px solid var(--border-strong);
  color: var(--accent-hover);
}
.text {
  color: var(--accent-hover);
  border: 0;
  background: transparent;
  padding: 3px 0;
}
.layout {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(240px, 29%);
  gap: 20px;
  align-items: start;
}
.main-column,
.side {
  display: grid;
  gap: 18px;
}
.panel,
.checkpoint {
  background: #fffefa;
  border: 1px solid var(--border-default);
  border-radius: 16px;
  min-width: 0;
  padding: clamp(18px, 2.8vw, 30px);
}
.route-summary,
.node {
  scroll-margin-top: 80px;
}
.route-summary h2 {
  margin: 14px 0 4px;
}
.route-summary .course {
  color: var(--accent-hover);
  font-size: 13px;
  font-weight: 620;
}
.progress-top {
  margin: 22px 0 6px;
  align-items: end;
  color: var(--text-secondary);
  font-size: 13px;
}
.progress-top strong {
  color: var(--accent-hover);
  font-weight: 620;
  font-size: 30px;
  font-variant-numeric: tabular-nums;
  line-height: 1;
}
.route-page progress {
  display: block;
  width: 100%;
  height: 6px;
  border: 0;
  background: #dce7db;
  border-radius: 20px;
  overflow: hidden;
  accent-color: var(--accent-hover);
}
.route-page progress::-webkit-progress-bar {
  background: #dce7db;
}
.route-page progress::-webkit-progress-value {
  background: var(--accent-hover);
}
.summary-note {
  flex-wrap: wrap;
  margin-top: 12px;
  gap: 5px;
  color: var(--text-secondary);
  font-size: 12px;
}
.summary-note span + span {
  border-left: 1px solid var(--border-strong);
  margin-left: 7px;
  padding-left: 11px;
}
.timeline {
  list-style: none;
  padding: 0;
  margin: 18px 0 0;
}
.timeline li {
  position: relative;
}
.timeline li:not(:last-child)::before {
  content: '';
  position: absolute;
  left: 14px;
  top: 39px;
  bottom: -10px;
  width: 2px;
  background: #d9e2d7;
}
.node {
  position: relative;
  width: 100%;
  text-align: left;
  border: 0;
  background: transparent;
  padding: 11px 0;
  color: var(--text-primary);
}
.marker {
  border: 1px solid #b9c9bc;
  background: #fafbf7;
  color: var(--text-secondary);
  width: 30px;
  height: 30px;
  display: grid;
  place-items: center;
  border-radius: 50%;
  font: 500 13px var(--font-mono);
  flex-shrink: 0;
}
.selected .marker,
.done .marker {
  color: #fff;
  background: var(--accent-hover);
  border-color: var(--accent-hover);
}
.node-name,
.history-open,
.ideas button {
  display: grid;
  gap: 4px;
}
.chevron {
  margin-left: auto;
  color: var(--text-secondary);
  transition: transform 0.15s;
}
.selected .chevron {
  transform: rotate(180deg);
}
.route-page small,
.route-page .muted {
  color: var(--text-secondary);
  font-size: 13px;
}
.node-content {
  margin: 0 0 12px 40px;
  background: #f2f5ed;
  padding: 16px;
  border-radius: 9px;
}
.node-content .node-goal {
  margin-top: 7px;
  font-size: 14px;
}
.actions,
.profile-context {
  flex-wrap: wrap;
}
.node-content .actions {
  margin-top: 14px;
  gap: 7px;
}
.node-content .secondary,
.node-content .primary {
  font-size: 13px;
  padding: 7px 10px;
}
.checkpoint {
  background: #174e44;
  color: #fff;
  border-color: #174e44;
}
.emblem {
  display: grid;
  place-items: center;
  background: #e6c77d;
  color: #29483d;
  width: 43px;
  height: 43px;
  border-radius: 11px;
  margin-bottom: 18px;
}
.checkpoint p {
  color: #deebe1;
  margin: 8px 0 16px;
}
.checkpoint-link {
  width: fit-content;
  color: #fff;
  font-weight: 620;
}
.planner,
.empty {
  margin-bottom: 18px;
}
.planner form,
.edit,
.feedback form {
  display: grid;
  gap: 13px;
  margin-top: 16px;
}
.route-page form > label {
  display: grid;
  gap: 5px;
  font-size: 14px;
  font-weight: 600;
}
.route-page textarea,
.route-page select,
.route-page form input:not([type='radio']) {
  background: white;
  border: 1px solid var(--border-strong);
  border-radius: 8px;
  color: var(--text-primary);
  padding: 10px;
  width: 100%;
}
.route-page textarea {
  resize: vertical;
  line-height: 1.6;
}
.route-page fieldset {
  padding: 0;
  margin: 0;
  border: 0;
}
.feedback legend,
.profile-context {
  color: var(--text-secondary);
  font-size: 13px;
}
.feedback legend {
  margin-bottom: 8px;
}
.rating {
  display: inline-block;
  position: relative;
  cursor: pointer;
  margin-right: 5px;
}
.rating input {
  position: absolute;
  opacity: 0;
  width: 1px;
  height: 1px;
}
.rating span {
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  border: 1px solid var(--border-default);
  border-radius: 8px;
}
.rating input:checked + span {
  background: var(--accent-hover);
  color: #fff;
}
.materials,
.ideas {
  margin-top: 14px;
  border-top: 1px solid var(--border-default);
  padding-top: 7px;
}
.materials a,
.ideas button {
  padding: 9px 0;
  color: var(--accent-hover);
}
.materials a {
  display: flex;
  gap: 12px;
  justify-content: space-between;
  text-decoration: none;
}
.ideas button {
  width: 100%;
  text-align: left;
  border: 0;
  background: transparent;
}
.archive {
  margin-top: 22px;
}
.history-item {
  padding: 12px 0;
  border-bottom: 1px solid var(--border-default);
}
.history-item:last-child {
  border: 0;
  padding-bottom: 0;
}
.history-open {
  flex: 1;
  padding: 4px 0;
  color: var(--text-primary);
  border: 0;
  background: transparent;
  text-align: left;
}
.icon {
  border-radius: 7px;
  padding: 7px;
}
.current {
  color: var(--accent-hover);
  font-size: 12px;
  background: var(--accent-soft);
  border-radius: 5px;
  padding: 3px 8px;
}
.empty .primary {
  margin-top: 13px;
}
.route-page .notice {
  margin: 6px 0 16px;
  padding: 10px 14px;
  border-radius: 8px;
  background: #fff0df;
  color: #794512;
}
.route-page .loading {
  padding: 22px 0;
}
@media (max-width: 800px) {
  .layout {
    grid-template-columns: 1fr;
  }
  .side {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
@media (max-width: 540px) {
  .side {
    grid-template-columns: 1fr;
  }
  .heading {
    align-items: start;
  }
  .heading .primary {
    white-space: nowrap;
  }
  .timeline-panel {
    padding: 16px;
  }
  .node-content {
    margin-left: 25px;
    padding: 12px;
  }
}
</style>
