import { test, expect } from '@playwright/test'
import { randomUUID } from 'node:crypto'
import { execFileSync } from 'node:child_process'
import { readdirSync, readFileSync } from 'node:fs'

test('MID-203 • reviewed portraits, replacement, broken image and fallback',async({page,browser},info)=>{
  test.setTimeout(90000)
  const author='portrait-relative-'+info.project.name+'@example.test'
  const steward='portrait-steward-'+info.project.name+'@example.test'
  const btn=(p,n)=>p.getByRole('button',{name:n,exact:true})
  const link=(p,n)=>p.getByRole('link',{name:n,exact:true})
  const field=(p,n)=>p.getByLabel(n,{exact:true})
  const guest=await browser.newPage({viewport:info.project.use.viewport,isMobile:info.project.name!=='desktop',hasTouch:info.project.name!=='desktop'})
  const inspect=async(p,n)=>{
    await p.evaluate(()=>document.fonts.ready)
    expect(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true)
    await p.screenshot({path:info.outputPath(n+'.png'),fullPage:true})
  }
  async function register(p,email){
    await link(p,'Create an account').click()
    await field(p,'Email address').fill(email)
    await field(p,'Password').fill(randomUUID())
    await btn(p,'Create account').click()
  }
  await page.goto('/')
  await register(page,steward)
  await field(page,'Workspace name').fill('Fictional portraits')
  await btn(page,'Create workspace').click()
  const workspace=page.url()
  await link(page,'Add a person').click()
  await field(page,'Display name').fill('Rudo')
  await btn(page,'Review profile').click()
  await btn(page,'Confirm and save').click()
  const profile=page.url()
  await page.goto(workspace)
  await link(page,'Manage access').click()
  await field(page,'Email address').fill(author)
  await btn(page,'Send invitation').click()
  await expect(page.getByText('Invitation sent',{exact:true})).toBeVisible()
  const folder='.uv-cache/outbox-'+process.env.MIDZI_TEST_ID
  const mail=readdirSync(folder).map(name=>readFileSync(folder+'/'+name,'utf8')).find(body=>body.includes('To: '+author))
  const code=mail.match(/[A-Z2-9]{4}(?:-[A-Z2-9]{4}){4}/)[0]
  await guest.goto(new URL('/join/',workspace).href)
  await register(guest,author)
  await field(guest,'Invitation code').fill(code)
  await btn(guest,'Accept invitation').click()
  await expect(guest).toHaveURL(workspace)
  async function propose(colour){
    await guest.goto(profile)
    await link(guest,'Portraits').click()
    await link(guest,'Propose portrait').click()
    const encoded=await guest.evaluate(colour=>{
      const c=document.createElement('canvas');c.width=96;c.height=128
      const ctx=c.getContext('2d');ctx.fillStyle=colour;ctx.fillRect(0,0,96,128)
      ctx.fillStyle='#f4d7a2';ctx.beginPath();ctx.arc(48,56,26,0,Math.PI*2);ctx.fill()
      return c.toDataURL('image/png').split(',')[1]
    },colour)
    await field(guest,'Choose portrait').setInputFiles({name:'fictional.png',mimeType:'image/png',buffer:Buffer.from(encoded,'base64')})
    await field(guest,'Private source / attribution').fill('Fictional private portrait')
    await btn(guest,'Submit portrait for review').click()
    await expect(guest.getByText('Pending',{exact:true})).toBeVisible()
    const url=guest.url()
    await expect(guest.locator('.portrait-preview')).toHaveCount(0)
    expect((await guest.request.get(url+'image/')).status()).toBe(404)
    return url
  }
  async function approve(url,stage){
    await page.goto(url)
    await expect(page.locator('.portrait-preview')).toBeVisible()
    await expect.poll(()=>page.locator('.portrait-preview').evaluate(img=>img.naturalWidth)).toBeGreaterThan(0)
    await field(page,'Reason for decision').fill('Reviewed synthetic portrait')
    await inspect(page,stage)
    await btn(page,'Approve portrait').click()
    await expect(page.getByText('Approved',{exact:true})).toBeVisible()
  }
  const first=await propose('#497665')
  await guest.goto(profile)
  await expect(guest.locator('.avatar-image')).toHaveCount(0)
  await approve(first,'review')
  await guest.goto(profile)
  const img=guest.locator('.avatar-image').first()
  await expect.poll(()=>img.evaluate(e=>e.naturalWidth)).toBeGreaterThan(0)
  const old=await img.getAttribute('data-portrait-src')
  await inspect(guest,'member-portrait')
  await guest.goto(workspace+'tree/')
  await expect(guest.locator('.tree-card image')).toHaveCount(1)
  await inspect(guest,'tree-portrait')
  // Actual server failure in this run’s own fictional fixture, not browser interception.
  execFileSync('uv',['run','--locked','python','tools/damage-portrait-fixture.py',old.split('/').filter(Boolean).at(-1)])
  expect((await guest.request.get(new URL(old,workspace).href)).status()).toBe(404)
  await guest.reload()
  await expect(guest.locator('.tree-card image')).toHaveCount(0)
  await expect(guest.locator('.tree-card .node-initial')).toHaveText('R')
  await guest.goto(profile)
  await expect(guest.locator('.avatar-image').first()).toBeHidden()
  await inspect(guest,'failed-fallback')
  const second=await propose('#58749c')
  await approve(second,'replacement-review')
  expect((await guest.request.get(new URL(old,workspace).href)).status()).toBe(404)
  await guest.goto(profile)
  await expect.poll(()=>guest.locator('.avatar-image').first().evaluate(img=>img.naturalWidth)).toBeGreaterThan(0)
  await page.goto(profile)
  await link(page,'Portraits').click()
  await link(page,'Remove portrait').click()
  await field(page,'Reason for removal').fill('Remove approved portrait')
  await btn(page,'Confirm removal').click()
  await guest.goto(profile)
  await expect(guest.locator('.avatar-image')).toHaveCount(0)
  await inspect(guest,'removed-fallback')
  await guest.close()
})
