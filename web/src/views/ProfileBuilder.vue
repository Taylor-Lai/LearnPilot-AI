<template>
  <main class="profile-workspace">
    <header>
      <h1>我的学习画像</h1>
      <p>记录你的学习目标和偏好，结合练习记录安排下一步。</p>
    </header>
    <p v-if="error" class="notice" role="alert">{{ error }}</p>
    <p v-if="initializing" role="status">正在读取画像…</p>
    <div v-else class="profile-columns">
      <section class="panel questionnaire">
        <template v-if="editing && !platform.profileBuilderEnabled">
          <h2>画像问卷已暂停</h2><p>管理员重新开放后，可以继续填写。</p>
        </template>
        <template v-else-if="editing">
          <h2>学习问卷</h2>
          <template v-if="question">
            <p class="muted">第 {{ step + 1 }} 题，共 {{ questions.length }} 题</p>
            <progress :value="step" :max="questions.length" aria-label="已完成的题数"></progress>
            <form @submit.prevent="next">
              <label :for="question.id">{{ question.question }}</label>
              <select v-if="question.options" :id="question.id" v-model="input" :disabled="busy">
                <option value="">请选择</option>
                <option v-for="option in question.options" :key="option" :value="option">{{ labels[option] || option }}</option>
              </select>
              <textarea v-else :id="question.id" v-model="input" :disabled="busy" rows="3" maxlength="2000"></textarea>
              <div class="actions">
                <button v-if="step" type="button" class="secondary" :disabled="busy" @click="back">上一题</button>
                <button type="submit" :disabled="busy || !input.trim()">{{ busy ? '保存中…' : step + 1 === questions.length ? '生成画像' : '下一题' }}</button>
              </div>
            </form>
          </template>
          <button v-else-if="!initializing" @click="initialize">重新加载问卷</button>
          <p v-if="!signedIn" class="muted">访客答卷仅在当前标签页保留。登录后可以保存到自己的账户。</p>
        </template>
        <template v-else>
          <h2>{{ signedIn ? '我的目标与偏好' : '我的访客画像' }}</h2>
          <dl class="facts">
            <template v-for="field in facts" :key="field[0]"><dt>{{ field[0] }}</dt><dd>{{ field[1] }}</dd></template>
          </dl>
          <div class="actions">
            <RouterLink v-if="signedIn" class="action" to="/learning-path">打开学习路径</RouterLink>
            <RouterLink v-else-if="platform.profileBuilderEnabled" class="action" :to="{name: 'login', query: { redirect: '/profile-builder?import=guest' }}">登录并保存画像</RouterLink>
            <button v-if="platform.profileBuilderEnabled" class="secondary" @click="restart">重新填写</button>
          </div>
        </template>
      </section>
      <section class="panel evidence" aria-label="学习记录">
        <h2>学习记录</h2>
        <p v-if="!signedIn" class="muted">登录后，已提交的测评和路径进度会显示在这里。</p>
        <template v-else>
          <h3>知识点练习正确率</h3>
          <div v-if="dashboard.knowledge?.length" class="scores">
            <div v-for="point in dashboard.knowledge" :key="point.name">
              <span>{{ point.name }}</span><strong>{{ point.value }}%</strong>
              <progress :value="point.value" max="100" :aria-label="point.name + '正确率'"></progress>
              <small>累计 {{ point.attempts }} 次作答</small>
            </div>
          </div>
          <p v-else>尚无可计分的知识点记录。<RouterLink to="/evaluation">开始测评</RouterLink></p>
          <h3>最近一条路径的完成度</h3>
          <template v-if="dashboard.goal?.progress != null">
            <strong>{{ dashboard.goal.progress }}%</strong>
            <progress :value="dashboard.goal.progress" max="100" aria-label="最近路径的完成度"></progress>
          </template>
          <p v-else>生成学习路径并完成节点后可查看进度。</p>
          <h3>近七天答题记录</h3>
          <ul v-if="dashboard.engagement?.length"><li v-for="item in dashboard.engagement" :key="item.day">{{ item.day }} · {{ item.value }} 次作答</li></ul>
          <p v-else>近七天还没有答题记录。</p>
          <template v-if="dashboard.feedback?.analysis"><h3>最近一次测评反馈</h3><p>{{ dashboard.feedback.analysis }}</p></template>
        </template>
      </section>
    </div>
  </main>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { generateProfile, getProfileQuestions, sendProfileAnswer } from '@/api/builder'
import { getCurrentProfile } from '@/api/path'
import { getStoredUserId } from '@/utils/user'
import { platform } from '@/stores/platform'

const route = useRoute()
const router = useRouter()
const labels = { beginner: '入门', foundation: '基础', intermediate: '进阶', advanced: '熟练' }
const owner = () => localStorage.getItem('token') ? getStoredUserId() : null
const storageKey = (id) => 'learning-profile-draft:' + (id ?? 'guest')
const account = ref(owner())
const signedIn = computed(() => account.value != null)
const questions = ref([])
const answers = ref([])
const step = ref(0)
const input = ref('')
const session = ref('')
const profile = ref({})
const dashboard = ref({})
const error = ref('')
const editing = ref(true)
const initializing = ref(true)
const busy = ref(false)
const question = computed(() => questions.value[step.value])
const facts = computed(() => [
  ['专业', profile.value.major], ['年级', profile.value.grade], ['课程', profile.value.course],
  ['学习目标', profile.value.goal], ['想加强的知识点', profile.value.weak_points?.join('、')],
  ['学习偏好', profile.value.preference], ['学习方式', profile.value.cognitive_style],
  ['自评基础', labels[profile.value.knowledge_level] || profile.value.knowledge_level],
].filter(([, value]) => value))

function newSession() {
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), byte => byte.toString(16).padStart(2, '0')).join('')
}
function readDraft(id) {
  try { return JSON.parse(sessionStorage.getItem(storageKey(id)) || 'null') }
  catch { return null }
}
function persist() {
  sessionStorage.setItem(storageKey(account.value), JSON.stringify({
    answers: answers.value, step: step.value, session: session.value,
    preview: !signedIn.value && !editing.value ? profile.value : null,
  }))
}
function restart() {
  editing.value = true
  step.value = 0
  session.value = newSession()
  input.value = ''
  answers.value = []
  error.value = ''
  persist()
}
function back() {
  step.value--
  input.value = answers.value[step.value]?.answer || ''
  persist()
}

let loadId = 0
async function initialize() {
  const id = ++loadId
  account.value = owner()
  const importing = signedIn.value && route.query.import === 'guest'
  const draft = readDraft(importing ? null : account.value)
  error.value = ''
  busy.value = false
  initializing.value = true
  profile.value = {}
  dashboard.value = {}
  questions.value = []
  editing.value = true
  session.value = draft?.session || newSession()
  answers.value = Array.isArray(draft?.answers) ? draft.answers : []
  step.value = Number(draft?.step) || 0
  try {
    const [list, current] = await Promise.all([getProfileQuestions(), signedIn.value ? getCurrentProfile() : null])
    if (loadId !== id) return
    questions.value = list.questions || []
    step.value = Math.max(0, Math.min(step.value, questions.value.length - 1))
    input.value = answers.value[step.value]?.answer || ''
    profile.value = current?.profile || draft?.preview || {}
    dashboard.value = current?.dashboard || {}
    if (importing && draft?.preview && answers.value.length) {
      const result = await generateProfile({ session_id: session.value, answers: answers.value })
      if (loadId !== id) return
      profile.value = result.profile
      dashboard.value = result.dashboard
      sessionStorage.removeItem(storageKey(null))
      sessionStorage.removeItem(storageKey(account.value))
      await router.replace({name: 'profileBuilder'})
      editing.value = false
    } else {
      editing.value = draft ? !draft.preview : !facts.value.length
    }
  } catch (err) {
    if (loadId === id) error.value = '读取画像失败。' + err.message
  } finally {
    if (loadId === id) initializing.value = false
  }
}
async function next() {
  if (busy.value || !question.value || !input.value.trim()) return
  const id = loadId
  const answer = { question_id: question.value.id, question: question.value.question, answer: input.value.trim() }
  answers.value[step.value] = answer
  persist()
  busy.value = true
  error.value = ''
  try {
    const result = await sendProfileAnswer({ ...answer, session_id: session.value })
    if (loadId !== id) return
    session.value = result.session_id
    persist()
    if (step.value < questions.value.length - 1) {
      step.value++
      input.value = answers.value[step.value]?.answer || ''
      persist()
    } else {
      const saved = await generateProfile({ session_id: session.value, answers: answers.value })
      if (loadId !== id) return
      profile.value = saved.profile
      dashboard.value = saved.dashboard
      editing.value = false
      if (signedIn.value) sessionStorage.removeItem(storageKey(account.value))
      else persist()
    }
  } catch (err) {
    if (loadId === id) error.value = '未能保存，请重试。' + err.message
  } finally {
    if (loadId === id) busy.value = false
  }
}
function accountChanged() { if (owner() !== account.value) initialize() }
onMounted(() => {
  window.addEventListener('userInfoUpdated', accountChanged)
  window.addEventListener('storage', accountChanged)
  initialize()
})
onUnmounted(() => {
  ++loadId
  window.removeEventListener('userInfoUpdated', accountChanged)
  window.removeEventListener('storage', accountChanged)
})
</script>

<style scoped>
.profile-workspace { max-width: 1080px; margin: auto; padding: 32px 24px 64px; color: var(--text-primary); }
header { margin-bottom: 28px; } h1 { font-size: clamp(1.8rem, 5vw, 2.7rem); margin: 0 0 .4em; }
h2 { font-size: 1.3rem; margin: 0 0 20px; } h3 { font-size: 1rem; margin: 24px 0 8px; }
p, small, .muted, dt { color: var(--text-secondary); } p { line-height: 1.65; }
.profile-columns { display: grid; grid-template-columns: 1.25fr 1fr; gap: 20px; align-items: start; }
.panel { border: 1px solid var(--border-default); border-radius: var(--radius-lg); background: var(--bg-card); padding: clamp(18px, 3vw, 32px); box-shadow: var(--shadow-sm); }
progress { width: 100%; height: 8px; display: block; accent-color: var(--accent-primary); margin: 10px 0; }
form label { display: block; font-weight: 650; margin: 24px 0 12px; }
textarea, select { width: 100%; font: inherit; box-sizing: border-box; background: var(--bg-card); color: inherit; padding: 12px; border: 1px solid var(--border-strong); border-radius: 8px; }
textarea { resize: vertical; }
.actions { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 20px; }
button, .action { font: inherit; color: #fff; background: var(--accent-primary); padding: 10px 16px; border: 1px solid transparent; border-radius: 8px; cursor: pointer; text-decoration: none; }
button.secondary { color: var(--text-primary); background: var(--bg-muted); }
button:disabled { opacity: .55; cursor: default; }
.facts { display: grid; grid-template-columns: max-content 1fr; gap: 14px; } dd { margin: 0; overflow-wrap: anywhere; }
.scores > div { margin-bottom: 14px; } .scores strong { float: right; }
ul { padding-left: 1.2em; } .notice { color: var(--danger); }
@media(max-width: 700px) { .profile-columns { grid-template-columns: 1fr; } .profile-workspace { padding: 20px 14px 40px; } }
</style>
