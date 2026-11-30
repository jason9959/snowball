import { defineConfig, devices } from '@playwright/test';

const port = Number(process.env.SMOKE_PORT || 8091);
const baseURL = process.env.SMOKE_BASE_URL || `http://127.0.0.1:${port}`;

export default defineConfig({
  testDir: './tests/browser',
  timeout: 45_000,
  expect: { timeout: 10_000 },
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI
    ? [['list'], ['html', { outputFolder: 'playwright-report', open: 'never' }]]
    : 'list',
  use: {
    baseURL,
    channel: process.env.SMOKE_BROWSER_CHANNEL || undefined,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    video: process.env.CI ? 'retain-on-failure' : 'off',
  },
  projects: [
    { name: 'desktop-chromium', use: { ...devices['Desktop Chrome'] } },
    { name: 'mobile-chromium', use: { ...devices['Pixel 7'] } },
  ],
  webServer: process.env.SMOKE_BASE_URL ? undefined : {
    command: `python nicegui_app.py`,
    url: `${baseURL}/healthz`,
    timeout: 180_000,
    reuseExistingServer: !process.env.CI,
    env: {
      ...process.env,
      PORT: String(port),
      NICEGUI_RELOAD: '0',
      NICEGUI_STORAGE_SECRET: 'browser-smoke-test-secret',
      SNOWBALL_SMOKE_FIXTURES: '1',
    },
  },
});
