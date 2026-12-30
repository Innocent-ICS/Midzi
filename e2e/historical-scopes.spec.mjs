import {test,expect} from '@playwright/test'
import {randomUUID} from 'node:crypto'
import {execFileSync} from 'node:child_process'
test('MID-701 • dated exact join and pinned vocabulary retain uncertain evidence',async({page},info)=>{
  test.setTimeout(120000)
  const password=randomUUID()
  const f=JSON.parse(execFileSync('uv',['run','--locked','python','tools/seed-history-scope-fixture.py'],{env:{...process.env,MIDZI_FIXTURE_PASSWORD:password},encoding:'utf8'}).trim().split('\n').at(-1))
  async function capture(name){
    await page.evaluate(()=>document.fonts.ready)
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true)
    await page.screenshot({path:info.outputPath(name+'.png'),fullPage:true})
  }
  const btn=n=>page.getByRole('button',{name:n,exact:true})
  const link=n=>page.getByRole('link',{name:n,exact:true})
  async function uncertain(value){
    await page.getByLabel('Uncertain dates',{exact:true}).selectOption(value)
    await btn('Show year').click()
    await expect(page).toHaveURL(new RegExp('[?&]uncertain='+value+'(?:&|$)'))
  }
  await page.goto('/sign-in/')
  await page.getByLabel('Email address',{exact:true}).fill(f.email)
  await page.getByLabel('Password',{exact:true}).fill(password)
  await btn('Sign in').click()
  const origin='year=1990&uncertain=show&focus='+f.focus+'&z=1.2&x=11'
  await page.goto(f.workspace+'groups/'+f.group+'/?'+origin)
  await expect(page.getByText('Date uncertain · recorded join depends on uncertain evidence',{exact:true})).toBeVisible()
  await capture('dated-group')
  await link('View combined tree').click()
  await expect(page.locator('#tree-svg[data-ready=true]')).toBeVisible()
  await expect(page.getByText('A selected join depends on uncertain dated evidence.',{exact:true})).toBeVisible()
  await page.goto(f.workspace+'groups/'+f.group+'/?'+origin)
  await uncertain('hide')
  await expect(page.getByText('A selected join is unavailable. No replacement was inferred.',{exact:true})).toBeVisible()
  await page.goto(f.workspace+'selections/'+f.selection+'/?'+origin)
  await expect(page.getByText(/Recorded membership evidence uncertain/)).toBeVisible()
  await capture('dated-selection')
  await uncertain('hide')
  await expect(page.locator('.selection-member')).toHaveCount(1)
  await page.goto(f.workspace+'terms/published/'+f.pub+'/?group='+f.group+'&family='+f.selection+'&edition='+f.edition+'&'+origin)
  await expect(page.locator('#match-'+f.target)).toBeVisible()
  await expect(page.getByText('Date uncertain: matching evidence depends on uncertain timing.',{exact:true})).toBeVisible()
  await capture('dated-term')
  await uncertain('hide')
  await expect(page.locator('#match-'+f.target)).toHaveCount(0)
  const params=new URL(page.url()).searchParams
  expect(params.get('group')).toBe(f.group);expect(params.get('family')).toBe(f.selection)
  expect(params.get('edition')).toBe(f.edition);expect(params.get('focus')).toBe(f.focus);expect(params.get('year')).toBe('1990')
})
