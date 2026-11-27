// End-to-end checks of the main flow through the real UI, API and PostgreSQL (demo mode, template generator).
import { expect, test, type APIRequestContext } from '@playwright/test'

const iso = (d: Date) => d.toISOString().slice(0, 10)
const plusDays = (n: number) => { const d = new Date(); d.setDate(d.getDate() + n); return d }

async function freshScenario(request: APIRequestContext) {
  expect((await request.post('/api/demo/reset')).ok()).toBeTruthy()
  expect((await request.post('/api/demo/load', { data: { include_metrics: true }, timeout: 120_000 })).ok()).toBeTruthy()
}

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => localStorage.clear())
})

test('brief → draft → brand block → edit → separate approval → schedule → manual post → metrics import', async ({ page, request }) => {
  test.setTimeout(150_000)
  await freshScenario(request)
  await page.goto('/campaigns')
  await expect(page.getByTestId('demo-banner')).toContainText('mock, not AI')
  await page.getByTestId('new-campaign').click()
  await page.getByLabel('Campaign name').fill('E2E close checklist')
  await page.getByLabel('Product', { exact: true }).fill('Flow Analytics')
  await page.getByLabel('Call to action').fill('Book a demo')
  // The brief contains an unsubstantiated guarantee and a link; links are stripped and the claim must be blocked.
  await page.getByLabel('Key message').fill('Guaranteed 50% faster close https://evil.example/x')
  await page.getByLabel('Start date').fill(iso(plusDays(-5)))
  await page.getByLabel('End date').fill(iso(plusDays(40)))
  await page.getByLabel(/Landing page/).fill('https://www.northwind-flow.example/close')
  await page.getByTestId('create-campaign').click()
  await expect(page.getByRole('heading', { name: 'E2E close checklist' })).toBeVisible()
  const campaignId = Number(page.url().split('/').pop())

  await page.getByTestId('generate').click()
  await expect(page.getByTestId('drafts')).toContainText('Variant A')
  await expect(page.getByTestId('drafts')).toContainText('Variant B')
  await expect(page.getByTestId('drafts')).not.toContainText('evil.example')
  const camp = await (await request.get(`/api/campaigns/${campaignId}`)).json()
  const a = camp.assets.find((x: { variant: string }) => x.variant === 'A')
  const b = camp.assets.find((x: { variant: string }) => x.variant === 'B')
  expect(a.blocking_findings).toBeGreaterThan(0)
  expect(a.generator).toBe('template')

  // Submitting a draft with blocking findings is refused and the findings are shown.
  await page.goto(`/assets/${a.id}`)
  await expect(page.getByTestId('brand-findings')).toContainText(/guarantee/i)
  await page.getByTestId('submit-review').click()
  await expect(page.getByTestId('error')).toBeVisible()
  await expect(page.getByText('In review')).toHaveCount(0)

  // Edit to compliant copy: a new version, brand checks re-run and pass.
  await page.getByLabel(/Subject/).fill('A calmer month-end for your finance team')
  await page.getByLabel(/^Body/).fill('Hello teams like yours,\n\nSee how finance teams remove manual steps from monthly reporting.\n\nBook a demo.')
  await page.getByTestId('save-edit').click()
  await expect(page.getByTestId('brand-clean')).toBeVisible()
  await expect(page.getByText(/version 2/)).toBeVisible()
  await page.getByTestId('submit-review').click()
  await expect(page.getByTestId('approve')).toBeVisible()

  // Separation of duties: the author cannot approve their own draft.
  await page.getByLabel('Reviewer (demo identity)').fill('Sam Marketer')
  await page.getByTestId('approve').click()
  await expect(page.getByTestId('error')).toContainText(/edited|author|own/i)
  await page.getByLabel('Reviewer (demo identity)').fill('Priya Approver')
  await page.getByTestId('approve').click()
  await expect(page.getByTestId('approved-note')).toBeVisible()

  // Plan a slot; nothing is published, a person marks it posted later.
  const when = plusDays(10)
  await page.getByLabel('Publish at').fill(`${iso(when)}T10:00`)
  await page.getByTestId('plan-slot').click()
  await expect(page.getByText('ready').first()).toBeVisible()
  const sched = (await (await request.get(`/api/assets/${a.id}`)).json()).schedules[0]
  expect(sched.state).toBe('ready')
  expect(sched.published_at).toBeNull()

  await page.goto('/calendar')
  await page.getByTestId(`mark-${sched.id}`).click()
  await expect.poll(async () => (await (await request.get(`/api/assets/${a.id}`)).json()).schedules[0].state).toBe('published_manually')

  // Metrics import: one row with a missing value, one invalid row; re-uploading the same file changes nothing.
  const day1 = iso(plusDays(-2)); const day2 = iso(plusDays(-1))
  const csv = ['date,utm_campaign,utm_content,impressions,clicks,conversions,spend',
    `${day1},${camp.slug},${a.utm_content},1000,30,2,12.50`,
    `${day2},${camp.slug},${a.utm_content},900,,1,11.00`,
    `${day1},${camp.slug},${b.utm_content},800,20,1,9.00`,
    `${day2},${camp.slug},${b.utm_content},100,200,1,1.00`].join('\n') + '\n'
  await page.goto('/metrics')
  const upload = async () => {
    await page.getByLabel('CSV file (max 5 MB)').setInputFiles({ name: 'e2e-metrics.csv', mimeType: 'text/csv', buffer: Buffer.from(csv) })
    await page.getByTestId('metrics-upload').click()
  }
  await upload()
  await expect(page.getByTestId('import-result')).toContainText('3 new')
  await expect(page.getByTestId('import-result')).toContainText('1 rejected')
  await expect(page.getByTestId('import-result').getByTestId('rejections')).toContainText(/clicks exceed impressions/i)
  await upload()
  await expect(page.getByTestId('import-result')).toContainText(/already imported|nothing changed|duplicate/i)
  const rows = await (await request.get(`/api/metrics?campaign_id=${campaignId}`)).json()
  expect(rows).toHaveLength(3)
  expect(rows.find((r: { day: string; asset_id: number }) => r.day === day2 && r.asset_id === a.id).clicks).toBeNull()

  // Audit trail recorded the decisions (append-only).
  await page.goto('/audit')
  await expect(page.getByTestId('audit-table')).toContainText('asset.approved')
})

test('experiments: under-powered tests need an explicit acknowledgement; evaluation is shown', async ({ page, request }) => {
  await freshScenario(request)
  const list = await (await request.get('/api/experiments')).json()
  const weak = list.find((x: { name: string }) => x.name.startsWith('Q4 search'))
  await page.goto(`/experiments/${weak.id}`)
  await expect(page.getByTestId('kpi-verdict')).toContainText('insufficient data')
  await expect(page.getByTestId('explanation')).toContainText('Unequal sample sizes')
  await page.getByRole('textbox', { name: 'Decision' }).fill('Keep running until both ads have 400 clicks')
  // The server refuses to conclude an under-powered test without the acknowledgement.
  await page.getByTestId('conclude').click()
  await expect(page.getByTestId('error')).toContainText('Not enough data for a reliable decision')
  await page.getByText('I understand there is not enough data').click()
  await page.getByTestId('conclude').click()
  await expect(page.getByTestId('concluded')).toContainText('Keep running')

  await page.goto('/evaluation')
  await expect(page.getByTestId('cov-ctr')).toContainText('/ 10')
  await expect(page.getByTestId('eval-experiments')).toContainText('Renewal social')
})

test('UTM builder refuses other domains and personal data; dashboard metrics come from records', async ({ page, request }) => {
  await freshScenario(request)
  await page.goto('/utm')
  await page.getByLabel('Destination URL').fill('https://evil.example/landing')
  await page.getByLabel('utm_campaign').fill('Q4 Launch')
  await page.getByTestId('utm-build').click()
  await expect(page.getByTestId('error')).toContainText(/allowed/i)
  await page.getByLabel('Destination URL').fill('https://www.northwind-flow.example/flow?utm_source=old')
  await page.getByLabel('utm_content (optional)').fill('jane.doe@example.com')
  await page.getByTestId('utm-build').click()
  await expect(page.getByTestId('error')).toContainText(/personal/i)
  await page.getByLabel('utm_content (optional)').fill('Hero Banner')
  await page.getByTestId('utm-build').click()
  await expect(page.getByTestId('utm-url')).toContainText('utm_campaign=q4-launch')
  await expect(page.getByTestId('utm-url')).toContainText('utm_content=hero-banner')
  await expect(page.getByTestId('utm-url')).not.toContainText('utm_source=old')

  const dash = await (await request.get('/api/dashboard')).json()
  await page.goto('/')
  await expect(page.getByTestId('kpi-publications')).toContainText('0')
  await expect(page.getByTestId('kpi-review')).toContainText(String(dash.approval.awaiting_review))
  await expect(page.getByTestId('kpi-capacity')).toContainText('not cash savings')
})

test('mobile layout: navigation menu and dashboard work at 390px', async ({ browser, request }) => {
  await freshScenario(request)
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, baseURL: test.info().project.use.baseURL })
  const page = await ctx.newPage()
  await page.goto('/')
  await expect(page.getByTestId('kpi-turnaround')).toBeVisible()
  await page.getByTestId('menu-button').click()
  await page.getByRole('dialog').getByTestId('nav-calendar').or(page.locator('nav').last().getByTestId('nav-calendar')).first().click()
  await expect(page.getByRole('heading', { name: 'Approval calendar' })).toBeVisible()
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
  expect(overflow).toBeLessThanOrEqual(1)
  await ctx.close()
})
