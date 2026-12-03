<template>
  <section class="artifacts study-card">
    <header class="card-heading">
      <div>
        <h2>{{ result.topic || '学习资源' }}</h2>
        <p v-if="result.requirement">{{ result.requirement }}</p>
      </div>
      <div class="art-tools">
        <button
          v-for="format in ['pdf', 'docx', 'pptx']"
          :key="format"
          :disabled="exporting"
          :aria-label="'导出 ' + format.toUpperCase()"
          @click="download(format)"
        >
          {{ format.toUpperCase() }}
          <Download :size="13" />
        </button>
      </div>
    </header>
    <nav class="art-tabs" aria-label="生成资源类型">
      <button
        v-for="item in tabs"
        :key="item.key"
        :aria-pressed="active === item.key"
        @click="active = item.key"
      >
        {{ item.title }}
      </button>
    </nav>
    <div class="art-body">
      <template v-if="active === 'lecture'">
        <article v-for="(section, i) in sections" :key="i" class="lecture">
          <h3>{{ section.title }}</h3>
          <div class="study-prose" v-html="renderMarkdown(section.content)"></div>
        </article>
        <p v-if="!sections.length">本次任务未生成讲义。</p>
      </template>
      <template v-else-if="active === 'mind_map'">
        <h3>{{ result.mind_map?.title || '知识结构' }}</h3>
        <div class="branch-grid">
          <section v-for="(node, i) in nodes" :key="i" class="branch">
            <h4>{{ node.title }}</h4>
            <p>{{ node.desc }}</p>
            <ul>
              <li v-for="child in node.children" :key="child">{{ child }}</li>
            </ul>
          </section>
        </div>
        <p v-if="!nodes.length">本次任务未生成知识结构。</p>
      </template>
      <StudioQuiz v-else-if="active === 'exercise'" :task-id="taskId" :questions="exercises" />
      <template v-else-if="active === 'roadmap'">
        <h3>学习路线</h3>
        <ol class="trace">
          <li v-for="(step, i) in result.roadmap?.nodes || []" :key="i">
            <strong>{{ step.title }}</strong>
            <p>{{ step.description }}</p>
            <small v-if="step.estimated_minutes">{{ step.estimated_minutes }} 分钟</small>
          </li>
        </ol>
      </template>
      <template v-else-if="active === 'video'">
        <article v-for="item in videos" :key="item.id" class="video-item">
          <h3>{{ item.title }}</h3>
          <video
            v-if="item.mp4Available && videoUrl"
            :src="videoUrl"
            controls
            playsinline
            :aria-label="item.title"
          ></video>
          <iframe
            v-else-if="item.animationHtml"
            :title="item.title"
            :srcdoc="protectedAnimation(item.animationHtml)"
            sandbox=""
            loading="lazy"
          ></iframe>
          <p>{{ item.desc }}</p>
          <span v-if="item.mp4Available && !videoUrl">{{ videoError || '正在读取视频…' }}</span>
          <button v-if="item.mp4Available && videoError" @click="loadVideo">重新加载视频</button>
          <a v-if="item.url" :href="item.url" target="_blank" rel="noopener noreferrer">
            打开视频
            <ArrowUpRight :size="14" />
          </a>
        </article>
        <p v-if="!videos.length">本次任务未生成视频。</p>
      </template>
      <template v-else-if="active === 'reading' || active === 'dataset'">
        <article v-for="(item, i) in readings" :key="i" class="reading">
          <small>{{ item.tag }}</small>
          <h3>{{ item.title }}</h3>
          <p>{{ item.desc }}</p>
          <a v-if="item.url" :href="item.url" target="_blank" rel="noopener noreferrer">
            阅读原文
            <ArrowUpRight :size="14" />
          </a>
          <RouterLink
            v-else-if="item.catalogId"
            :to="{ path: '/resources', query: { course: item.courseId, open: item.catalogId } }"
          >
            打开资料
          </RouterLink>
        </article>
        <p v-if="!readings.length">本次任务未返回拓展资料。</p>
      </template>
      <PracticeEditor v-else-if="active === 'code'" :examples="codeExamples" :topic="result.topic" />
      <template v-else>
        <h3>生成记录</h3>
        <div v-if="result.delivery_checks?.length" class="delivery-checks">
          <strong>产物完整性检查</strong>
          <span v-for="check in result.delivery_checks" :key="check.type">
            {{ check.label }} · {{ check.passed ? '通过' : '缺少内容' }}
          </span>
        </div>
        <p v-if="result.generation_fallback" class="helper">本次使用内置课程模板生成。</p>
        <div
          v-if="result.review_cycle?.attempts || result.generation_quality?.score != null"
          class="review"
        >
          <strong>资源质量复核</strong>
          <p v-if="result.review_cycle?.attempts">
            复核 {{ result.review_cycle.attempts }} 轮
            <span v-if="result.review_cycle.repaired">· 已修订</span>
          </p>
          <p v-if="result.generation_quality?.passed != null">
            {{ result.generation_quality.passed ? '审核通过' : '需要复核' }}
            <span v-if="result.generation_quality.score != null">
              · 得分 {{ result.generation_quality.score }}
            </span>
          </p>
          <ul v-if="result.generation_quality?.issues?.length">
            <li v-for="issue in result.generation_quality.issues" :key="issue">{{ issue }}</li>
          </ul>
        </div>
        <ol class="trace">
          <li v-for="(item, i) in result.agent_traces" :key="i">
            <strong>{{ item.agent }}</strong>
            <p>{{ item.action }}</p>
            <small>{{ item.output }}</small>
          </li>
        </ol>
        <h3>引用资料</h3>
        <p v-if="!result.reused_resources?.length" class="helper">
          {{
            result.course_name
              ? '本课程没有匹配材料，本次生成缺少课程来源。'
              : '本次未引用公共资料库条目。'
          }}
        </p>
        <p v-for="item in result.reused_resources || []" :key="item.id">
          <RouterLink :to="{ path: '/resources', query: { course: item.course_id, open: item.id } }">
            {{ item.title }}
          </RouterLink>
          <span v-if="item.course_id">· {{ item.source }} {{ item.version }}</span>
          <small v-if="item.snippet" class="source-excerpt">{{ item.snippet }}</small>
        </p>
        <blockquote
          v-for="item in result.retrieval_evidence || []"
          :key="item.chunk_id || item.resource_id"
        >
          <strong>{{ item.title || item.source_title || item.resource_id }}</strong>
          <p>{{ item.snippet }}</p>
          <small>{{ item.chunk_id }}</small>
        </blockquote>
      </template>
      <p v-if="error" role="alert" class="notice">{{ error }}</p>
    </div>
  </section>
</template>
<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { ArrowUpRight, Download } from 'lucide-vue-next'
import { downloadTaskExport, downloadTaskVideo } from '../api/producer'
import { renderMarkdown } from '../utils/contentPresentation'
import {
  artifactTypes,
  buildMindNodes,
  mapCodeExamples,
  mapExercises,
  mapVideos,
  parseLecture,
  parseReading,
} from '../utils/studioArtifacts'
import { saveFile } from '../utils/studioFiles'
import PracticeEditor from './PracticeEditor.vue'
import StudioQuiz from './StudioQuiz.vue'

const props = defineProps({
  result: { type: Object, required: true },
  taskId: { type: String, required: true },
})
const tabs = computed(() => [
  ...artifactTypes.filter((item) => item.field in props.result),
  { key: 'trace', title: '来源与审核' },
])
const active = ref(tabs.value[0].key)
const sections = computed(() => parseLecture(props.result.lecture))
const nodes = computed(() => buildMindNodes(props.result.mind_map, props.result.roadmap))
const exercises = computed(() => mapExercises(props.result.exercises))
const videos = computed(() => mapVideos(props.result.videos))
const readings = computed(() =>
  active.value === 'dataset'
    ? parseReading(null, props.result.datasets)
    : parseReading(props.result.reading, null),
)
const codeExamples = computed(() => mapCodeExamples(props.result.code_examples))
const error = ref('')
const exporting = ref(false)
const videoUrl = ref('')
const videoError = ref('')
let loadingVideo = false
let disposed = false
function protectedAnimation(html) {
  return (
    '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; img-src data:">' +
    html
  )
}
async function loadVideo() {
  if (loadingVideo || videoUrl.value || !videos.value.some((v) => v.mp4Available)) return
  loadingVideo = true
  videoError.value = ''
  try {
    const blob = await downloadTaskVideo(props.taskId)
    if (!disposed) videoUrl.value = URL.createObjectURL(blob)
  } catch (cause) {
    videoError.value = cause.message
  } finally {
    loadingVideo = false
  }
}
watch(
  active,
  (tab) => {
    if (tab === 'video') loadVideo()
  },
  { immediate: true },
)
onBeforeUnmount(() => {
  disposed = true
  if (videoUrl.value) URL.revokeObjectURL(videoUrl.value)
})
async function download(format) {
  exporting.value = true
  error.value = ''
  try {
    saveFile(
      await downloadTaskExport(props.taskId, format),
      (props.result.topic || '课程讲义') + '.' + format,
    )
  } catch (cause) {
    error.value = cause.message
  } finally {
    exporting.value = false
  }
}
</script>
<style scoped src="../styles/study-workspace.css"></style>
<style scoped>
.source-excerpt {
  display: block;
  white-space: pre-wrap;
}
.art-tabs,
.art-tools {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
  align-items: center;
}
.artifacts .card-heading {
  flex-wrap: wrap;
}
.art-tabs {
  border-bottom: 1px solid var(--rule);
  padding: 10px 18px;
  background: #f6f7ef;
}
.art-tabs button,
.art-tools button,
.video-item button {
  border: 1px solid transparent;
  background: transparent;
  color: var(--pine);
  padding: 7px 10px;
  border-radius: 6px;
  cursor: pointer;
}
.art-tabs button[aria-pressed='true'] {
  border-color: #bed1c1;
  background: white;
}
.art-tools h3 {
  margin: 0 auto 0 0;
}
.art-tools button {
  border-color: var(--rule);
  display: inline-flex;
  align-items: center;
  gap: 5px;
}
.art-body {
  padding: clamp(16px, 3vw, 30px);
  min-width: 0;
}
.card-heading p,
.art-body p,
.art-body small {
  color: var(--muted);
  line-height: 1.7;
}
.art-body .lecture,
.reading,
.video-item {
  padding: 16px 0;
  border-bottom: 1px solid var(--rule);
}
.branch-grid {
  display: grid;
  margin-top: 15px;
  gap: 12px;
  grid-template-columns: repeat(auto-fit, minmax(min(190px, 100%), 1fr));
}
.branch,
.review {
  background: #f2f5eb;
  border-left: 3px solid #a9b584;
  padding: 13px 16px;
}
.branch h4,
.branch ul {
  margin: 4px 0;
}
.trace strong {
  color: var(--pine);
  font-weight: 650;
}
.review {
  margin-top: 10px;
}
.video-item video,
.video-item iframe {
  width: 100%;
  aspect-ratio: 16/9;
  border: 0;
  border-radius: 9px;
  background: #1f332c;
  margin: 10px 0;
}
.art-body a {
  color: var(--pine);
  text-underline-offset: 3px;
}
.trace {
  padding-inline-start: 20px;
}
.trace li {
  padding: 4px;
}
.delivery-checks {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 14px;
  margin: 12px 0;
  font-size: 0.9rem;
}
.delivery-checks strong {
  width: 100%;
}
</style>
