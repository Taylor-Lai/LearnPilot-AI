<template>
  <main class="catalog">
    <header class="catalog-header">
      <div>
        <h1>课程中心</h1>
        <p>按学科查找课程，或从具体的知识点开始。</p>
      </div>
      <label class="search">
        <Search :size="18" />
        <input
          type="search"
          :value="term"
          aria-label="搜索公开课程"
          placeholder="搜索课程、章节或知识点"
          @input="setFilter('q', $event.target.value)"
        />
      </label>
    </header>
    <nav class="filters" aria-label="筛选学科">
      <button
        v-for="name in ['', ...subjects]"
        :key="name"
        type="button"
        :aria-pressed="subject === name"
        @click="setFilter('subject', name)"
      >
        {{ name || '全部学科' }}
      </button>
    </nav>
    <p v-if="catalogError" class="notice" role="status">
      暂时无法更新公开课程。
      <button @click="refreshCatalog">重新加载</button>
    </p>
    <p class="result" role="status">{{ subject || '全部学科' }} · {{ filtered.length }} 门课程</p>
    <section v-if="filtered.length" class="shelves" aria-label="课程列表">
      <article v-for="entry in filtered" :key="entry.slug" class="course-card">
        <div class="cover" :class="'cover-' + entry.slug">
          <small>{{ entry.subject }}</small>
          <h2>
            <RouterLink :to="courseLocation(entry, undefined, false)">
              {{ entry.course.name }}
            </RouterLink>
          </h2>
          <p>
            {{ entry.chapters.length }} 章
            <template v-if="entry.course.total_hours">
              <span>·</span>
              {{ entry.course.total_hours }} 学时
            </template>
            <template v-else-if="entry.version">
              <span>·</span>
              版本 {{ entry.version }}
            </template>
          </p>
        </div>
        <div class="body">
          <p>{{ entry.course.description }}</p>
          <small v-if="entry.last">上次读到《{{ entry.last.title }}》</small>
          <RouterLink :to="courseLocation(entry, entry.last?.id, false)">
            {{ entry.last ? '继续阅读' : '查看课程' }}
            <ArrowUpRight :size="17" />
          </RouterLink>
        </div>
      </article>
    </section>
    <p v-else-if="catalogLoading" role="status">正在查找公开课程…</p>
    <section v-else class="empty">
      <h2>没有找到匹配课程</h2>
      <p>可以换一个关键词，或查看全部学科。</p>
      <RouterLink :to="{ name: 'courseCatalog' }">清除筛选</RouterLink>
    </section>
  </main>
</template>
<script setup>
import { computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowUpRight, Search } from 'lucide-vue-next'
import { courses, catalogError, catalogLoading, refreshCatalog } from '../stores/courseCatalog'
import { courseLocation, lastChapter } from '../utils/courseReading'

const router = useRouter()
const route = useRoute()
onMounted(refreshCatalog)
const subjects = computed(() => [...new Set(courses.value.map((entry) => entry.subject))])
const subject = computed(() => String(route.query.subject || ''))
const term = computed(() => String(route.query.q || ''))
const entries = computed(() =>
  courses.value.map((entry) => ({
    ...entry,
    last: lastChapter(entry),
    text: [
      entry.course.name,
      entry.subject,
      entry.course.description,
      ...entry.chapters.flatMap((ch) => [ch.title, ...ch.points.map((p) => p.name)]),
    ]
      .join(' ')
      .toLocaleLowerCase(),
  })),
)
const filtered = computed(() => {
  const text = term.value.trim().toLocaleLowerCase()
  return entries.value.filter(
    (entry) => (!subject.value || entry.subject === subject.value) && entry.text.includes(text),
  )
})
function setFilter(key, value) {
  const query = { ...route.query }
  if (value) query[key] = value
  else delete query[key]
  router.replace({ name: 'courseCatalog', query })
}
</script>
<style scoped>
.catalog {
  max-width: 1280px;
  margin: auto;
  padding: clamp(24px, 3.2vw, 48px);
}
.catalog-header {
  display: flex;
  justify-content: space-between;
  align-items: end;
  gap: 24px;
  flex-wrap: wrap;
}
.catalog-header h1 {
  font: 700 clamp(2.1rem, 4vw, 3.5rem)/1.12 var(--font-display);
  margin: 7px 0;
}
.catalog-header p {
  margin: 0;
  color: var(--text-secondary);
}
.search {
  display: flex;
  align-items: center;
  gap: 9px;
  border: 1px solid var(--border-strong);
  background: var(--bg-card);
  border-radius: 9px;
  padding: 8px 12px;
  color: var(--text-muted);
  width: min(100%, 320px);
}
.search input {
  border: 0;
  min-width: 0;
  width: 100%;
  background: transparent;
  color: var(--text-primary);
}
.filters {
  display: flex;
  gap: 7px;
  flex-wrap: wrap;
  margin: 28px 0 14px;
}
.filters button {
  border: 1px solid var(--border-default);
  background: var(--bg-card);
  border-radius: 20px;
  padding: 5px 14px;
  color: var(--text-secondary);
}
.filters button[aria-pressed='true'] {
  background: var(--forest);
  border-color: var(--forest);
  color: white;
}
.result,
.body small {
  color: var(--text-secondary);
  font-size: 0.83rem;
}
.notice {
  color: var(--text-secondary);
}
.notice button {
  color: var(--accent-hover);
  background: none;
  border: 0;
  text-decoration: underline;
}
.shelves {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 255px), 1fr));
  gap: 18px;
}
.course-card {
  overflow-wrap: anywhere;
  border: 1px solid var(--border-default);
  border-radius: 15px;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  background: var(--bg-card);
}
.cover {
  background: var(--forest);
  color: #fff;
  padding: 22px;
  min-height: 144px;
  display: flex;
  flex-direction: column;
  align-items: start;
}
.cover-statistics-foundations {
  background: #294f67;
}
.cover-critical-reading {
  background: #62452f;
}
.cover small {
  opacity: 0.86;
  letter-spacing: 0.06em;
}
.cover h2 {
  font: 600 clamp(1.55rem, 2.8vw, 2.2rem)/1.27 var(--font-editorial);
  margin: 10px 0;
}
.cover h2 a {
  text-decoration: none;
}
.cover h2 a:hover,
.body a:hover {
  text-decoration: underline;
}
.cover p {
  margin: auto 0 0;
  font-size: 0.85rem;
}
.cover span {
  margin: 0 5px;
}
.body {
  display: flex;
  flex-direction: column;
  align-items: start;
  gap: 12px;
  flex: 1;
  padding: 20px;
}
.body p {
  margin: 0 0 4px;
  line-height: 1.75;
  color: var(--text-secondary);
}
.body a,
.empty a {
  color: var(--accent-hover);
  font-weight: 650;
  text-underline-offset: 3px;
}
.body a {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  margin-top: auto;
  text-decoration: none;
}
.empty {
  border: 1px dashed var(--border-strong);
  padding: 22px;
  border-radius: 12px;
}
@media (max-width: 600px) {
  .catalog {
    padding: 22px 16px;
  }
  .search {
    width: 100%;
  }
}
</style>
