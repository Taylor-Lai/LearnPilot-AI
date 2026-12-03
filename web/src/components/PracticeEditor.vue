<template>
  <section class="practice">
    <div class="toolbar">
      <h3>代码练习</h3>
      <label
        >语言
        <select v-model="language">
          <option v-for="lang in languages" :key="lang">{{ lang }}</option>
        </select></label
      >
    </div>
    <p>{{ help[language] || '可编辑并下载源文件，在对应语言环境中运行。' }}</p>
    <textarea
      v-model="code"
      spellcheck="false"
      maxlength="8192"
      rows="9"
      aria-label="练习代码"
    ></textarea>
    <div class="toolbar">
      <button @click="reset">还原示例</button><button @click="download">下载源文件</button>
      <button v-if="language === 'HTML'" class="primary" @click="previewHtml">预览页面</button>
      <button v-if="runnable" class="primary" :disabled="running || !code.trim()" @click="execute">
        {{ running ? '计算中…' : '运行练习' }}
      </button>
    </div>
    <pre v-if="output" role="status">{{ output }}</pre>
    <iframe v-if="preview" :srcdoc="preview" sandbox="" title="静态 HTML 预览"></iframe>
  </section>
</template>
<script setup>
import { computed, ref, watch } from 'vue'
import { runCode } from '../api/producer'
import { saveFile } from '../utils/studioFiles'
import { sanitizeHtml } from '../utils/contentPresentation'

const props = defineProps({
  examples: { type: Array, required: true },
  topic: { type: String, default: '' },
})
const starterPrograms = {
  Python: 'scores = [7, 8, 9]\nmean = (scores[0] + scores[1] + scores[2]) / 3\nprint(mean)',
  JavaScript: 'const scores = [7, 8, 9];\nconsole.log(scores);',
  Java: 'class Exercise {\n  public static void main(String[] args) {\n    System.out.println((7 + 8 + 9) / 3.0);\n  }\n}',
  'C++': '#include <iostream>\nint main() {\n  std::cout << (7 + 8 + 9) / 3.0 << "\\n";\n}',
  HTML: '<!doctype html>\n<html lang="zh-CN"><title>学习笔记</title>\n<h1>学习笔记</h1>\n<p>在这里解释你的解法。</p></html>',
  SQL: 'SELECT (7 + 8 + 9) / 3.0 AS mean_score;',
}
const extensions = {
  Python: 'py',
  JavaScript: 'js',
  Java: 'java',
  'C++': 'cpp',
  HTML: 'html',
  SQL: 'sql',
}
const help = {
  Python: '支持变量赋值、数字运算、列表、字典、索引与 print 输出。',
  JavaScript: '每行写一条语句，支持 const / let、JSON 字面量、变量引用与 console.log。',
  SQL: '在独立的临时 SQLite 数据库中运行一条只读查询，最多展示 100 行。',
  HTML: '预览标题、段落、列表与表格等静态内容。完整源文件可下载。',
}
const languages = Object.keys(starterPrograms)
const language = ref('Python')
const code = ref('')
const running = ref(false)
const output = ref('')
const preview = ref('')
const runnable = computed(() => ['Python', 'JavaScript', 'SQL'].includes(language.value))
const drafts = new Map()
let revision = 0
function initial() {
  return (
    props.examples.find((item) => item.language?.toLowerCase() === language.value.toLowerCase())?.code ||
    starterPrograms[language.value]
  )
}
function reset() {
  code.value = initial()
  output.value = ''
  preview.value = ''
  ++revision
  running.value = false
}
function previewHtml() {
  preview.value =
    '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'">' +
    sanitizeHtml(code.value)
}
watch(
  language,
  (_, previous) => {
    if (previous) drafts.set(previous, code.value)
    reset()
    if (drafts.has(language.value)) code.value = drafts.get(language.value)
  },
  { immediate: true },
)
async function execute() {
  const version = ++revision
  running.value = true
  try {
    const result = await runCode({ code: code.value, language: language.value.toLowerCase() })
    if (version === revision)
      output.value = result.success ? result.output || '执行完成，没有输出。' : result.error
  } catch (error) {
    if (version === revision) output.value = error.message
  } finally {
    if (version === revision) running.value = false
  }
}
function download() {
  const name = language.value === 'Java' ? 'Exercise' : props.topic || 'exercise'
  saveFile(
    new Blob([code.value], { type: 'text/plain;charset=utf-8' }),
    name + '.' + extensions[language.value],
  )
}
</script>
<style scoped>
.practice {
  display: grid;
  gap: 14px;
}
.toolbar {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  align-items: center;
}
.toolbar h3 {
  margin: 0 auto 0 0;
}
.practice p {
  color: #55685e;
  margin: 0;
}
.practice textarea,
.practice pre {
  width: 100%;
  box-sizing: border-box;
  padding: 16px;
  border: 1px solid #ccd8cc;
  border-radius: 10px;
  background: #f5f7ee;
  color: #203c32;
  font: 0.93rem/1.65 var(--font-mono, monospace);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.practice button,
.practice select {
  border: 1px solid #c9d4c8;
  background: white;
  color: #28503d;
  border-radius: 7px;
  padding: 7px 11px;
  cursor: pointer;
}
.practice .primary {
  background: #20543f;
  color: white;
}
.practice iframe {
  width: 100%;
  min-height: 200px;
  border: 1px solid #ccd8cc;
  background: white;
}
</style>
