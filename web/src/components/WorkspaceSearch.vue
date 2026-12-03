<template>
  <dialog ref="dialog" class="search-panel" aria-label="搜索课程与工具" @click="dismissOutside">
    <form @submit.prevent="openFirst">
      <div class="search-field">
        <Search :size="21" />
        <input
          ref="input"
          v-model="term"
          aria-label="搜索课程与工具"
          placeholder="搜索课程、章节、知识点或工具"
          autocomplete="off"
        />
        <button type="button" @click="dialog.close()">关闭</button>
      </div>
      <div class="results">
        <RouterLink v-for="item in results" :key="item.key" :to="item.to" @click="dialog.close()">
          <component :is="item.icon" :size="18" />
          <span>
            {{ item.title }}
            <small>{{ item.detail }}</small>
          </span>
        </RouterLink>
        <p v-if="!results.length">没有匹配结果，可以输入课程名称、学科或知识点。</p>
      </div>
    </form>
  </dialog>
</template>
<script setup>
import { computed, nextTick, ref } from 'vue'
import { useRouter } from 'vue-router'
import { BookOpenText, Search } from 'lucide-vue-next'
import { courses, refreshCatalog } from '../stores/courseCatalog'
import { courseLocation } from '../utils/courseReading'
import { workspaceLinks, toolLinks, auxiliaryLinks } from '../utils/navigation'
import { userStore } from '../stores/userStore'
const router = useRouter()
const dialog = ref(null)
const input = ref(null)
const term = ref('')
const courseItems = computed(() =>
  courses.value.map((entry) => ({
    key: entry.slug,
    title: entry.course.name,
    detail: entry.subject + ' · 公开课程',
    keywords: entry.subject,
    icon: BookOpenText,
    to: courseLocation(entry),
  })),
)
const studyItems = computed(() =>
  courses.value.flatMap((entry) =>
    entry.chapters.flatMap((ch) => {
      const key = entry.slug + '/' + ch.id
      return [
        {
          key,
          title: ch.title,
          detail: entry.course.name + ' · 第 ' + ch.order + ' 章',
          icon: BookOpenText,
          to: courseLocation(entry, ch.id),
        },
        ...ch.points.map((point) => ({
          key: key + '#' + point.anchor,
          title: point.name,
          detail: entry.course.name + ' · ' + ch.title,
          icon: BookOpenText,
          to: { ...courseLocation(entry, ch.id), hash: '#' + point.anchor },
        })),
      ]
    }),
  ),
)
const tools = [...workspaceLinks, ...toolLinks, ...auxiliaryLinks].map((link) => ({
  ...link,
  key: 'tool:' + link.name,
  detail: '工作台工具',
  to: { name: link.name },
}))
const results = computed(() => {
  const query = term.value.trim().toLocaleLowerCase()
  const entries = query
    ? [...courseItems.value, ...studyItems.value, ...tools]
    : [...courseItems.value, ...tools]
  return entries.filter(
    (entry) =>
      (entry.to.name !== 'adminDashboard' || userStore.state.isAdmin) &&
      (entry.title + ' ' + (entry.keywords || '')).toLocaleLowerCase().includes(query),
  )
})
async function open() {
  refreshCatalog()
  term.value = ''
  if (!dialog.value.open) dialog.value.showModal()
  await nextTick()
  input.value?.focus()
}
function dismissOutside(event) {
  if (event.target === dialog.value) dialog.value.close()
}
function openFirst() {
  if (results.value.length) {
    router.push(results.value[0].to)
    dialog.value.close()
  }
}
defineExpose({ open })
</script>
<style scoped>
dialog {
  width: min(560px, 94vw);
  padding: 0;
  border: 1px solid var(--border-strong);
  border-radius: 16px;
  color: var(--text-primary);
  box-shadow: var(--shadow-lg);
}
dialog::backdrop {
  background: rgb(10 35 30 / 48%);
}
.search-field {
  display: flex;
  gap: 12px;
  padding: 18px;
  border-bottom: 1px solid var(--border-default);
  align-items: center;
}
input {
  border: 0;
  min-width: 0;
  flex: 1;
  background: transparent;
}
button {
  border: 0;
  background: var(--bg-muted);
  color: var(--text-secondary);
  border-radius: 6px;
  padding: 4px 8px;
}
.results {
  max-height: 55vh;
  overflow: auto;
  padding: 8px;
}
.results a {
  display: flex;
  align-items: center;
  gap: 13px;
  padding: 10px 13px;
  border-radius: 8px;
  text-decoration: none;
}
.results a:hover,
.results a:focus-visible {
  background: var(--accent-soft);
}
.results small {
  display: block;
  color: var(--text-secondary);
  font-size: 0.8rem;
}
.results p {
  margin: 12px;
}
</style>
