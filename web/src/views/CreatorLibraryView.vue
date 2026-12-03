<script setup>
import { computed, nextTick, onMounted, reactive, ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { ArrowUpRight, BookOpen, FilePenLine, FolderOpen, Plus, Search, X } from 'lucide-vue-next'
import { createAuthorCourse, listAuthorCourses } from '../api/author'
import { formatAuthorDate } from '../utils/courseAuthoring'
import '../styles/course-authoring.css'

const router = useRouter()
const courses = ref([])
const loading = ref(true)
const error = ref('')
const createError = ref('')
const creating = ref(false)
const dialog = ref()
const titleInput = ref()
const search = ref('')
const filter = ref('all')
const form = reactive({ title: '', subject: '', description: '' })
const published = computed(() => courses.value.filter((course) => course.current_version).length)
const visible = computed(() => {
  const query = search.value.trim().toLocaleLowerCase()
  return courses.value.filter(
    (course) =>
      (filter.value === 'all' || (filter.value === 'published') === !!course.current_version) &&
      [course.title, course.subject].some((value) => (value || '').toLocaleLowerCase().includes(query)),
  )
})

function resetFilters() {
  search.value = ''
  filter.value = 'all'
}
async function load() {
  loading.value = true
  error.value = ''
  try {
    courses.value = (await listAuthorCourses()).items
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}
onMounted(load)

async function openCreate() {
  createError.value = ''
  dialog.value.showModal()
  await nextTick()
  titleInput.value?.focus()
}
async function create() {
  if (creating.value || !form.title.trim()) return
  creating.value = true
  createError.value = ''
  try {
    const course = await createAuthorCourse({
      title: form.title.trim(),
      subject: form.subject.trim(),
      description: form.description.trim(),
    })
    dialog.value.close()
    await router.push({ name: 'courseEditor', params: { id: course.id } })
  } catch (e) {
    createError.value = e.message
  } finally {
    creating.value = false
  }
}
</script>

<template>
  <main class="creator-shell">
    <header class="au-library-head">
      <div>
        <div class="au-eyebrow">
          <FilePenLine :size="17" />
          课程创作
        </div>
        <h1>我的课程</h1>
        <p>管理课程草稿、上传学习资料，向学生发布新版本。</p>
      </div>
      <button class="au-btn primary" @click="openCreate">
        <Plus :size="18" />
        新建课程
      </button>
    </header>
    <section class="au-library" aria-label="我的课程列表">
      <div class="au-toolbar">
        <div class="au-filters" aria-label="课程状态">
          <button
            v-for="f in [
              { key: 'all', label: '全部课程', count: courses.length },
              { key: 'draft', label: '草稿', count: courses.length - published },
              { key: 'published', label: '已发布', count: published },
            ]"
            :key="f.key"
            :aria-pressed="filter === f.key"
            @click="filter = f.key"
          >
            {{ f.label }}
            <span>{{ f.count }}</span>
          </button>
        </div>
        <label class="au-search">
          <Search :size="16" />
          <input
            v-model="search"
            type="search"
            aria-label="搜索我的课程"
            placeholder="按课程或学科搜索"
          />
        </label>
      </div>
      <p v-if="loading" class="au-empty" role="status">正在读取课程…</p>
      <div v-else-if="error" class="au-alert" role="alert">
        {{ error }}
        <button class="au-link" @click="load">重试</button>
      </div>
      <div v-else-if="!visible.length" class="au-empty">
        <span class="au-empty-icon"><FolderOpen :size="32" :stroke-width="1.4" /></span>
        <h2>{{ courses.length ? '未找到匹配的课程' : '创建你的第一门课' }}</h2>
        <p>
          {{
            courses.length ? '调整搜索词或课程状态。' : '从课程名称开始，逐章编写内容、添加资料和练习。'
          }}
        </p>
        <button v-if="!courses.length" class="au-btn" @click="openCreate">
          创建第一门课程
          <ArrowUpRight :size="16" />
        </button>
        <button v-else class="au-link" @click="resetFilters">显示全部课程</button>
      </div>
      <div v-else class="au-course-grid">
        <article v-for="course in visible" :key="course.id" class="au-course-card">
          <div class="au-card-top">
            <span class="au-course-symbol"><BookOpen :size="22" /></span>
            <span class="au-status" :class="{ live: course.current_version }">
              {{ course.current_version ? '已发布 · V' + course.current_version : '草稿' }}
            </span>
          </div>
          <p class="au-subject">{{ course.subject || '待填写学科' }}</p>
          <h2>
            <RouterLink :to="{ name: 'courseEditor', params: { id: course.id } }">
              {{ course.title || '未命名课程' }}
            </RouterLink>
          </h2>
          <div class="au-card-foot">
            <small>更新于 {{ formatAuthorDate(course.updated_at) }}</small>
            <RouterLink
              class="au-link"
              :aria-label="'编辑 ' + course.title"
              :to="{ name: 'courseEditor', params: { id: course.id } }"
            >
              编辑
              <ArrowUpRight :size="15" />
            </RouterLink>
          </div>
        </article>
      </div>
    </section>
    <dialog
      ref="dialog"
      class="au-dialog"
      aria-labelledby="au-create-title"
      @cancel="creating && $event.preventDefault()"
    >
      <form @submit.prevent="create">
        <header>
          <h2 id="au-create-title">新建课程</h2>
          <button
            type="button"
            class="au-icon-btn"
            aria-label="关闭"
            :disabled="creating"
            @click="dialog.close()"
          >
            <X :size="18" />
          </button>
        </header>
        <p>新课程将保存为仅你可见的草稿。</p>
        <label>
          课程名称
          <input
            ref="titleInput"
            v-model="form.title"
            maxlength="128"
            required
            placeholder="例如：世界建筑史入门"
          />
        </label>
        <label>
          学科
          <input v-model="form.subject" maxlength="64" placeholder="例如：建筑、艺术或历史" />
        </label>
        <label>
          课程简介
          <textarea
            v-model="form.description"
            rows="3"
            maxlength="10000"
            placeholder="学生将学到什么？"
          />
        </label>
        <p v-if="createError" class="au-alert" role="alert">{{ createError }}</p>
        <footer>
          <button type="button" class="au-btn" :disabled="creating" @click="dialog.close()">取消</button>
          <button class="au-btn primary" :disabled="creating || !form.title.trim()">
            {{ creating ? '正在创建…' : '创建草稿' }}
          </button>
        </footer>
      </form>
    </dialog>
  </main>
</template>
