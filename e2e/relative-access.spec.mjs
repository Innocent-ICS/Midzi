import { test, expect } from '@playwright/test'
import { randomUUID } from 'node:crypto'
import { readdir, readFile } from 'node:fs/promises'
import { join } from 'node:path'

test('MID-102 • AC-103, AC-104, AC-118, AC-119', async ({ page, browser }, info) => {
  const password = randomUUID()
  const steward = 'invite-steward-' + info.project.name + '@example.test'
  const relative = 'invited-' + info.project.name + '@example.test'
  const field = (p, name) => p.getByLabel(name, { exact: true })
  const button = (p, name) => p.getByRole('button', { name, exact: true })
  const link = (p, name) => p.getByRole('link', { name, exact: true })
  async function inspect(p, stage) {
    await p.evaluate(() => document.fonts.ready)
    expect(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
    await p.screenshot({ path: info.outputPath(stage + '.png'), fullPage: true })
  }
  await page.goto('/')
  await link(page, 'Create an account').click()
  await field(page, 'Email address').fill(steward)
  await field(page, 'Password').fill(password)
  await button(page, 'Create account').click()
  await field(page, 'Workspace name').fill('Fictional family')
  await button(page, 'Create workspace').click()
  await expect(page).toHaveURL(/\/w\/[a-f0-9-]+\/$/)
  const workspace = page.url()
  await link(page, 'Add a person').click()
  await field(page, 'Display name').fill('Tariro Example')
  await field(page, 'Birth year').fill('1984')
  await field(page, 'Source').fill('Private synthetic interview')
  await field(page, 'Private note').fill('Synthetic private note')
  await button(page, 'Review profile').click()
  await button(page, 'Confirm and save').click()
  await expect(page).toHaveURL(/\/w\/[a-f0-9-]+\/people\/[a-f0-9-]+\/$/)
  const profile = page.url()
  await page.goto(workspace)
  await link(page, 'Manage access').click()
  await field(page, 'Email address').fill(relative)
  await button(page, 'Send invitation').click()
  await expect(page.getByText('Invitation sent', { exact: true })).toBeVisible()
  await inspect(page, 'manage-pending')
  const outbox = '.uv-cache/outbox-' + process.env.MIDZI_TEST_ID
  let code
  for (const file of await readdir(outbox)) {
    const body = await readFile(join(outbox, file), 'utf8')
    if (body.includes(relative)) {
      code = body.match(/[A-Z2-9]{4}(?:-[A-Z2-9]{4}){4}/)?.[0]
    }
  }
  expect(code).toBeTruthy()
  const guest = await browser.newPage({ viewport: info.project.name === 'desktop' ?
    { width: 360, height: 800 } : { width: 1440, height: 900 } })
  await guest.goto(new URL('/join/', workspace).href)
  await link(guest, 'Create an account').click()
  await field(guest, 'Email address').fill(relative)
  await field(guest, 'Password').fill(password)
  await button(guest, 'Create account').click()
  await expect(guest.getByRole('heading', { name: 'Join a family' })).toBeVisible()
  await inspect(guest, 'join')
  await field(guest, 'Invitation code').fill(code)
  await button(guest, 'Accept invitation').click()
  await expect(guest).toHaveURL(workspace)
  await expect(guest.getByText('Private workspace · Relative')).toBeVisible()
  await expect(link(guest, 'Manage access')).toHaveCount(0)
  await guest.goto(profile)
  await expect(guest.getByRole('heading', { name: 'Tariro Example' })).toBeVisible()
  for (const privateText of ['1984', 'Private synthetic interview', 'Synthetic private note', 'Stewards only', steward]) {
    await expect(guest.getByText(privateText, { exact: false })).toHaveCount(0)
  }
  await inspect(guest, 'relative-profile')
  await page.reload()
  const memberRow = page.locator('.access-row').filter({ hasText: relative }).filter({ hasText: 'Relative' })
  await memberRow.getByRole('link', { name: 'Make steward' }).click()
  await inspect(page, 'confirm-role')
  await button(page, 'Make steward').click()
  await guest.reload()
  await expect(guest.getByText('Synthetic private note')).toBeVisible()
  await page.locator('.access-row').filter({ hasText: relative }).filter({ hasText: 'Steward' }).getByRole('link', { name: 'Make relative' }).click()
  await button(page, 'Make relative').click()
  await guest.reload()
  await expect(guest.getByText('Synthetic private note')).toHaveCount(0)
  await page.locator('.access-row').filter({ hasText: relative }).filter({ hasText: 'Relative' }).getByRole('link', { name: 'Remove access' }).click()
  await button(page, 'Remove access').click()
  expect((await guest.goto(profile)).status()).toBe(404)
  await expect(guest.getByText('Tariro Example')).toHaveCount(0)
  await guest.close()
})
