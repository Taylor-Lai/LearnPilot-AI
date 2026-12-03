<template>
  <nav class="admin-switcher" aria-label="教学管理导航">
    <RouterLink v-for="link in links" :key="link.name" :to="{ name: link.name }"
      ><component :is="link.icon" :size="16" />{{ link.title }}</RouterLink
    >
  </nav>
</template>
<script setup>
import { ChartColumn, ListChecks, MessagesSquare, Settings2, Users } from 'lucide-vue-next'
const links = [
  { name: 'adminDashboard', title: '数据总览', icon: ChartColumn },
  { name: 'admin', title: '用户管理', icon: Users },
  { name: 'adminTasks', title: '生成任务', icon: ListChecks },
  { name: 'adminFeedback', title: '用户反馈', icon: MessagesSquare },
  { name: 'adminSettings', title: '平台设置', icon: Settings2 },
]
</script>
<style scoped>
.admin-switcher {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  border-bottom: 1px solid var(--border-default);
  padding-bottom: 10px;
}
.admin-switcher a {
  display: flex;
  align-items: center;
  gap: 7px;
  border-radius: 7px;
  padding: 8px 12px;
  font-size: 0.87rem;
  color: var(--text-secondary);
  text-decoration: none;
}
.admin-switcher a:hover,
.admin-switcher a.router-link-exact-active {
  background: var(--accent-soft);
  color: var(--accent-hover);
}
</style>
