import { courses } from '../stores/courseCatalog'
import { getStoredUserId } from './user'

export const legacyCourse = 'ai-foundations'

export function courseLocation(entry, chapterId, legacy = entry.slug === legacyCourse) {
  if (legacy && entry.slug === legacyCourse) {
    return chapterId ? { name: 'chapter', params: { chapter: chapterId } } : { name: 'course' }
  }
  return chapterId
    ? { name: 'catalogChapter', params: { courseSlug: entry.slug, chapter: chapterId } }
    : { name: 'catalogCourse', params: { courseSlug: entry.slug } }
}

function accountKey(prefix) {
  return prefix + ':' + (getStoredUserId() || 'visitor')
}

function read(key) {
  try {
    return localStorage.getItem(key)
  } catch {
    return null
  }
}

function write(key, value) {
  try {
    localStorage.setItem(key, value)
  } catch {
    // Storage can be unavailable in private browsing; active-page navigation still works.
  }
}

export function currentCourseSlug() {
  return read(accountKey('learnpilot:current-course')) || legacyCourse
}

export function currentCourse(slug = currentCourseSlug()) {
  return (
    courses.value.find((entry) => entry.slug === slug) ||
    courses.value.find((entry) => entry.slug === legacyCourse)
  )
}

export function courseQuery(entry) {
  return {
    courseName: entry.course.name,
    ...(entry.course_id ? { course: String(entry.course_id) } : {}),
  }
}

export function practiceQuery(entry, chapter) {
  const query = courseQuery(entry)
  if (!entry.course_id) return query
  const hasQuestions = chapter && (chapter.graded_question_count || chapter.reference_question_count)
  const scope = hasQuestions ? chapter : entry
  if (hasQuestions) Object.assign(query, { chapter: chapter.id, chapterTitle: chapter.title })
  if (!scope.graded_question_count && scope.reference_question_count) query.mode = 'reference'
  return query
}

export function rememberCourse(entry) {
  if (entry) write(accountKey('learnpilot:current-course'), entry.slug)
}

function readingKey(entry) {
  const oldKey = accountKey('learnpilot:last-chapter')
  return entry.slug === legacyCourse ? oldKey : oldKey + ':' + entry.slug
}

export function lastChapter(entry = currentCourse()) {
  return entry.chapters.find((chapter) => chapter.id === read(readingKey(entry)))
}

export function rememberChapter(entry, id) {
  if (entry.chapters.some((chapter) => chapter.id === id)) {
    write(readingKey(entry), id)
    rememberCourse(entry)
  }
}
