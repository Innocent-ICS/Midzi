import {test,expect} from '@playwright/test'
import {randomUUID} from 'node:crypto'
import {execFileSync} from 'node:child_process'
import {readFile} from 'node:fs/promises'

test('R7 • private portable timing history recovery',async({page},info)=>{
  test.setTimeout(120000)
  const password=randomUUID()
  const f=JSON.parse(execFileSync('uv',['run','--locked','python','tools/seed-history-archive-fixture.py'],{env:{...process.env,MIDZI_FIXTURE_PASSWORD:password},encoding:'utf8'}).trim().split('\n').at(-1))
  await page.goto('/sign-in/')
  await page.getByLabel('Email address',{exact:true}).fill(f.email)
  await page.getByLabel('Password',{exact:true}).fill(password)
  await page.getByRole('button',{name:'Sign in',exact:true}).click()
  await page.goto(f.workspace+'backup/')
  await expect(page.getByText(/all reviewed effective-date accounts/)).toBeVisible()
  async function download(){
    const pending=page.waitForEvent('download',{timeout:10000})
    const response=page.waitForResponse(r=>r.url().endsWith('/backup/') && r.request().method()==='POST')
    await page.getByRole('button',{name:'Download private archive'}).click()
    expect((await response).status()).toBe(200)
    return (await pending).path()
  }
  const path=await download()
  const archive=JSON.parse(await readFile(path,'utf8'))
  expect(archive.version).toBe(6)
  expect(archive.payload.r6.timing_revisions).toHaveLength(2)
  expect(archive.payload.r6.timing_revisions.find(r=>r.relationship===f.adoption).start.low).toBe(1990)
  await page.getByRole('link',{name:'Restore a private copy'}).click()
  await page.getByLabel('Private Midzi archive').setInputFiles(path)
  await page.getByLabel('Create a new private workspace. Do not replace any existing family or transfer access.').check()
  await page.getByRole('button',{name:'Restore new private copy'}).click()
  await expect(page.getByText('Private copy restored.',{exact:false})).toBeVisible()
  await page.waitForURL(/\/w\/[a-f0-9-]+\/$/)
  const relative=new URL(page.url()).pathname
  expect(relative).not.toBe(f.workspace)
  await page.goto(relative+'backup/')
  const copy=JSON.parse(await readFile(await download(),'utf8'))
  expect(copy.payload.r6).toEqual(archive.payload.r6)
  await page.goto(relative+'compare/?compare_from=1989&compare_to=1990&compare_uncertain=show')
  await expect(page.getByRole('heading',{name:'Compare family history'})).toBeVisible()
  await expect(page.getByText(/Adoptive parentage ·/)).toBeVisible()
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true)
  await page.screenshot({path:info.outputPath('restored-comparison.png'),fullPage:true})
})
