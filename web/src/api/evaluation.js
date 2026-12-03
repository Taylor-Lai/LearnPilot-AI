import request from './request'

function normalizeQuestionType(type) {
  const value = String(type || '').toLowerCase()
  if (value === 'true_false' || value === 'judgment' || value === 'judge') {
    return 'true_false'
  }
  if (value === 'single_choice' || value === 'multiple_choice') return value
  return 'short_answer'
}

function buildQuestionOptions(question, type) {
  if (type === 'true_false') {
    return [
      { value: 'true', text: '正确' },
      { value: 'false', text: '错误' },
    ]
  }

  if (Array.isArray(question.options) && question.options.length) {
    return question.options.map((option, index) => {
      if (typeof option === 'string') {
        return { value: String.fromCharCode(65 + index), text: option }
      }
      return {
        value: option.value || String.fromCharCode(65 + index),
        text: option.text || option.label || String(option.value || ''),
      }
    })
  }

  return []
}

function adaptCourseQuestion(question) {
  const type = normalizeQuestionType(question.question_type)
  return {
    id: question.id,
    type,
    stem: question.stem,
    knowledge_point: question.knowledge_point || null,
    options: buildQuestionOptions(question, type),
  }
}

export async function startEvaluation(params = {}) {
  const courseId = Number(params.course_id)
  if (!Number.isInteger(courseId) || courseId <= 0) throw new Error('请选择测评课程')
  const limit = Number(params.limit) > 0 ? Number(params.limit) : 5

  const rawQuestions = await request({
    url: `/api/v1/courses/${courseId}/assessment/questions`,
    method: 'GET',
    params: {
      limit,
      mode: params.mode || 'graded',
      chapter: params.chapter || undefined,
      path_id: params.path_id || undefined,
      retry_question_id: params.retry_question_id || undefined,
    },
  })

  const sourceQuestions = Array.isArray(rawQuestions) ? rawQuestions.slice(0, limit) : []

  return {
    path_id: params.path_id ?? null,
    course_id: courseId,
    questions: sourceQuestions.map(adaptCourseQuestion),
  }
}

export async function submitEvaluation(data) {
  const answers = Array.isArray(data.answers) ? data.answers : []

  const response = await request({
    url: '/api/v1/evaluations/submit',
    method: 'POST',
    data: {
      user_id: data.user_id,
      course_id: data.course_id,
      path_id: data.path_id,
      answers,
      completed_resource_count: data.completed_resource_count || 0,
      study_minutes: data.study_minutes ?? 0,
    },
  })

  return {
    ...response,
    weak_points: response.profile_update?.weak_points || [],
    adaptation: response.adaptation || response.profile_update?.adaptation || null,
  }
}

export function getEvaluationHistory() {
  return request({
    url: '/api/v1/evaluations/history',
    method: 'GET',
  })
}

export function getEvaluationDetail(evaluationId) {
  return request({
    url: `/api/v1/evaluations/${evaluationId}`,
    method: 'GET',
  })
}

export function applyEvaluation(evaluationId) {
  return request({ url: `/api/v1/evaluations/${evaluationId}/apply`, method: 'POST' })
}

export function readCourseResource(courseId, resourceId) {
  return request({ url: `/api/v1/courses/${courseId}/resources/${resourceId}`, method: 'GET' })
}

export default {
  startEvaluation,
  submitEvaluation,
  getEvaluationHistory,
  getEvaluationDetail,
}
