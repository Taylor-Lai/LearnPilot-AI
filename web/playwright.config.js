import { defineConfig } from '@playwright/test'
import { existsSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import process from 'node:process'

const windows = process.platform === 'win32'
const localPython = fileURLToPath(
  new URL(windows ? '../.venv/Scripts/python.exe' : '../.venv/bin/python', import.meta.url),
)
const python = process.env.LEARNPILOT_TEST_PYTHON || (existsSync(localPython) ? localPython : 'python')
function testPort(variable, fallback) {
  const port = Number(process.env[variable] || fallback)
  if (!Number.isInteger(port) || port < 1 || port > 65535) throw new Error('Invalid ' + variable)
  return port
}
const webPort = testPort('LEARNPILOT_TEST_WEB_PORT', 15317)
const apiPort = testPort('LEARNPILOT_TEST_API_PORT', 18317)
const live = process.env.LEARNPILOT_LIVE_MYSQL_ENV
const simulated = process.env.LEARNPILOT_SIMULATED_MYSQL_ENV
if (live && simulated) throw new Error('Choose either live or simulated MySQL acceptance')
const baseURL = 'http://127.0.0.1:' + webPort
const apiURL = 'http://127.0.0.1:' + apiPort
export default defineConfig({
  testDir: './tests/browser',
  testMatch: live || simulated ? '**/publication.spec.js' : '**/*.spec.js',
  fullyParallel: true,
  workers: 3,
  timeout: 45000,
  use: { baseURL, channel: process.env.PLAYWRIGHT_CHANNEL || undefined, trace: 'retain-on-failure' },
  webServer: [
    {
      command: '"' + python + '" tests/serve_backend.py',
      url: apiURL + '/api/v1/courses',
      env: { LEARNPILOT_TEST_API_PORT: String(apiPort) },
      timeout: 60000,
    },
    {
      command:
        'node node_modules/vite/bin/vite.js --mode browser-test --host 127.0.0.1 --strictPort --port ' +
        webPort,
      url: baseURL,
      env: { VITE_DEV_API_TARGET: apiURL, VITE_API_BASE_URL: '' },
      timeout: 60000,
    },
  ],
})
