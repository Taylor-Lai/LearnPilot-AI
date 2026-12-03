<template>
  <main v-if="entry" class="reader">
    <header class="reader-title">
      <RouterLink :to="{ name: 'courseCatalog' }">课程中心</RouterLink>
      <h1>{{ course.name }}</h1>
      <p>{{ course.description }}</p>
    </header>
    <div class="reader-layout">
      <nav class="toc" aria-label="课程目录">
        <h2>章节目录</h2>
        <RouterLink v-for="item in chapters" :key="item.id" :to="location(item.id)">
          <span>{{ String(item.order).padStart(2, '0') }}</span>
          {{ item.title }}
        </RouterLink>
      </nav>
      <article v-if="route.params.chapter && !chapter" class="chapter-sheet">
        <h2>当前版本没有这一章</h2>
        <p>课程目录已更新，可以从左侧选择章节继续学习。</p>
        <RouterLink :to="location()">查看最新课程总览</RouterLink>
      </article>
      <article v-else-if="chapter" class="chapter-sheet">
        <header>
          <p class="meta">
            第 {{ chapter.order }} 章
            <span v-if="chapter.hours">· {{ chapter.hours }} 学时</span>
            <span v-if="entry.version">· 版本 {{ entry.version }}</span>
          </p>
          <h2>{{ chapter.title }}</h2>
        </header>
        <div v-if="chapter.body" class="chapter-prose" v-html="renderMarkdownText(chapter.body)"></div>
        <h3 v-if="chapter.objectives?.length">学习目标</h3>
        <ul v-if="chapter.objectives?.length">
          <li v-for="goal in chapter.objectives" :key="goal">{{ goal }}</li>
        </ul>
        <section v-if="chapter.materials?.length" class="chapter-materials" aria-label="本章资料">
          <h3>本章资料</h3>
          <details v-for="material in chapter.materials" :key="material.id">
            <summary>
              <FileText :size="17" />
              {{ material.title }}
              <ChevronDown :size="16" />
            </summary>
            <p class="filename">{{ material.filename }}</p>
            <div class="material-text">{{ material.text }}</div>
            <div class="point-tools">
              <a v-if="material.download_url" :href="buildUrl(material.download_url)" download>
                下载原件
              </a>
              <RouterLink
                :to="{
                  name: 'aiTutor',
                  query: {
                    ...courseQuery(entry),
                    resource_id: material.resource_id,
                    materialTitle: material.title,
                    question: '请结合《' + material.title + '》解释本章要点。',
                  },
                }"
              >
                就这份资料提问
              </RouterLink>
            </div>
          </details>
        </section>
        <div v-if="chapter.points.length" class="topic-heading">
          <h3>核心知识点</h3>
          <button @click="recall = !recall">{{ recall ? '结束自测' : '用知识卡自测' }}</button>
        </div>
        <template v-if="!recall">
          <section
            v-for="point in chapter.points"
            :id="point.anchor"
            :key="point.anchor"
            class="point"
            :aria-current="route.hash === '#' + point.anchor ? 'location' : undefined"
          >
            <h4>{{ point.name }}</h4>
            <p>{{ point.description }}</p>
            <small v-if="point.prerequisites.length">
              先修知识 · {{ point.prerequisites.join('、') }}
            </small>
            <div class="point-tools">
              <RouterLink
                :to="{ name: 'resources', query: { ...courseQuery(entry), keyword: point.name } }"
              >
                查找资料
              </RouterLink>
              <RouterLink :to="{ name: 'aiTutor', query: { ...courseQuery(entry), topic: point.name } }">
                向导师提问
              </RouterLink>
              <RouterLink
                :to="{ name: 'multiAgentResource', query: { ...courseQuery(entry), topic: point.name } }"
              >
                制作练习资料
              </RouterLink>
            </div>
          </section>
        </template>
        <section v-else class="recall" aria-live="polite">
          <p class="meta">知识卡 {{ card + 1 }} / {{ chapter.points.length }}</p>
          <h4>{{ chapter.points[card].name }}</h4>
          <p>
            {{ revealed ? chapter.points[card].description : '用自己的话解释这个概念，再核对要点。' }}
          </p>
          <button @click="revealed = !revealed">{{ revealed ? '收起要点' : '查看要点' }}</button>
          <button @click="nextCard">
            {{ card === chapter.points.length - 1 ? '回到第一张' : '下一张' }}
          </button>
        </section>
        <h3 v-if="chapter.lab">章节实验</h3>
        <p v-if="chapter.lab">{{ chapter.lab }}</p>
        <footer>
          <RouterLink :to="location()">返回课程总览</RouterLink>
          <RouterLink v-if="next" :to="location(next.id)">下一章 · {{ next.title }}</RouterLink>
          <RouterLink :to="{ name: 'evaluation', query: practiceQuery(entry, chapter) }">
            进入技能测评
          </RouterLink>
        </footer>
      </article>
      <article v-else class="chapter-sheet">
        <p class="meta">
          {{ entry.subject }}
          <span v-if="entry.version">· 版本 {{ entry.version }}</span>
          <span v-else-if="course.code">· {{ course.code }}</span>
          <span v-if="course.credits">· {{ course.credits }} 学分</span>
        </p>
        <h2>课程总览</h2>
        <p>
          共 {{ chapters.length }} 章
          <span v-if="course.total_hours">，{{ course.total_hours }} 学时</span>
          。
          <span v-if="course.audience">适合{{ course.audience }}。</span>
        </p>
        <h3 v-if="course.learning_outcomes?.length">完成课程后，你可以</h3>
        <ul v-if="course.learning_outcomes?.length">
          <li v-for="outcome in course.learning_outcomes" :key="outcome">{{ outcome }}</li>
        </ul>
        <RouterLink
          v-if="chapters.length"
          class="ui-btn-primary"
          :to="location((last || chapters[0]).id)"
        >
          {{ last ? '继续阅读 · ' + last.title : '阅读第一章' }}
        </RouterLink>
        <div v-if="entry.course_id" class="point-tools">
          <RouterLink :to="{ name: 'aiTutor', query: courseQuery(entry) }">询问课程导师</RouterLink>
          <RouterLink :to="{ name: 'evaluation', query: practiceQuery(entry) }">进入技能测评</RouterLink>
        </div>
      </article>
    </div>
  </main>
  <main v-else class="reader">
    <section class="chapter-sheet" role="alert">
      <h1>暂时无法打开课程</h1>
      <p>连接恢复后，可以重新加载当前版本。</p>
      <button class="ui-btn-primary" @click="router.go(0)">重新加载课程</button>
    </section>
  </main>
</template>
<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ChevronDown, FileText } from 'lucide-vue-next'
import { buildUrl } from '../api/request'
import { renderMarkdownText } from '../utils/contentPresentation'
import {
  courseLocation,
  courseQuery,
  practiceQuery,
  lastChapter,
  rememberCourse,
  rememberChapter,
} from '../utils/courseReading'
const route = useRoute()
const router = useRouter()
const entry = computed(() => route.meta.courseEntry)
const course = computed(() => entry.value?.course)
const chapters = computed(() => entry.value?.chapters || [])
const chapter = computed(() => chapters.value.find((ch) => ch.id === route.params.chapter))
const next = computed(() => chapters.value.find((ch) => ch.order === chapter.value?.order + 1))
const last = ref()
const recall = ref(false)
const revealed = ref(false)
const card = ref(0)
function location(chapterId) {
  return courseLocation(entry.value, chapterId, !route.params.courseSlug)
}
watch(
  [entry, chapter],
  ([selection, ch]) => {
    if (!selection) return
    recall.value = false
    revealed.value = false
    card.value = 0
    if (ch) rememberChapter(selection, ch.id)
    else rememberCourse(selection)
    last.value = ch || lastChapter(selection)
  },
  { immediate: true },
)
function nextCard() {
  card.value = (card.value + 1) % chapter.value.points.length
  revealed.value = false
}
watch(
  () => route.hash,
  (hash) => {
    if (hash) recall.value = false
  },
)
</script>
<style scoped>
.reader {
  max-width: 1250px;
  margin: auto;
  padding: clamp(22px, 3.2vw, 48px);
  overflow-wrap: anywhere;
}
.reader-title {
  margin-bottom: 24px;
}
.reader-title h1 {
  margin: 6px 0;
  font-size: clamp(2rem, 3vw, 2.8rem);
}
.reader-title p,
.chapter-sheet p,
.chapter-sheet li {
  color: var(--text-secondary);
}
.reader a {
  color: var(--accent-hover);
  text-underline-offset: 4px;
}
.reader-title a,
.point-tools,
.meta,
small {
  font-size: 0.83rem;
}
.reader-layout {
  display: grid;
  grid-template-columns: minmax(210px, 0.65fr) minmax(0, 1.8fr);
  gap: 20px;
  align-items: start;
}
.toc,
.chapter-sheet {
  background: #fff;
  border: 1px solid var(--border-default);
  border-radius: 14px;
}
.toc {
  padding: 18px 12px;
}
.toc h2 {
  font-size: 1rem;
  margin: 0 9px 12px;
}
.toc a {
  display: flex;
  align-items: baseline;
  gap: 10px;
  padding: 8px;
  border-radius: 7px;
  font-size: 0.88rem;
  color: var(--text-primary);
  text-decoration: none;
}
.toc a:hover,
.toc a.router-link-active {
  background: var(--accent-soft);
}
.toc span {
  font: 0.78rem var(--font-mono);
  color: var(--text-secondary);
}
.chapter-sheet {
  min-width: 0;
  padding: clamp(20px, 3vw, 36px);
}
.chapter-sheet h2 {
  margin: 8px 0;
  font-size: clamp(1.6rem, 2.6vw, 2rem);
}
.chapter-sheet h3 {
  margin: 26px 0 10px;
  font-size: 1.1rem;
}
.chapter-sheet ul {
  padding-left: 1.3em;
}
.chapter-sheet li {
  margin: 7px 0;
}
.topic-heading,
footer {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px;
}
.topic-heading button,
.recall button {
  border: 1px solid var(--border-strong);
  color: var(--accent-hover);
  background: white;
  border-radius: 7px;
  padding: 5px 9px;
  font-size: 0.83rem;
}
.point {
  padding: 15px 0;
  border-top: 1px solid var(--border-default);
}
.point[aria-current='location'] {
  background: var(--accent-soft);
  box-shadow: -6px 0 0 var(--accent-primary);
  padding-inline: 12px;
}
.point h4,
.point p {
  margin: 0 0 6px;
}
.point small {
  color: var(--text-secondary);
}
.point-tools {
  display: flex;
  flex-wrap: wrap;
  gap: 15px;
  margin-top: 5px;
}
.chapter-prose {
  margin: 1.35rem 0 2rem;
  line-height: 1.85;
  overflow-wrap: anywhere;
}
.chapter-prose :deep(pre),
.chapter-prose :deep(table) {
  max-width: 100%;
  overflow-x: auto;
  display: block;
}
.chapter-materials details {
  border: 1px solid var(--border-default);
  border-radius: 10px;
  margin: 8px 0;
  padding: 12px 16px;
  overflow-wrap: anywhere;
}
.chapter-materials summary {
  cursor: pointer;
  display: flex;
  align-items: center;
  gap: 9px;
  font-weight: 600;
}
.chapter-materials summary svg:last-child {
  margin-left: auto;
}
.chapter-materials details[open] summary svg:last-child {
  transform: rotate(180deg);
}
.filename {
  font: 0.8rem var(--font-mono);
}
.material-text {
  white-space: pre-wrap;
  line-height: 1.75;
  max-height: 24rem;
  overflow-y: auto;
  margin-bottom: 1rem;
}
.recall {
  padding: 20px;
  border: 1px solid #d8dfbe;
  background: #f5f6e9;
  border-radius: 10px;
}
.recall button {
  margin-right: 8px;
}
.chapter-sheet footer {
  border-top: 1px solid var(--border-default);
  margin-top: 25px;
  padding-top: 16px;
  font-size: 0.88rem;
}
.chapter-sheet a.ui-btn-primary {
  color: #fff;
}
@media (max-width: 800px) {
  .reader-layout {
    grid-template-columns: 1fr;
  }
  .toc {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .toc h2 {
    grid-column: 1/-1;
  }
  .toc a {
    font-size: 0.8rem;
  }
}
</style>
