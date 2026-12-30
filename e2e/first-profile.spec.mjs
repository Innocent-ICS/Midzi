import { test, expect } from '@playwright/test'
import { randomUUID } from 'node:crypto'

test('MID-101 • AC-101, AC-102, AC-116, AC-117', async ({ page, context, browser }, info) => {
  const email = 'steward-' + info.project.name + '@example.test'
  const password = randomUUID()
  const button = name => page.getByRole('button', { name, exact: true })
  const link = name => page.getByRole('link', { name, exact: true })
  const field = name => page.getByLabel(name, { exact: true })
  async function inspect(stage) {
    await page.evaluate(() => document.fonts.ready)
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
    await page.screenshot({ path: info.outputPath(stage + '.png'), fullPage: true })
  }

  await page.goto('/')
  await inspect('sign-in')
  if (info.project.name === 'desktop') {
    await link('Create an account').press('Enter')
  } else {
    await link('Create an account').tap()
  }
  await field('Email address').fill(email)
  await field('Password').fill(password)
  await button('Create account').click()
  await field('Workspace name').fill('Example family')
  await inspect('workspace')
  await button('Create workspace').click()
  await inspect('empty')
  await link('Add a person').click()
  await field('Display name').fill('Tari')
  await field('Birth year').fill('1984')
  await field('Source').fill('Oral account')
  await field('Private note').fill('Recorded by a steward')
  await inspect('editor')
  await button('Review profile').click()
  await link('Edit details').click()
  await field('Display name').fill('Tariro')
  await button('Review profile').click()
  await inspect('preview')
  await button('Confirm and save').click()
  await expect(page.getByRole('heading', { name: 'Tariro' })).toBeVisible()
  const url = page.url()
  await inspect('profile')
  await page.reload()
  await expect(page.getByText('Recorded by a steward')).toBeVisible()

  const second = await browser.newPage({ viewport: info.project.name === 'desktop'
    ? { width: 360, height: 800 } : { width: 1440, height: 900 } })
  await second.goto(url)
  await expect(second.getByText('Tariro')).toHaveCount(0)
  await second.getByLabel('Email address').fill(email)
  await second.getByLabel('Password', { exact: true }).fill(password)
  await second.getByRole('button', { name: 'Sign in', exact: true }).press('Enter')
  await expect(second).toHaveURL(url)
  await expect(second.getByRole('heading', { name: 'Tariro' })).toBeVisible()
  await second.close()

  if (info.project.name !== 'webkit') {
    const devtools = await context.newCDPSession(page)
    const manifest = await devtools.send('Page.getAppManifest')
    expect(manifest.errors).toEqual([])
    expect(JSON.parse(manifest.data).display).toEqual('standalone')
    await devtools.detach()
    await page.evaluate(() => navigator.serviceWorker.ready)
    await expect.poll(() => page.evaluate(() => !!navigator.serviceWorker.controller)).toBe(true)
    const keys = await page.evaluate(async () =>
      (await Promise.all((await caches.keys()).map(async name => (await caches.open(name)).keys())))
        .flat().map(request => new URL(request.url).pathname))
    expect(keys).toContain('/assets/offline.html')
    expect(keys.every(path => path.startsWith('/assets/'))).toBe(true)
    await context.setOffline(true)
    await page.reload()
    await expect(page.getByText('Tariro')).toHaveCount(0)
    await expect(page.getByRole('heading', { name: 'You’re offline' })).toBeVisible()
    await inspect('offline')
    await context.setOffline(false)
    await link('Try again').click()
    await link('Example family Private · Steward').click()
    await link('Tariro Born 1984').click()
    await expect(page).toHaveURL(url)
  }
  await button('Sign out').click()
  await page.goto(url)
  await expect(page.getByText('Tariro')).toHaveCount(0)
  await expect(button('Sign in')).toBeVisible()
})
