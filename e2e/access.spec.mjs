import { test, expect } from '@playwright/test'
import { readdirSync, readFileSync } from 'node:fs'
import { randomUUID } from 'node:crypto'

function readInvitation(email, previous = null) {
  const directory = '.uv-cache/outbox-' + process.env.MIDZI_TEST_ID
  const messages = readdirSync(directory).map(file => readFileSync(directory + '/' + file, 'utf8'))
    .filter(body => body.includes('To: ' + email))
  expect(messages).toHaveLength(previous === null ? 1 : 2)
  const codes = messages.map(body => {
    expect(body).not.toContain('Moyo archive')
    return body.match(/[A-Z2-9]{4}(?:-[A-Z2-9]{4}){4}/)[0]
  }).filter(code => code !== previous)
  expect(codes).toHaveLength(1)
  return codes[0]
}

test('MID-102 • invitation, privacy and revocation across independent accounts', async ({page, browser}, info) => {
  test.setTimeout(60000)
  const mobile = info.project.name !== 'desktop'
  const relative = await browser.newPage({
    baseURL: 'http://127.0.0.1:8765',
    viewport: info.project.use.viewport, isMobile: mobile, hasTouch: mobile,
  })
  const address = 'relative-' + info.project.name + '@example.test'
  const owner = 'owner-' + info.project.name + '@example.test'
  const press = async (tab, name, role = 'button') => {
    const control = tab.getByRole(role, { name, exact: true })
    if (mobile) await control.tap()
    else await control.press('Enter')
  }
  async function inspect(tab, stage) {
    await tab.evaluate(() => document.fonts.ready)
    expect(await tab.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
    await tab.screenshot({ path: info.outputPath(stage + '.png'), fullPage: true })
  }
  async function register(tab, email) {
    await press(tab, 'Create an account', 'link')
    await tab.getByLabel('Email address').fill(email)
    await tab.getByLabel('Password', { exact: true }).fill(randomUUID())
    await press(tab, 'Create account')
  }
  await page.goto('/')
  await register(page, owner)
  await page.getByLabel('Workspace name').fill('Moyo archive')
  await press(page, 'Create workspace')
  await expect(page).toHaveURL(/\/w\/[0-9a-f-]+\/$/)
  const workspace = page.url()
  await press(page, 'Add a person', 'link')
  await page.getByLabel('Display name').fill('Tariro')
  await page.getByLabel('Also known as').fill('Tari')
  await page.getByLabel('Life status').selectOption('living')
  await page.getByLabel('Birth year').fill('1986')
  await page.getByLabel('Source').fill('Private interview')
  await page.getByLabel('Private note').fill('Steward notebook')
  await press(page, 'Review profile')
  await press(page, 'Confirm and save')
  await expect(page).toHaveURL(/\/people\/[0-9a-f-]+\/$/)
  await expect(page.getByText('Steward notebook')).toBeVisible()
  const profile = page.url()
  await press(page, 'Moyo archive', 'link')
  await press(page, 'Manage access', 'link')
  await page.getByLabel('Email address').fill(address)
  await press(page, 'Send invitation')
  await expect(page.getByText('Pending', {exact: true})).toBeVisible()
  await inspect(page, 'pending')
  const first = readInvitation(address)
  await press(page, 'Resend')
  await expect(page.getByText('Withdrawn', {exact: true})).toBeVisible()
  const replacement = readInvitation(address, first)
  expect(first === replacement).toBe(false)

  await relative.goto('/join/')
  await register(relative, address)
  await expect(relative).toHaveURL(/\/join\/$/)
  await inspect(relative, 'join')
  const accept = async code => {
    await relative.getByLabel('Invitation code').fill(code)
    await press(relative, 'Accept invitation')
  }
  await accept(first)
  await expect(relative.getByText(/Invitation unavailable/)).toBeVisible()
  await expect(relative.getByText('Moyo archive')).toHaveCount(0)
  await accept(replacement)
  await expect(relative).toHaveURL(workspace)
  const sharedOnly = async () => {
    const html = await relative.content()
    for (const value of [owner, 'Steward notebook', 'Private interview', '1986',
      'Manage access', 'Stewards only', 'Add a person', 'Revision 1']) {
      expect(html.includes(value), 'Private value in member response: ' + value).toBe(false)
    }
  }
  await sharedOnly()
  await inspect(relative, 'family')
  await relative.getByRole('link', {name:/Tariro/}).click()
  await expect(relative).toHaveURL(profile)
  await expect(relative.getByText('Tari', {exact:true})).toBeVisible()
  await sharedOnly()
  await inspect(relative, 'member-profile')
  expect((await relative.request.get(workspace + 'access/')).status()).toBe(404)
  expect((await relative.request.get(workspace + 'people/new/')).status()).toBe(404)

  await page.reload()
  await expect(page.getByText('Accepted', {exact:true})).toBeVisible()
  await inspect(page, 'members')
  await press(page, 'Remove access', 'link')
  await expect(page.getByRole('heading', { name: 'Remove access', exact: true })).toBeVisible()
  await inspect(page, 'remove')
  await press(page, 'Remove access')
  await expect(page.getByRole('status')).toHaveText(/Access removed/)
  const result = await relative.reload()
  expect(result.status()).toBe(404)
  await expect(relative.getByText('Tariro')).toHaveCount(0)
  expect((await relative.request.get(workspace)).status()).toBe(404)
  await relative.close()
})
