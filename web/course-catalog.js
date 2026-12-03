import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'

const directory = fileURLToPath(new URL('../backend/data/knowledge_base/', import.meta.url))
const virtualId = 'virtual:learnpilot-course'

function publicCourse({ slug, subject, course, chapters }) {
  const { name, code, credits, total_hours, description, audience, learning_outcomes } = course
  return {
    slug,
    subject,
    course: { name, code, credits, total_hours, description, audience, learning_outcomes },
    chapters: chapters.map(({ id, order, title, hours, objectives, lab, knowledge_points }) => ({
      id,
      order,
      title,
      hours,
      objectives,
      lab,
      points: knowledge_points.map(({ name, description, difficulty, prerequisites }, index) => ({
        anchor: 'point-' + (index + 1),
        name,
        description,
        difficulty,
        prerequisites,
      })),
    })),
  }
}

export function courseCatalog() {
  return {
    name: 'learnpilot-course-catalog',
    resolveId(id) {
      if (id === virtualId) return '\0' + id
    },
    load(id) {
      if (id !== '\0' + virtualId) return
      const courses = readdirSync(directory)
        .filter((name) => name.endsWith('_seed.json'))
        .sort()
        .map((name) => {
          const path = join(directory, name)
          this.addWatchFile(path)
          return publicCourse(JSON.parse(readFileSync(path, 'utf8')))
        })
      if (!courses.some((entry) => entry.slug === 'ai-foundations'))
        throw new Error('Missing default course')
      return (
        'export const courses = ' +
        JSON.stringify(courses) +
        '; export const {course, chapters} = courses.find(item => item.slug === "ai-foundations")'
      )
    },
  }
}
