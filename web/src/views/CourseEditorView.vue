<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate, RouterLink, useRoute, useRouter } from 'vue-router'
import {
  ArrowDown,
  ArrowLeft,
  ArrowUp,
  ArrowUpRight,
  BookOpen,
  Check,
  ChevronRight,
  Eye,
  FilePenLine,
  History,
  Layers,
  ListTree,
  Plus,
  RotateCcw,
  Save,
  Send,
  Settings2,
  Trash2,
  X,
} from 'lucide-vue-next'
import AuthorChapterForm from '../components/AuthorChapterForm.vue'
import AuthorDraftPreview from '../components/AuthorDraftPreview.vue'
import {
  createAuthorCourse,
  getAuthorCourse,
  getCourseVersion,
  publishAuthorCourse,
  rollbackAuthorCourse,
  saveAuthorCourse,
} from '../api/author'
import { emptyChapter, formatAuthorDate, publicationIssues } from '../utils/courseAuthoring'
import { getStoredUserId } from '../utils/user'
import '../styles/course-authoring.css'

const route = useRoute()
const router = useRouter()
const detail = ref(null)
const draft = ref(null)
const baseline = ref('')
const loading = ref(false)
const busy = ref(false)
const uploading = ref(false)
const conflict = ref(false)
const error = ref('')
const message = ref('')
const section = ref('settings')
const currentId = ref('')
const snapshot = ref(null)
const snapshotError = ref('')
const snapshotLoading = ref(false)
const dialog = ref()
const action = ref('')
const targetVersion = ref(null)
const localRevision = ref(null)
const editorOwner = getStoredUserId()
let loadSequence = 0
let versionSequence = 0
let cacheTimeout
let allowLeave = false
let forkId = null
const index = computed(() => draft.value?.chapters.findIndex((c) => c.id === currentId.value) ?? -1)
const active = computed(() => draft.value?.chapters[index.value])
const dirty = computed(() => Boolean(draft.value) && JSON.stringify(draft.value) !== baseline.value)
const hasChangesToPublish = computed(
  () => dirty.value || detail.value?.has_unpublished_changes !== false,
)
const locked = computed(() => busy.value || uploading.value)
const issues = computed(() => (draft.value ? publicationIssues(draft.value) : []))
const cacheKey = () => 'author-draft:' + editorOwner + ':' + detail.value.id

function persist() {
  clearTimeout(cacheTimeout)
  if (!detail.value || !draft.value) return
  try {
    if (dirty.value)
      sessionStorage.setItem(
        cacheKey(),
        JSON.stringify({ revision: localRevision.value, draft: draft.value }),
      )
    else sessionStorage.removeItem(cacheKey())
  } catch {
    /* The unload guard also covers tabs without available storage. */
  }
}
watch(
  draft,
  () => {
    clearTimeout(cacheTimeout)
    cacheTimeout = setTimeout(persist, 500)
  },
  { deep: true },
)

function acceptDetail(value) {
  detail.value = value
  baseline.value = JSON.stringify(value.draft)
  draft.value = JSON.parse(baseline.value)
  localRevision.value = value.revision
  conflict.value = false
  if (!draft.value.chapters.some((c) => c.id === currentId.value))
    currentId.value = draft.value.chapters[0]?.id || ''
  if (section.value === 'chapter' && !currentId.value) section.value = 'settings'
}
async function load(id, restore = true) {
  const seq = ++loadSequence
  ++versionSequence
  loading.value = true
  error.value = ''
  message.value = ''
  snapshot.value = null
  snapshotLoading.value = false
  forkId = null
  try {
    const value = await getAuthorCourse(id)
    if (seq !== loadSequence) return
    acceptDetail(value)
    if (restore) {
      let cache
      try {
        cache = JSON.parse(sessionStorage.getItem(cacheKey()))
      } catch {
        /* Ignore unreadable cache. */
      }
      if (
        cache?.draft &&
        Array.isArray(cache.draft.chapters) &&
        JSON.stringify(cache.draft) !== baseline.value
      ) {
        draft.value = cache.draft
        localRevision.value = cache.revision
        conflict.value = cache.revision !== value.revision
        message.value = '已恢复此标签页尚未保存的编辑。'
      }
    }
    persist()
  } catch (e) {
    if (seq === loadSequence) error.value = e.message
  } finally {
    if (seq === loadSequence) loading.value = false
  }
}
watch(
  () => route.params.id,
  (id) => {
    if (!id) return
    detail.value = null
    draft.value = null
    section.value = 'settings'
    currentId.value = ''
    load(id)
  },
  { immediate: true },
)

function beforeUnload(e) {
  persist()
  if (!dirty.value && !locked.value) return
  e.preventDefault()
  e.returnValue = ''
}
function leave() {
  if (allowLeave) return true
  persist()
  if (locked.value) {
    message.value = '正在处理请求，完成后即可离开。'
    return false
  }
  return !dirty.value || window.confirm('草稿尚未保存到服务器，确定离开编辑器？')
}
onBeforeRouteUpdate(leave)
onBeforeRouteLeave(leave)
onMounted(() => window.addEventListener('beforeunload', beforeUnload))
onBeforeUnmount(() => {
  ++loadSequence
  ++versionSequence
  persist()
  window.removeEventListener('beforeunload', beforeUnload)
})

function editChapter(id) {
  currentId.value = id
  section.value = 'chapter'
}
function addChapter() {
  const chapter = emptyChapter()
  draft.value.chapters.push(chapter)
  editChapter(chapter.id)
}
function move(offset) {
  const list = draft.value.chapters
  const target = index.value + offset
  if (target < 0 || target >= list.length) return
  const [c] = list.splice(index.value, 1)
  list.splice(target, 0, c)
}
function selectSection(value) {
  section.value = value
  if (value === 'versions') {
    versionSequence++
    snapshot.value = null
    snapshotLoading.value = false
    snapshotError.value = ''
  }
}
async function recordError(e) {
  error.value = e.message
  if (e.status !== 409) return
  try {
    const latest = await getAuthorCourse(detail.value.id)
    conflict.value = latest.revision !== localRevision.value
  } catch {
    // Preserve the editing buffer if the revision check loses its connection.
  }
}
async function saveChanges() {
  const result = await saveAuthorCourse(detail.value.id, localRevision.value, draft.value)
  acceptDetail(result)
  persist()
}
async function save() {
  if (locked.value || conflict.value) return
  if (!dirty.value) {
    message.value = '当前草稿已保存。'
    return
  }
  busy.value = true
  error.value = ''
  message.value = ''
  try {
    await saveChanges()
    message.value = '草稿已保存。'
  } catch (e) {
    await recordError(e)
  } finally {
    busy.value = false
  }
}
async function openConfirm(kind, number = null) {
  if (locked.value) return
  action.value = kind
  targetVersion.value = number
  await nextTick()
  dialog.value.showModal()
}
function closeDialog() {
  dialog.value?.close()
}
async function confirmAction() {
  if (locked.value) return
  if (action.value === 'publish' && issues.value.length) return
  const kind = action.value
  closeDialog()
  error.value = ''
  message.value = ''
  if (kind === 'delete') {
    const list = draft.value.chapters,
      pos = index.value
    list.splice(pos, 1)
    currentId.value = (list[pos] || list[pos - 1])?.id || ''
    if (!currentId.value) section.value = 'settings'
    return
  }
  if (kind === 'reload') {
    await load(detail.value.id, false)
    return
  }
  busy.value = true
  try {
    if (kind === 'publish') {
      if (dirty.value) await saveChanges()
      acceptDetail(await publishAuthorCourse(detail.value.id, localRevision.value))
      message.value = '课程已发布，学生现在可以打开版本 V' + detail.value.current_version + '。'
    } else if (kind === 'rollback') {
      acceptDetail(await rollbackAuthorCourse(detail.value.id, localRevision.value, targetVersion.value))
      snapshot.value = null
      message.value =
        '已回滚到 V' + targetVersion.value + ' 的内容，并发布为 V' + detail.value.current_version + '。'
    }
    persist()
  } catch (e) {
    await recordError(e)
  } finally {
    busy.value = false
  }
}
function goToIssue(issue) {
  closeDialog()
  if (issue.chapterId) editChapter(issue.chapterId)
  else section.value = 'settings'
}
async function readVersion(number) {
  const seq = ++versionSequence
  snapshotLoading.value = true
  snapshotError.value = ''
  snapshot.value = null
  try {
    const result = await getCourseVersion(detail.value.id, number)
    if (seq === versionSequence) snapshot.value = result
  } catch (e) {
    if (seq === versionSequence) snapshotError.value = e.message
  } finally {
    if (seq === versionSequence) snapshotLoading.value = false
  }
}
async function forkEdits() {
  if (locked.value) return
  busy.value = true
  error.value = ''
  try {
    if (!forkId)
      forkId = (
        await createAuthorCourse({
          title: (draft.value.title || '未命名课程').slice(0, 124) + ' 副本',
          subject: draft.value.subject,
        })
      ).id
    const target = await getAuthorCourse(forkId)
    const copy = { ...draft.value, title: target.title }
    await saveAuthorCourse(target.id, target.revision, copy)
    try {
      sessionStorage.removeItem(cacheKey())
    } catch {
      /* Storage may be unavailable. */
    }
    allowLeave = true
    await router.push({ name: 'courseEditor', params: { id: target.id } })
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
    allowLeave = false
  }
}
</script>

<template>
  <main class="creator-shell">
    <RouterLink :to="{ name: 'creator' }" class="au-back">
      <ArrowLeft :size="15" />
      我的课程
    </RouterLink>
    <p v-if="loading" class="au-empty" role="status">正在读取课程草稿…</p>
    <div v-else-if="!detail" class="au-alert" role="alert">
      {{ error }}
      <button class="au-link" @click="load(route.params.id)">重新读取</button>
    </div>
    <template v-else>
      <header class="au-editor-head">
        <div>
          <div class="au-eyebrow">
            <FilePenLine :size="15" />
            课程编辑器
            <span class="au-status" :class="{ live: detail.current_version }">
              {{ detail.current_version ? '已发布 · V' + detail.current_version : '草稿' }}
            </span>
          </div>
          <h1>{{ draft.title || '未命名课程' }}</h1>
        </div>
        <div class="au-editor-actions">
          <small class="au-save-state" role="status">
            <span v-if="dirty" class="au-dot"></span>
            <Check v-else :size="14" />
            {{
              busy
                ? '正在提交…'
                : dirty
                  ? '有未保存的编辑'
                  : detail.current_version && detail.has_unpublished_changes
                    ? '草稿已保存，待发布'
                    : '草稿已保存'
            }}
          </small>
          <button class="au-btn" :disabled="locked || conflict || !dirty" @click="save">
            <Save :size="16" />
            保存草稿
          </button>
          <button
            class="au-btn primary"
            :disabled="locked || conflict || !hasChangesToPublish"
            :title="hasChangesToPublish ? '发布当前草稿' : '学生看到的内容已是最新版本'"
            @click="openConfirm('publish')"
          >
            <Send :size="16" />
            发布课程
          </button>
        </div>
      </header>
      <p v-if="message" class="au-notice" role="status">{{ message }}</p>
      <p v-if="error" class="au-alert" role="alert">{{ error }}</p>
      <div v-if="conflict" class="au-alert" role="alert">
        <strong>服务器已有较新的草稿，你的输入仍保留在这里。</strong>
        <div class="au-inline-actions">
          <button class="au-btn compact" :disabled="locked" @click="forkEdits">另存为新课程</button>
          <button class="au-btn compact" :disabled="locked" @click="openConfirm('reload')">
            载入服务器草稿
          </button>
        </div>
      </div>
      <div class="au-layout">
        <aside class="au-outline" aria-label="课程编辑导航">
          <div class="au-outline-head">
            <ListTree :size="16" />
            <strong>课程大纲</strong>
          </div>
          <fieldset :disabled="locked" class="au-nav-group">
            <button
              :aria-current="section === 'settings' ? 'page' : undefined"
              @click="selectSection('settings')"
            >
              <Settings2 />
              课程设置
            </button>
            <div class="au-outline-label">
              章节
              <span>{{ draft.chapters.length }}</span>
            </div>
            <button
              v-for="(c, ci) in draft.chapters"
              :key="c.id"
              :aria-current="section === 'chapter' && currentId === c.id ? 'page' : undefined"
              @click="editChapter(c.id)"
            >
              <small>{{ String(ci + 1).padStart(2, '0') }}</small>
              <span>{{ c.title || '未命名章节' }}</span>
            </button>
            <button class="au-add" @click="addChapter">
              <Plus />
              添加章节
            </button>
            <div class="au-nav-divider"></div>
            <button
              :aria-current="section === 'preview' ? 'page' : undefined"
              @click="selectSection('preview')"
            >
              <Eye />
              草稿预览
            </button>
            <button
              :aria-current="section === 'versions' ? 'page' : undefined"
              @click="selectSection('versions')"
            >
              <History />
              版本记录
            </button>
          </fieldset>
          <RouterLink
            v-if="detail.current_version"
            class="au-public-link"
            :to="{ name: 'catalogCourse', params: { courseSlug: detail.slug } }"
          >
            <BookOpen :size="15" />
            打开学生端
            <ArrowUpRight :size="14" />
          </RouterLink>
        </aside>
        <div class="au-editor-main">
          <fieldset v-if="section === 'settings'" class="au-panel" :disabled="busy">
            <div class="au-section-head">
              <div class="au-section-title">
                <Settings2 />
                <h2>课程设置</h2>
              </div>
            </div>
            <label>
              课程名称
              <input v-model="draft.title" maxlength="128" />
            </label>
            <label>
              学科
              <input v-model="draft.subject" maxlength="64" placeholder="填写适合这门课程的学科" />
            </label>
            <label>
              课程简介
              <textarea v-model="draft.description" rows="4" maxlength="10000" />
            </label>
            <div v-if="!draft.chapters.length" class="au-first-chapter">
              <Layers :size="22" />
              <div>
                <strong>课程还没有章节</strong>
                <p>使用大纲中的“添加章节”开始编写学习内容。</p>
              </div>
            </div>
          </fieldset>
          <template v-if="section === 'chapter' && active">
            <div class="au-chapter-bar">
              <small>
                课程大纲
                <ChevronRight :size="13" />
                第 {{ index + 1 }} 章
              </small>
              <div>
                <button
                  class="au-icon-btn"
                  aria-label="上移章节"
                  :disabled="locked || index === 0"
                  @click="move(-1)"
                >
                  <ArrowUp :size="15" />
                </button>
                <button
                  class="au-icon-btn"
                  aria-label="下移章节"
                  :disabled="locked || index === draft.chapters.length - 1"
                  @click="move(1)"
                >
                  <ArrowDown :size="15" />
                </button>
                <button
                  class="au-icon-btn danger"
                  aria-label="删除章节"
                  :disabled="locked"
                  @click="openConfirm('delete')"
                >
                  <Trash2 :size="15" />
                </button>
              </div>
            </div>
            <fieldset class="au-form-wrapper" :disabled="busy">
              <AuthorChapterForm
                :key="active.id"
                v-model="draft.chapters[index]"
                :index="index"
                @uploading="uploading = $event"
              />
            </fieldset>
          </template>
          <section v-if="section === 'preview'" class="au-panel">
            <div class="au-section-head">
              <div class="au-section-title">
                <Eye />
                <h2>草稿预览</h2>
              </div>
              <span class="au-count">仅作者可见</span>
            </div>
            <AuthorDraftPreview :draft="draft" />
          </section>
          <section v-if="section === 'versions'" class="au-panel">
            <div class="au-section-head">
              <div class="au-section-title">
                <History />
                <h2>版本记录</h2>
              </div>
              <span class="au-count">{{ detail.versions.length }} 个版本</span>
            </div>
            <p v-if="!detail.versions.length" class="au-help">
              首次发布后，可以在这里查看每版内容并回滚。
            </p>
            <div v-for="version in detail.versions" :key="version.number" class="au-version">
              <div class="au-version-info">
                <strong>V{{ version.number }}</strong>
                <span v-if="version.number === detail.current_version" class="au-status live">
                  当前发布
                </span>
                <small>
                  {{ formatAuthorDate(version.created_at) }}
                  <template v-if="version.restored_from">
                    · 从 V{{ version.restored_from }} 恢复
                  </template>
                </small>
              </div>
              <div class="au-inline-actions">
                <button class="au-link" @click="readVersion(version.number)">查看内容</button>
                <button
                  v-if="version.number !== detail.current_version"
                  class="au-link"
                  :disabled="locked || conflict"
                  @click="openConfirm('rollback', version.number)"
                >
                  <RotateCcw :size="13" />
                  回滚到此版本
                </button>
              </div>
            </div>
            <p v-if="snapshotLoading" role="status">正在读取版本…</p>
            <p v-if="snapshotError" class="au-alert" role="alert">{{ snapshotError }}</p>
            <div v-if="snapshot" class="au-snapshot">
              <div class="au-subhead">
                <h3>V{{ snapshot.number }} 内容快照</h3>
                <button class="au-icon-btn" aria-label="关闭快照" @click="snapshot = null">
                  <X :size="16" />
                </button>
              </div>
              <AuthorDraftPreview :draft="snapshot.draft" />
            </div>
          </section>
        </div>
      </div>
      <dialog ref="dialog" class="au-dialog" aria-labelledby="au-confirm-title">
        <header>
          <h2 id="au-confirm-title">
            {{
              {
                publish: issues.length ? '发布前还需完善' : '发布课程',
                rollback: '回滚课程版本',
                delete: '删除章节',
                reload: '载入服务器草稿',
              }[action]
            }}
          </h2>
          <button class="au-icon-btn" aria-label="关闭" @click="closeDialog"><X :size="17" /></button>
        </header>
        <template v-if="action === 'publish' && issues.length">
          <p>点击条目即可返回相应位置。</p>
          <ul class="au-issues">
            <li v-for="(issue, i) in issues" :key="i">
              <button @click="goToIssue(issue)">
                {{ issue.message }}
                <ChevronRight :size="14" />
              </button>
            </li>
          </ul>
        </template>
        <p v-else-if="action === 'publish'">
          将当前草稿发布为 V{{
            (detail.current_version || 0) + 1
          }}。发布后，学生即可阅读课程、提问和练习。{{ dirty ? '本次编辑会同时保存。' : '' }}
        </p>
        <p v-else-if="action === 'rollback'">
          将 V{{ targetVersion }} 的内容发布为新版本，并替换当前草稿。{{
            dirty ? '本标签页未保存的编辑也会被替换。' : ''
          }}历史版本将保留。
        </p>
        <p v-else-if="action === 'delete'">
          将从草稿中删除“{{ active?.title || '未命名章节' }}”及其资料、知识点和练习。
        </p>
        <p v-else>将以服务器上的内容替换此标签页的编辑。如需保留本地内容，请先另存为新课程。</p>
        <footer>
          <button class="au-btn" @click="closeDialog">
            {{ action === 'publish' && issues.length ? '继续编辑' : '取消' }}
          </button>
          <button
            v-if="action !== 'publish' || !issues.length"
            class="au-btn primary"
            @click="confirmAction"
          >
            {{
              { publish: '确认发布', rollback: '确认回滚', delete: '确认删除', reload: '确认载入' }[
                action
              ]
            }}
          </button>
        </footer>
      </dialog>
    </template>
  </main>
</template>
