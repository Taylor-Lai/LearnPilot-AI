import { expect, test } from '@playwright/test'
import { randomUUID } from 'node:crypto'

test('重复原句按保存的引文定位，旧链接的位置不明确时只打开正文', async ({ page, request }) => {
  const username = 'cite-' + randomUUID().slice(0, 8)
  const login = await request.post('/api/auth/register', {
    data: { username, email: username + '@example.test', password: 'reading-' + username },
  })
  expect(login.ok()).toBeTruthy()
  await page.addInitScript(
    (account) => {
      localStorage.setItem('token', account.access_token)
      localStorage.setItem('userInfo', JSON.stringify(account.user))
    },
    await login.json(),
  )
  const courses = await (await request.get('/api/v1/courses')).json()
  const course = courses[0].id
  const id = 7321
  const quote = '🎼重奏。'
  const middle = '\n\n# 间奏\n换位。\n\n'
  const content = quote + middle + quote
  const oldEnd = Array.from(quote).length
  const start = Array.from(quote + middle).length
  const link = '/resources?course=' + course + '&open=' + id + '&start=0&end=' + oldEnd
  await page.route('**/api/v1/courses/' + course + '/resources', (route) =>
    route.fulfill({
      json: [{ id, course_id: course, title: '排演谱', resource_type: 'document', content }],
    }),
  )
  await page.route('**/turns/7/citations/1', (route) =>
    route.fulfill({
      json: {
        resource_id: id,
        course_id: course,
        snippet: quote,
        quote_start: start,
        quote_end: start + oldEnd,
        archived: false,
      },
    }),
  )
  const reader = page.getByRole('dialog')
  await page.goto(link + '&turn=7&cite=1')
  await expect(reader.locator('mark')).toHaveText(quote)
  await expect(reader.locator('.source-transcript span').first()).toContainText('换位。')
  await page.goto(link)
  await expect(reader.locator('.study-prose')).toContainText('换位。')
  await expect(reader.locator('mark')).toHaveCount(0)
})

test('访客按课程和正文关键词找到教材，阅读章节并恢复原文', async ({ page }) => {
  await page.goto('/resources')
  await page.getByRole('combobox', { name: '资料范围' }).selectOption({ label: '人工智能' })
  await expect(page).toHaveURL(/course=\d+/)
  // This name appears inside the Microsoft lesson, not in the catalogue title.
  await page.getByRole('searchbox', { name: '搜索资料' }).fill('Leung-Malik')
  await expect(page).toHaveURL(/keyword=Leung-Malik/)
  await page.getByRole('button', { name: '卷积神经网络', exact: true }).click()

  const reader = page.getByRole('dialog')
  await expect(
    reader.getByRole('heading', { level: 2, name: '卷积神经网络', exact: true }),
  ).toBeVisible()
  await expect(reader.getByRole('heading', { name: 'CNN 的主要思想', exact: true })).toBeVisible()
  await expect(reader).toContainText('小窗口在整个图像上滑动')
  await expect(reader.getByRole('link', { name: '打开原文' })).toHaveAttribute(
    'href',
    /\/blob\/[\da-f]+\/.+07-ConvNets\/README\.md$/i,
  )
  await expect(page).toHaveURL(/open=\d+/)
  await page.reload()
  await expect(reader).toContainText('CNN 的主要思想')
  await reader.getByRole('button', { name: '关闭资料' }).click()
  await expect(reader).not.toBeVisible()
  await expect(page).not.toHaveURL(/open=/)
  await expect(page.getByRole('searchbox', { name: '搜索资料' })).toHaveValue('Leung-Malik')
})

test('从章节知识点进入对应课程，刷新与后退保留范围和关键词', async ({ page }) => {
  await page.goto('/course/ch06')
  const point = page
    .locator('section.point')
    .filter({ has: page.getByRole('heading', { name: 'CNN', exact: true }) })
  await point.getByRole('link', { name: '查找资料' }).click()
  const scope = page.getByRole('combobox', { name: '资料范围' })
  const search = page.getByRole('searchbox', { name: '搜索资料' })
  await expect(scope.locator('option:checked')).toHaveText('人工智能')
  const courseId = await scope.inputValue()
  expect(courseId).toMatch(/^\d+$/)
  await expect.poll(() => new URL(page.url()).searchParams.get('course')).toBe(courseId)
  await expect(search).toHaveValue('CNN')
  await search.fill('Leung-Malik')
  await expect(page).toHaveURL(/keyword=Leung-Malik/)
  await page.reload()
  await expect(search).toHaveValue('Leung-Malik')
  await expect(scope).toHaveValue(courseId)
  await scope.selectOption({ label: '公共资源' })
  await expect(scope).toHaveValue('')
  await expect(search).toHaveValue('Leung-Malik')
  await page.goBack()
  await expect(scope).toHaveValue(courseId)
  await expect(search).toHaveValue('Leung-Malik')
  await expect(page.getByRole('button', { name: '卷积神经网络', exact: true })).toBeVisible()
})

test('课程服务不可用时仍可从知识点搜索返回本地章节', async ({ page }) => {
  await page.route('**/api/v1/courses', (route) => route.abort('failed'))
  await page.route('**/resources*', (route) =>
    route.request().resourceType() === 'fetch' &&
    new URL(route.request().url()).pathname === '/resources'
      ? route.abort('failed')
      : route.continue(),
  )
  await page.goto('/course/ch06')
  const point = page
    .locator('section.point')
    .filter({ has: page.getByRole('heading', { name: 'CNN', exact: true }) })
  await point.getByRole('link', { name: '查找资料' }).click()
  await expect(page.getByRole('searchbox', { name: '搜索资料' })).toHaveValue('CNN')
  await expect(page.getByText(/已改为搜索公共资源/)).toBeVisible()
  await page
    .getByRole('link', { name: /阅读本地章节/ })
    .first()
    .click()
  await expect(page).toHaveURL(/\/course\/ch06$/)
})

test('学生更新个人资料并提交勘误，管理员按类型找到完整反馈', async ({ page, browser, baseURL }) => {
  const id = randomUUID().slice(0, 8)
  const email = 'feedback-' + id + '@example.test'
  const nickname = '课程读者-' + id
  const content =
    `勘误记录 ${id}。我在阅读卷积神经网络章节时发现案例中的说明容易引起歧义，希望在滤波器示例旁补上一段计算步骤，便于核对。 `.trim()

  await page.goto('/profile')
  await page.getByRole('link', { name: '创建账号' }).click()
  await page.getByLabel('用户名').fill('reader-' + id)
  await page.getByLabel('邮箱').fill(email)
  await page.getByLabel('密码').fill('reader-test-' + id)
  await page.getByRole('button', { name: '注册并开始学习' }).click()
  await expect(page).toHaveURL(/\/profile$/)
  await expect(page.getByText(email, { exact: true })).toBeVisible()
  await page.getByRole('button', { name: '编辑资料' }).click()
  await page.getByLabel('昵称', { exact: true }).fill(nickname)
  await page.getByRole('button', { name: '保存修改' }).click()
  await expect(page.getByRole('button', { name: '编辑资料' })).toBeVisible()

  const fetched = page.waitForResponse(
    (response) =>
      new URL(response.url()).pathname === '/api/user/info' && response.request().method() === 'GET',
  )
  await page.reload()
  expect((await (await fetched).json()).nickname).toBe(nickname)
  await expect(page.locator('main').getByText(nickname, { exact: true })).toBeVisible()

  await page.goto('/feedback')
  await page.getByLabel('反馈类型').selectOption('内容勘误')
  await page.getByLabel('反馈内容').fill(content)
  await page.getByRole('checkbox', { name: /我愿意收到/ }).check()
  await page.getByLabel('邮箱或手机号').fill(email)
  await page.getByRole('button', { name: '提交反馈' }).click()
  await expect(page.getByRole('status').filter({ hasText: /已收到反馈，编号 \d+/ })).toBeVisible()

  const adminContext = await browser.newContext({ baseURL })
  try {
    const admin = await adminContext.newPage()
    await admin.goto('/admin/feedback')
    await admin.getByLabel('邮箱').fill('admin@browser.example.test')
    await admin.getByLabel('密码').fill('local-browser-fixture')
    await admin.getByRole('button', { name: '登录', exact: true }).click()
    await expect(admin.getByRole('heading', { name: '问题反馈管理' })).toBeVisible()
    await admin.getByRole('textbox', { name: '搜索反馈' }).fill(id)
    await admin.getByRole('combobox', { name: '反馈类型' }).selectOption('内容勘误')
    const row = admin.getByRole('row').filter({ hasText: id })
    await expect(row).toContainText('内容勘误')
    await expect(row).toContainText(email)
    await expect(row).toContainText('待处理')
    await row.getByRole('button', { name: '详情', exact: true }).click()
    await expect(admin.getByText(content, { exact: true })).toBeVisible()
  } finally {
    await adminContext.close()
  }
})
