<template>
  <div class="admin-page">
    <div class="admin-layout admin-container">
      <AdminSidebar />
      <main class="settings-main">
        <h1>系统设置</h1>
        <p v-if="error" class="error" role="alert">{{ error }}</p>
        <p v-if="loading" role="status">正在读取设置…</p>
        <button v-else-if="!saved" type="button" @click="load">重新加载</button>
        <form v-else @submit.prevent="save">
          <section class="settings-card">
            <h2>平台信息</h2>
            <label for="site-name">平台名称</label>
            <input id="site-name" v-model.trim="form.siteName" maxlength="80" required />
            <label for="notice">首页公告</label>
            <textarea id="notice" v-model.trim="form.notice" maxlength="1000" rows="3" placeholder="留空可撤下公告"></textarea>
          </section>
          <section class="settings-card">
            <h2>功能开放范围</h2>
            <label v-for="item in toggles" :key="item.key" class="toggle">
              <span><strong>{{ item.name }}</strong><small>{{ item.description }}</small></span>
              <input v-model="form[item.key]" type="checkbox" />
            </label>
          </section>
          <section class="settings-card">
            <h2>部署配置</h2>
            <p>这些值来自当前后端环境，随服务部署更新。</p>
            <dl>
              <dt>模型提供方</dt><dd>{{ deployment.llmProvider === 'qwen' ? '通义千问' : '讯飞星火' }}</dd>
              <dt>模型调用模式</dt><dd>{{ deployment.llmMode }}</dd>
              <dt>独立 ML 服务</dt><dd>{{ enabledLabel(deployment.mlServiceEnabled) }}</dd>
              <dt>资源异步队列</dt><dd>{{ enabledLabel(deployment.producerAsyncEnabled) }}</dd>
              <dt>MP4 视频渲染</dt><dd>{{ enabledLabel(deployment.videoRenderEnabled) }}</dd>
            </dl>
          </section>
          <div class="actions">
            <button type="submit" :disabled="saving || !changed">{{ saving ? '保存中…' : '保存更改' }}</button>
            <button type="button" class="secondary" :disabled="saving || !changed" @click="restore">撤销编辑</button>
            <span role="status">{{ message }}</span>
          </div>
        </form>
      </main>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import AdminSidebar from '../components/admin/AdminSidebar.vue'
import { getAdminSettings, updateAdminSettings } from '../api/admin'
import '../styles/admin-layout.css'

const toggles = [
  { key: 'allowRegister', name: '开放注册', description: '允许创建新账户。已有账户可继续登录。' },
  { key: 'profileBuilderEnabled', name: '构建学习画像', description: '允许填写问卷和生成新画像。' },
  { key: 'learningPathEnabled', name: '学习路径规划', description: '允许生成新路径和应用测评调整；已有路径可继续学习。' },
  { key: 'multiAgentEnabled', name: '资源生成', description: '允许创建和重试生成任务，已完成的任务可继续查看与导出。' },
  { key: 'resourceRecommendEnabled', name: '路径节点资源推荐', description: '按所选学习节点推荐资料。' },
  { key: 'aiTutorEnabled', name: '导师答疑', description: '允许向 AI 导师提交新问题。' },
]
const form = reactive({})
const deployment = ref({})
const saved = ref(null)
const loading = ref(true)
const saving = ref(false)
const error = ref('')
const message = ref('')
const enabledLabel = (on) => on ? '已启用' : '已关闭'
const changed = computed(() => saved.value && Object.keys(form).some(key => form[key] !== saved.value[key]))

function apply(data) {
  const { deployment: runtime, ...preferences } = data
  saved.value = preferences
  deployment.value = runtime
  Object.assign(form, preferences)
}
async function load() {
  error.value = ''
  loading.value = true
  try { apply(await getAdminSettings()) }
  catch (err) { error.value = '读取设置失败。' + err.message }
  finally { loading.value = false }
}
function restore() {
  Object.assign(form, saved.value)
  message.value = ''
  error.value = ''
}
async function save() {
  if (saving.value || !changed.value) return
  error.value = ''
  message.value = ''
  saving.value = true
  try {
    const edits = Object.fromEntries(Object.entries(form).filter(([key, value]) => saved.value[key] !== value))
    apply(await updateAdminSettings(edits))
    window.dispatchEvent(new CustomEvent('platformSettingsUpdated', { detail: { ...saved.value } }))
    message.value = '设置已生效。'
  } catch (err) { error.value = '保存失败。' + err.message }
  finally { saving.value = false }
}
onMounted(load)
</script>

<style scoped>
.settings-main { flex: 1; min-width: 0; color: var(--text-primary); }
h1 { font-size: 1.9rem; margin: 0 0 22px; } h2 { font-size: 1.16rem; margin: 0 0 16px; }
.settings-card { background: var(--bg-card); padding: clamp(16px, 3vw, 28px); border: 1px solid var(--border-default); border-radius: var(--radius-lg); margin-bottom: 16px; }
label { display: block; font-weight: 600; }
input:not([type=checkbox]), textarea { font: inherit; color: inherit; width: 100%; box-sizing: border-box; padding: 10px 12px; border: 1px solid var(--border-strong); border-radius: 8px; background: var(--bg-card); margin: 8px 0 16px; }
textarea { resize: vertical; margin-bottom: 0; }
.toggle { display: flex; align-items: center; justify-content: space-between; gap: 20px; padding: 12px 0; }
.toggle + .toggle { border-top: 1px solid var(--border-default); } small, dt, p { color: var(--text-secondary); }
small { font-weight: normal; display: block; margin-top: 4px; } input[type=checkbox] { accent-color: var(--accent-primary); width: 20px; height: 20px; }
dl { display: grid; grid-template-columns: max-content 1fr; gap: 10px 25px; } dd { margin: 0; }
.actions { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; } .error { color: var(--danger); }
button { background: var(--accent-primary); color: #fff; border: 0; padding: 10px 16px; border-radius: 7px; font: inherit; cursor: pointer; }
button.secondary { color: var(--text-primary); background: var(--bg-muted); } button:disabled { opacity: .55; cursor: default; }
</style>
