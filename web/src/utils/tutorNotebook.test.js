import test from 'node:test'
import assert from 'node:assert/strict'
import {
  readTutorStream,
  restoreConversation,
  persistConversation,
  conversationContext,
  externalSource,
} from './tutorNotebook.js'

test('restores the last twenty tutor turns only for their account and course', () => {
  const values = new Map()
  const storage = {
    getItem: (k) => values.get(k),
    setItem: (k, v) => values.set(k, v),
    removeItem: (k) => values.delete(k),
  }
  const turns = Array.from({ length: 22 }, (_, n) => ({ question: '问题' + n, answer: '讲解' + n }))
  persistConversation(storage, 7, '3', turns)
  assert.deepEqual(restoreConversation(storage, 7, '3'), turns.slice(-20))
  assert.deepEqual(restoreConversation(storage, 7, '4'), [])
  assert.deepEqual(restoreConversation(storage, 8, '3'), [])
  assert.equal(conversationContext(turns).length, 8)
  persistConversation(storage, 7, '3', [])
  assert.deepEqual(restoreConversation(storage, 7, '3'), [])
})

test('sources permit public web links and reject embedded documents and relative paths', () => {
  assert.equal(externalSource('https://example.org/book'), 'https://example.org/book')
  assert.equal(externalSource('data:text/plain,hello'), '')
  assert.equal(externalSource('/1/path'), '')
})

test('incremental tutor events decode across byte and line boundaries', async () => {
  const events = []
  const source = [
    { type: 'status', stage: 'retrieving' },
    { type: 'delta', text: '讲解。' },
    { type: 'done', result: { answer: '讲解。' } },
  ]
  const bytes = new TextEncoder().encode(source.map((event) => JSON.stringify(event)).join('\n'))
  const stream = new ReadableStream({
    start(controller) {
      for (const byte of bytes) controller.enqueue(Uint8Array.of(byte))
      controller.close()
    },
  })
  const result = await readTutorStream(new Response(stream), (event) => events.push(event))
  assert.deepEqual(events, source.slice(0, 2))
  assert.equal(result.answer, '讲解。')
})

test('a stream failure or missing terminal event is never returned as a completed answer', async () => {
  const delta = JSON.stringify({ type: 'delta', text: '部分内容。' }) + '\n'
  await assert.rejects(
    readTutorStream(new Response(delta), () => {}),
    /中断/,
  )
  const failure = JSON.stringify({ type: 'error', message: '生成失败' })
  await assert.rejects(
    readTutorStream(new Response(delta + failure), () => {}),
    /生成失败/,
  )
})
