import { test, expect } from '@playwright/test'
import { randomUUID } from 'node:crypto'

test('访客问卷登录后归入本人，资料问题携带章节和对应来源', async ({ page }) => {
  const id = randomUUID().slice(0, 8)
  await page.goto('/profile-builder')
  const form = page.locator('form')
  let complete = false
  for (let index = 0; index < 15; index++) {
    await expect(form.getByRole('button', { name: /下一题|生成画像/ })).toBeVisible()
    if (await form.locator('select').count()) await form.locator('select').selectOption({ index: 1 })
    else
      await form
        .locator('textarea')
        .fill(
          ['计算机专业大二，正在学习人工智能', '理解智能体与搜索', '卷积和反向传播需要复习'][index % 3],
        )
    const done = form.getByRole('button', { name: '生成画像' })
    if (await done.count()) {
      await done.click()
      complete = true
      break
    }
    const progress = page.getByRole('progressbar', { name: '已完成的题数' })
    await form.getByRole('button', { name: '下一题' }).click()
    await expect(progress).toHaveJSProperty('value', index + 1)
  }
  expect(complete).toBeTruthy()
  await page.getByRole('link', { name: '登录并保存画像' }).click()
  await page.getByRole('link', { name: '创建账号' }).click()
  await page.getByLabel('用户名').fill('reader-' + id)
  await page.getByLabel('邮箱').fill(id + '@example.test')
  await page.getByLabel('密码').fill('reader-' + id)
  await page.getByRole('button', { name: '注册并开始学习' }).click()
  await expect(page.getByRole('heading', { name: '我的目标与偏好' })).toBeVisible()
  await page.reload()
  await expect(page.getByRole('heading', { name: '我的目标与偏好' })).toBeVisible()
  await page.goto('/course/ch01')
  await page.getByRole('link', { name: '向导师提问' }).first().click()
  const question = page.locator('#tutor-input')
  await expect(question).toHaveValue(/人工智能概述/)
  await question.fill('卷积神经网络为什么能提取局部特征？')
  await page.getByRole('button', { name: '发送', exact: true }).click()
  await expect(page.getByRole('heading', { name: '卷积神经网络为什么能提取局部特征？' })).toBeVisible()
  await expect(page.locator('.source-panel blockquote').first()).toBeVisible()
})

test('管理后台的公告在工作台生效', async ({ page }) => {
  await page.goto('/admin/settings')
  await page.getByLabel('邮箱').fill('admin@browser.example.test')
  await page.getByLabel('密码').fill('local-browser-fixture')
  await page.getByRole('button', { name: '登录', exact: true }).click()
  await expect(page.getByRole('heading', { name: '部署配置' })).toBeVisible()
  const notice = '学习工作台回归验证公告'
  await page.getByLabel('首页公告').fill(notice)
  await page.getByRole('button', { name: '保存更改' }).click()
  await expect(page.getByRole('button', { name: '保存更改' })).toBeDisabled()
  await page.goto('/')
  await expect(page.getByRole('status').filter({ hasText: notice })).toBeVisible()
})
