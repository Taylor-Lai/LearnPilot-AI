import { expect, test } from '@playwright/test'
import { randomUUID } from 'node:crypto'

test('从阅读章节生成本课资料，刷新任务后打开原课程正文', async ({ page, request }) => {
  const id = randomUUID().slice(0, 8)
  const response = await request.post('/api/auth/register', {
    data: { username: 'reader-' + id, email: id + '@example.test', password: 'studio-' + id },
  })
  expect(response.ok()).toBeTruthy()
  await page.addInitScript(
    (account) => {
      localStorage.setItem('token', account.access_token)
      localStorage.setItem('userInfo', JSON.stringify(account.user))
    },
    await response.json(),
  )
  await page.goto('/courses/critical-reading/ch01')
  await page.getByRole('link', { name: '制作练习资料' }).first().click()
  const courses = await (await request.get('/api/v1/courses')).json()
  const reading = courses.find((course) => course.name === '批判性阅读')
  await expect(page.getByLabel('课程范围')).toHaveValue(String(reading.id))
  await expect(page.getByLabel('课程范围').locator('option:checked')).toHaveText('批判性阅读')
  await expect(page.getByLabel('学习主题')).toHaveValue('主张与证据')
  await page.getByRole('button', { name: '生成资料', exact: true }).click()
  const trace = page
    .getByRole('navigation', { name: '生成资源类型' })
    .getByRole('button', { name: '来源与审核' })
  await expect(trace).toBeVisible()
  await page.reload()
  await trace.click()
  const source = page.locator('.art-body a[href*="open="]').first()
  await expect(source).toHaveAttribute('href', /course=\d+.*open=\d+/)
  await source.click()
  const reader = page.getByRole('dialog')
  await expect(reader).toBeVisible()
  await expect(reader.locator('.study-prose')).toContainText('主张与证据')
})

test('注册后选择资源类型，生成并运行代码、导出和恢复任务', async ({ page }) => {
  const id = randomUUID().slice(0, 8)
  await page.goto('/multi-agent-resource')
  await page.getByRole('link', { name: '创建账号' }).click()
  await page.getByLabel('用户名').fill('studio-' + id)
  await page.getByLabel('邮箱').fill(id + '@example.test')
  await page.getByLabel('密码').fill('studio-test-' + id)
  await page.getByRole('button', { name: '注册并开始学习' }).click()
  await expect(page).toHaveURL(/\/multi-agent-resource$/)
  await page.getByLabel('学习主题').fill('卷积神经网络-' + id)
  await page.getByRole('checkbox', { name: '讲义', exact: true }).uncheck()
  await page.getByRole('checkbox', { name: '知识结构', exact: true }).uncheck()
  await page.getByRole('checkbox', { name: '代码实验', exact: true }).check()
  await page.getByRole('button', { name: '生成资料', exact: true }).click()
  const tabs = page.getByRole('navigation', { name: '生成资源类型' })
  await expect(tabs.getByRole('button', { name: '练习', exact: true })).toBeVisible()
  await expect(tabs.getByRole('button', { name: '视频', exact: true })).toHaveCount(0)
  await expect(tabs.getByRole('button', { name: '讲义', exact: true })).toHaveCount(0)
  await tabs.getByRole('button', { name: '代码实验' }).click()
  await page.getByRole('textbox', { name: '练习代码' }).fill('score = 7 * 6\nprint(score)')
  await page.getByRole('button', { name: '运行练习' }).click()
  await expect(page.getByRole('status').filter({ hasText: '42' })).toBeVisible()
  const downloadEvent = page.waitForEvent('download')
  await page.getByRole('button', { name: '导出 DOCX' }).click()
  expect((await downloadEvent).suggestedFilename()).toMatch(/\.docx$/)
  await page.reload()
  await expect(tabs.getByRole('button', { name: '代码实验' })).toBeVisible()
  await tabs.getByRole('button', { name: '来源与审核' }).click()
  await expect(page.getByRole('heading', { name: '生成记录', exact: true })).toBeVisible()
})
