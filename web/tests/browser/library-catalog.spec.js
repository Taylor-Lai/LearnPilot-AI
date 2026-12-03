import { expect, test } from '@playwright/test'

test('课程中心按学科和知识点发现教材，刷新保留筛选', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/courses')
  await expect(page.getByRole('heading', { name: '课程中心' })).toBeVisible()
  await page.getByRole('button', { name: '数学与统计' }).click()
  await page.getByRole('searchbox', { name: '搜索公开课程' }).fill('中位数')
  await expect(page).toHaveURL(/q=/)
  await expect(page.locator('.course-card')).toHaveCount(1)
  await page.reload()
  await expect(page.getByRole('searchbox')).toHaveValue('中位数')
  await expect(page.getByRole('button', { name: '数学与统计' })).toHaveAttribute('aria-pressed', 'true')
  await page.getByRole('link', { name: '查看课程' }).click()
  await expect(page).toHaveURL(/\/courses\/statistics-foundations$/)
  await page.getByRole('link', { name: '阅读第一章' }).click()
  await expect(page.getByRole('heading', { name: '先确定在数什么' })).toBeVisible()
  await page.getByRole('button', { name: '用知识卡自测' }).click()
  await page.getByRole('button', { name: '查看要点' }).click()
  await expect(page.locator('.recall')).toContainText('一行')
  await page.getByRole('button', { name: '结束自测' }).click()
  const source = page.getByRole('link', { name: '查找资料' }).first()
  const url = new URL(await source.getAttribute('href'), page.url())
  expect(url.searchParams.get('courseName')).toBe('统计学基础')
  expect(url.searchParams.get('keyword')).toBe('观测单位与变量')
  const tutor = page.getByRole('link', { name: '向导师提问' }).first()
  await tutor.click()
  await expect(page).toHaveURL(/\/login\?redirect=/)
  expect(
    new URL(new URL(page.url()).searchParams.get('redirect'), page.url()).searchParams.get('courseName'),
  ).toBe('统计学基础')
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy()
})

test('首页按课恢复章节，两个引导练习和跨课程搜索可用', async ({ page }) => {
  await page.goto('/')
  const picker = page.getByRole('group', { name: '选择当前课程' })
  const courseButton = (name) => picker.getByRole('button', { name })
  await courseButton('统计学基础').click()
  const range = page.getByRole('slider', { name: '第五次测量' })
  await range.focus()
  await range.press('End')
  await expect(page.locator('.numbers')).toContainText('10.4')
  await page.getByRole('link', { name: /用中心和比例作比较/ }).click()
  await expect(page).toHaveURL(/statistics-foundations\/ch02/)
  await page.goto('/')
  await expect(courseButton('统计学基础')).toHaveAttribute('aria-pressed', 'true')
  await expect(page.getByRole('link', { name: '继续阅读', exact: true })).toHaveAttribute(
    'href',
    '/courses/statistics-foundations/ch02',
  )
  await courseButton('批判性阅读').click()
  await page.getByRole('button', { name: '对比延时前后同类教学周的去重入馆人数' }).click()
  await expect(page.locator('.activity').getByRole('status')).toContainText('可比时段')
  await page.getByRole('button', { name: '搜索课程和工具' }).click()
  const search = page.getByRole('textbox', { name: '搜索课程与工具' })
  await search.fill('横向查证与来源独立性')
  await search.press('Enter')
  await expect(page).toHaveURL(/\/courses\/critical-reading\/ch02#point-/)
  await expect(page.locator('section[aria-current="location"]')).toContainText('横向查证与来源独立性')
  await page.goto('/')
  await expect(courseButton('批判性阅读')).toHaveAttribute('aria-pressed', 'true')
  await courseButton('统计学基础').click()
  await expect(page.getByRole('link', { name: '继续阅读', exact: true })).toHaveAttribute(
    'href',
    '/courses/statistics-foundations/ch02',
  )
})

test('旧 AI 阅读位置可继续，课程与章节未知时进入未找到页', async ({ page }) => {
  await page.goto('/')
  await page.evaluate(() => localStorage.setItem('learnpilot:last-chapter:visitor', 'ch05'))
  await page.reload()
  await expect(page.getByRole('link', { name: '继续阅读', exact: true })).toHaveAttribute(
    'href',
    '/course/ch05',
  )
  await page.goto('/courses/ai-foundations/ch05')
  await expect(page.getByRole('heading', { name: '神经网络与优化', exact: true })).toBeVisible()
  await page.goto('/courses/statistics-foundations/ch08')
  await expect(page.locator('.not-found-page')).toBeVisible()
  await page.goto('/courses/unknown-course')
  await expect(page.locator('.not-found-page')).toBeVisible()
})
