// Captures README screenshots from the running app: CAPTURE_SCREENSHOTS=1 npx playwright test screenshots.spec.ts
import { expect, test } from '@playwright/test'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const OUT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../screenshots')
test.skip(!process.env.CAPTURE_SCREENSHOTS, 'set CAPTURE_SCREENSHOTS=1 to capture screenshots')

test('capture screenshots of the seeded demo', async ({ page, request, browser }) => {
  test.setTimeout(180_000)
  await request.post('/api/demo/reset')
  expect((await request.post('/api/demo/load', { data: { include_metrics: true }, timeout: 120_000 })).ok()).toBeTruthy()
  const campaigns = await (await request.get('/api/campaigns')).json()
  const webinar = campaigns.find((c: { slug: string }) => c.slug === 'month-end-close-webinar')
  const detail = await (await request.get(`/api/campaigns/${webinar.id}`)).json()
  const blocked = detail.assets.find((a: { blocking_findings: number }) => a.blocking_findings > 0)
  const experiments = await (await request.get('/api/experiments')).json()
  const weak = experiments.find((x: { name: string }) => x.name.startsWith('Q4 search'))
  const strong = experiments.find((x: { name: string }) => x.name.startsWith('Q4 email'))

  const shot = async (url: string, name: string, ready: string, fn?: () => Promise<void>) => {
    await page.goto(url)
    await expect(page.getByText(ready).first()).toBeVisible()
    if (fn) await fn()
    await page.waitForTimeout(700)
    await page.screenshot({ path: `${OUT}/${name}.png`, fullPage: true })
  }
  await shot('/', '01-performance-dashboard', 'Click-through rate by campaign')
  await shot(`/campaigns/${webinar.id}`, '02-campaign-brief-and-drafts', 'Generate drafts')
  await shot(`/assets/${blocked.id}`, '03-brand-check-blocking', 'Brand checks', async () => {
    await page.getByTestId('submit-review').click()
    await expect(page.getByTestId('error')).toBeVisible()
  })
  await shot('/approvals', '04-approval-queue', 'Approval queue')
  await shot('/calendar', '05-approval-calendar', 'Upcoming slots')
  await shot(`/experiments/${strong.id}`, '06-ab-test-b-better', 'What this means')
  await shot(`/experiments/${weak.id}`, '07-ab-test-insufficient-data', 'What this means')
  await shot('/experiments', '08-experiments-list', 'A/B experiments')
  await shot('/metrics', '09-metrics-import-rejections', 'Import history', async () => { await page.locator('summary').first().click() })
  await shot('/evaluation', '10-analytics-check-ground-truth', 'Per-asset rates')
  await shot('/brand', '11-brand-rules', 'Active rules')
  await shot('/utm', '12-utm-builder', 'Build a tracked link', async () => {
    await page.getByLabel('utm_campaign').fill('Q4 Launch')
    await page.getByLabel('utm_content (optional)').fill('Hero Banner')
    await page.getByTestId('utm-build').click()
    await expect(page.getByTestId('utm-url')).toBeVisible()
  })
  await shot('/segments', '13-audience-segments', 'Audience segments')

  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true, baseURL: test.info().project.use.baseURL })
  const m = await ctx.newPage()
  await m.goto('/')
  await expect(m.getByTestId('kpi-turnaround')).toBeVisible()
  await m.waitForTimeout(700)
  await m.screenshot({ path: `${OUT}/14-mobile-dashboard.png`, fullPage: true })
  await ctx.close()
})
