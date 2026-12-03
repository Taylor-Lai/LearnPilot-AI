<template>
  <nav class="menu" aria-label="主导航">
    <div v-for="group in groups" :key="group.title" class="menu-group">
      <p>{{ group.title }}</p>
      <RouterLink v-for="item in group.links" :key="item.name" :to="{ name: item.name }">
        <component :is="item.icon" :size="19" :stroke-width="1.65" />
        {{ item.title }}
        <small v-if="paused(item.name)">已暂停</small>
      </RouterLink>
    </div>
    <div class="menu-group utilities">
      <RouterLink :to="{ name: 'guide' }">
        <Compass :size="18" />
        使用指南
      </RouterLink>
      <RouterLink :to="{ name: 'feedback' }">
        <MessageCircle :size="18" />
        问题反馈
      </RouterLink>
      <RouterLink v-if="userStore.state.isAdmin" :to="{ name: 'adminDashboard' }">
        <Settings2 :size="18" />
        教学管理
      </RouterLink>
    </div>
  </nav>
</template>
<script setup>
import { Compass, MessageCircle, Settings2 } from 'lucide-vue-next'
import { workspaceLinks, toolLinks } from '../utils/navigation'
import { userStore } from '../stores/userStore'
import { platform } from '../stores/platform'
const flags = {
  profileBuilder: 'profileBuilderEnabled',
  learningPath: 'learningPathEnabled',
  multiAgentResource: 'multiAgentEnabled',
  aiTutor: 'aiTutorEnabled',
}
const paused = (name) => flags[name] && !platform[flags[name]]
const groups = [
  { title: '学习空间', links: workspaceLinks },
  { title: '课程工具', links: toolLinks },
]
</script>
<style scoped>
.menu {
  display: flex;
  flex-direction: column;
  min-height: 0;
  height: 100%;
  overflow: auto;
  padding: 0 16px 20px;
  gap: 23px;
}
.menu-group {
  display: grid;
  gap: 3px;
}
.menu-group small {
  font-size: 0.68rem;
  color: var(--text-secondary);
}
.menu-group p {
  color: var(--text-muted);
  font-size: 0.76rem;
  font-weight: 600;
  margin: 0 0 5px 13px;
}
.menu a {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 11px 14px;
  min-height: 43px;
  border-radius: 8px;
  color: var(--text-secondary);
  font-weight: 550;
  font-size: 0.9rem;
  text-decoration: none;
}
.menu a:hover {
  color: var(--forest);
  background: #f0f4ee;
}
.menu a.router-link-active {
  color: var(--accent-hover);
  background: #dfede3;
  font-weight: 750;
}
.utilities {
  border-top: 1px solid var(--border-default);
  padding-top: 15px;
  margin-top: auto;
}
</style>
