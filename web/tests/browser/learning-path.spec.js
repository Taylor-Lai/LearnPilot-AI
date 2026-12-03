import { expect, test } from '@playwright/test'
import { randomUUID } from 'node:crypto'

async function startCoursePath(page, request) {
  const id = randomUUID().slice(0, 12)
  const registered = await request.post('/api/auth/register', {
    data: { username: 'path-' + id, email: id + '@example.test', password: 'practice-' + id },
  })
  expect(registered.ok()).toBeTruthy()
  await page.addInitScript(
    (account) => {
      localStorage.setItem('token', account.access_token)
      localStorage.setItem('userInfo', JSON.stringify(account.user))
    },
    await registered.json(),
  )
  await page.goto('/learning-path')
  await page.getByLabel('学习课程').selectOption({ label: '人工智能' })
  await page.getByLabel('学习目标', { exact: true }).fill('理解卷积与池化并解释图像识别结果')
  await page.getByRole('button', { name: '生成学习路径' }).click()
  await expect(page.locator('.timeline .node').first()).toBeVisible()
}

test('路径节点进度经过测评、建议应用与刷新后仍保留', async ({ page, request }) => {
  await startCoursePath(page, request)
  const firstNode = await page.locator('.node-name strong').first().innerText()
  await page.getByRole('button', { name: '开始学习', exact: true }).click()
  await page.getByRole('button', { name: '学习资料', exact: true }).click()
  await expect(page.locator('.materials a').first()).toBeVisible()
  await page.getByRole('button', { name: '标记完成', exact: true }).click()
  await expect(page.locator('.timeline .done .node-name strong')).toHaveText(firstNode)

  await page.getByRole('button', { name: '编辑', exact: true }).click()
  await page.getByLabel('路径名称').fill('我的图像识别路径')
  await page.getByRole('button', { name: '保存', exact: true }).click()
  await expect(page.getByRole('heading', { name: '我的图像识别路径' })).toBeVisible()
  await page.getByRole('link', { name: '进入测评' }).click()
  await expect(page.getByLabel('学习路径').locator('option:checked')).toContainText('我的图像识别路径')
  const pathDeepLink = new URL(page.url())
  const pathId = pathDeepLink.searchParams.get('path_id')
  expect(Number(pathId)).toBeGreaterThan(0)
  const courses = await (await request.get('/api/v1/courses')).json()
  const other = courses.find((course) => course.name !== '人工智能')
  expect(other).toBeTruthy()
  const query = new URLSearchParams({ courseName: other.name })
  await page.goto('/evaluation?' + query)
  await expect(page.getByLabel('测评课程')).toHaveValue(String(other.id))
  await expect(page.getByLabel('学习路径').locator('option:checked')).toHaveText('按课程练习')
  await page.reload()
  await expect(page.getByLabel('测评课程')).toHaveValue(String(other.id))
  query.set('path_id', pathId)
  await page.goto('/evaluation?' + query)
  await expect(page.getByLabel('学习路径').locator('option:checked')).toContainText('我的图像识别路径')
  await expect(page.getByLabel('测评课程').locator('option:checked')).toHaveText('人工智能')

  await page.getByText('3 题', { exact: true }).click()
  await page.getByRole('button', { name: '开始测评' }).click()
  for (let i = 0; i < 3; i++) {
    await expect(page.locator('#question-title')).toBeVisible()
    const answer = page.getByRole('textbox', { name: '你的回答' })
    if (await answer.count()) await answer.fill('需要复习')
    else await page.locator('.options input').first().check()
    await page.getByRole('button', { name: i === 2 ? '提交测评' : /下一题/ }).click()
  }
  await page.getByRole('button', { name: '应用到我的路径' }).click()
  await expect(page.getByRole('heading', { name: '已应用的路径安排' })).toBeVisible()
  await page.locator('button.material').first().click()
  await expect(page.locator('.reading .study-prose')).not.toBeEmpty()
  await page.getByRole('link', { name: '查看学习路径' }).click()
  await expect(page).toHaveURL(new RegExp('/learning-path\\?path_id=' + pathId + '$'))
  await page.reload()
  await expect(page.getByRole('heading', { name: '我的图像识别路径' })).toBeVisible()
  await expect(page.locator('.timeline .done .node-name strong')).toHaveText(firstNode)
  await expect(page.locator('.timeline .node-name strong').first()).toHaveText(firstNode)
})

test('节点保存失败后保留原状态并支持重试', async ({ page, request }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await startCoursePath(page, request)
  await page.route('**/path/progress/update', (route) =>
    route.fulfill({
      status: 503,
      contentType: 'application/json',
      body: JSON.stringify({ detail: '暂时无法保存进度' }),
    }),
  )
  await page.getByRole('button', { name: '开始学习', exact: true }).click()
  await expect(page.getByRole('alert')).toContainText('暂时无法保存进度')
  await expect(page.locator('.timeline .done')).toHaveCount(0)
  await page.unroute('**/path/progress/update')
  await page.getByRole('button', { name: '开始学习', exact: true }).click()
  await expect(page.getByRole('button', { name: '标记完成', exact: true })).toBeVisible()
  await expect(page.getByRole('alert')).toHaveCount(0)
  await expect
    .poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
    .toBeTruthy()
})
