import { test, expect } from '@playwright/test'
import { randomUUID } from 'node:crypto'
import { readdirSync, readFileSync } from 'node:fs'

test('MID-302 • explicit father lines, multiple bases and independent head designations',async({page,browser},info)=>{
  test.setTimeout(150000)
  const btn=(p,n)=>p.getByRole('button',{name:n,exact:true})
  const link=(p,n)=>p.getByRole('link',{name:n,exact:true})
  const field=(p,n)=>p.getByLabel(n,{exact:true})
  async function register(p,email){
    await link(p,'Create an account').click();await field(p,'Email address').fill(email)
    await field(p,'Password').fill(randomUUID());await btn(p,'Create account').click()
  }
  async function inspect(p,n){
    await p.evaluate(()=>document.fonts.ready)
    expect(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true)
    await p.screenshot({path:info.outputPath(n+'.png'),fullPage:true})
  }
  const guest=await browser.newPage({viewport:info.project.use.viewport,isMobile:info.project.name!=='desktop',hasTouch:info.project.name!=='desktop'})
  const relative='lines-relative-'+info.project.name+'@example.test'
  await page.goto('/');await register(page,'lines-steward-'+info.project.name+'@example.test')
  await field(page,'Workspace name').fill('Fictional lines');await btn(page,'Create workspace').click()
  const workspace=page.url();const people={}
  for(const name of ['Tariro','Farai','Joram','Rudo','Other father']){
    await page.goto(workspace);await link(page,'Add a person').click()
    await field(page,'Display name').fill(name);await btn(page,'Review profile').click();await btn(page,'Confirm and save').click()
    await expect(page.getByRole('heading',{name,exact:true})).toBeVisible();people[name]=page.url()
  }
  const id=name=>people[name].split('/').filter(Boolean).at(-1)
  async function father(a,b,share=true){
    await page.goto(people[a]);await link(page,'Record relationship details').click()
    await field(page,'Second person').selectOption(id(b));await field(page,'Type of relationship').selectOption('adoption')
    await field(page,'Reported role of adoptive parent').selectOption('father')
    await field(page,'Original source (private)').fill('Private fictional source')
    await field(page,'Share the broad relationship with family').check()
    await btn(page,'Review relationship').click();await btn(page,'Confirm relationship').click()
    if(share){
      await link(page,'Review lineage visibility').click()
      await field(page,'Share the recorded parent role').check()
      await field(page,'Share the recorded parentage basis').check()
      await btn(page,'Review').click();await inspect(page,'disclosure-review')
      await btn(page,'Confirm').click()
    }
  }
  await father('Farai','Tariro')
  await father('Joram','Farai')
  await father('Other father','Tariro',false)
  async function head(name){
    await page.goto(workspace+'tree/?focus='+id('Tariro'))
    await page.locator('.line-mode-panel summary').click()
    await link(page,'Designate a head').click()
    await field(page,'Designated family head').selectOption(id(name))
    await field(page,'Start year (if known)').fill('1990')
    await field(page,'Source or reason (private)').fill('Private head evidence')
    await field(page,'Share designation and recorded years with family').check()
    await btn(page,'Review').click();await inspect(page,'head-review')
    await btn(page,'Confirm').click();await expect(page.getByRole('heading',{name:'Family head',exact:true})).toBeVisible()
    return page.url()
  }
  const rudo=await head('Rudo');await head('Farai')
  await page.goto(workspace);await link(page,'Manage access').click()
  await field(page,'Email address').fill(relative);await btn(page,'Send invitation').click()
  await expect(page.getByText('Invitation sent',{exact:true})).toBeVisible()
  const folder='.uv-cache/outbox-'+process.env.MIDZI_TEST_ID
  const mail=readdirSync(folder).map(name=>readFileSync(folder+'/'+name,'utf8')).find(body=>body.includes('To: '+relative))
  const code=mail.match(/[A-Z2-9]{4}(?:-[A-Z2-9]{4}){4}/)[0]
  await guest.goto(new URL('/join/',workspace).href);await register(guest,relative)
  await field(guest,'Invitation code').fill(code);await btn(guest,'Accept invitation').click()
  await guest.goto(workspace+'tree/?focus='+id('Tariro')+'&depth=4')
  async function mode(m,b='all'){
    await guest.locator('.line-mode-panel summary').click()
    await field(guest,'Tree view').selectOption(m)
    await field(guest,'Father-line basis').selectOption(b)
    await btn(guest,'Show view').click()
    return JSON.parse(await guest.locator('#midzi-tree-data').textContent())
  }
  const a=await mode('fathers')
  expect(a.nodes.map(n=>n.name).sort()).toEqual(['Farai','Joram','Tariro'])
  expect(a.edges.map(e=>e.label)).toEqual(['Father · Adoptive','Father · Adoptive'])
  await expect(guest.getByText('Joram · No further eligible recorded father in this view.')).toBeVisible()
  await inspect(guest,'father-line')
  const b=await mode('heads')
  expect(b.edges).toHaveLength(0)
  await expect(guest.getByRole('link',{name:'Expand generations'})).toHaveCount(0)
  expect(b.nodes.filter(n=>n.roles.includes('Family head')).map(n=>n.name).sort()).toEqual(['Farai','Rudo'])
  await inspect(guest,'heads')
  const c=await mode('combined')
  const f=c.nodes.filter(n=>n.name==='Farai');expect(f).toHaveLength(1)
  expect(f[0].roles).toEqual(['Father line','Family head'])
  expect(c.edges).toHaveLength(2)
  await expect(guest.getByText(/Outside traced line/)).toBeVisible()
  await inspect(guest,'combined')
  const narrowed=await mode('fathers','birth')
  expect(narrowed.nodes.map(n=>n.name)).toEqual(['Tariro'])
  await inspect(guest,'filtered-gap')
  await guest.goto(rudo);expect((await guest.content()).includes('Private head evidence')).toBe(false)
  await page.goto(rudo);await link(page,'Archive designation').click()
  await field(page,'Reason (private)').fill('Fictional correction')
  await btn(page,'Review').click();await btn(page,'Confirm').click()
  await expect(page.getByText(/Archived ·/)).toBeVisible()
  expect((await guest.goto(rudo)).status()).toBe(404)
  await page.goto(workspace);await link(page,'Private backup').click()
  await expect(page.getByRole('button',{name:'Download private archive'})).toBeVisible()
  async function download(name){
    const pending=page.waitForEvent('download')
    await btn(page,'Download private archive').click()
    const path=info.outputPath(name+'.json');await (await pending).saveAs(path)
    return {path,doc:JSON.parse(readFileSync(path,'utf8'))}
  }
  const original=await download('r3-original')
  expect(original.doc.version).toBe(3)
  expect(original.doc.payload.r3.heads).toHaveLength(2)
  expect(original.doc.payload.r3.relationships).toHaveLength(3)
  await inspect(page,'r3-backup')
  await link(page,'Restore a private copy').click()
  await field(page,'Private Midzi archive').setInputFiles(original.path)
  await page.getByLabel(/Create a new private workspace/).check()
  await btn(page,'Restore new private copy').click()
  await expect(page.getByRole('heading',{name:'Restored: Fictional lines'})).toBeVisible()
  const restored=page.url()
  expect(restored).not.toBe(workspace)
  await page.goto(restored+'tree/?mode=heads')
  await expect(page.getByRole('heading',{name:'Archived designations · stewards only'})).toBeVisible()
  await inspect(page,'restored-heads')
  await page.goto(restored)
  await link(page,'Private backup').click()
  const again=await download('r3-restored')
  for(const key of ['people','relationships','proposals','changes','r3']) expect(again.doc.payload[key]).toEqual(original.doc.payload[key])
  await guest.close()
})
