import request from './request'
import { readTutorStream } from '../utils/tutorNotebook'
import { buildLearningPathProfilePayload } from '../utils/profile'

export { getCourses as getTutorCourses } from './resource'

function tutorPayload({
  question,
  profile,
  history = [],
  courseId,
  resourceId,
  replaceTurnId,
  historyRevision,
}) {
  const data = { question, course_id: courseId ?? null, history }
  if (resourceId) data.resource_id = resourceId
  if (replaceTurnId) data.replace_turn_id = replaceTurnId
  if (historyRevision !== undefined) data.history_revision = historyRevision
  if (profile) data.profile = buildLearningPathProfilePayload(profile)
  return data
}

export function askTutor(input) {
  return request({ url: '/api/v1/tutor/ask', method: 'POST', data: tutorPayload(input), timeout: 90000 })
}

export function streamTutor(input, signal, onEvent) {
  return request({
    url: '/api/v1/tutor/ask/stream',
    method: 'POST',
    data: tutorPayload(input),
    headers: { Accept: 'application/x-ndjson' },
    signal,
    timeout: 120000,
    consume: (response) => readTutorStream(response, onEvent),
  })
}

export function getTutorHistory(course, signal) {
  return request({ url: '/api/v1/tutor/history', params: { course_id: course }, signal })
}

export function clearTutorHistory(course) {
  return request({ url: '/api/v1/tutor/history', method: 'DELETE', params: { course_id: course } })
}

export function getTutorCitation(turnId, citationId) {
  return request({ url: `/api/v1/tutor/turns/${turnId}/citations/${citationId}` })
}

export default { askTutor, streamTutor, getTutorHistory, clearTutorHistory }
