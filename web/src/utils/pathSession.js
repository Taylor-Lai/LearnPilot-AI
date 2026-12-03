import { getStoredUserId } from './user'

function storageKey() {
  return 'currentLearningPathId:' + (getStoredUserId() ?? 'guest')
}

export function getCurrentPathId() {
  try {
    const raw = sessionStorage.getItem(storageKey())
    if (!raw) return null
    const id = Number(raw)
    return Number.isFinite(id) && id > 0 ? id : null
  } catch {
    return null
  }
}

export function setCurrentPathId(pathId) {
  const id = Number(pathId)
  if (!Number.isFinite(id) || id <= 0) return
  sessionStorage.setItem(storageKey(), String(id))
}

export function clearCurrentPathId() {
  sessionStorage.removeItem(storageKey())
}
