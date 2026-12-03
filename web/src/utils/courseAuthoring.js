export function newContentId() {
  if (globalThis.crypto?.randomUUID) return globalThis.crypto.randomUUID()
  const bytes = crypto.getRandomValues(new Uint8Array(16))
  bytes[6] = (bytes[6] & 15) | 64
  bytes[8] = (bytes[8] & 63) | 128
  const hex = Array.from(bytes, (value) => value.toString(16).padStart(2, '0')).join('')
  return [hex.slice(0, 8), hex.slice(8, 12), hex.slice(12, 16), hex.slice(16, 20), hex.slice(20)].join(
    '-',
  )
}

export function emptyChapter() {
  return { id: newContentId(), title: '', body: '', points: [], materials: [], questions: [] }
}

export const questionKinds = {
  single_choice: '单选题',
  multiple_choice: '多选题',
  true_false: '判断题',
  short_answer: '简答自评',
}

export function displayedOptions(question) {
  return question.kind === 'true_false' ? ['正确', '错误'] : question.options
}

export function publicationIssues(draft) {
  const issues = []
  const add = (message, chapterId) => issues.push({ message, chapterId })
  if (!draft.title.trim()) add('填写课程名称。')
  if (!draft.subject.trim()) add('填写学科。')
  if (!draft.chapters.length) add('添加第一个章节。')
  for (const [index, chapter] of draft.chapters.entries()) {
    const name = chapter.title.trim() || '第 ' + (index + 1) + ' 章'
    const issue = (message) => add(name + ' · ' + message, chapter.id)
    if (!chapter.title.trim()) issue('填写章节名称。')
    if (!chapter.body.trim() && !chapter.materials.some((m) => m.text.trim()))
      issue('填写正文或上传资料。')
    if (!chapter.points.length || chapter.points.some((p) => !p.name.trim()))
      issue('添加知识点并填写名称。')
    if (chapter.materials.some((m) => !m.title.trim() || !m.filename.trim() || !m.text.trim()))
      issue('补全资料标题和正文。')
    for (const [n, q] of chapter.questions.entries()) {
      const label = '练习 ' + (n + 1) + '，'
      if (!q.stem.trim()) issue(label + '填写题干。')
      if (!chapter.points.some((p) => p.id === q.point_id)) issue(label + '选择关联知识点。')
      if (q.kind === 'short_answer') {
        if (!q.reference?.trim()) issue(label + '填写参考答案。')
        continue
      }
      if (q.kind === 'true_false') {
        if (![0, 1].includes(q.answer)) issue(label + '选择正确或错误。')
        continue
      }
      const options = q.options.map((option) => option.trim())
      if (options.length < 2 || options.some((o) => !o) || new Set(options).size !== options.length)
        issue(label + '填写至少两个不同的选项。')
      if (q.kind === 'multiple_choice') {
        if (
          !Array.isArray(q.correct_indices) ||
          q.correct_indices.length < 2 ||
          q.correct_indices.some((i) => !Number.isInteger(i) || i < 0 || i >= options.length) ||
          new Set(q.correct_indices).size !== q.correct_indices.length
        )
          issue(label + '勾选至少两个正确选项。')
      } else if (!Number.isInteger(q.answer) || q.answer < 0 || q.answer >= options.length)
        issue(label + '选择正确答案。')
    }
  }
  if (!draft.chapters.some((c) => c.questions.length))
    add('为课程添加至少一道练习。', draft.chapters[0]?.id)
  return issues
}

const formatter = new Intl.DateTimeFormat('zh-CN', { dateStyle: 'medium', timeStyle: 'short' })
export function formatAuthorDate(value) {
  if (!value) return ''
  const date = new Date(/[Zz]|[+-]\d{2}:?\d{2}$/.test(value) ? value : value + 'Z')
  return Number.isNaN(date.getTime()) ? '' : formatter.format(date)
}
