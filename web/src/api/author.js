import request from './request'

const collection = '/api/author/courses'
const courseUrl = (id) => collection + '/' + encodeURIComponent(id)

export const listAuthorCourses = () => request({ url: collection })
export const createAuthorCourse = (data) => request({ url: collection, method: 'POST', data })
export const getAuthorCourse = (id) => request({ url: courseUrl(id) })
export const saveAuthorCourse = (id, revision, draft) =>
  request({ url: courseUrl(id), method: 'PUT', data: { revision, draft } })
export const publishAuthorCourse = (id, revision) =>
  request({ url: courseUrl(id) + '/publish', method: 'POST', data: { revision } })
export const rollbackAuthorCourse = (id, revision, version) =>
  request({ url: courseUrl(id) + '/rollback', method: 'POST', data: { revision, version } })
export const getCourseVersion = (id, version) =>
  request({ url: courseUrl(id) + '/versions/' + encodeURIComponent(version) })

export function parseAuthorMaterial(file, signal) {
  const data = new FormData()
  data.append('file', file)
  return request({ url: '/api/author/materials/parse', method: 'POST', data, signal, timeout: 90000 })
}
