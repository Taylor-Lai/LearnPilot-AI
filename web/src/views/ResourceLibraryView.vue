<template>
  <main class="study-page library-page">
    <header class="study-heading">
      <div>
        <h1>学习资料库</h1>
        <p>查找讲义、课程原文和练习，把读到的问题带去讨论。</p>
      </div>
      <label class="course-picker">
        资料范围
        <select :value="scope" @change="changeScope($event.target.value)">
          <option value="">公共资源</option>
          <option v-for="course in courses" :key="course.id" :value="String(course.id)">
            {{ course.name }}
          </option>
        </select>
      </label>
    </header>
    <div class="library-layout">
      <aside class="library-index">
        <h2>
          <LibraryBig :size="18" />
          资料类型
        </h2>
        <button
          v-for="entry in types"
          :key="entry.value"
          :class="{ active: type === entry.value }"
          @click="type = entry.value"
        >
          {{ entry.label }}
          <span>{{ entry.count }}</span>
        </button>
      </aside>
      <section class="library-results">
        <div class="library-tools">
          <label class="search-field">
            <Search :size="19" />
            <input
              :value="query"
              @input="changeKeyword($event.target.value)"
              aria-label="搜索资料"
              placeholder="搜索标题、知识点或正文"
              type="search"
            />
          </label>
          <select v-model="sort" aria-label="排序">
            <option value="default">默认排序</option>
            <option value="latest">最新优先</option>
            <option v-if="!scope" value="hot">热门优先</option>
          </select>
        </div>
        <div class="library-subhead">
          <h2>{{ type ? label(type) : '全部资料' }}</h2>
          <div>
            <select v-if="categories.length" v-model="category" aria-label="筛选分类">
              <option value="">全部分类</option>
              <option v-for="item in categories" :key="item">{{ item }}</option>
            </select>
            <span v-if="!loading">{{ filtered.length }} 份</span>
          </div>
        </div>
        <p v-if="coursesError" class="notice">
          课程目录加载失败。
          <span v-if="requestedName && !scope">已改为搜索公共资源。</span>
          <button @click="loadCourses">重试</button>
        </p>
        <p v-else-if="requestedName && !scope && !resolvingScope" class="notice">
          未找到课程“{{ requestedName }}”，已改为搜索公共资源。
        </p>
        <p v-if="loading" class="study-card blank" role="status">正在读取资料…</p>
        <div v-else-if="error" class="study-card blank" role="alert">
          <p>{{ error }}</p>
          <button @click="load">重新加载</button>
          <RouterLink v-for="ch in localChapters" :key="ch.key" :to="ch.to">
            {{ ch.bundled ? '阅读本地章节' : '阅读课程章节' }} · {{ ch.title }}
          </RouterLink>
          <RouterLink v-if="!localChapters.length" to="/courses">浏览课程目录</RouterLink>
        </div>
        <div v-else-if="!filtered.length" class="study-card blank">
          <BookOpen :size="28" />
          <h3>没有匹配的资料</h3>
          <button @click="resetFilters">清除筛选</button>
        </div>
        <div v-else class="file-list">
          <article v-for="item in visible" :key="item.id" class="file-row">
            <div class="file-icon">
              <component
                :is="item.type === 'video' ? Film : item.type === 'ppt' ? Presentation : FileText"
                :size="22"
              />
            </div>
            <div class="file-copy">
              <p class="source-meta">
                {{ label(item.type) }}
                <template v-if="item.category">· {{ item.category }}</template>
              </p>
              <h3>
                <button @click="openItem(item)">{{ item.title }}</button>
              </h3>
              <p v-if="item.summary" class="file-description">{{ item.summary }}</p>
              <small v-if="item.source">{{ item.source }}</small>
            </div>
            <button class="open-file" :aria-label="'查看' + item.title" @click="openItem(item)">
              <ArrowUpRight :size="18" />
            </button>
          </article>
        </div>
        <nav v-if="pages > 1" class="library-pages" aria-label="资料分页">
          <button :disabled="page <= 1" @click="page--">上一页</button>
          <span>{{ page }} / {{ pages }}</span>
          <button :disabled="page >= pages" @click="page++">下一页</button>
        </nav>
      </section>
    </div>
    <dialog ref="reader" class="reader" @cancel.prevent="closeReader" @click="onBackdrop">
      <div class="reader-head">
        <span>
          <BookOpen :size="16" />
          资料阅读
        </span>
        <button aria-label="关闭资料" @click="closeReader"><X :size="20" /></button>
      </div>
      <div class="reader-body">
        <p v-if="reading" role="status">正在打开资料…</p>
        <p v-else-if="readerError" role="alert">{{ readerError }}</p>
        <template v-else-if="detail">
          <p class="source-meta">{{ detail.source || label(detail.type) }}</p>
          <h2>{{ detail.title }}</h2>
          <p v-if="detail.archived" role="status">
            历史引用 · 当前课程已更新。以下为这次回答保存的原文摘录。
          </p>
          <div v-else class="reader-actions">
            <a v-if="detail.url" :href="detail.url" target="_blank" rel="noopener noreferrer">
              打开原文
              <ArrowUpRight :size="15" />
            </a>
            <button @click="discuss">
              <MessagesSquare :size="15" />
              向助教提问
            </button>
          </div>
          <blockquote v-if="detail.archived" class="study-prose">{{ detail.content }}</blockquote>
          <div v-else-if="citation" class="study-prose source-transcript">
            <span>{{ citation.before }}</span>
            <mark ref="highlight">{{ citation.quote }}</mark>
            <span>{{ citation.after }}</span>
          </div>
          <div
            v-else-if="detail.content"
            class="study-prose"
            v-html="
              detail.sourceType === 'authored_course'
                ? renderMarkdownText(detail.content)
                : renderMarkdown(detail.content)
            "
          ></div>
          <p v-else>{{ detail.summary || '此资料提供外部链接，可打开原文阅读。' }}</p>
        </template>
      </div>
    </dialog>
  </main>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { courses as catalogCourses, refreshCatalog } from '../stores/courseCatalog'
import { courseLocation } from '../utils/courseReading'
import {
  ArrowUpRight,
  BookOpen,
  FileText,
  Film,
  LibraryBig,
  MessagesSquare,
  Presentation,
  Search,
  X,
} from 'lucide-vue-next'
import {
  getCourseMaterials,
  getCourses,
  getResourceList,
  getResourceDetail,
  viewResource,
} from '../api/resource'
import { renderMarkdown, renderMarkdownText } from '../utils/contentPresentation'
import { getTutorCitation } from '../api/tutor'
import { externalSource } from '../utils/tutorNotebook'
import { getStoredUserId } from '../utils/user'

const route = useRoute()
const router = useRouter()
const scope = computed(() => String(route.query.course || ''))
const query = computed(() => String(route.query.keyword || ''))
const requestedName = computed(() => String(route.query.courseName || '').trim())
const type = ref('')
const category = ref('')
const sort = ref(route.query.sort || 'default')
const page = ref(1)
const courses = ref([])
const coursesLoading = ref(true)
const matchedCourse = computed(() => courses.value.find((course) => course.name === requestedName.value))
const resolvingScope = computed(() =>
  Boolean(!scope.value && requestedName.value && (coursesLoading.value || matchedCourse.value)),
)
const localChapters = computed(() => {
  const term = query.value.trim().toLowerCase()
  if (!term) return []
  const courseName =
    requestedName.value || courses.value.find((item) => String(item.id) === scope.value)?.name
  const matchingId = catalogCourses.value.find(
    (entry) => entry.course_id && String(entry.course_id) === scope.value,
  )
  const entries = matchingId
    ? [matchingId]
    : catalogCourses.value.filter((entry) => {
        if (scope.value) return !entry.course_id && entry.course.name === courseName
        return !courseName || entry.course.name === courseName
      })
  return entries.flatMap((entry) =>
    entry.chapters
      .filter((ch) =>
        [ch.title, ...ch.points.map((p) => p.name + ' ' + (p.description || ''))]
          .join(' ')
          .toLowerCase()
          .includes(term),
      )
      .map((ch) => ({
        key: entry.slug + '/' + ch.id,
        bundled: !entry.course_id,
        title: ch.title,
        to: courseLocation(entry, ch.id),
      })),
  )
})
const items = ref([])
const loading = ref(true)
const error = ref('')
const coursesError = ref(false)
const reader = ref(null)
const reading = ref(false)
const readerError = ref('')
const detail = ref(null)
const highlight = ref(null)
const citation = computed(() => {
  const item = detail.value
  const saved = item?.savedCitation
  const start = route.query.cite ? saved?.quote_start : route.query.start
  const end = route.query.cite ? saved?.quote_end : route.query.end
  if (!item?.content || !/^\d+$/.test(start) || !/^\d+$/.test(end)) return null
  // API offsets count Unicode code points, including non-BMP characters.
  const text = Array.from(item.content)
  const first = Number(start),
    last = Number(end)
  if (first >= last || last > text.length) return null
  const quote = text.slice(first, last).join('')
  if (saved ? quote !== saved.snippet : item.content.indexOf(quote) !== item.content.lastIndexOf(quote))
    return null
  return {
    before: text.slice(0, first).join(''),
    quote,
    after: text.slice(last).join(''),
  }
})
watch(highlight, async (element) => {
  if (!element) return
  await nextTick()
  element.scrollIntoView({ block: 'center' })
})
const labels = {
  document: '文档',
  ppt: '课件',
  video: '视频',
  lecture: '讲义',
  markdown: '文档',
  exercise: '练习',
  dataset: '数据集',
  code: '代码',
}
const label = (key) => labels[key] || key || '资料'
const types = computed(() => {
  const counts = new Map()
  items.value.forEach((item) => counts.set(item.type, (counts.get(item.type) || 0) + 1))
  return [
    { value: '', label: '全部类型', count: items.value.length },
    ...Array.from(counts, ([value, count]) => ({ value, label: label(value), count })),
  ]
})
const categories = computed(() => [...new Set(items.value.map((item) => item.category).filter(Boolean))])
const filtered = computed(() =>
  items.value
    .filter(
      (item) =>
        (!type.value || item.type === type.value) &&
        (!category.value || item.category === category.value) &&
        (!scope.value ||
          [item.title, item.content, item.source]
            .join(' ')
            .toLowerCase()
            .includes(query.value.toLowerCase())),
    )
    .sort((a, b) =>
      sort.value === 'hot'
        ? b.popularity - a.popularity
        : sort.value === 'latest'
          ? b.id - a.id
          : a.id - b.id,
    ),
)
const pages = computed(() => Math.ceil(filtered.value.length / 10))
const visible = computed(() => filtered.value.slice((page.value - 1) * 10, page.value * 10))
function normalize(item) {
  return {
    id: item.id,
    title: item.title,
    type: item.resource_type || item.type || 'document',
    sourceType: item.source_type,
    content: item.content,
    summary: item.summary || item.description || '',
    category: item.category,
    source: item.source_name || item.author || item.source,
    url: externalSource(item.source_url || item.url),
    popularity: (item.views || 0) + (item.likes || 0),
  }
}
let revision = 0
let opened = 0
let timer
async function loadCourses() {
  coursesLoading.value = true
  coursesError.value = false
  try {
    courses.value = await getCourses()
  } catch {
    coursesError.value = true
  } finally {
    coursesLoading.value = false
  }
}
async function load() {
  const version = ++revision
  loading.value = true
  error.value = ''
  try {
    const all = scope.value
      ? await getCourseMaterials(scope.value)
      : (await getResourceList({ keyword: query.value })).items
    if (version === revision) items.value = all.map(normalize)
  } catch (cause) {
    if (version === revision) {
      items.value = []
      error.value = cause.message || '资料加载失败。'
    }
  } finally {
    if (version === revision) loading.value = false
  }
}
function resetFilters() {
  type.value = ''
  category.value = ''
  page.value = 1
  changeKeyword('')
}
function changeScope(id) {
  type.value = ''
  category.value = ''
  page.value = 1
  sort.value = 'default'
  router.push({
    path: route.path,
    query: {
      ...route.query,
      course: id || undefined,
      courseName: undefined,
      open: undefined,
      start: undefined,
      end: undefined,
      turn: undefined,
      cite: undefined,
      sort: undefined,
    },
  })
}
function changeKeyword(value) {
  router.replace({ path: route.path, query: { ...route.query, keyword: value || undefined } })
}
watch(
  [matchedCourse, scope, query],
  ([match, id]) => {
    if (match && !id)
      router.replace({
        path: route.path,
        query: { ...route.query, course: String(match.id), courseName: undefined },
      })
  },
  { immediate: true },
)
watch([type, sort, category], () => {
  page.value = 1
})
watch(query, () => {
  page.value = 1
  if (!scope.value && !resolvingScope.value) {
    clearTimeout(timer)
    ++revision
    loading.value = true
    timer = setTimeout(load, 220)
  }
})
watch(
  [scope, () => route.query.open, resolvingScope, () => route.query.turn, () => route.query.cite],
  async ([newScope, id, resolving], previous) => {
    if (resolving) {
      clearTimeout(timer)
      ++revision
      loading.value = true
      return
    }
    const needsLoad = !previous.length || newScope !== previous[0] || previous[2]
    if (needsLoad) {
      clearTimeout(timer)
      await load()
    }
    if (scope.value !== newScope || route.query.open !== id || resolvingScope.value) return
    if (Number(id) > 0) await readItem(Number(id))
    else {
      ++opened
      reader.value?.close()
    }
  },
  { immediate: true },
)
function openItem(item) {
  router.push({
    path: route.path,
    query: {
      ...route.query,
      open: item.id,
      start: undefined,
      end: undefined,
      turn: undefined,
      cite: undefined,
    },
    state: { libraryReader: true },
  })
}
async function readItem(id) {
  const version = ++opened
  detail.value = null
  readerError.value = ''
  reading.value = true
  if (!reader.value?.open) reader.value?.showModal()
  try {
    let row = scope.value
      ? items.value.find((item) => item.id === id)
      : normalize(await getResourceDetail(id))
    const { turn, cite } = route.query
    if (scope.value && getStoredUserId() && /^\d+$/.test(turn) && /^\d+$/.test(cite)) {
      let saved
      try {
        saved = await getTutorCitation(turn, cite)
      } catch (cause) {
        // A shared course link still opens its public material without access to the original conversation.
        if (!row || cause.status !== 404) throw cause
      }
      if (saved?.resource_id === id && Number(saved.course_id) === Number(scope.value)) {
        if (saved.archived) {
          row = { title: saved.title, source: saved.location, content: saved.snippet, archived: true }
        } else if (row) {
          row = { ...row, savedCitation: saved }
        }
      }
    }
    if (!row) throw new Error('当前课程版本中找不到这份资料。之前回答所用的原文摘录保存在对话中。')
    if (version === opened) detail.value = row
    if (!scope.value) viewResource(id).catch(() => {})
  } catch (cause) {
    if (version === opened) readerError.value = cause.message
  } finally {
    if (version === opened) reading.value = false
  }
}
function closeReader() {
  if (window.history.state?.libraryReader) {
    router.back()
    return
  }
  const next = { ...route.query }
  delete next.open
  delete next.start
  delete next.end
  delete next.turn
  delete next.cite
  router.replace({ path: route.path, query: next })
}
function onBackdrop(event) {
  if (event.target === reader.value) closeReader()
}
function discuss() {
  const source = detail.value
  const excerpt = (source.content || source.summary || '').replace(/\s+/g, ' ').slice(0, 320)
  const question = `我在阅读《${source.title}》。${excerpt ? '文中提到：“' + excerpt + '”。' : ''}请用一个例子解释其中的核心概念。`
  reader.value?.close()
  router.push({
    path: '/ai-tutor',
    query: {
      ...(scope.value
        ? { course: scope.value, resource_id: source.id, materialTitle: source.title }
        : {}),
      question,
    },
  })
}
onMounted(loadCourses)
onMounted(refreshCatalog)
onBeforeUnmount(() => {
  clearTimeout(timer)
  ++opened
  ++revision
})
</script>
<style scoped src="../styles/study-workspace.css"></style>
<style scoped>
.source-transcript {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.source-transcript mark {
  background: #ffedb0;
  color: #413715;
}
</style>
