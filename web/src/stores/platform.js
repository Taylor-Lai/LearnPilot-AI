import { reactive } from 'vue'
import request from '../api/request'

const defaults = {
  siteName: '汇知灵创',
  notice: '',
  allowRegister: true,
  multiAgentEnabled: true,
  learningPathEnabled: true,
  profileBuilderEnabled: true,
  aiTutorEnabled: true,
  resourceRecommendEnabled: true,
}
export const platform = reactive({ ...defaults })
function update(values) {
  for (const [name, fallback] of Object.entries(defaults)) {
    platform[name] = typeof values?.[name] === typeof fallback ? values[name] : fallback
  }
}
let revision = 0
export async function refreshPlatform() {
  const requested = ++revision
  try {
    const values = await request({ url: '/api/platform/settings', method: 'GET' })
    if (requested === revision) update(values)
  } catch {
    /* Public course reading is available while the API is offline. */
  }
}
window.addEventListener('platformSettingsUpdated', (event) => {
  revision++
  update(event.detail)
})
