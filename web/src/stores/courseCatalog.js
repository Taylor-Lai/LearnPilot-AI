import { computed, ref, shallowRef } from 'vue'
import { courses as bundled } from 'virtual:learnpilot-course'
import request from '../api/request'

const published = shallowRef([])
const pendingDetails = new Map()
let pendingIndex
export const catalogError = ref(false)
export const catalogLoading = ref(false)
export const courses = computed(() => [...bundled, ...published.value])

export function catalogForCourse(record) {
  if (!record) return undefined
  if (record.catalog_slug) return published.value.find((entry) => entry.slug === record.catalog_slug)
  return (
    published.value.find((entry) => entry.course_id === record.id) ||
    bundled.find((entry) => entry.course.name === record.name)
  )
}

export function refreshCatalog() {
  if (pendingIndex) return pendingIndex
  catalogLoading.value = true
  catalogError.value = false
  pendingIndex = request({ url: '/api/catalog/courses' })
    .then(({ items }) => {
      if (!Array.isArray(items)) throw new Error('课程目录格式有误')
      published.value = items
    })
    .catch(() => {
      catalogError.value = true
    })
    .finally(() => {
      pendingIndex = undefined
      catalogLoading.value = false
    })
  return pendingIndex
}

// Resolve every new reader navigation against the current publication, including rollbacks.
export function loadCourse(slug) {
  const local = bundled.find((entry) => entry.slug === slug)
  if (local) return Promise.resolve(local)
  if (pendingDetails.has(slug)) return pendingDetails.get(slug)
  const loading = request({ url: '/api/catalog/courses/' + encodeURIComponent(slug) })
    .then((entry) => {
      if (entry?.slug !== slug || !Array.isArray(entry.chapters)) throw new Error('课程内容格式有误')
      return entry
    })
    .finally(() => pendingDetails.delete(slug))
  pendingDetails.set(slug, loading)
  return loading
}
