import { normalizeDisplayContent } from './contentPresentation'
import { externalSource } from './tutorNotebook'

export const artifactTypes = [
  { key: 'lecture', field: 'lecture', title: '讲义' },
  { key: 'mind_map', field: 'mind_map', title: '知识结构' },
  { key: 'exercise', field: 'exercises', title: '练习' },
  { key: 'video', field: 'videos', title: '视频' },
  { key: 'reading', field: 'reading', title: '拓展阅读' },
  { key: 'dataset', field: 'datasets', title: '数据集' },
  { key: 'code', field: 'code_examples', title: '代码实验' },
  { key: 'roadmap', field: 'roadmap', title: '学习路线' },
]

function pickList(
  data,
  keys = ['items', 'list', 'nodes', 'questions', 'exercises', 'videos', 'code_examples'],
) {
  if (!data) return []
  if (Array.isArray(data)) return data
  for (const key of keys) {
    if (Array.isArray(data[key])) return data[key]
  }
  return []
}

function normalizeOptions(options) {
  if (!Array.isArray(options) || !options.length) {
    return []
  }
  if (typeof options[0] === 'string') {
    const letters = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'
    return options.map((text, index) => ({
      value: letters[index] || String(index + 1),
      text,
    }))
  }
  return options.map((option, index) => {
    if (typeof option === 'string') {
      const letters = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'
      return { value: letters[index] || String(index + 1), text: option }
    }
    return {
      value: option.value || option.label || String(index + 1),
      text: option.text || option.label || String(option.value || ''),
    }
  })
}

export function parseLecture(lecture) {
  if (!lecture) return []
  if (typeof lecture === 'string') {
    return [{ title: '讲解文档', content: normalizeDisplayContent(lecture), points: [] }]
  }
  const content = lecture.content || ''
  const sections = content
    .split(/\n(?=##\s)/)
    .map((part) => part.trim())
    .filter(Boolean)
    .map((part, index) => {
      const lines = part.split('\n')
      const title = lines[0].replace(/^#+\s*/, '').trim() || `章节${index + 1}`
      const body = normalizeDisplayContent(lines.slice(1).join('\n').trim())
      return {
        title,
        content: body || part,
        points: [],
      }
    })
  if (sections.length) return sections
  return [
    {
      title: lecture.title || '讲解文档',
      content: normalizeDisplayContent(content),
      points: pickList(lecture.references)
        .map((item) => item.title || item.name || '')
        .filter(Boolean),
    },
  ]
}

function normalizeMindmapChildren(value) {
  const items = Array.isArray(value) ? value : []
  return items
    .map((item) => (typeof item === 'string' ? item : item?.title || item?.name || item?.label || ''))
    .map((item) => String(item).trim())
    .filter(Boolean)
    .slice(0, 6)
}

function parseMindmapOutline(content) {
  const branches = []
  let current = null
  for (const rawLine of String(content || '').split('\n')) {
    const match = rawLine.match(/^(\s*)[-*]\s+(.+)$/)
    if (!match) continue
    const indent = match[1].replace(/\t/g, '  ').length
    const text = match[2].trim()
    if (!text) continue
    if (indent < 2 || !current) {
      current = { title: text, desc: '', children: [] }
      branches.push(current)
    } else if (current.children.length < 6) {
      current.children.push(text)
    }
  }
  return branches.slice(0, 9)
}

export function buildMindNodes(mindMap, roadmap) {
  if (mindMap?.content) {
    const outline = parseMindmapOutline(mindMap.content)
    if (outline.length) return outline
  }
  const generatedNodes = pickList(mindMap, ['nodes', 'items', 'list'])
  if (generatedNodes.length) {
    return generatedNodes.slice(0, 9).map((node, index) => ({
      title: node.label || node.title || node.name || `节点${index + 1}`,
      desc: node.desc || node.description || '',
      children: normalizeMindmapChildren(node.children || node.subtopics || node.points),
    }))
  }
  const roadmapNodes = pickList(roadmap, ['nodes', 'items', 'list'])
  if (roadmapNodes.length) {
    return roadmapNodes.map((node, index) => ({
      title: node.title || node.name || `节点${index + 1}`,
      desc: node.desc || node.description || '',
      children: normalizeMindmapChildren(node.children || node.subtopics || node.points),
    }))
  }
  return []
}

export function parseReading(reading, datasets) {
  const items = []
  if (reading) {
    if (typeof reading === 'string') {
      items.push({ title: '拓展阅读', desc: reading, tag: '推荐' })
    } else if (Array.isArray(reading)) {
      reading.forEach((entry, index) => {
        if (typeof entry === 'string') {
          items.push({ title: `阅读${index + 1}`, desc: entry, tag: '推荐' })
        } else {
          items.push({
            title: entry.title || `阅读${index + 1}`,
            desc: entry.desc || entry.description || entry.content || '',
            tag: entry.tag || '推荐阅读',
          })
        }
      })
    } else {
      items.push({
        title: reading.title || '拓展阅读',
        desc: reading.content || reading.description || '',
        tag: '必读推荐',
      })
      pickList(reading, ['items', 'references', 'list']).forEach((entry, index) => {
        items.push({
          title: entry.title || `参考资料${index + 1}`,
          url: externalSource(entry.url),
          catalogId: Number(entry.id) || null,
          courseId: entry.course_id,
          desc: entry.description || entry.desc || entry.content || '',
          tag: entry.type || '参考资料',
        })
      })
    }
  }
  pickList(datasets).forEach((entry, index) => {
    items.push({
      title: entry.title || `数据集${index + 1}`,
      url: externalSource(entry.url),
      desc: entry.description || entry.desc || '',
      catalogId: Number(entry.id) || null,
      courseId: entry.course_id,
      tag: '数据集',
    })
  })
  return items
}

export function mapExercises(raw) {
  const questions = pickList(raw, ['items', 'questions', 'exercises', 'list'])
  return questions
    .filter((question) => question && typeof question === 'object')
    .map((question, index) => {
      const options = normalizeOptions(question.options)
      return {
        id: question.id || index + 1,
        type: question.type || (options.length ? 'single_choice' : 'short_answer'),
        title: question.title || `习题 ${index + 1}`,
        question: normalizeDisplayContent(
          question.question || question.prompt || question.content || '',
        ),
        options,
        answer: question.answer || '',
        analysis:
          question.analysis || question.explanation || '请对照参考答案检查概念、步骤与推理过程。',
        evidenceRefs: question.evidence_refs || [],
        gradable: options.length > 0 && Boolean(question.answer),
      }
    })
    .filter((question) => question.question)
}

export function mapVideos(raw) {
  const videoList = pickList(raw, ['items', 'videos', 'list'])
  return videoList.map((video, index) => ({
    id: video.id || index + 1,
    title: video.title || `视频${index + 1}`,
    desc: video.desc || video.description || '',
    duration: video.duration || '',
    level: video.level || '',
    type: video.type || '视频',
    url: video.mp4_available ? '' : externalSource(video.url),
    apiUrl: video.url || '',
    generated: Boolean(video.generated),
    mediaStatus: video.media_status || '',
    renderingMode: video.rendering_mode || '',
    mp4Available: Boolean(video.mp4_available),
    animationHtml: video.animation_html || '',
  }))
}

export function mapCodeExamples(raw) {
  return pickList(raw, ['items', 'code_examples', 'list']).map((item, index) => ({
    title: item.title || `代码案例${index + 1}`,
    code: item.code || '',
    explanation: item.explanation || item.description || '',
    language: item.language || 'python',
  }))
}
