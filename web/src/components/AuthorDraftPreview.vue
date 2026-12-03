<script setup>
import { ref, watch } from 'vue'
import { BookOpen, FileText } from 'lucide-vue-next'
import { renderMarkdownText } from '../utils/contentPresentation'
import { displayedOptions, questionKinds } from '../utils/courseAuthoring'
const props = defineProps({ draft: { type: Object, required: true } })
const selected = ref({})
const written = ref({})
const multiple = ref({})
const checked = ref({})
watch(
  () => props.draft,
  () => {
    selected.value = {}
    multiple.value = {}
    written.value = {}
    checked.value = {}
  },
)

function toggleOption(id, index, chosen) {
  const values = new Set(multiple.value[id] || [])
  if (chosen) values.add(index)
  else values.delete(index)
  multiple.value[id] = [...values]
  delete checked.value[id]
}
function answered(question) {
  if (question.kind === 'short_answer') return Boolean(written.value[question.id]?.trim())
  if (question.kind === 'multiple_choice') return Boolean(multiple.value[question.id]?.length)
  return selected.value[question.id] !== undefined
}
function feedback(q) {
  if (q.kind === 'short_answer') return '参考答案：' + (q.reference || '待填写')
  if (q.kind === 'multiple_choice') {
    const correct = q.correct_indices || []
    const choices = multiple.value[q.id]
    return choices.length === correct.length && correct.every((i) => choices.includes(i))
      ? '回答正确。'
      : '正确选项：' + correct.map((i) => String.fromCharCode(65 + i)).join('、') + '。'
  }
  const label =
    q.kind === 'true_false'
      ? displayedOptions(q)[q.answer]
      : '选项 ' + String.fromCharCode(65 + q.answer)
  return selected.value[q.id] === q.answer ? '回答正确。' : '正确答案为' + label + '。'
}
</script>

<template>
  <div class="au-preview">
    <div class="au-preview-head">
      <span class="au-preview-subject">
        <BookOpen :size="16" />
        {{ draft.subject || '待填写学科' }}
      </span>
      <h2>{{ draft.title || '未命名课程' }}</h2>
      <p v-if="draft.description">{{ draft.description }}</p>
      <small>
        {{ draft.chapters.length }} 章 ·
        {{ draft.chapters.reduce((n, c) => n + c.questions.length, 0) }} 道练习
      </small>
    </div>
    <p v-if="!draft.chapters.length" class="au-empty">添加章节后即可预览课程内容。</p>
    <details
      v-for="(chapter, ci) in draft.chapters"
      :key="chapter.id"
      class="au-preview-chapter"
      :open="ci === 0"
    >
      <summary>
        <span>第 {{ ci + 1 }} 章</span>
        {{ chapter.title || '未命名章节' }}
      </summary>
      <div class="au-preview-body">
        <div v-if="chapter.body" class="au-prose" v-html="renderMarkdownText(chapter.body)"></div>
        <section v-if="chapter.materials.length">
          <h3>学习资料</h3>
          <details v-for="m in chapter.materials" :key="m.id" class="au-material">
            <summary>
              <FileText :size="15" />
              <strong>{{ m.title }}</strong>
              <small>{{ m.filename }}</small>
            </summary>
            <div class="au-source-text">{{ m.text }}</div>
          </details>
        </section>
        <section v-if="chapter.points.length">
          <h3>知识点</h3>
          <dl class="au-concepts">
            <div v-for="p in chapter.points" :key="p.id">
              <dt>{{ p.name || '未命名知识点' }}</dt>
              <dd v-if="p.description">{{ p.description }}</dd>
            </div>
          </dl>
        </section>
        <section v-if="chapter.questions.length">
          <h3>章节练习</h3>
          <fieldset v-for="(q, qi) in chapter.questions" :key="q.id" class="au-quiz">
            <legend>{{ qi + 1 }}. {{ q.stem || '待填写题干' }}</legend>
            <small>{{ questionKinds[q.kind || 'single_choice'] }}</small>
            <label v-if="q.kind === 'short_answer'">
              我的回答
              <textarea v-model="written[q.id]" rows="3" @input="delete checked[q.id]" />
            </label>
            <template v-else>
              <label v-for="(o, oi) in displayedOptions(q)" :key="oi">
                <input
                  v-if="q.kind === 'multiple_choice'"
                  type="checkbox"
                  :checked="multiple[q.id]?.includes(oi)"
                  @change="toggleOption(q.id, oi, $event.target.checked)"
                />
                <input
                  v-else
                  v-model="selected[q.id]"
                  type="radio"
                  :name="q.id"
                  :value="oi"
                  @change="delete checked[q.id]"
                />
                {{ q.kind === 'true_false' ? o : String.fromCharCode(65 + oi) + '. ' + o }}
              </label>
            </template>
            <button class="au-btn compact" :disabled="!answered(q)" @click="checked[q.id] = true">
              {{ q.kind === 'short_answer' ? '对照参考答案' : '核对答案' }}
            </button>
            <p v-if="checked[q.id]" class="au-note" role="status">
              {{ feedback(q) }}
              {{ q.explanation }}
            </p>
          </fieldset>
        </section>
      </div>
    </details>
  </div>
</template>
