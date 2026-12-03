<template>
  <main class="workbench">
    <header class="page-title">
      <div>
        <h1>学习工作台</h1>
        <p>
          {{
            user.isLoggedIn
              ? (user.nickname || user.username) + '，欢迎回来。'
              : '欢迎来到' + platform.siteName + '。'
          }}{{ last ? '上次读到《' + last.title + '》。' : '选择一个章节开始学习。' }}
        </p>
      </div>
      <time :datetime="today.iso">
        <CalendarDays :size="16" />
        {{ today.label }}
      </time>
    </header>
    <p v-if="platform.notice" class="site-notice" role="status">{{ platform.notice }}</p>
    <div class="course-picker">
      <div class="course-tabs" role="group" aria-label="选择当前课程">
        <button
          v-for="entry in picks"
          :key="entry.slug"
          type="button"
          :aria-pressed="selected.slug === entry.slug"
          @click="choose(entry.slug)"
        >
          {{ entry.course.name }}
        </button>
      </div>
      <RouterLink :to="{ name: 'courseCatalog' }">
        浏览全部课程
        <ChevronRight :size="15" />
      </RouterLink>
    </div>
    <section class="course-hero" :class="'hero-' + selected.slug" aria-labelledby="course-title">
      <div class="course-copy">
        <p class="course-code">
          <BookOpen :size="16" />
          {{ selected.version ? '公开课程 · 版本 ' + selected.version : course.code }}
        </p>
        <h2 id="course-title">{{ course.name }}</h2>
        <p class="course-desc">
          {{ course.description }}
        </p>
        <div class="course-meta">
          <span>{{ chapters.length }} 个章节</span>
          <template v-if="course.total_hours">
            <i>·</i>
            <span>{{ course.total_hours }} 学时</span>
          </template>
          <i>·</i>
          <span v-if="course.credits">{{ course.credits }} 学分</span>
          <span v-else>{{ selected.subject }}</span>
        </div>
        <div class="hero-actions">
          <RouterLink :to="chapterLink" class="gold-btn">
            <BookOpenText :size="17" />
            {{ last ? '继续阅读' : '开始第一章' }}
          </RouterLink>
          <RouterLink :to="courseLocation(selected)" class="outline-btn">课程目录</RouterLink>
        </div>
      </div>
      <CourseActivity :key="selected.slug" :entry="selected" />
    </section>
    <div class="work-grid">
      <section class="chapters panel">
        <div class="section-title">
          <div>
            <LibraryBig :size="19" />
            <h2>课程章节</h2>
          </div>
          <RouterLink :to="courseLocation(selected)">全部 {{ chapters.length }} 章</RouterLink>
        </div>
        <RouterLink
          v-for="ch in chapters.slice(0, 4)"
          :key="ch.id"
          class="lesson"
          :to="courseLocation(selected, ch.id)"
        >
          <span class="chapter-number">{{ String(ch.order).padStart(2, '0') }}</span>
          <span class="lesson-text">
            <strong>{{ ch.title }}</strong>
            <small>
              {{
                ch.points
                  .slice(0, 2)
                  .map((p) => p.name)
                  .join(' · ')
              }}
            </small>
          </span>
          <span v-if="ch.hours" class="hours">{{ ch.hours }} 学时</span>
          <ChevronRight :size="16" />
        </RouterLink>
      </section>
      <section class="panel next-up">
        <div class="section-title">
          <div>
            <Route :size="19" />
            <h2>接下来学什么</h2>
          </div>
        </div>
        <div class="next-body">
          <p class="context">{{ activePath ? '当前学习路径' : '我的学习计划' }}</p>
          <h3>{{ activePath?.title || (user.isLoggedIn ? '制定学习路径' : '从学习画像开始') }}</h3>
          <p v-if="loading" role="status">正在读取路径…</p>
          <template v-else-if="error">
            <p role="status">暂时无法读取学习路径。</p>
            <button class="text-btn" @click="loadPaths">重新加载</button>
          </template>
          <template v-else-if="activePath">
            <p>{{ activePath.goal || '打开路径，继续下一个知识点。' }}</p>
            <progress :value="activePath.progress" max="100"></progress>
            <small>已完成 {{ activePath.progress }}%</small>
          </template>
          <p v-else>告诉我们你的基础、偏好和学习目标，为下一次学习选择合适的起点。</p>
          <RouterLink class="next-link" :to="pathLink" @click="rememberPath">
            {{ activePath ? '继续我的路径' : user.isLoggedIn ? '进入学习路径' : '建立学习画像' }}
          </RouterLink>
        </div>
      </section>
    </div>
    <section class="tools">
      <h2>学习工具</h2>
      <div>
        <RouterLink v-for="item in tools" :key="item.name" :to="item.to">
          <span class="tool-icon"><component :is="item.icon" :size="22" /></span>
          <span>
            <strong>{{ item.title }}</strong>
            <small>{{ item.caption }}</small>
          </span>
        </RouterLink>
      </div>
    </section>
  </main>
</template>
<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import {
  BookOpen,
  BookOpenText,
  CalendarDays,
  ChevronRight,
  FlaskConical,
  LibraryBig,
  MessagesSquare,
  Route,
  SquareCheckBig,
} from 'lucide-vue-next'
import { courses, refreshCatalog } from '../stores/courseCatalog'
import { getUserPathList } from '../api/path'
import { adaptPathListResponse } from '../utils/path'
import { setCurrentPathId } from '../utils/pathSession'
import {
  courseLocation,
  courseQuery,
  practiceQuery,
  currentCourse,
  currentCourseSlug,
  lastChapter,
  rememberCourse,
} from '../utils/courseReading'
import { platform } from '../stores/platform'
import { userStore } from '../stores/userStore'
import CourseActivity from '../components/CourseActivity.vue'
const user = userStore.state
const selectedSlug = ref(currentCourseSlug())
const selected = computed(() => currentCourse(selectedSlug.value))
onMounted(refreshCatalog)
const picks = computed(() => {
  const first = courses.value.slice(0, 3)
  return first.some((entry) => entry.slug === selected.value.slug) ? first : [...first, selected.value]
})
const course = computed(() => selected.value.course)
const chapters = computed(() => selected.value.chapters)
const last = computed(() => lastChapter(selected.value))
const chapterLink = computed(() => courseLocation(selected.value, (last.value || chapters.value[0])?.id))
function choose(slug) {
  const next = courses.value.find((entry) => entry.slug === slug)
  if (next) {
    selectedSlug.value = slug
    rememberCourse(next)
  }
}
const now = new Date()
const today = {
  iso: now.toLocaleDateString('sv-SE'),
  label: new Intl.DateTimeFormat('zh-CN', { month: 'long', day: 'numeric', weekday: 'long' }).format(
    now,
  ),
}
const tools = computed(() => [
  {
    to: { name: 'aiTutor', query: courseQuery(selected.value) },
    name: 'aiTutor',
    title: '课程导师',
    caption: '带着本课知识点提问',
    icon: MessagesSquare,
  },
  {
    to: { name: 'resources', query: courseQuery(selected.value) },
    name: 'resources',
    title: '课程资料',
    caption: '阅读本课程的参考资料',
    icon: LibraryBig,
  },
  {
    to: { name: 'multiAgentResource', query: courseQuery(selected.value) },
    name: 'multiAgentResource',
    title: '生成工作室',
    caption: '制作自己的学习材料',
    icon: FlaskConical,
  },
  {
    to: { name: 'evaluation', query: practiceQuery(selected.value) },
    name: 'evaluation',
    title: '技能测评',
    caption: '检验本课程的掌握程度',
    icon: SquareCheckBig,
  },
])
const paths = ref([])
const loading = ref(false)
const error = ref(false)
const activePath = computed(() =>
  paths.value.find(
    (p) =>
      p.progress < 100 &&
      (selected.value.course_id
        ? String(p.courseId) === String(selected.value.course_id)
        : p.course === course.value.name),
  ),
)
const pathLink = computed(() =>
  user.isLoggedIn
    ? { name: 'learningPath', query: courseQuery(selected.value) }
    : { name: 'profileBuilder' },
)
async function loadPaths() {
  if (!user.isLoggedIn) return
  loading.value = true
  error.value = false
  try {
    paths.value = adaptPathListResponse(await getUserPathList()).items
  } catch {
    error.value = true
  } finally {
    loading.value = false
  }
}
function rememberPath() {
  if (activePath.value) setCurrentPathId(activePath.value.pathId)
}
watch(() => user.userId, loadPaths, { immediate: true })
watch(
  () => user.userId,
  () => {
    selectedSlug.value = currentCourseSlug()
  },
)
</script>
<style scoped>
.course-picker,
.course-tabs,
.course-picker a {
  display: flex;
  align-items: center;
  gap: 8px;
}
.course-picker {
  justify-content: space-between;
  margin: 0 0 13px;
  flex-wrap: wrap;
  color: var(--text-secondary);
  font-size: 0.87rem;
}
.course-tabs {
  flex-wrap: wrap;
  gap: 6px;
}
.course-tabs button {
  border: 1px solid var(--border-default);
  border-radius: 20px;
  padding: 5px 12px;
  color: var(--text-secondary);
  background: var(--bg-card);
  font-weight: 550;
}
.course-tabs button[aria-pressed='true'] {
  background: var(--accent-soft);
  color: var(--forest);
  border-color: var(--border-strong);
  font-weight: 700;
}
.course-picker a {
  color: var(--accent-hover);
  text-decoration: none;
  font-weight: 650;
}
.course-hero.hero-statistics-foundations {
  background: linear-gradient(110deg, #193e52, #305e73);
}
.course-hero.hero-critical-reading {
  background: linear-gradient(110deg, #49372c, #6d4f38);
}

.site-notice {
  border-left: 3px solid var(--gold);
  background: #fbf3df;
  padding: 10px 16px;
  font-size: 0.9rem;
}
.workbench {
  width: min(1280px, 100%);
  padding: clamp(24px, 3.2vw, 48px);
  margin: 0 auto;
}
.page-title,
.section-title,
.section-title > div,
.hero-actions,
.course-meta,
.course-code,
.page-title time,
.gold-btn,
.outline-btn {
  display: flex;
  align-items: center;
}
.page-title,
.section-title {
  justify-content: space-between;
  gap: 12px;
}
.page-title {
  margin-bottom: 24px;
}
.page-title h1 {
  margin: 0;
  font-size: clamp(1.9rem, 3vw, 2.7rem);
  letter-spacing: -0.055em;
}
.page-title p {
  margin: 6px 0 0;
  color: var(--text-secondary);
  font-size: 0.95rem;
}
.page-title time {
  gap: 7px;
  font-size: 0.85rem;
  color: var(--text-secondary);
  white-space: nowrap;
}
.course-hero {
  display: grid;
  grid-template-columns: 1.12fr 1fr;
  position: relative;
  padding: clamp(21px, 2.6vw, 42px);
  gap: 10px;
  align-items: center;
  color: white;
  border-radius: 18px;
  background:
    radial-gradient(ellipse at 82% 31%, #245e51 0%, transparent 52%),
    linear-gradient(102deg, #123e38, #123f36 80%, #174a3f);
}
.course-code {
  gap: 9px;
  color: #bedcc9;
  font: 0.79rem var(--font-mono);
  letter-spacing: 0.09em;
  margin: 0 0 18px;
}
.course-copy h2 {
  font: 650 clamp(2.25rem, 4vw, 3.9rem)/1.18 var(--font-editorial);
  letter-spacing: 0.015em;
  margin: 0;
}
.course-desc {
  font-size: 0.94rem;
  margin: 12px 0;
  line-height: 1.8;
  color: #d3e5da;
  max-width: 39em;
}
.course-meta {
  color: #d1e1d5;
  gap: 9px;
  font-size: 0.8rem;
}
.course-meta i {
  font-style: normal;
  opacity: 0.6;
}
.hero-actions {
  gap: 10px;
  margin-top: 20px;
}
.gold-btn,
.outline-btn {
  gap: 8px;
  justify-content: center;
  min-height: 40px;
  padding: 0 16px;
  border-radius: 7px;
  font-weight: 650;
  font-size: 0.88rem;
  text-decoration: none;
}
.gold-btn {
  background: #efca7d;
  color: #24372a;
}
.gold-btn:hover {
  background: #f5daa1;
}
.outline-btn {
  border: 1px solid #81a596;
  color: #edf2e9;
}
.outline-btn:hover {
  background: #ffffff10;
}
.work-grid {
  display: grid;
  grid-template-columns: 1.5fr 1fr;
  gap: 20px;
  margin-top: 24px;
}
.panel {
  background: var(--bg-card);
  border: 1px solid var(--border-default);
  border-radius: 14px;
  overflow: hidden;
}
.section-title {
  padding: 18px 22px 14px;
}
.section-title > div {
  gap: 9px;
}
.section-title svg {
  color: var(--accent-primary);
}
.section-title h2,
.tools h2 {
  font-size: 1.12rem;
  margin: 0;
}
.section-title a,
.text-btn {
  font-size: 0.82rem;
  color: var(--accent-primary);
  text-decoration: none;
  font-weight: 650;
}
.lesson {
  margin: 0 21px;
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 0;
  border-top: 1px solid #e9ede7;
  text-decoration: none;
}
.lesson:last-child {
  padding-bottom: 15px;
}
.lesson:hover strong {
  color: var(--accent-primary);
  text-decoration: underline;
}
.chapter-number {
  flex: none;
  display: grid;
  place-items: center;
  width: 36px;
  height: 38px;
  background: #edf1e7;
  color: #4e6956;
  border-radius: 6px;
  font: 0.86rem var(--font-mono);
}
.lesson:nth-child(3) .chapter-number {
  background: #f8eedc;
  color: #7c6031;
}
.lesson:nth-child(4) .chapter-number {
  background: #e7eff1;
  color: #41606c;
}
.lesson-text {
  min-width: 0;
  display: grid;
}
.lesson-text strong {
  font-size: 0.92rem;
}
.lesson-text small,
.hours,
.next-body small,
.tools small {
  color: var(--text-secondary);
  font-size: 0.79rem;
}
.hours {
  margin-left: auto;
  white-space: nowrap;
}
.lesson > svg {
  color: #86988e;
}
.next-up {
  display: flex;
  flex-direction: column;
}
.next-body {
  border-top: 1px solid var(--border-default);
  padding: 18px 22px;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  flex: 1;
}
.next-body p {
  margin: 4px 0 10px;
  color: var(--text-secondary);
  font-size: 0.9rem;
}
.next-body p.context {
  color: var(--accent-primary);
  margin: 0 0 5px;
  font-size: 0.78rem;
}
.next-body h3 {
  margin: 0 0 6px;
  font-size: 1.3rem;
}
.next-link {
  margin-top: auto;
  padding-top: 12px;
  color: var(--accent-hover);
  text-underline-offset: 4px;
  font-size: 0.9rem;
  font-weight: 650;
}
progress {
  width: 100%;
  height: 8px;
  accent-color: var(--accent-primary);
}
.text-btn {
  background: none;
  border: 0;
  padding: 0;
}
.tools {
  margin: 24px 0 0;
}
.tools h2 {
  margin-bottom: 12px;
}
.tools > div {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 188px), 1fr));
  gap: 14px;
}
.tools a {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 15px;
  background: #fff;
  border: 1px solid var(--border-default);
  border-radius: 11px;
  text-decoration: none;
}
.tools a:hover {
  border-color: var(--border-strong);
}
.tools strong,
.tools small {
  display: block;
}
.tools strong {
  font-size: 0.94rem;
}
.tool-icon {
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  border-radius: 10px;
  color: #346c59;
  background: #edf3e7;
}
.tools a:nth-child(2) .tool-icon {
  color: #816027;
  background: #f7efdf;
}
.tools a:nth-child(3) .tool-icon {
  color: #496975;
  background: #eaf1f3;
}
@media (max-width: 760px) {
  .workbench {
    padding: 20px 16px 32px;
  }
  .work-grid {
    grid-template-columns: 1fr;
    gap: 14px;
  }
  .page-title time {
    display: none;
  }
  .course-hero {
    padding: 22px;
  }
  .tools > div {
    gap: 8px;
  }
  .tools a {
    padding: 11px;
    gap: 7px;
  }
}
@media (max-width: 570px) {
  .course-hero {
    grid-template-columns: 1fr;
    gap: 5px;
  }
  .hero-actions {
    margin-top: 14px;
  }
  .course-code {
    margin-bottom: 8px;
  }
  .work-grid {
    margin-top: 16px;
  }
  .tools > div {
    grid-template-columns: 1fr;
  }
  .lesson {
    margin: 0 14px;
  }
}
</style>
