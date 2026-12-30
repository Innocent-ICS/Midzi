import { test, expect } from '@playwright/test'
import { execFileSync } from 'node:child_process'
import { randomUUID } from 'node:crypto'
import { writeFileSync } from 'node:fs'
import { performance } from 'node:perf_hooks'

const base='http://127.0.0.1:8765'
function fixture(mode) {
  const password=randomUUID()
  const output=execFileSync('uv',['run','--locked','python','tools/seed-navigation-fixture.py'],{
    env:{...process.env,MIDZI_FIXTURE_MODE:mode,MIDZI_FIXTURE_PASSWORD:password},encoding:'utf8'
  })
  return {...JSON.parse(output.trim().split('\n').at(-1)),password}
}
async function login(page,f) {
  await page.goto(base+'/sign-in/')
  await page.getByLabel('Email address').fill(f.email)
  await page.getByLabel('Password',{exact:true}).fill(f.password)
  await page.getByRole('button',{name:'Sign in',exact:true}).click()
  await expect(page.getByRole('heading',{name:'Your workspaces'})).toBeVisible()
}
const ready=p=>p.locator('#tree-svg[data-ready=true]')
const getState=p=>Object.fromEntries(new URL(p.url()).searchParams)
const graphData=p=>p.locator('#midzi-tree-data').textContent().then(JSON.parse)
async function evidence(page,info,name) {
  await page.evaluate(()=>document.fonts.ready)
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true)
  await page.screenshot({path:info.outputPath(name+'.png'),fullPage:true})
}

test('MID-105/106 • find namesakes, inspect connections, pan, expand and return',async({page,context},info)=>{
  test.setTimeout(120000)
  const f=fixture('small')
  await login(page,f)
  await page.goto(base+f.workspace+'tree/?focus='+f.focus)
  await expect(ready(page)).toBeVisible()
  let graph=await graphData(page)
  expect(graph.nodes).toHaveLength(7)
  const svgIds=await page.locator('[data-node-id]').evaluateAll(nodes=>nodes.map(n=>n.dataset.nodeId).sort())
  const listIds=await page.locator('[data-tree-person]').evaluateAll(nodes=>nodes.map(n=>n.dataset.treePerson).sort())
  expect(svgIds).toEqual(listIds)
  await expect(page.getByText('Private branch person')).toHaveCount(0)
  await expect(page.locator('#tree-selection-name')).toHaveText('Tariro')
  // Verify independent connection tracks do not cross unrelated node interiors.
  const routes=await page.evaluate(()=>Array.from(document.querySelectorAll('[data-edge-id] .edge-line')).map(p=>({id:p.parentNode.dataset.edgeId,d:p.getAttribute('d')})))
  expect(new Set(routes.map(r=>r.d)).size).toBe(routes.length)
  const crossings=await page.evaluate(()=>{
    const graph=JSON.parse(document.getElementById('midzi-tree-data').textContent);
    const nodes=Array.from(document.querySelectorAll('[data-node-id]')).map(e=>{
      const [x,y]=e.getAttribute('transform').match(/-?[0-9.]+/g).map(Number);return {id:e.dataset.nodeId,x,y}
    });
    let count=0;
    for(const path of document.querySelectorAll('[data-edge-id] .edge-line')){
      const edge=graph.edges.find(e=>e.id===path.parentNode.dataset.edgeId);
      const parts=path.getAttribute('d').split(' ');let x=Number(parts[1]),y=Number(parts[2]);
      for(let i=3;i<parts.length;i+=2){const n=Number(parts[i+1]),nx=parts[i]==='H'?n:x,ny=parts[i]==='V'?n:y;
        for(const card of nodes){if(card.id===edge.from||card.id===edge.to)continue;
          if(x===nx&&x>card.x-100&&x<card.x+100&&Math.min(y,ny)<card.y+44&&Math.max(y,ny)>card.y-44)count++;
          if(y===ny&&y>card.y-44&&y<card.y+44&&Math.min(x,nx)<card.x+100&&Math.max(x,nx)>card.x-100)count++;}
        x=nx;y=ny;
      }
    }return count
  })
  expect(crossings).toBe(0)
  await evidence(page,info,'tree')
  if(info.project.name==='desktop'){
    const sibling=graph.nodes.find(n=>n.name==='Nhamo')
    await page.locator('[data-node-id="'+sibling.id+'"]').press('Enter')
    await expect(page.locator('#tree-selection-name')).toHaveText('Nhamo')
    await expect(page.locator('#tree-selection-focus')).toBeVisible()
    const e=graph.edges[0]
    await page.locator('[data-edge-id="'+e.id+'"]').press('Enter')
    await expect(page.locator('#tree-selection-label')).toHaveText('Selected relationship')
    await expect(page.locator('#tree-selection-profile')).toHaveText('Inspect connection')
    await page.locator('[data-node-id="'+f.focus+'"]').press('Enter')
    await expect(page.locator('#tree-selection-name')).toHaveText('Tariro')
    await page.setViewportSize({width:720,height:450})
    await evidence(page,info,'narrow-desktop')
    await page.setViewportSize({width:1440,height:900})
  }
  await page.getByRole('button',{name:'Zoom in',exact:true}).click()
  const old=getState(page)
  await page.locator('#tree-viewport').focus()
  await page.keyboard.press('ArrowRight')
  expect(Number(getState(page).x)).not.toBe(Number(old.x))
  await page.getByRole('button',{name:'Recenter',exact:true}).click()
  expect(Number(getState(page).x)).toBe(0)
  await page.getByRole('button',{name:'Fit',exact:true}).click()
  await page.getByRole('link',{name:'Expand generations',exact:true}).click()
  await expect(ready(page)).toBeVisible()
  graph=await graphData(page)
  expect(graph.nodes.some(n=>n.name.startsWith('An exceptionally long'))).toBe(true)
  await evidence(page,info,'expanded')
  await page.getByRole('link',{name:'Collapse',exact:true}).click()
  await expect(ready(page)).toBeVisible()
  expect((await graphData(page)).nodes).toHaveLength(7)
  const state=getState(page)
  await page.getByLabel('Find anyone in the family').fill('Rudo')
  await page.getByRole('button',{name:'Search',exact:true}).click()
  await expect(page.getByRole('heading',{name:'Find people'})).toBeVisible()
  await expect(page.getByText('2 matching people',{exact:true})).toBeVisible()
  await evidence(page,info,'directory')
  await page.getByRole('link',{name:/Rudo Example/}).click()
  await expect(page.getByRole('heading',{name:'Rudo',exact:true})).toBeVisible()
  expect(page.url()).toContain(f.namesake)
  await page.getByRole('link',{name:'Return to tree',exact:true}).click()
  await expect(ready(page)).toBeVisible()
  expect(getState(page)).toEqual(state)
  await page.locator('#tree-selection-profile').click()
  await expect(page.getByRole('heading',{name:'Tariro',exact:true})).toBeVisible()
  await expect(page.locator('.connection-row')).toHaveCount(6)
  await expect(page.getByText('Synthetic restricted provenance')).toHaveCount(0)
  await page.getByRole('link',{name:'Inspect spouse link',exact:true}).click()
  await expect(page.getByRole('heading',{name:'Relationship details'})).toBeVisible()
  await expect(page.locator('.relationship-divider')).toContainText('Marriage')
  await expect(page.getByText('Source details unavailable.')).toBeVisible()
  await evidence(page,info,'evidence')
  await page.getByRole('link',{name:'Return to tree',exact:true}).click()
  await expect(ready(page)).toBeVisible()
  const before=getState(page)
  // Touch coordinates must target the visible canvas, not an offscreen element.
  await page.locator('#tree-viewport').scrollIntoViewIfNeeded()
  const box=await page.locator('#tree-viewport').boundingBox()
  if(info.project.name==='phone') {
    const cdp=await context.newCDPSession(page)
    await cdp.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{x:box.x+15,y:box.y+15}]})
    await cdp.send('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:[{x:box.x+65,y:box.y+45}]})
    await cdp.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]})
    await expect.poll(()=>Number(getState(page).x)).not.toBe(Number(before.x))
    const beforePinch=Number(getState(page).z)
    await cdp.send('Input.dispatchTouchEvent',{type:'touchStart',touchPoints:[{x:box.x+105,y:box.y+100,id:1},{x:box.x+155,y:box.y+100,id:2}]})
    await cdp.send('Input.dispatchTouchEvent',{type:'touchMove',touchPoints:[{x:box.x+75,y:box.y+100,id:1},{x:box.x+185,y:box.y+100,id:2}]})
    await cdp.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]})
    await cdp.detach()
    await expect.poll(()=>Number(getState(page).z)).toBeGreaterThan(beforePinch)
  } else if(info.project.name==='desktop') {
    await page.mouse.move(box.x+15,box.y+15);await page.mouse.down()
    await page.mouse.move(box.x+70,box.y+45,{steps:4});await page.mouse.up()
    await expect.poll(()=>Number(getState(page).x)).not.toBe(Number(before.x))
  }
  const accessible=await page.locator('.tree-layout').ariaSnapshot()
  expect(accessible).toContain('Current focus')
  expect(accessible).toContain('In this view')
  writeFileSync(info.outputPath('accessibility.txt'),accessible)
})

test('AC-113 • bounded 1000-person scale and measured navigation/search',async({browser},info)=>{
  test.setTimeout(240000)
  const f=fixture('scale')
  expect(f.count).toBe(1000);expect(f.links).toBe(1500)
  const page=await browser.newPage({viewport:info.project.use.viewport,isMobile:info.project.name!=='desktop',
    hasTouch:info.project.name!=='desktop',serviceWorkers:'block'})
  await login(page,f)
  await page.goto(base+f.workspace+'tree/?focus='+f.dense+'&depth=4')
  await expect(ready(page)).toBeVisible()
  const graph=await graphData(page)
  expect(graph.nodes.length).toBeLessThanOrEqual(80)
  expect(graph.bounded).toBe(true)
  await expect(page.getByText('This view is bounded.',{exact:false})).toBeVisible()
  await evidence(page,info,'bounded-scale')
  await page.route('**/*',async route=>{
    if(new URL(route.request().url()).origin!==base){await route.abort();return}
    await new Promise(resolve=>setTimeout(resolve,100))
    await route.continue()
  })
  const navigation=[],search=[],searchDriver=[]
  for(let i=0;i<20;i++){
    let start=performance.now()
    await page.goto(base+f.workspace+'tree/?focus='+f.focus)
    await expect(ready(page)).toBeVisible()
    navigation.push(performance.now()-start)
    await page.goto(base+f.workspace+'directory/')
    start=performance.now()
    await page.getByLabel('Name or alias').fill(f.search)
    await page.waitForFunction(q=>{const r=document.getElementById('directory-results');return r?.dataset.query===q && Number(r.dataset.elapsedMs)>0},f.search)
    search.push(Number(await page.locator('#directory-results').getAttribute('data-elapsed-ms')))
    await expect(page.getByText('1 matching person',{exact:true})).toBeVisible()
    searchDriver.push(performance.now()-start)
  }
  const p95=values=>[...values].sort((a,b)=>a-b)[Math.ceil(values.length*.95)-1]
  const report={device:info.project.name,viewport:info.project.use.viewport,
    simulated_delay_ms:100,navigation_ms:navigation,search_ms:search,search_driver_wall_ms:searchDriver,p95_navigation_ms:p95(navigation),p95_search_ms:p95(search)}
  writeFileSync(info.outputPath('timings.json'),JSON.stringify(report,null,2))
  console.log('MIDZI_SCALE '+JSON.stringify({device:report.device,p95_navigation_ms:report.p95_navigation_ms,p95_search_ms:report.p95_search_ms}))
  await page.close()
  expect(report.p95_navigation_ms).toBeLessThan(3000)
  expect(report.p95_search_ms).toBeLessThan(500)
})
