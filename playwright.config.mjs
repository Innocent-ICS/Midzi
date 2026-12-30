import { defineConfig } from '@playwright/test'
import { randomUUID } from 'node:crypto'

const testId = process.env.MIDZI_TEST_ID ??= randomUUID()
const baseURL = 'http://127.0.0.1:8765'
export default defineConfig({
  testDir: './e2e',
  workers: 1,
  use: { baseURL, actionTimeout: 5000 },
  webServer: {
    command: 'uv run --locked python manage.py migrate --noinput && uv run --locked python manage.py runserver 127.0.0.1:8765 --noreload',
    env: { MIDZI_ENV: 'local', MIDZI_DB: '.uv-cache/browser-' + testId + '.sqlite3',
      MIDZI_OUTBOX: '.uv-cache/outbox-' + testId },
    url: baseURL,
    reuseExistingServer: false,
  },
  projects: [
    { name: 'desktop', use: { browserName: 'chromium', viewport: { width: 1440, height: 900 } } },
    { name: 'phone', use: { browserName: 'chromium', viewport: { width: 360, height: 800 }, isMobile: true, hasTouch: true } },
    { name: 'webkit', use: { browserName: 'webkit', viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true } },
  ],
})
