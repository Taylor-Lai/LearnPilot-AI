import { expect, test } from '@playwright/test'
import { Buffer } from 'node:buffer'
import { randomUUID } from 'node:crypto'
import { readFile } from 'node:fs/promises'
import process from 'node:process'

const simulated = Boolean(process.env.LEARNPILOT_SIMULATED_MYSQL_ENV)
const mysqlAcceptance = simulated || Boolean(process.env.LEARNPILOT_LIVE_MYSQL_ENV)

async function askAboutNotes(page, question, expectedGrouping = '三短一长') {
  await page.locator('#tutor-input').fill(question)
  const result = page.waitForResponse((r) => r.url().endsWith('/api/v1/tutor/ask/stream'))
  await page.getByRole('button', { name: '发送', exact: true }).click()
  const response = await result
  expect(response.ok()).toBeTruthy()
  expect(response.request().postDataJSON().question).toBe(question)
  const events = (await response.text())
    .trim()
    .split('\n')
    .map((line) => JSON.parse(line))
  const final = events.at(-1)
  expect(final.type).toBe('done')
  if (mysqlAcceptance) {
    const meta = final.result.generation_meta
    expect(meta.fallback_used).toBe(false)
    if (simulated) {
      expect(meta).toMatchObject({ provider: 'qwen', model: 'learnpilot-local-fixture' })
    } else {
      expect(['spark', 'qwen']).toContain(meta.provider)
      expect(meta.model).toBeTruthy()
      expect(meta.model).not.toBe('learnpilot-local-fixture')
    }
    expect(final.result.grounded).toBe(true)
    expect(final.result.answer).toContain(expectedGrouping)
    const streamed = events
      .filter((event) => event.type === 'delta')
      .map((event) => event.text)
      .join('')
    expect(streamed.trim()).toBe(final.result.answer.trim())
    await expect(page.locator('.turn.selected .study-prose')).toContainText(expectedGrouping)
  } else {
    await expect(page.locator('.turn.selected')).toContainText('本次使用本地模式')
  }
}

async function checkPublishedNotes(page, chapterUrl, materialText, expectedGrouping) {
  await page.goto(chapterUrl)
  await page.locator('.chapter-materials summary').click()
  await expect(page.locator('.material-text')).toHaveText(materialText)
  await page.getByRole('link', { name: '就这份资料提问' }).click()
  await askAboutNotes(page, '附点节奏观察记录中，钟琴示范采用了什么分组？', expectedGrouping)
  await expect(
    page.locator('.source-panel blockquote').filter({ hasText: expectedGrouping }),
  ).toHaveText(materialText)
}

async function signIn(page, request, username) {
  const response = await request.post('/api/auth/register', {
    data: { username, email: username + '@example.test', password: 'study-' + username },
  })
  expect(response.ok()).toBeTruthy()
  await page.addInitScript(
    (account) => {
      localStorage.setItem('token', account.access_token)
      localStorage.setItem('userInfo', JSON.stringify(account.user))
    },
    await response.json(),
  )
}

async function publish(page) {
  await page.getByRole('button', { name: '发布课程', exact: true }).click()
  const posted = page.waitForResponse(
    (res) => res.url().endsWith('/publish') && res.request().method() === 'POST',
  )
  await page.getByRole('button', { name: '确认发布' }).click()
  expect((await posted).ok()).toBeTruthy()
}

async function takeQuiz(page, chapterUrl, expectedStem, choice, expectedCount) {
  await page.goto(chapterUrl)
  const practice = page.getByRole('link', { name: '进入技能测评' })
  const target = new URL(await practice.getAttribute('href'), chapterUrl)
  expect(target.searchParams.get('chapter')).toBe(new URL(chapterUrl).pathname.split('/').at(-1))
  await practice.click()
  await page.getByRole('button', { name: '开始测评' }).click()
  await expect(page.locator('#question-title')).toHaveText(expectedStem)
  await page.getByRole('radio', { name: choice }).check()
  const scored = page.waitForResponse(
    (res) => res.url().endsWith('/evaluations/submit') && res.request().method() === 'POST',
  )
  await page.getByRole('button', { name: '提交测评' }).click()
  const response = await scored
  expect(response.ok()).toBeTruthy()
  expect(await response.json()).toMatchObject({ correct_count: expectedCount, total_count: 1 })
  await expect(page.locator('.metrics')).toContainText(expectedCount + ' / 1')
}

test('普通作者上传教材并发布，独立学生读课、引用原文、答题，再看到修订与回滚', async ({
  page: author,
  browser,
  request,
  baseURL,
}) => {
  test.setTimeout(120000)
  const id = randomUUID().slice(0, 8)
  const title = '节奏听辨 ' + id
  const chapter = '练耳笔记'
  const point = '附点节奏 ' + id
  const body = '先用脚均匀打拍，再用手敲出附点节奏。'
  const revised = '修订课文：听写前先跟随节拍器数出六个八分音符。'
  const filename = 'rhythm-' + id + '.txt'
  const materialText = '附点节奏观察记录：附点四分音符包含三个八分音符，钟琴示范采用三短一长的分组。'
  const revisedMaterial = materialText.replace('三短一长', '两长两短')
  const stem = '附点四分音符相当于几个八分音符？'
  const stem2 = '修订题：两个附点四分音符相当于几个八分音符？'
  const studentContext = await browser.newContext({ baseURL, viewport: { width: 390, height: 844 } })
  try {
    const student = await studentContext.newPage()
    await Promise.all([
      signIn(author, request, 'author-' + id),
      signIn(student, request, 'student-' + id),
    ])
    await author.goto('/creator')
    await author.getByRole('button', { name: '新建课程' }).click()
    await author.getByLabel('课程名称', { exact: true }).fill(title)
    await author.getByLabel('学科', { exact: true }).fill('音乐')
    await author.getByLabel('课程简介', { exact: true }).fill('用听写和拍击练习认识节奏。')
    await author.getByRole('button', { name: '创建草稿' }).click()
    await author.getByRole('button', { name: '添加章节', exact: true }).click()
    await author.getByLabel('章节名称', { exact: true }).fill(chapter)
    await author.getByLabel('章节正文', { exact: true }).fill(body)
    await author.getByRole('button', { name: '添加知识点', exact: true }).click()
    await author.getByLabel('知识点名称', { exact: true }).fill(point)
    await author.getByLabel('知识点说明', { exact: true }).fill('一个附点延长原音符时值的一半。')
    const parsed = author.waitForResponse((res) => res.url().endsWith('/materials/parse'))
    await author.getByLabel('上传资料', { exact: true }).setInputFiles({
      name: filename,
      mimeType: 'text/plain',
      buffer: Buffer.from(materialText),
    })
    expect((await parsed).ok()).toBeTruthy()
    await author.getByRole('button', { name: '添加练习', exact: true }).click()
    await author.getByLabel('题干', { exact: true }).fill(stem)
    await author.getByLabel('关联知识点').selectOption({ label: point })
    await author.getByLabel('选项 A', { exact: true }).fill('三个')
    await author.getByLabel('选项 B', { exact: true }).fill('六个')
    await author.getByLabel('正确答案').selectOption('0')
    await author.getByLabel('答案解析').fill('附点四分音符等于四分音符加八分音符。')
    await author.getByRole('button', { name: '保存草稿', exact: true }).click()

    await student.goto('/courses')
    await student.getByRole('searchbox', { name: '搜索公开课程' }).fill(point)
    await expect(student.getByRole('heading', { name: '没有找到匹配课程' })).toBeVisible()
    await publish(author)
    await student.reload()
    await student.getByRole('link', { name: title, exact: true }).click()
    await student.getByRole('link', { name: '阅读第一章' }).click()
    await expect(student.locator('.chapter-prose')).toHaveText(body)
    const chapterUrl = student.url()
    await student.locator('.chapter-materials summary').click()
    await expect(student.locator('.material-text')).toHaveText(materialText)
    const downloaded = student.waitForEvent('download')
    await student.getByRole('link', { name: '下载原件' }).click()
    const file = await downloaded
    expect(file.suggestedFilename()).toBe(filename)
    expect(await readFile(await file.path(), 'utf8')).toBe(materialText)
    await expect(student.getByRole('heading', { name: point })).toBeVisible()
    expect(await student.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy()

    await student.getByRole('link', { name: '就这份资料提问' }).click()
    await expect(student.getByLabel('讨论范围').locator('option:checked')).toHaveText(title)
    expect(Number(new URL(student.url()).searchParams.get('resource_id'))).toBeGreaterThan(0)
    await askAboutNotes(student, '附点节奏观察记录中，钟琴示范采用了什么分组？')
    await expect(
      student.locator('.source-panel blockquote').filter({ hasText: '钟琴示范' }).first(),
    ).toBeVisible()
    await student
      .locator('.source-item')
      .filter({ hasText: '钟琴示范' })
      .first()
      .getByRole('link', { name: '查看资料' })
      .click()
    await expect(student.getByRole('dialog').locator('.study-prose')).toContainText(materialText)
    await expect(student.getByRole('dialog').locator('mark')).toContainText('钟琴示范')
    const previousSource = new URL(student.url())
    await student.goto('/')
    await expect(student.getByRole('link', { name: '继续阅读', exact: true })).toHaveAttribute(
      'href',
      new URL(chapterUrl).pathname,
    )
    await student.getByRole('button', { name: '搜索课程和工具' }).click()
    const search = student.getByRole('textbox', { name: '搜索课程与工具' })
    await search.fill(point)
    await search.press('Enter')
    await expect(student.locator('section[aria-current="location"]')).toContainText(point)
    await student.getByRole('link', { name: '向导师提问' }).click()
    await expect(student.getByLabel('讨论范围').locator('option:checked')).toHaveText(title)
    expect(new URL(student.url()).searchParams.has('resource_id')).toBeFalsy()
    await askAboutNotes(student, '钟琴示范里采用什么分组？')
    await expect(student.locator('.source-panel .context-question')).toHaveText(
      '钟琴示范里采用什么分组？',
    )
    await expect(
      student.locator('.source-panel blockquote').filter({ hasText: '钟琴示范' }).first(),
    ).toBeVisible()
    await takeQuiz(student, chapterUrl, stem, '三个', 1)

    await author.getByLabel('章节正文', { exact: true }).fill(revised)
    await author.locator('.au-material summary').click()
    await author.getByLabel('资料正文', { exact: true }).fill(revisedMaterial)
    await author.getByLabel('题干', { exact: true }).fill(stem2)
    await author.getByLabel('正确答案').selectOption('1')
    await author.getByRole('button', { name: '添加章节', exact: true }).click()
    await author.getByLabel('章节名称', { exact: true }).fill('进阶听辨')
    await author.getByLabel('章节正文', { exact: true }).fill('比较两种速度下的节奏。')
    await author.getByRole('button', { name: '添加知识点', exact: true }).click()
    await author.getByLabel('知识点名称', { exact: true }).fill('速度对比')
    await author.getByRole('button', { name: '保存草稿', exact: true }).click()
    await student.goto(chapterUrl)
    await expect(student.locator('.chapter-prose')).toHaveText(body)
    await publish(author)
    await student.reload()
    await expect(student.locator('.chapter-prose')).toHaveText(revised)
    const secondChapter = student
      .getByRole('navigation', { name: '课程目录' })
      .getByRole('link', { name: /进阶听辨/ })
    const secondUrl = await secondChapter.getAttribute('href')
    await takeQuiz(student, chapterUrl, stem2, '三个', 0)
    if (mysqlAcceptance) {
      expect(previousSource.searchParams.has('turn')).toBe(true)
      await student.goto(previousSource.href)
      const archived = student.getByRole('dialog')
      await expect(archived.getByRole('status')).toContainText('历史引用')
      await expect(archived.locator('blockquote')).toHaveText(materialText)
      await expect(archived.getByRole('link', { name: '打开原文' })).toHaveCount(0)
      await checkPublishedNotes(student, chapterUrl, revisedMaterial, '两长两短')
    }

    await author.getByRole('button', { name: '版本记录', exact: true }).click()
    await author.getByRole('button', { name: '回滚到此版本', exact: true }).click()
    const rolledBack = author.waitForResponse((res) => res.url().endsWith('/rollback'))
    await author.getByRole('button', { name: '确认回滚' }).click()
    expect((await rolledBack).ok()).toBeTruthy()
    await student.goto(chapterUrl)
    await expect(student.locator('.chapter-prose')).toHaveText(body)
    await takeQuiz(student, chapterUrl, stem, '三个', 1)
    if (mysqlAcceptance) {
      await checkPublishedNotes(student, chapterUrl, materialText, '三短一长')
      await student.goto(previousSource.href)
      await expect(student.getByRole('dialog').locator('mark')).toHaveText(materialText)
    }
    await student.goto(secondUrl)
    await expect(student.getByRole('heading', { name: '当前版本没有这一章' })).toBeVisible()
    await student.getByRole('link', { name: '查看最新课程总览' }).click()
    await expect(student.getByRole('heading', { name: title })).toBeVisible()
    const courseApi = '**/api/catalog/courses/' + new URL(chapterUrl).pathname.split('/')[2]
    await student.route(courseApi, (route) => route.fulfill({ status: 503 }))
    await student.goto(chapterUrl)
    await expect(student.getByRole('heading', { name: '暂时无法打开课程' })).toBeVisible()
    await student.unroute(courseApi)
    await student.getByRole('button', { name: '重新加载课程' }).click()
    await expect(student.locator('.chapter-prose')).toHaveText(body)
  } finally {
    await studentContext.close()
  }
})
