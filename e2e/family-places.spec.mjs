import {test,expect} from '@playwright/test'
import {randomUUID} from 'node:crypto'
import {execFileSync} from 'node:child_process'

test('MID-801 • review residence and burial with private source, broad relative evidence',async({page},info)=>{
  test.setTimeout(120000)
  const password=randomUUID()
  const f=JSON.parse(execFileSync('uv',['run','--locked','python','tools/seed-place-fixture.py'],{env:{...process.env,MIDZI_FIXTURE_PASSWORD:password},encoding:'utf8'}).trim().split('\n').at(-1))
  async function signIn(email){
    await page.goto('/sign-in/')
    await page.getByLabel('Email address',{exact:true}).fill(email)
    await page.getByLabel('Password',{exact:true}).fill(password)
    await page.getByRole('button',{name:'Sign in',exact:true}).click()
    await page.waitForURL(/\/$/)
  }
  const profile=f.workspace+'people/'+f.person+'/'
  await signIn(f.owner)
  await page.goto(profile)
  async function review(kind,area,year,ended=false){
    await page.getByRole('link',{name:'Record a place',exact:true}).click()
    await page.getByLabel('Place purpose',{exact:true}).selectOption(kind)
    await page.getByLabel('Original place or locality (private)',{exact:true}).fill('Fictional private locality '+kind)
    await page.getByLabel('Date precision',{exact:true}).selectOption('year')
    await page.getByLabel('Year / earliest year',{exact:true}).fill(String(year))
    if(ended){
      await page.getByLabel('Residence end status',{exact:true}).selectOption('ended')
      await page.getByLabel('End date precision',{exact:true}).selectOption('year')
      await page.getByLabel('End year / earliest year',{exact:true}).fill('1999')
    }
    await page.getByLabel('Source or reason (private)',{exact:true}).fill('Private fictional witness')
    await page.getByLabel('Share with family',{exact:true}).selectOption('area')
    await page.getByLabel('Shared country',{exact:true}).fill('Zimbabwe')
    await page.getByLabel('Shared broad area',{exact:true}).fill(area)
    if(kind==='burial'){
      await page.getByText('Broad map point (optional)',{exact:true}).click()
      await page.getByLabel('Broad area latitude (optional)',{exact:true}).fill('-18.9')
      await page.getByLabel('Broad area longitude (optional)',{exact:true}).fill('32.7')
      await page.getByLabel('I confirm these coordinates represent a broad area, not an address or grave',{exact:true}).check()
      await page.evaluate(()=>document.fonts.ready)
      expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true)
      await page.screenshot({path:info.outputPath('place-form.png'),fullPage:true})
    }
    await page.getByRole('button',{name:'Review place',exact:true}).click()
    await expect(page.getByRole('heading',{name:'Review place',exact:true})).toBeVisible()
    await expect(page.getByText('Family view',{exact:true})).toBeVisible()
    await page.getByRole('button',{name:'Confirm',exact:true}).click()
    await expect(page.getByRole('heading',{name:kind==='residence'?'Residence':'Burial place',exact:true})).toBeVisible()
    await expect(page.getByText('Private fictional witness',{exact:true})).toBeVisible()
    await page.goto(profile)
  }
  await review('residence','Harare',1980,true)
  await review('burial','Mutare',2001)
  await page.getByRole('button',{name:'Sign out',exact:true}).click()
  await signIn(f.relative)
  await page.goto(profile+'?year=2001&uncertain=show&focus='+f.person+'&z=1.2&x=12')
  await expect(page.getByText('Residence · Harare, Zimbabwe',{exact:true})).toBeVisible()
  await expect(page.getByText('Burial place · Mutare, Zimbabwe',{exact:true})).toBeVisible()
  expect(await page.content()).not.toContain('Fictional private locality')
  expect(await page.content()).not.toContain('Private fictional witness')
  await expect(page.getByRole('link',{name:'Record a place',exact:true})).toHaveCount(0)
  await page.getByText('Burial place · Mutare, Zimbabwe',{exact:true}).locator('../..').getByRole('link',{name:'Inspect place',exact:true}).click()
  await expect(page.getByRole('heading',{name:'Burial place',exact:true})).toBeVisible()
  await expect(page.getByText('Broad area point: -18.9, 32.7',{exact:true})).toBeVisible()
  expect(await page.content()).not.toContain('Private fictional witness')
  await page.evaluate(()=>document.fonts.ready)
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true)
  await page.screenshot({path:info.outputPath('relative-place.png'),fullPage:true})
  await page.getByRole('link',{name:'← Return to person',exact:true}).click()
  expect(new URL(page.url()).searchParams.get('year')).toBe('2001')
  expect(new URL(page.url()).searchParams.get('z')).toBe('1.2')
})
