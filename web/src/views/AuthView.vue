<template>
  <main class="auth-layout">
    <section class="auth-cover">
      <RouterLink to="/" aria-label="LearnPilot 首页"><BrandMark /></RouterLink>
      <div>
        <BookOpenText :size="30" />
        <h2>个人学习工作台</h2>
        <p>把课程、练习和每一次新的理解留在自己的学习档案中。</p>
      </div>
      <RouterLink class="back" to="/">返回学习工作台</RouterLink>
    </section>
    <section class="auth-form">
      <div>
        <h1>{{ signup ? '创建学习账号' : '欢迎回来' }}</h1>
        <p>{{ signup ? '保存学习路径、课程问答和测评记录。' : '登录后，继续你的学习路径。' }}</p>
        <p v-if="signup && !platform.allowRegister" role="status">
          管理员已暂停新账户注册，已有账号可继续登录。
        </p>
        <form v-else @submit.prevent="submit">
          <label v-if="signup">
            用户名
            <input v-model.trim="form.username" required maxlength="64" autocomplete="username" />
          </label>
          <label>
            邮箱
            <input v-model.trim="form.email" required type="email" autocomplete="email" />
          </label>
          <label>
            密码
            <input
              v-model="form.password"
              required
              :minlength="signup ? 8 : 1"
              type="password"
              :autocomplete="signup ? 'new-password' : 'current-password'"
            />
            <small v-if="signup">至少 8 个字符</small>
          </label>
          <p v-if="message" class="error" role="alert">{{ message }}</p>
          <button class="ui-btn-primary" :disabled="busy">
            {{ busy ? '正在提交…' : signup ? '注册并开始学习' : '登录' }}
          </button>
        </form>
        <p class="switch" v-if="signup || platform.allowRegister">
          {{ signup ? '已有账号？' : '还没有账号？' }}
          <RouterLink :to="{ name: signup ? 'login' : 'register', query: route.query }">
            {{ signup ? '去登录' : '创建账号' }}
          </RouterLink>
        </p>
      </div>
    </section>
  </main>
</template>
<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { BookOpenText } from 'lucide-vue-next'
import BrandMark from '../components/BrandMark.vue'
import { platform } from '../stores/platform'
import { login, register } from '../api/auth'
const route = useRoute(),
  router = useRouter()
const signup = computed(() => route.name === 'register')
const message = ref(''),
  busy = ref(false)
const form = reactive({ username: '', email: '', password: '' })
watch(signup, () => {
  message.value = ''
  form.password = ''
})
async function submit() {
  if (busy.value) return
  busy.value = true
  message.value = ''
  try {
    const result = signup.value ? await register(form) : await login(form)
    if (!result.access_token) {
      await router.replace({ name: 'login', query: route.query })
      return
    }
    const target = route.query.redirect
    const safe =
      typeof target === 'string' &&
      target.startsWith('/') &&
      !target.startsWith('//') &&
      !target.includes('\\')
    await router.replace(safe ? target : '/')
  } catch (err) {
    message.value = err.message || '提交失败，请重试。'
  } finally {
    busy.value = false
  }
}
</script>
<style scoped>
.auth-layout {
  min-height: 100dvh;
  display: grid;
  grid-template-columns: 0.9fr 1fr;
}
.auth-cover {
  padding: clamp(25px, 5vw, 80px);
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  background: radial-gradient(ellipse at 90% 60%, #285d4c, transparent 60%), var(--forest);
  color: #fafaf1;
}
.auth-cover a {
  text-decoration: none;
}
.auth-cover :deep(.brand-lockup) {
  color: white;
}
.auth-cover :deep(.brand-symbol) {
  background: #204e41;
}
.auth-cover h2 {
  margin: 20px 0;
  font: 600 clamp(2.5rem, 5vw, 5rem)/1.2 var(--font-editorial);
}
.auth-cover p {
  max-width: 24em;
  color: #cee1d4;
}
.auth-cover .back {
  font-size: 0.9rem;
  text-decoration: underline;
  text-underline-offset: 5px;
}
.auth-form {
  display: grid;
  place-items: center;
  background: #fafbf7;
  padding: 32px 24px;
}
.auth-form > div {
  width: min(100%, 390px);
}
h1 {
  font-size: 2.2rem;
  margin: 0;
}
.auth-form p,
small {
  color: var(--text-secondary);
}
form {
  display: grid;
  gap: 18px;
  margin: 26px 0;
}
label {
  display: grid;
  gap: 6px;
  font-weight: 600;
  font-size: 0.9rem;
}
input {
  width: 100%;
  border: 1px solid var(--border-strong);
  border-radius: 8px;
  background: white;
  padding: 10px 12px;
}
small {
  font-weight: 400;
}
form .error {
  color: var(--danger);
  margin: 0;
}
.switch a {
  color: var(--accent-primary);
  font-weight: 650;
}
@media (max-width: 700px) {
  .auth-layout {
    grid-template-columns: 1fr;
    grid-template-rows: auto 1fr;
  }
  .auth-cover {
    padding: 18px 24px;
    flex-direction: row;
    align-items: center;
  }
  .auth-cover > div {
    display: none;
  }
  .auth-form {
    align-items: start;
    padding-top: 48px;
  }
}
</style>
