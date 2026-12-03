import { expect, test } from '@playwright/test'
import { randomUUID } from 'node:crypto'

async function register(request) {
  const id = randomUUID()
  const response = await request.post('/api/auth/register', {
    data: { username: 'tutor-' + id, email: id + '@example.test', password: 'practice-' + id },
  })
  expect(response.ok()).toBeTruthy()
  return response.json()
}

async function login(page, auth) {
  await page.addInitScript((userSession) => {
    localStorage.setItem('token', userSession.access_token)
    localStorage.setItem('userInfo', JSON.stringify(userSession.user))
  }, auth)
  await page.goto('/ai-tutor')
}

const question = '卷积核如何提取图像特征？'
const selectCourse = (page) => page.getByLabel('讨论范围').selectOption({ label: '人工智能' })
const turns = (page) => page.locator('.turn-list > article')

test('打开资料后立即输入的问题会留在本课，课程载入后按原文发送', async ({ page, request }) => {
  const account = await register(request)
  await login(page, account)
  await selectCourse(page)
  const courseId = await page.getByLabel('讨论范围').inputValue()
  const draftPrefix = 'learnpilot.tutor.draft.' + account.user.id + '.'
  await page.evaluate((key) => sessionStorage.setItem(key, '跨课程草稿'), draftPrefix + 'all')
  let releaseCourses
  const waiting = new Promise((resolve) => {
    releaseCourses = resolve
  })
  await page.route('**/api/v1/courses', async (route) => {
    await waiting
    await route.continue()
  })
  await page.goto('/ai-tutor?' + new URLSearchParams({ course: courseId, question: '默认提问' }))
  const input = page.locator('#tutor-input')
  const send = page.getByRole('button', { name: '发送', exact: true })
  try {
    await expect(page.getByLabel('讨论范围')).toBeDisabled()
    await input.fill(question)
    await expect(send).toBeDisabled()
  } finally {
    releaseCourses()
  }
  await expect(send).toBeEnabled()
  await expect(input).toHaveValue(question)
  expect(
    await page.evaluate(
      ([all, course]) => [sessionStorage.getItem(all), sessionStorage.getItem(course)],
      [draftPrefix + 'all', draftPrefix + courseId],
    ),
  ).toEqual(['跨课程草稿', question])
  const response = page.waitForResponse((item) => item.url().endsWith('/api/v1/tutor/ask/stream'))
  await send.click()
  expect((await response).request().postDataJSON()).toMatchObject({
    course_id: Number(courseId),
    question,
  })
  await expect(turns(page).locator('h3')).toHaveText(question)
})

test('导师在独立浏览器读取同一回合和完整引用，重答与清空同步', async ({
  browser,
  page,
  request,
  baseURL,
}) => {
  const account = await register(request)
  await login(page, account)
  await selectCourse(page)
  await page.getByLabel('你的问题').fill(question)
  const completed = page.waitForResponse((response) =>
    response.url().endsWith('/api/v1/tutor/ask/stream'),
  )
  await page.getByRole('button', { name: '发送', exact: true }).click()
  expect((await completed).headers()['content-type']).toContain('application/x-ndjson')
  await expect(turns(page).locator('.study-prose')).toContainText('卷积')
  const citations = page.locator('.source-panel .source-item')
  await expect(citations.first()).toBeVisible()
  const originals = await citations.allTextContents()

  const second = await browser.newContext({ baseURL })
  try {
    const device = await second.newPage()
    await login(device, account)
    await expect(device.getByRole('heading', { name: '今天想弄懂什么？' })).toBeVisible()
    await selectCourse(device)
    await expect(turns(device)).toHaveCount(1)
    await expect(turns(device).locator('h3')).toHaveText(question)
    await expect(device.locator('.source-panel .source-item')).toHaveText(originals)
    await expect(device.getByText('本次使用内置教学讲解。')).toBeVisible()
    await device.getByRole('button', { name: '重新回答' }).click()
    await expect(device.getByRole('button', { name: '重新回答' })).toBeEnabled()
    await page.reload()
    await selectCourse(page)
    await expect(turns(page)).toHaveCount(1)
    await expect(page.locator('.source-panel .source-item')).toHaveText(originals)
    device.once('dialog', (dialog) => dialog.accept())
    await device.getByRole('button', { name: '清空对话' }).click()
    await expect(device.getByText('对话已清空。')).toBeVisible()
    await page.reload()
    await selectCourse(page)
    await expect(page.getByRole('heading', { name: '今天想弄懂什么？' })).toBeVisible()
    await expect(turns(page)).toHaveCount(0)
  } finally {
    await second.close()
  }
})

test('旧版课程记录按账号可见，课程切换隔离草稿和未完成的响应', async ({ page, request }) => {
  const account = await register(request)
  await login(page, account)
  await selectCourse(page)
  const course = await page.getByLabel('讨论范围').inputValue()
  await page.evaluate(
    ({ user, course }) => {
      const old = [{ question: '旧提问', answer: '旧版课程讲解', evidence: [] }]
      localStorage.setItem(`learnpilot.tutor.v1.${user}.${course}`, JSON.stringify(old))
      localStorage.setItem(
        `learnpilot.tutor.v1.${user + 1}.${course}`,
        JSON.stringify([{ question: '另一账号', answer: '其他人' }]),
      )
    },
    { user: account.user.id, course },
  )
  await page.reload()
  await selectCourse(page)
  await page.getByText('旧版学习记录', { exact: true }).click()
  await expect(page.getByText('旧版课程讲解')).toBeVisible()
  await expect(page.getByText('其他人', { exact: true })).toHaveCount(0)
  await page.getByLabel('你的问题').fill('我的课程草稿')
  let finish
  const release = new Promise((resolve) => {
    finish = resolve
  })
  await page.route('**/api/v1/tutor/ask/stream', async (route) => {
    await release
    await route
      .fulfill({
        contentType: 'application/x-ndjson',
        body: '{"type":"done","result":{"turn_id":42,"answer":"过期回复"}}\n',
      })
      .catch(() => {})
  })
  await page.getByRole('button', { name: '发送', exact: true }).click()
  await expect(page.getByRole('button', { name: '停止回答' })).toBeVisible()
  await page.getByLabel('讨论范围').selectOption('')
  finish()
  await expect(page.getByRole('heading', { name: '今天想弄懂什么？' })).toBeVisible()
  await expect(page.getByLabel('你的问题')).toHaveValue('')
  await expect(page.getByText('过期回复')).toHaveCount(0)
  await expect(page.getByText('旧版学习记录', { exact: true })).toHaveCount(0)
  await selectCourse(page)
  await expect(page.getByLabel('你的问题')).toHaveValue('我的课程草稿')
  await page.getByRole('button', { name: '清空对话' }).waitFor()
  page.once('dialog', (dialog) => dialog.accept())
  await page.getByRole('button', { name: '清空对话' }).click()
  await expect(page.getByText('对话已清空。')).toBeVisible()
  await page.reload()
  await selectCourse(page)
  await expect(page.getByRole('heading', { name: '今天想弄懂什么？' })).toBeVisible()
  await expect(page.getByText('旧版学习记录', { exact: true })).toHaveCount(0)
})
