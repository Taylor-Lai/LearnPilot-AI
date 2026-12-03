function key(user, course) {
  return `learnpilot.tutor.v1.${user}.${course || 'all'}`
}

export function restoreConversation(storage, user, course) {
  if (!user) return []
  try {
    const value = JSON.parse(storage.getItem(key(user, course)) || '[]')
    return Array.isArray(value)
      ? value
          .filter((turn) => typeof turn?.question === 'string' && typeof turn?.answer === 'string')
          .slice(-20)
      : []
  } catch {
    return []
  }
}

export function persistConversation(storage, user, course, turns) {
  if (!user) return
  const name = key(user, course)
  try {
    if (turns.length) storage.setItem(name, JSON.stringify(turns.slice(-20)))
    else storage.removeItem(name)
  } catch {
    // Storage may be disabled in private browsing. Keep the active conversation usable.
  }
}

export function conversationContext(turns) {
  return turns
    .slice(-4)
    .flatMap((turn) => [`学生：${turn.question}`, `助教：${turn.answer.slice(0, 2000)}`])
}

export function externalSource(value) {
  try {
    const parsed = new URL(value)
    return ['https:', 'http:'].includes(parsed.protocol) ? parsed.href : ''
  } catch {
    return ''
  }
}

export async function readTutorStream(response, onEvent) {
  if (!response.body) throw new Error('当前浏览器无法读取实时讲解。')
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let pending = ''
  let result
  function line(value) {
    if (!value.trim()) return
    const event = JSON.parse(value)
    if (event.type === 'error') throw new Error(event.message)
    if (event.type === 'done') result = event.result
    else onEvent(event)
  }
  try {
    while (true) {
      const { done, value } = await reader.read()
      pending += decoder.decode(value, { stream: !done })
      const lines = pending.split('\n')
      pending = lines.pop()
      for (const item of lines) line(item)
      if (done) break
    }
    line(pending)
    if (!result || typeof result.answer !== 'string') throw new Error('讲解连接已中断，请重新发送。')
    return result
  } finally {
    try {
      await reader.cancel()
    } finally {
      reader.releaseLock()
    }
  }
}
