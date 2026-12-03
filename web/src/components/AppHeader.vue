<template>
  <aside class="rail">
    <RouterLink class="brand-link" to="/" aria-label="LearnPilot 汇知灵创首页"><BrandMark /></RouterLink>
    <WorkspaceMenu />
  </aside>
  <header class="bar">
    <div class="crumb">
      <button class="menu-toggle icon-btn" aria-label="打开导航" @click="mobile.showModal()">
        <Menu :size="22" />
      </button>
      <span class="area">{{ platform.siteName }}</span>
      <ChevronRight class="area" :size="15" />
      <strong>{{ title }}</strong>
    </div>
    <div class="actions">
      <button class="search-toggle" aria-label="搜索课程和工具" @click="search.open()">
        <Search :size="17" />
        <span>搜索课程和工具</span>
        <kbd>Ctrl K</kbd>
      </button>
      <template v-if="user.isLoggedIn">
        <RouterLink class="account" to="/profile">
          <CircleUserRound :size="19" />
          <span>{{ user.nickname || user.username || '个人档案' }}</span>
        </RouterLink>
        <button class="icon-btn" aria-label="退出登录" @click="signOut"><LogOut :size="18" /></button>
      </template>
      <RouterLink
        v-else
        class="account signin"
        :to="{ name: 'login', query: { redirect: route.fullPath } }"
      >
        <LogIn :size="16" />
        登录
      </RouterLink>
    </div>
  </header>
  <dialog ref="mobile" class="mobile-menu" aria-label="工作台导航" @click="outside">
    <div class="mobile-head">
      <RouterLink to="/" aria-label="LearnPilot 首页" @click="mobile.close()"><BrandMark /></RouterLink>
      <button class="icon-btn" aria-label="关闭导航" @click="mobile.close()"><X :size="20" /></button>
    </div>
    <div class="mobile-menu-body" @click="closeLink"><WorkspaceMenu /></div>
  </dialog>
  <WorkspaceSearch ref="search" />
</template>
<script setup>
import { computed, onMounted, onBeforeUnmount, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ChevronRight, CircleUserRound, LogIn, LogOut, Menu, Search, X } from 'lucide-vue-next'
import { getUserInfo, logout } from '../api/auth'
import { platform } from '../stores/platform'
import { userStore } from '../stores/userStore'
import BrandMark from './BrandMark.vue'
import WorkspaceMenu from './WorkspaceMenu.vue'
import WorkspaceSearch from './WorkspaceSearch.vue'
import { routeTitles } from '../router'
const route = useRoute()
const router = useRouter()
const user = userStore.state
const mobile = ref(null)
const search = ref(null)
const title = computed(() => routeTitles[route.name] || '学习工作台')
function signOut() {
  logout()
  router.replace('/')
}
function shortcut(event) {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
    event.preventDefault()
    if (!mobile.value?.open) search.value.open()
  }
}
function outside(event) {
  if (event.target === mobile.value) mobile.value.close()
}
function closeLink(event) {
  if (event.target.closest('a')) mobile.value.close()
}
onMounted(() => {
  window.addEventListener('keydown', shortcut)
  if (user.isLoggedIn) getUserInfo().catch(() => {})
})
onBeforeUnmount(() => window.removeEventListener('keydown', shortcut))
</script>
<style scoped>
.rail {
  position: fixed;
  z-index: 12;
  top: 0;
  bottom: 0;
  left: 0;
  width: var(--rail);
  display: flex;
  flex-direction: column;
  background: #fafbf7;
  border-right: 1px solid var(--border-default);
}
.brand-link {
  padding: 28px 27px 36px;
  text-decoration: none;
}
.bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  min-height: 66px;
  padding: 8px clamp(16px, 3vw, 48px);
  background: #fcfdf9;
  border-bottom: 1px solid var(--border-default);
}
.crumb,
.actions,
.search-toggle,
.icon-btn,
.account,
.mobile-head {
  display: flex;
  align-items: center;
}
.crumb {
  gap: 12px;
  font-size: 0.875rem;
}
.crumb .area {
  color: var(--text-muted);
}
.actions {
  gap: 12px;
}
.search-toggle {
  gap: 9px;
  border: 1px solid var(--border-default);
  min-height: 35px;
  padding: 4px 10px;
  border-radius: 8px;
  background: #f6f8f3;
  color: var(--text-secondary);
  font-size: 0.82rem;
}
kbd {
  border: 1px solid var(--border-default);
  padding: 0 4px;
  margin-left: 8px;
  border-radius: 3px;
  background: #fff;
  font: 0.71rem/1.6 var(--font-mono);
}
.account {
  gap: 7px;
  color: var(--forest);
  text-decoration: none;
  font-size: 0.85rem;
  font-weight: 650;
  max-width: 150px;
}
.account span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.signin {
  padding: 6px 13px;
  border-radius: 7px;
  color: #fff;
  background: var(--forest);
}
.icon-btn {
  border: 0;
  padding: 7px;
  border-radius: 7px;
  color: var(--text-secondary);
  background: transparent;
}
.icon-btn:hover {
  background: var(--accent-soft);
}
.menu-toggle {
  display: none;
}
.mobile-menu {
  border: 0;
  position: fixed;
  inset: 0 auto 0 0;
  margin: 0;
  height: 100dvh;
  max-height: 100dvh;
  width: min(285px, 86vw);
  padding: 0;
  background: #fafbf7;
}
.mobile-menu::backdrop {
  background: #0d27246e;
}
.mobile-head {
  justify-content: space-between;
  padding: 24px;
}
.mobile-head a {
  text-decoration: none;
}
.mobile-menu-body {
  height: calc(100% - 88px);
}
@media (max-width: 1000px) {
  .rail {
    display: none;
  }
  .menu-toggle {
    display: flex;
  }
}
@media (max-width: 620px) {
  .crumb .area,
  .search-toggle span,
  kbd {
    display: none;
  }
  .bar {
    min-height: 56px;
  }
  .search-toggle {
    background: transparent;
    border: 0;
    padding: 8px;
  }
  .actions {
    gap: 6px;
  }
}
</style>
