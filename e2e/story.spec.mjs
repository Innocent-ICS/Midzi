import { test, expect } from '@playwright/test'
import { randomUUID } from 'node:crypto'
import { readdirSync, readFileSync } from 'node:fs'

test('MID-202 • one reviewed family story appears in both timelines',async({page,browser},info)=>{
  test.setTimeout(90000)
  const author='story-author-'+info.project.name+'@example.test'
  const steward='story-steward-'+info.project.name+'@example.test'
  const btn=(p,n)=>p.getByRole('button',{name:n,exact:true})
  const link=(p,n)=>p.getByRole('link',{name:n,exact:true})
  const field=(p,n)=>p.getByLabel(n,{exact:true})
  const guest=await browser.newPage({viewport:info.project.use.viewport,isMobile:info.project.name!=='desktop',hasTouch:info.project.name!=='desktop'})
  async function register(p,email){
    await link(p,'Create an account').click()
    await field(p,'Email address').fill(email)
    await field(p,'Password').fill(randomUUID())
    await btn(p,'Create account').click()
  }
  async function inspect(p,name){
    await p.evaluate(()=>document.fonts.ready)
    expect(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true)
    await p.screenshot({path:info.outputPath(name+'.png'),fullPage:true})
  }
  await page.goto('/')
  await register(page,steward)
  await field(page,'Workspace name').fill('Fictional story family')
  await btn(page,'Create workspace').click()
  const workspace=page.url()
  const people=[]
  for(const name of ['Rudo','Simba']){
    await page.goto(workspace)
    await link(page,'Add a person').click()
    await field(page,'Display name').fill(name)
    await btn(page,'Review profile').click()
    await btn(page,'Confirm and save').click()
    await expect(page.getByRole('heading',{name,exact:true})).toBeVisible()
    people.push(page.url())
  }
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
  await guest.goto(people[0])
  await link(guest,'Record a story').click()
  await field(guest,'People in this story').selectOption(people.map(url=>url.split('/').filter(Boolean).at(-1)))
  await field(guest,'Private title').fill('Fictional move account')
  await field(guest,'Original account').fill('Private fictional narrative about a move.')
  await field(guest,'Narrator / original attribution').fill('Private fictional narrator')
  await field(guest,'Private source / citation').fill('Private fictional notes')
  await field(guest,'Original event date wording').fill('in 1970')
  await field(guest,'Event date precision').selectOption('year')
  await field(guest,'Year / earliest year').fill('1970')
  await field(guest,'Year this story was recorded').fill('2024')
  await field(guest,'Original places (one per line)').fill('Fictional private place A\nFictional private place B')
  await inspect(guest,'proposal')
  await btn(guest,'Submit story for review').click()
  await expect(guest).toHaveURL(/\/stories\/[0-9a-f-]+\/$/)
  const story=guest.url()
  await expect(guest.getByText('Private fictional narrative about a move.')).toHaveCount(0)
  await page.goto(workspace)
  await link(page,'Family stories').click()
  await page.getByRole('link',{name:/Fictional move account/}).click()
  await expect(page).toHaveURL(story)
  await expect(page.getByText('Private fictional narrator',{exact:true}).first()).toBeVisible()
  await field(page,'Family-visible title').fill('A family move')
  await field(page,'Family-visible excerpt').fill('Rudo and Simba moved together.')
  await field(page,'Reviewed public attribution (optional)').fill('Family oral history')
  await field(page,'Reviewed broad places (optional)').fill('Zimbabwe')
  await field(page,'Reason for approval').fill('Safe account reviewed')
  await inspect(page,'review')
  await btn(page,'Approve and publish story').click()
  await expect(page.getByRole('heading',{name:'A family move',exact:true})).toBeVisible()
  for(const profile of people){
    await guest.goto(profile)
    await expect(link(guest,'A family move')).toBeVisible()
    await expect(guest.getByText('1970',{exact:true})).toBeVisible()
    await inspect(guest,profile===people[0]?'first-timeline':'second-timeline')
    await link(guest,'A family move').click()
    await expect(guest).toHaveURL(story)
    await expect(guest.getByText('Recorded 2024',{exact:false})).toBeVisible()
    for(const privateValue of ['Private fictional narrator','Private fictional notes','Fictional private place A','Fictional move account',steward]){
      expect((await guest.content()).includes(privateValue)).toBe(false)
    }
  }
  await inspect(guest,'family-story')
  await guest.close()
})
