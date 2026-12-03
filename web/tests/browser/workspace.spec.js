import { expect, test } from '@playwright/test'
import { randomUUID } from 'node:crypto'

test('访客操作实验，通过搜索进入章节，自测后继续阅读', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { name: '学习工作台' })).toBeVisible()
  await page.getByRole('button', { name: '迭代一步' }).click()
  await expect(page.getByRole('img', { name: /第 1 步的损失/ })).toBeVisible()
  await page.getByRole('button', { name: '搜索课程和工具' }).click()
  await page.getByRole('textbox', { name: '搜索课程与工具' }).fill('搜索与博弈')
  await page.getByRole('dialog').getByRole('link').click()
  await page.getByRole('button', { name: '用知识卡自测' }).click()
  await page.getByRole('button', { name: '查看要点' }).click()
  await expect(page.getByRole('button', { name: '收起要点' })).toBeVisible()
  await page.keyboard.press('Control+k')
  await page.getByRole('textbox', { name: '搜索课程与工具' }).fill('状态空间建模')
  await page.getByRole('textbox', { name: '搜索课程与工具' }).press('Enter')
  await expect(page.locator('section[aria-current="location"]')).toContainText('状态空间建模')
  await page.goto('/')
  await expect(page.getByRole('link', { name: '继续阅读' })).toHaveAttribute('href', '/course/ch01')
})

test('手机导航、公开资料和核心页面适配窄屏', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/')
  await page.getByRole('button', { name: '打开导航' }).click()
  await page.getByRole('dialog').getByRole('link', { name: '资料库' }).click()
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
  await expect(page.getByRole('dialog')).not.toBeVisible()
  await expect
    .poll(() => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth))
    .toBeTruthy()
  await page.goto('/course/ch01')
  await expect(page.getByRole('heading', { name: '人工智能导论与问题建模', exact: true })).toBeVisible()
  await expect
    .poll(() => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth))
    .toBeTruthy()
})

test('注册后回到测评，作答、订正并查看真实历史', async ({ page }) => {
  const id = randomUUID().slice(0, 8)
  await page.goto('/evaluation')
  await page.getByRole('link', { name: '创建账号' }).click()
  await page.getByLabel('用户名').fill('learner-' + id)
  await page.getByLabel('邮箱').fill(id + '@example.test')
  await page.getByLabel('密码').fill('practice-' + id)
  await page.getByRole('button', { name: '注册并开始学习' }).click()
  await expect(page).toHaveURL(/\/evaluation$/)
  await page.getByText('3 题', { exact: true }).click()
  await page.getByRole('button', { name: /开始测评/ }).click()
  await expect(page.locator('#question-title')).toBeVisible()
  for (let index = 0; index < 3; index++) {
    const answer = page.getByRole('textbox', { name: '你的回答' })
    if (await answer.count()) await answer.fill('本次练习需要进一步复习')
    else await page.locator('fieldset.options input').first().check()
    await page.getByRole('button', { name: index < 2 ? /下一题/ : /提交测评/ }).click()
  }
  await expect(page.getByText('答题正确率', { exact: true })).toBeVisible()
  await expect(page.getByRole('heading', { name: '订正错题' })).toBeVisible()
  await page.reload()
  await expect(page.getByRole('heading', { name: '测评记录' })).toBeVisible()
  await expect(page.locator('#practice-history button').first()).toBeVisible()
})

test('简答自评保留本人作答和参考要点，刷新后可回读', async ({ page, request }) => {
  const id = randomUUID().slice(0, 10)
  const reply = await request.post('/api/auth/register', {
    data: { username: 'review-' + id, email: id + '@example.test', password: 'practice-' + id },
  })
  expect(reply.ok()).toBeTruthy()
  const account = await reply.json()
  await page.addInitScript((user) => {
    localStorage.setItem('token', user.access_token)
    localStorage.setItem('userInfo', JSON.stringify(user.user))
  }, account)
  await page.goto('/evaluation')
  await page.getByLabel('练习方式').selectOption('reference')
  await page.getByText('3 题', { exact: true }).click()
  await page.getByRole('button', { name: /开始简答自评/ }).click()
  for (let index = 0; index < 3; index++) {
    await page.getByLabel('你的回答').fill('我记录的原始思路 ' + index)
    await page.getByRole('button', { name: index < 2 ? /下一题/ : '保存并对照要点' }).click()
  }
  await expect(page.getByRole('heading', { name: '简答自评结果' })).toBeVisible()
  await expect(page.getByText('答题正确率', { exact: true })).toHaveCount(0)
  const first = page.locator('.result details').first()
  await first.locator('summary').click()
  await expect(first).toContainText('我记录的原始思路 0')
  await expect(first).toContainText('参考要点')
  await page.reload()
  await expect(page.getByRole('heading', { name: '最近的简答自评' })).toBeVisible()
  await expect(page.locator('#practice-history details')).toHaveCount(3)
  await expect(page.locator('#practice-history button.record')).toHaveCount(0)
})
