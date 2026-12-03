<script setup>
import { onBeforeUnmount, ref } from 'vue'
import {
  ChevronDown,
  FileText,
  ListChecks,
  Paperclip,
  Plus,
  Tags,
  Trash2,
  Upload,
} from 'lucide-vue-next'
import AuthorItemActions from './AuthorItemActions.vue'
import { parseAuthorMaterial } from '../api/author'
import { displayedOptions, newContentId, questionKinds } from '../utils/courseAuthoring'

const chapter = defineModel({ type: Object, required: true })
defineProps({ index: { type: Number, required: true } })
const emit = defineEmits(['uploading'])
const uploadMessage = ref('')
const uploadError = ref('')
const importing = ref(false)
const expanded = ref(new Set())
let controller
onBeforeUnmount(() => controller?.abort())

function addPoint() {
  const id = newContentId()
  chapter.value.points.push({ id, name: '', description: '' })
  expanded.value.add(id)
}
function toggleItem(id) {
  if (expanded.value.has(id)) expanded.value.delete(id)
  else expanded.value.add(id)
}
function removePoint(point) {
  const linked = chapter.value.questions.filter((q) => q.point_id === point.id)
  if (
    !window.confirm(
      linked.length
        ? '删除后，关联此知识点的练习需要重新选择知识点。确定删除？'
        : '确定删除这个知识点？',
    )
  )
    return
  for (const question of linked) question.point_id = ''
  chapter.value.points = chapter.value.points.filter((item) => item.id !== point.id)
}
function addQuestion() {
  const id = newContentId()
  chapter.value.questions.push({
    id,
    kind: 'single_choice',
    stem: '',
    point_id: chapter.value.points[0]?.id || '',
    options: ['', ''],
    answer: 0,
    explanation: '',
    correct_indices: [],
    reference: '',
  })
  expanded.value.add(id)
}
function removeOption(question, index) {
  question.options.splice(index, 1)
  question.correct_indices = (question.correct_indices || [])
    .filter((i) => i !== index)
    .map((i) => (i > index ? i - 1 : i))
  if (question.answer === index) question.answer = -1
  else if (question.answer > index) question.answer--
}
function changeKind(question, kind) {
  question.kind = kind
  if (['single_choice', 'multiple_choice'].includes(kind)) {
    while (question.options.length < 2) question.options.push('')
  }
  if (kind === 'true_false' && ![0, 1].includes(question.answer)) question.answer = 0
  if (kind === 'multiple_choice') question.correct_indices ??= []
}
function removeItem(field, index, noun) {
  if (window.confirm('确定从本章删除这' + noun + '？')) chapter.value[field].splice(index, 1)
}
function moveItem(items, index, offset) {
  const next = index + offset
  if (next < 0 || next >= items.length) return
  const [item] = items.splice(index, 1)
  items.splice(next, 0, item)
}
async function importFile(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (!file || importing.value) return
  uploadError.value = ''
  uploadMessage.value = ''
  if (file.size > 8 * 1024 * 1024) {
    uploadError.value = '文件超过 8 MB，请缩小文件后重新上传。'
    return
  }
  const original = chapter.value
  importing.value = true
  emit('uploading', true)
  controller = new AbortController()
  try {
    const material = await parseAuthorMaterial(file, controller.signal)
    if (chapter.value.id !== original.id || controller.signal.aborted) return
    original.materials.push(material)
    uploadMessage.value = '已导入 ' + material.filename + '，保存草稿后可在其他设备继续编辑。'
  } catch (e) {
    if (!controller.signal.aborted) uploadError.value = e.message
  } finally {
    importing.value = false
    emit('uploading', false)
  }
}
const letter = (index) => String.fromCharCode(65 + index)
</script>

<template>
  <div class="au-chapter-form">
    <section class="au-panel">
      <div class="au-section-head">
        <div class="au-section-title">
          <FileText />
          <h2>章节内容</h2>
        </div>
        <span class="au-count">第 {{ index + 1 }} 章</span>
      </div>
      <label>
        章节名称
        <input v-model="chapter.title" maxlength="200" placeholder="输入章节名称" />
      </label>
      <label>
        章节正文
        <textarea
          v-model="chapter.body"
          rows="9"
          maxlength="500000"
          placeholder="编写学习内容，支持 Markdown 标题、列表、链接和代码块。"
        />
      </label>
    </section>
    <section class="au-panel">
      <div class="au-section-head">
        <div class="au-section-title">
          <Paperclip />
          <h2>学习资料</h2>
          <span class="au-count">{{ chapter.materials.length }}</span>
        </div>
      </div>
      <label class="au-upload" :class="{ disabled: importing }">
        <Upload :size="20" />
        <span>
          <strong>{{ importing ? '正在解析资料…' : '上传资料' }}</strong>
          <small>TXT、Markdown、含文字的 PDF 或 DOCX，单份最多 8 MB</small>
        </span>
        <input
          type="file"
          aria-label="上传资料"
          accept=".txt,.md,.pdf,.docx"
          :disabled="importing"
          @change="importFile"
        />
      </label>
      <p v-if="uploadMessage" class="au-note" role="status">{{ uploadMessage }}</p>
      <p v-if="uploadError" class="au-alert" role="alert">{{ uploadError }}</p>
      <details v-for="(material, mi) in chapter.materials" :key="material.id" class="au-material">
        <summary>
          <FileText :size="15" />
          <strong>{{ material.title || '未命名资料' }}</strong>
          <small>{{ material.filename }}</small>
        </summary>
        <div>
          <label>
            资料标题
            <input v-model="material.title" maxlength="200" />
          </label>
          <label>
            资料正文
            <textarea v-model="material.text" rows="7" maxlength="500000" />
          </label>
          <AuthorItemActions
            noun="资料"
            :index="mi"
            :count="chapter.materials.length"
            @move="moveItem(chapter.materials, mi, $event)"
            @remove="removeItem('materials', mi, '份资料')"
          />
        </div>
      </details>
    </section>
    <section class="au-panel">
      <div class="au-section-head">
        <div class="au-section-title">
          <Tags />
          <h2>知识点</h2>
          <span class="au-count">{{ chapter.points.length }}</span>
        </div>
        <button class="au-btn compact" @click="addPoint">
          <Plus :size="15" />
          添加知识点
        </button>
      </div>
      <p v-if="!chapter.points.length" class="au-help">
        添加本章要掌握的概念，练习可以关联到对应知识点。
      </p>
      <div v-for="(point, pi) in chapter.points" :key="point.id" class="au-subform">
        <div class="au-subhead">
          <button
            class="au-item-toggle"
            :aria-expanded="expanded.has(point.id)"
            @click="toggleItem(point.id)"
          >
            <ChevronDown :size="15" />
            <strong>知识点 {{ pi + 1 }}</strong>
            <span>{{ point.name || '未命名知识点' }}</span>
          </button>
          <AuthorItemActions
            noun="知识点"
            :index="pi"
            :count="chapter.points.length"
            @move="moveItem(chapter.points, pi, $event)"
            @remove="removePoint(point)"
          />
        </div>
        <template v-if="expanded.has(point.id)">
          <label>
            知识点名称
            <input v-model="point.name" maxlength="128" />
          </label>
          <label>
            知识点说明
            <textarea v-model="point.description" rows="2" maxlength="10000" />
          </label>
        </template>
      </div>
    </section>
    <section class="au-panel">
      <div class="au-section-head">
        <div class="au-section-title">
          <ListChecks />
          <h2>章节练习</h2>
          <span class="au-count">{{ chapter.questions.length }}</span>
        </div>
        <button class="au-btn compact" @click="addQuestion">
          <Plus :size="15" />
          添加练习
        </button>
      </div>
      <p v-if="!chapter.questions.length" class="au-help">可添加单选、多选、判断或简答自评题。</p>
      <div v-for="(q, qi) in chapter.questions" :key="q.id" class="au-subform">
        <div class="au-subhead">
          <button class="au-item-toggle" :aria-expanded="expanded.has(q.id)" @click="toggleItem(q.id)">
            <ChevronDown :size="15" />
            <strong>练习 {{ qi + 1 }}</strong>
            <span>{{ questionKinds[q.kind || 'single_choice'] }} · {{ q.stem || '待填写题干' }}</span>
          </button>
          <AuthorItemActions
            noun="练习"
            :index="qi"
            :count="chapter.questions.length"
            @move="moveItem(chapter.questions, qi, $event)"
            @remove="removeItem('questions', qi, '道练习')"
          />
        </div>
        <template v-if="expanded.has(q.id)">
          <label>
            题型
            <select :value="q.kind || 'single_choice'" @change="changeKind(q, $event.target.value)">
              <option v-for="(name, key) in questionKinds" :key="key" :value="key">{{ name }}</option>
            </select>
          </label>
          <label>
            题干
            <textarea v-model="q.stem" rows="2" maxlength="4000" />
          </label>
          <label>
            关联知识点
            <select v-model="q.point_id">
              <option value="">选择本章知识点</option>
              <option v-for="p in chapter.points" :key="p.id" :value="p.id">
                {{ p.name || '未命名知识点' }}
              </option>
            </select>
          </label>
          <template v-if="!q.kind || ['single_choice', 'multiple_choice'].includes(q.kind)">
            <div v-for="(_, oi) in q.options" :key="oi" class="au-option">
              <label>
                选项 {{ letter(oi) }}
                <input v-model="q.options[oi]" maxlength="900" />
              </label>
              <button
                v-if="q.options.length > 2"
                class="au-icon-btn danger"
                :aria-label="'移除选项 ' + letter(oi)"
                @click="removeOption(q, oi)"
              >
                <Trash2 :size="14" />
              </button>
            </div>
            <button v-if="q.options.length < 8" class="au-link" @click="q.options.push('')">
              <Plus :size="14" />
              添加选项
            </button>
          </template>
          <fieldset v-if="q.kind === 'multiple_choice'" class="au-answer-group">
            <legend>正确答案（至少两项）</legend>
            <label v-for="(_, oi) in q.options" :key="oi">
              <input v-model="q.correct_indices" type="checkbox" :value="oi" />
              选项 {{ letter(oi) }} 正确
            </label>
          </fieldset>
          <label v-else-if="q.kind === 'short_answer'">
            参考答案
            <textarea
              v-model="q.reference"
              maxlength="10000"
              rows="3"
              placeholder="供学生对照自评的答案要点"
            />
          </label>
          <label v-else>
            正确答案
            <select v-model.number="q.answer">
              <option disabled :value="-1">请选择</option>
              <option v-for="(o, oi) in displayedOptions(q)" :key="oi" :value="oi">
                {{ q.kind === 'true_false' ? o : '选项 ' + letter(oi) }}
              </option>
            </select>
          </label>
          <label>
            答案解析
            <textarea
              v-model="q.explanation"
              rows="2"
              maxlength="10000"
              placeholder="补充解题思路或点评"
            />
          </label>
        </template>
      </div>
    </section>
  </div>
</template>
