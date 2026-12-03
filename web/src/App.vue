<template>
  <div class="app-root" :class="{ workspace: showShell }">
    <a v-if="showShell" class="skip" href="#page-content">跳到主要内容</a>
    <AppHeader v-if="showShell" />
    <div id="page-content" tabindex="-1"><RouterView :key="viewKey" /></div>
  </div>
</template>
<script setup>
import { computed, onMounted, watch, watchEffect } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AppHeader from './components/AppHeader.vue'
import { userStore } from './stores/userStore'
import { platform, refreshPlatform } from './stores/platform'
import { routeTitles } from './router'
onMounted(refreshPlatform)
const route = useRoute()
const router = useRouter()
const showShell = computed(() => !['login', 'register'].includes(route.name))
const identity = computed(() => (showShell.value ? String(userStore.state.userId || 'guest') : 'auth'))
const viewKey = computed(() =>
  ['evaluation', 'learningPath'].includes(route.name)
    ? JSON.stringify([
        identity.value,
        route.name,
        route.query.path_id,
        route.query.course,
        route.query.courseName,
        route.query.chapter,
        route.query.mode,
      ])
    : identity.value,
)

watchEffect(() => {
  document.title = `${routeTitles[route.name] || '个性化学习平台'} · ${platform.siteName}`
})
watch(
  () => userStore.state.isLoggedIn,
  (loggedIn) => {
    if (!loggedIn && (route.meta.requiresAuth || route.meta.requiresAdmin))
      router.replace({ name: 'login', query: { redirect: route.fullPath } })
  },
)
</script>
<style scoped>
.app-root {
  --rail: 208px;
  min-height: 100vh;
}
.workspace {
  padding-left: var(--rail);
}
.skip {
  position: fixed;
  top: -80px;
  left: 12px;
  padding: 8px 16px;
  background: white;
  z-index: 2000;
}
.skip:focus {
  top: 10px;
}
#page-content:focus {
  outline: 0;
}
@media (max-width: 1000px) {
  .workspace {
    padding-left: 0;
  }
}
</style>
