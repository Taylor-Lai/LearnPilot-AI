import { expect, test } from '@playwright/test'
import { randomUUID } from 'node:crypto'

async function openDraft(page, request) {
  const username = 'edit-' + randomUUID().slice(0, 8)
  const registration = await request.post('/api/auth/register', {
    data: { username, email: username + '@example.test', password: username + '-password' },
  })
  expect(registration.ok()).toBeTruthy()
  const account = await registration.json()
  const headers = { Authorization: 'Bearer ' + account.access_token }
  const response = await request.post('/api/author/courses', {
    headers,
    data: { title: '创作测试 ' + username, subject: '建筑史' },
  })
  expect(response.ok()).toBeTruthy()
  const course = await response.json()
  const url = '/api/author/courses/' + course.id
  const chapter = {
    id: 'chapter',
    title: '建筑学习',
    body: '从结构开始阅读。',
    materials: [],
    points: [{ id: 'stone', name: '石结构', description: '' }],
    questions: [],
  }
  const saved = await request.put(url, {
    headers,
    data: { revision: course.revision, draft: { ...course.draft, chapters: [chapter] } },
  })
  expect(saved.ok()).toBeTruthy()
  await page.addInitScript((account) => {
    localStorage.setItem('token', account.access_token)
    localStorage.setItem('userInfo', JSON.stringify(account.user))
  }, account)
  await page.goto('/creator/' + course.id)
  await expect(page.getByLabel('课程名称', { exact: true })).toHaveValue(course.title)
  return { course: await saved.json(), url, headers }
}

test('移动端编写多选、判断和简答，预览自测，再打开已发布快照', async ({ page, request }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await openDraft(page, request)
  await page.getByRole('button', { name: /建筑学习/ }).click()
  const kinds = ['multiple_choice', 'true_false', 'short_answer']
  const stems = ['选择石结构特征', '拱可以传递压力。', '举例说明拱的作用。']
  for (const [index, kind] of kinds.entries()) {
    await page.getByRole('button', { name: '添加练习' }).click()
    const form = page
      .locator('.au-subform')
      .filter({ has: page.getByText('练习 ' + (index + 1), { exact: true }) })
    await form.getByLabel('题型').selectOption(kind)
    await form.getByLabel('题干', { exact: true }).fill(stems[index])
    if (kind === 'multiple_choice') {
      await form.getByLabel('选项 A', { exact: true }).fill('耐久')
      await form.getByLabel('选项 B', { exact: true }).fill('抗压')
      await form.getByLabel('选项 A 正确').check()
      await form.getByLabel('选项 B 正确').check()
    }
    if (kind === 'true_false') await form.getByLabel('正确答案').selectOption('0')
    if (kind === 'short_answer') await form.getByLabel('参考答案').fill('拱将荷载传给两端的支座。')
  }
  await page.getByRole('button', { name: '草稿预览' }).click()
  const multiple = page.getByRole('group', { name: /选择石结构特征/ })
  await multiple.getByLabel(/耐久/).check()
  await multiple.getByLabel(/抗压/).check()
  await multiple.getByRole('button', { name: '核对答案' }).click()
  await expect(multiple.getByRole('status')).toContainText('回答正确')
  const judge = page.getByRole('group', { name: /拱可以传递压力/ })
  await judge.getByRole('radio', { name: '错误', exact: true }).check()
  await judge.getByRole('button', { name: '核对答案' }).click()
  await expect(judge.getByRole('status')).toContainText('正确答案为正确')
  const short = page.getByRole('group', { name: /举例说明拱的作用/ })
  await short.getByLabel('我的回答').fill('转移桥上的荷载')
  await short.getByRole('button', { name: '对照参考答案' }).click()
  await expect(short.getByRole('status')).toContainText('拱将荷载传给两端的支座')
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy()
  await page.getByRole('button', { name: '发布课程', exact: true }).click()
  await page.getByRole('button', { name: '确认发布' }).click()
  await expect(page.getByRole('status').filter({ hasText: '课程已发布' })).toBeVisible()
  await page.getByRole('button', { name: '版本记录' }).click()
  await page.getByRole('button', { name: '查看内容' }).click()
  await expect(page.getByRole('heading', { name: 'V1 内容快照' })).toBeVisible()
  await expect(page.getByText(stems[2], { exact: false }).first()).toBeVisible()
})

test('并发保存保留本地输入，可另存副本且原稿保持最新编辑', async ({ page, request }) => {
  const { course, url, headers } = await openDraft(page, request)
  await page.getByLabel('课程简介', { exact: true }).fill('离线编辑记录')
  const concurrent = await request.put(url, {
    headers,
    data: { revision: course.revision, draft: { ...course.draft, description: '其他设备写入' } },
  })
  expect(concurrent.ok()).toBeTruthy()
  await page.getByRole('button', { name: '保存草稿' }).click()
  await expect(page.getByText('服务器已有较新的草稿，你的输入仍保留在这里。')).toBeVisible()
  await expect(page.getByLabel('课程简介', { exact: true })).toHaveValue('离线编辑记录')
  await page.getByRole('button', { name: '另存为新课程' }).click()
  await expect(page.getByRole('heading', { name: course.title + ' 副本', exact: true })).toBeVisible()
  await expect(page.getByLabel('课程简介', { exact: true })).toHaveValue('离线编辑记录')
  const current = await request.get(url, { headers })
  expect((await current.json()).draft.description).toBe('其他设备写入')
})
