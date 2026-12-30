import {test,expect} from '@playwright/test'
import {randomUUID} from 'node:crypto'
import {execFileSync} from 'node:child_process'
test('MID-701 • dated profile timeline and authorized event evidence',async({page},info)=>{
  test.setTimeout(120000)
  const password=randomUUID()
  const f=JSON.parse(execFileSync('uv',['run','--locked','python','tools/seed-life-history-fixture.py'],{env:{...process.env,MIDZI_FIXTURE_PASSWORD:password},encoding:'utf8'}).trim().split('\n').at(-1))
  async function capture(name){
    await page.evaluate(()=>document.fonts.ready)
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true)
    await page.screenshot({path:info.outputPath(name+'.png'),fullPage:true})
  }
  async function select(y,u){
    await page.getByLabel('Year',{exact:true}).fill(String(y))
    await page.getByLabel('Uncertain dates',{exact:true}).selectOption(u)
    await page.getByRole('button',{name:'Show year',exact:true}).click()
    await expect(page.locator('.history-current')).toHaveText('End of '+y)
  }
  await page.goto('/sign-in/')
  await page.getByLabel('Email address',{exact:true}).fill(f.email)
  await page.getByLabel('Password',{exact:true}).fill(password)
  await page.getByRole('button',{name:'Sign in',exact:true}).click()
  const profile=f.workspace+'people/'+f.focus+'/'
  const origin='focus='+f.focus+'&depth=2&z=1.2&x=12&year=1989&uncertain=show'
  await page.goto(profile+'?'+origin)
  await expect(page.getByText('End of 1989 · Living at this date',{exact:true})).toBeVisible()
  const move=page.locator('#life-event-'+f.events.move)
  await expect(move).toContainText('Occurrence uncertain')
  await expect(page.locator('#life-event-'+f.events.work)).toBeVisible()
  await expect(page.locator('#life-event-'+f.events.education)).toHaveCount(0)
  await expect(page.locator('#life-event-'+f.events.other)).toHaveCount(0)
  expect(await page.content()).not.toContain('Private fictional register')
  await capture('dated-profile')
  await move.getByRole('link',{name:'Inspect life evidence'}).click()
  await expect(page.getByRole('heading',{name:'Move evidence'})).toBeVisible()
  await expect(page.getByText(/Occurrence uncertain. Current reviewed record is shown/)).toBeVisible()
  await capture('event-evidence')
  await page.getByRole('link',{name:'← Return to profile',exact:true}).click()
  await expect(move).toBeVisible()
  await select(1989,'hide')
  await expect(page.locator('.life-entry')).toHaveCount(0)
  await select(1993,'hide')
  await expect(page.locator('#life-event-'+f.events.education)).toBeVisible()
  await expect(page.locator('#life-event-'+f.events.work)).toBeVisible()
  await expect(page.locator('#life-event-'+f.events.move)).toHaveCount(0)
  await page.getByRole('link',{name:'Return to tree',exact:true}).click()
  await expect(page.locator('#tree-svg[data-ready=true]')).toBeVisible()
  const q=new URL(page.url()).searchParams
  expect(q.get('year')).toBe('1993');expect(q.get('focus')).toBe(f.focus);expect(q.get('z')).toBe('1.2')
})
