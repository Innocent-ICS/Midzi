/* Read-only visualization of the server-filtered neighborhood. No private cache. */
(() => {
  'use strict'
  const dataEl = document.getElementById('midzi-tree-data')
  const viewport = document.getElementById('tree-viewport')
  const svg = document.getElementById('tree-svg')
  if (!dataEl || !viewport || !svg) return
  const data = JSON.parse(dataEl.textContent)
  const ns = 'http://www.w3.org/2000/svg'
  const zero = '00000000-0000-0000-0000-000000000000'
  const network=Boolean(data.network)
  const byId = new Map(data.nodes.map(n => [n.id,n]))
  const position = new Map()
  const generations = new Map()
  const GROUP = { w: 200, h: 88, gap: 36, band: 178 }
  const el = (tag, attrs = {}, content = null) => {
    const e = document.createElementNS(ns, tag)
    Object.entries(attrs).forEach(([key,value]) => e.setAttribute(key, String(value)))
    if (content !== null) e.textContent = content
    return e
  }
  const clamp = (n,min,max) => Math.min(max, Math.max(min,n))
  const asNumber = (v,d) => Number.isFinite(Number(v)) && v !== '' ? Number(v) : d
  let zoom=clamp(asNumber(data.state.z,1),.1,3)
  let ox=clamp(asNumber(data.state.x,0),-100000,100000)
  let oy=clamp(asNumber(data.state.y,0),-100000,100000)
  let selected=data.focus, selectionKind='person', width=0, height=0, dragged=false
  const g = el('g')
  const edgeLayer=el('g'), cardLayer=el('g'), clusterLayer=el('g')
  g.append(edgeLayer,cardLayer)
  const defs=el('defs')
  const arrow=el('marker',{id:'parent-arrow',markerWidth:8,markerHeight:8,refX:7,refY:4,orient:'auto',markerUnits:'userSpaceOnUse'})
  arrow.append(el('path',{d:'M 0 0 L 8 4 L 0 8 z',fill:'#547464'}));defs.append(arrow)
  svg.append(defs,g,clusterLayer)
  data.nodes.forEach(n => {
    if (!generations.has(n.generation)) generations.set(n.generation,[])
    generations.get(n.generation).push(n)
  })
  // The network uses deterministic hop neighbourhoods, not generation claims.
  // Give each ring enough circumference for readable cards and space between rings.
  if(network){
    let radius=0
    for(const [hop,original] of [...generations].sort((a,b)=>a[0]-b[0])){
      const ordered=[...original].sort((a,b)=>a.name.localeCompare(b.name)||a.id.localeCompare(b.id))
      if(hop===0){position.set(data.focus,{x:0,y:0});continue}
      radius=Math.max(radius+245,ordered.length*(GROUP.w+GROUP.gap)/(2*Math.PI)+30)
      // Later rings stay near the average bearing of their already placed
      // neighbours. This avoids sending a shared ancestor behind the focus.
      const bearings=new Map()
      for(const n of ordered){
        let x=0,y=0
        for(const e of data.edges){
          const other=e.from===n.id?e.to:e.to===n.id?e.from:null,p=position.get(other)
          if(p&&Math.hypot(p.x,p.y)>1){const len=Math.hypot(p.x,p.y);x+=p.x/len;y+=p.y/len}
        }
        if(Math.hypot(x,y)>.01)bearings.set(n.id,Math.atan2(y,x))
      }
      if(bearings.size)ordered.sort((a,b)=>(bearings.get(a.id)??0)-(bearings.get(b.id)??0)||a.name.localeCompare(b.name))
      let sumX=0,sumY=0
      ordered.forEach((n,i)=>{if(bearings.has(n.id)){const offset=bearings.get(n.id)-2*Math.PI*i/ordered.length;sumX+=Math.cos(offset);sumY+=Math.sin(offset)}})
      const start=Math.hypot(sumX,sumY)>.01?Math.atan2(sumY,sumX):-Math.PI/2
      ordered.forEach((n,i)=>{
        const angle=start+2*Math.PI*i/ordered.length
        position.set(n.id,{x:Math.cos(angle)*radius,y:Math.sin(angle)*radius})
      })
    }
  }else for (const [gen,original] of generations) {
    const ordered=data.state.group?[...original].sort((a,b)=>(a.family_sort||"").localeCompare(b.family_sort||"")||a.name.localeCompare(b.name)||a.id.localeCompare(b.id)):original
    const pending = new Map(ordered.map(n => [n.id,n]))
    const arranged=[]
    while(pending.size) {
      const n=pending.values().next().value
      pending.delete(n.id); arranged.push(n)
      const partner=data.edges.find(e=>e.kind==='partnership' && (!data.state.group||e.selected_join) &&
        ((e.from===n.id && pending.has(e.to)) || (e.to===n.id && pending.has(e.from))))
      if(partner) {
        const id=partner.from===n.id?partner.to:partner.from
        arranged.push(pending.get(id));pending.delete(id)
      }
    }
    const focusIdx=arranged.findIndex(n=>n.id===data.focus)
    const middle=focusIdx>=0?focusIdx:(arranged.length-1)/2
    arranged.forEach((n,i)=>position.set(n.id,{x:(i-middle)*(GROUP.w+GROUP.gap),y:gen*GROUP.band}))
  }
  const points=[...position.values()]
  const minX=Math.min(...points.map(p=>p.x-GROUP.w/2))-20
  const maxX=Math.max(...points.map(p=>p.x+GROUP.w/2))+20
  const minY=Math.min(...points.map(p=>p.y-GROUP.h/2))-26
  const maxY=Math.max(...points.map(p=>p.y+GROUP.h/2))+22
  const baseBounds={minX,maxX,minY,maxY}
  const status=document.getElementById('tree-zoom-status')
  function keyboardActivate(e,fn) {
    if(e.key==='Enter' || e.key===' ') {e.preventDefault(); e.stopPropagation(); fn()}
  }
  function nameLines(name) {
    const parts=name.trim().split(/\s+/u), lines=['']
    for(const part of parts) {
      if(lines.length===2 && (lines[1]+' '+part).length>22) {
        lines[1]=Array.from(lines[1]||part).slice(0,19).join('')+'…';break
      }
      const last=lines.length-1
      if((lines[last]+' '+part).trim().length<=22) lines[last]=(lines[last]+' '+part).trim()
      else if(lines.length<2 && lines[last]) lines.push(Array.from(part).slice(0,21).join('')+(part.length>21?'…':''))
      else {lines[last]=Array.from(part).slice(0,20).join('')+'…';break}
    }
    return lines
  }
  const portraitObjects=new Set()
  addEventListener('pagehide',()=>{for(const url of portraitObjects) URL.revokeObjectURL(url);portraitObjects.clear()})
  async function addPortrait(c,n) {
    // WebKit does not consistently emit SVG image errors. Fetch the current
    // authorized bytes without cache before inserting the SVG; failed reads
    // never cover the initials. Object URLs live only in this document.
    try {
      const response=await fetch(n.portrait_url,{cache:'no-store',credentials:'same-origin',redirect:'error'})
      if(!response.ok || response.headers.get('content-type')?.split(';')[0]!=='image/jpeg')return
      const blob=await response.blob()
      if(blob.size===0||blob.size>262144||!c.isConnected)return
      const url=URL.createObjectURL(blob);portraitObjects.add(url)
      const probe=new Image()
      probe.onload=()=>{
        if(!c.isConnected){URL.revokeObjectURL(url);portraitObjects.delete(url);return}
        const clip=el('clipPath',{id:'portrait-'+n.id})
        clip.append(el('circle',{cx:-70,cy:-4,r:20}));defs.append(clip)
        const image=el('image',{x:-90,y:-24,width:40,height:40,href:url,'clip-path':'url(#portrait-'+n.id+')',preserveAspectRatio:'xMidYMid slice','aria-hidden':'true'})
        image.addEventListener('error',()=>{image.remove();URL.revokeObjectURL(url);portraitObjects.delete(url)},{once:true})
        c.append(image)
      }
      probe.onerror=()=>{URL.revokeObjectURL(url);portraitObjects.delete(url)}
      probe.src=url
    } catch (_) { /* stable initials remain */ }
  }
  function card(n) {
    const p=position.get(n.id)
    const c=el('g',{class:'tree-card'+(n.id===data.focus?' focus':'')+(n.highlighted?' route-active':'')+(n.witness?' route-witness':'')+(n.historical_presence==='uncertain'?' historical-uncertain':''),transform:'translate('+p.x+' '+p.y+')',
      tabindex:0,role:'button','aria-label':(n.id===data.focus?'Current focus: ':'')+n.name+(n.historical_presence==='uncertain'?', existence uncertain':'')+(n.historical_death?', '+n.status:'')+(n.roles.length?', '+n.roles.join(', '):'')+(n.group_join_person?', selected shared identity':'')+(n.term_labels?.length?', '+n.term_labels.map(t=>t.label+' '+t.meaning+(t.family?' in '+t.family+' · '+t.language+' · Edition '+t.edition+' · Version '+t.version:'')).join(', '):''),'data-node-id':n.id})
    c.append(el('title',{},n.name))
    c.append(el('rect',{x:-100,y:-44,width:200,height:88,rx:13}))
    c.append(el('circle',{cx:-70,cy:-4,r:20,fill:'#e5eee5'}))
    c.append(el('text',{x:-70,y:1,'text-anchor':'middle',class:'node-initial'},n.initials))
    if(n.portrait_url) addPortrait(c,n)
    nameLines(n.name).forEach((line,i)=>c.append(el('text',{x:-43,y:-12+i*17,class:'node-name'},line)))
    const roleLabel=(n.group_families?.length>1?n.group_families.length+' family memberships':n.roles[0]||n.status).replace(/ · generation (\d+)$/,' · G$1')
    const compactRole=network?(n.hop===null?'Disconnected':n.hop+' hop'+(n.hop===1?'':'s')+' away'):(roleLabel.length>20?roleLabel.slice(0,19)+'…':roleLabel)
    c.append(el('text',{x:-43,y:28,class:'node-meta'}, n.id===data.focus?'Current focus':(n.term_labels?.length?(n.term_labels[0].label.length>13?n.term_labels[0].label.slice(0,12)+'…':n.term_labels[0].label)+(n.term_labels.length>1?' +'+(n.term_labels.length-1):''):(n.years||compactRole))))
    const marks=[['Father line','F','#276a50'],['Family head','H','#97602a']].filter(([role])=>n.roles.includes(role))
    if(n.group_join_person)marks.push(['Selected shared identity','J','#b18430'])
    if(n.historical_presence==='uncertain'||n.historical_death==='uncertain'||n.historical_head_uncertain)marks.push(['Date uncertain','?','#925b21'])
    if(n.historical_death==='included')marks.push(['Deceased by this year','D','#4d5961'])
    marks.forEach(([role,letter,color],i)=>{
      const x=80-i*23
      const marker=el('g',{'aria-hidden':'true'})
      marker.append(el('rect',{x:x-9,y:-39,width:18,height:18,rx:letter==='F'?9:3,fill:color,stroke:'none'}))
      marker.append(el('text',{x,y:-26,'text-anchor':'middle',fill:'#fff','font-size':11,'font-weight':700},letter))
      c.append(marker)
    })
    c.addEventListener('click',()=>{if(!dragged) choosePerson(n.id)})
    c.addEventListener('keydown',e=>keyboardActivate(e,()=>choosePerson(n.id)))
    return c
  }
  // Allocate distinct edge tracks in generation gaps and distinct ports on each
  // person's card. An intersection is a crossing, never an inferred junction.
  const portGroups=new Map(), trackGroups=new Map(), ports=new Map(), tracks=new Map()
  const add=(map,key,value)=>{if(!map.has(key))map.set(key,[]);map.get(key).push(value)}
  for(const e of data.edges){
    const a=position.get(e.from), b=position.get(e.to)
    const direction=b.y>a.y?1:-1
    const same=a.y===b.y, adjacent=Math.abs(b.x-a.x)<GROUP.w+GROUP.gap+1
    const sideA=same?(adjacent?(b.x>=a.x?'right':'left'):'top'):(direction===1?'bottom':'top')
    const sideB=same?(adjacent?(b.x>=a.x?'left':'right'):'top'):(direction===1?'top':'bottom')
    add(portGroups,e.from+'|'+sideA,{id:e.id,which:'a',side:sideA,other:b.x})
    add(portGroups,e.to+'|'+sideB,{id:e.id,which:'b',side:sideB,other:a.x})
    if(!same && Math.abs(a.y-b.y)<=GROUP.band)
      add(trackGroups,String(Math.min(a.y,b.y)),e)
    else if(same&&!adjacent)add(trackGroups,'same'+a.y,e)
  }
  for(const group of portGroups.values()){
    group.sort((a,b)=>a.other-b.other||a.id.localeCompare(b.id))
    group.forEach((p,i)=>{
      const vertical=p.side==='left'||p.side==='right'
      const max=vertical?48:128
      const offset=(i-(group.length-1)/2)*Math.min(14,max/Math.max(1,group.length-1))
      ports.set(p.id+'|'+p.which,{side:p.side,offset})
    })
  }
  for(const [key,group] of trackGroups){
    group.sort((a,b)=>a.id.localeCompare(b.id))
    group.forEach((e,i)=>{
      if(key.startsWith('same'))tracks.set(e.id,Number(key.slice(4))-44-8-5*i)
      else tracks.set(e.id,Number(key)+44+(GROUP.band-88)*(i+1)/(group.length+1))
    })
  }
  function port(edge,which){
    const node=position.get(which==='a'?edge.from:edge.to),p=ports.get(edge.id+'|'+which)
    if(p.side==='top')return {x:node.x+p.offset,y:node.y-44}
    if(p.side==='bottom')return {x:node.x+p.offset,y:node.y+44}
    return {x:node.x+(p.side==='right'?100:-100),y:node.y+p.offset}
  }
  const parallel=new Map(), networkLanes=new Map()
  if(network){
    for(const e of data.edges)add(parallel,[e.from,e.to].sort().join('|'),e)
    for(const list of parallel.values()){
      list.sort((a,b)=>a.id.localeCompare(b.id))
      list.forEach((e,i)=>networkLanes.set(e.id,(i-(list.length-1)/2)*32*(e.from<e.to?1:-1)))
    }
  }
  function boundary(node,control,other){
    let x=control.x-node.x,y=control.y-node.y
    if(Math.hypot(x,y)<1){x=other.x-node.x;y=other.y-node.y}
    const t=1/Math.max(Math.abs(x)/100,Math.abs(y)/44,1e-9)
    return {x:node.x+x*t,y:node.y+y*t}
  }
  // For a curved edge whose track intersects another person's card, find
  // a bounded visibility route around card corners. Intersections are not
  // implied relationships; the exact link is always present in the list.
  function segmentHits(a,b,r){
    let low=0,high=1
    const dx=b.x-a.x,dy=b.y-a.y
    for(const [p,q] of [[-dx,a.x-r.minX],[dx,r.maxX-a.x],[-dy,a.y-r.minY],[dy,r.maxY-a.y]]){
      if(Math.abs(p)<1e-9){if(q<0)return false;continue}
      const t=q/p
      if(p<0)low=Math.max(low,t);else high=Math.min(high,t)
      if(low>high)return false
    }
    return high>=0&&low<=1
  }
  let ambiguousTracks=0
  function networkRoute(edge,start,control,end,lane){
    const margin=8+Math.min(12,Math.abs(lane)/5)
    const boxes=[...position].filter(([id])=>id!==edge.from&&id!==edge.to).map(([,p])=>({
      minX:p.x-100-margin,maxX:p.x+100+margin,minY:p.y-44-margin,maxY:p.y+44+margin}))
    const clear=(a,b)=>!boxes.some(r=>segmentHits(a,b,r))
    let prev=start,collision=false
    for(let i=1;i<=24;i++){
      const t=i/24,u=1-t,point={x:u*u*start.x+2*u*t*control.x+t*t*end.x,y:u*u*start.y+2*u*t*control.y+t*t*end.y}
      if(!clear(prev,point)){collision=true;break}prev=point
    }
    if(!collision)return null
    // Slightly outside inflated corners so that a tangent is a valid route.
    const pts=[start,end,...boxes.flatMap(r=>[{x:r.minX-2,y:r.minY-2},{x:r.minX-2,y:r.maxY+2},{x:r.maxX+2,y:r.minY-2},{x:r.maxX+2,y:r.maxY+2}])]
    const length=(a,b)=>Math.hypot(a.x-b.x,a.y-b.y)
    const cost=new Map([[0,0]]),parents=new Map(),queued=new Set([0]),visited=new Set()
    let budget=12000
    while(queued.size&&budget>0){
      const current=[...queued].sort((a,b)=>(cost.get(a)+length(pts[a],end))-(cost.get(b)+length(pts[b],end))||a-b)[0]
      if(current===1){
        const path=[];let at=current
        while(at!==0){path.push(pts[at]);at=parents.get(at)}
        return path.reverse()
      }
      queued.delete(current);visited.add(current)
      for(let i=1;i<pts.length&&budget>0;i++){
        if(visited.has(i)||i===current)continue
        const next=cost.get(current)+length(pts[current],pts[i])
        if(next>=(cost.get(i)??Infinity))continue
        budget--
        if(!clear(pts[current],pts[i]))continue
        cost.set(i,next);parents.set(i,current);queued.add(i)
      }
    }
    ambiguousTracks++;return null
  }
  let sideLane=0
  function edgePath(edge) {
    if(network){
      const a=position.get(edge.from),b=position.get(edge.to),dx=b.x-a.x,dy=b.y-a.y,l=Math.max(1,Math.hypot(dx,dy))
      const lane=networkLanes.get(edge.id)||0
      const control={x:(a.x+b.x)/2-dy/l*lane,y:(a.y+b.y)/2+dx/l*lane}
      const start=boundary(a,control,b),end=boundary(b,control,a)
      baseBounds.minX=Math.min(baseBounds.minX,control.x-18);baseBounds.maxX=Math.max(baseBounds.maxX,control.x+18)
      baseBounds.minY=Math.min(baseBounds.minY,control.y-18);baseBounds.maxY=Math.max(baseBounds.maxY,control.y+18)
      const route=networkRoute(edge,start,control,end,lane)
      if(route){
        for(const p of route){baseBounds.minX=Math.min(baseBounds.minX,p.x-18);baseBounds.maxX=Math.max(baseBounds.maxX,p.x+18);baseBounds.minY=Math.min(baseBounds.minY,p.y-18);baseBounds.maxY=Math.max(baseBounds.maxY,p.y+18)}
        return 'M '+start.x+' '+start.y+route.map(p=>' L '+p.x+' '+p.y).join('')
      }
      return 'M '+start.x+' '+start.y+' Q '+control.x+' '+control.y+' '+end.x+' '+end.y
    }
    const a=position.get(edge.from), b=position.get(edge.to), start=port(edge,'a'),end=port(edge,'b')
    if(a.y===b.y){
      if(!tracks.has(edge.id)){
        const mid=(start.x+end.x)/2
        return 'M '+start.x+' '+start.y+' H '+mid+' V '+end.y+' H '+end.x
      }
      const track=tracks.get(edge.id)
      return 'M '+start.x+' '+start.y+' V '+track+' H '+end.x+' V '+end.y
    }
    if(Math.abs(a.y-b.y)<=GROUP.band){
      const track=tracks.get(edge.id)
      return 'M '+start.x+' '+start.y+' V '+track+' H '+end.x+' V '+end.y
    }
    const direction=b.y>a.y?1:-1
    const lane=maxX+22+(sideLane++)*7
    baseBounds.maxX=Math.max(baseBounds.maxX,lane+12)
    const sy=start.y+direction*12,ey=end.y-direction*12
    return 'M '+start.x+' '+start.y+' V '+sy+' H '+lane+' V '+ey+' H '+end.x+' V '+end.y
  }
  function edgeCard(e) {
    const d=edgePath(e)
    const label=(e.uncertain?'Date uncertain: ':'')+(e.selected_join?'Selected join: ':e.additional_cross_link?'Other eligible link: ':'')+byId.get(e.from).name+' — '+e.label+' — '+byId.get(e.to).name+(network?' · '+[e.basis,e.role,e.period,'Ref '+e.id.slice(0,8)].filter(Boolean).join(' · '):'')
    const node=el('g',{class:'tree-edge'+(e.kind==='partnership'?' partner':e.kind==='care'?' care':e.kind==='recognized'?' recognized':'')+(e.basis==='Adoptive'?' adoptive':'')+(e.selected_join?' joined':'')+(e.highlighted?' route-active':'')+(e.witness?' route-witness':'')+(e.uncertain?' historical-uncertain':''),tabindex:0,role:'button','aria-label':label,'data-edge-id':e.id})
    node.append(el('title',{},label))
    node.append(el('path',{d,class:'edge-halo'}))
    node.append(el('path',{d,fill:'none',stroke:'transparent','stroke-width':18,'vector-effect':'non-scaling-stroke'}))
    const line=el('path',{d,class:'edge-line'})
    if(e.kind==='parentage'||e.kind==='care') line.setAttribute('marker-end','url(#parent-arrow)')
    node.append(line)
    node.addEventListener('click',()=>{if(!dragged)chooseEdge(e)})
    node.addEventListener('keydown',ev=>keyboardActivate(ev,()=>chooseEdge(e)))
    return node
  }
  data.edges.forEach(e=>edgeLayer.append(edgeCard(e)))
  const trackNotice=document.getElementById('network-track-notice')
  if(trackNotice&&ambiguousTracks){trackNotice.hidden=false;trackNotice.textContent='Some dense links could not be routed around other cards within the canvas budget. Inspect the exact relationship list; crossings do not indicate a link.'}
  data.nodes.forEach(n=>cardLayer.append(card(n)))
  const clusters=[]
  for(const [gen,nodes] of generations) {
    const ps=nodes.map(n=>position.get(n.id))
    const cx=network?ps[0].x:(Math.min(...ps.map(p=>p.x))+Math.max(...ps.map(p=>p.x)))/2
    const cy=network?ps[0].y:gen*GROUP.band
    const cluster=el('g',{class:'tree-cluster',tabindex:0,role:'button','aria-label':nodes.length+' people in '+(network?(nodes[0].hop===null?'disconnected group':gen+' hop'+(gen===1?'':'s')+' from focus'):'generation '+gen)+', zoom in'})
    cluster.append(el('rect',{x:-62,y:-20,width:124,height:40,rx:12}))
    cluster.append(el('text',{x:0,y:-3},(network?(gen===0?'Current focus':nodes[0].hop===null?'Disconnected':gen+' hop'+(gen===1?'':'s')+' away'):(gen===0?'Focus generation':'Generation '+gen))))
    cluster.append(el('text',{x:0,y:12},nodes.length+' '+(nodes.length===1?'person':'people')))
    const open=()=>{zoom=Math.max(.6,zoom);ox=-cx*zoom;oy=-cy*zoom;apply(true)}
    cluster.addEventListener('click',()=>{if(!dragged)open()})
    cluster.addEventListener('keydown',e=>keyboardActivate(e,open))
    clusterLayer.append(cluster);clusters.push({cluster,cx,cy})
  }
  function state() {
    return {...data.state,focus:data.focus,depth:data.depth,z:Number(zoom.toFixed(3)),x:Number(ox.toFixed(2)),y:Number(oy.toFixed(2))}
  }
  function query(extra={}) {return new URLSearchParams({...state(),...extra}).toString()}
  const personUrl=id=>data.profile_base.replace(zero,id)+'?'+query()
  const edgeUrl=id=>data.relationship_base.replace(zero,id)+'?'+query()
  function syncLinks() {
    const params=state()
    const url=data.tree_url+'?'+query()
    history.replaceState(null,'',url)
    document.querySelectorAll('[data-tree-return]').forEach(a=>{
      const u=new URL(a.getAttribute('href'),location.origin)
      Object.entries(params).forEach(([k,v])=>u.searchParams.set(k,String(v)))
      a.setAttribute('href',u.pathname+u.search)
    })
    document.querySelectorAll('[data-tree-depth]').forEach(a=>a.setAttribute('href',data.tree_url+'?'+query({depth:a.dataset.treeDepth})))
    document.querySelectorAll('[data-view-focus]').forEach(a=>a.setAttribute('href',data.tree_url+'?'+query({focus:a.dataset.viewFocus,z:1,x:0,y:0})))
    document.querySelectorAll('[data-network-query]').forEach(a=>{
      const u=new URL(a.getAttribute('href'),location.href)
      for(const k of ['z','x','y'])u.searchParams.set(k,String(params[k]))
      a.href=u.pathname+u.search
    })
    document.querySelectorAll('[data-network-form]').forEach(form=>{
      for(const k of ['z','x','y']){
        let input=form.querySelector('input[name="'+k+'"]')
        if(!input){input=document.createElement('input');input.type='hidden';input.name=k;form.append(input)}
        input.value=String(params[k])
      }
    })
    document.querySelectorAll('[data-history-reset]').forEach(a=>{const q=new URLSearchParams(params);q.delete('year');q.delete('uncertain');a.href=data.tree_url+'?'+q})
    const toNetwork=document.getElementById('view-switch-network')
    if(toNetwork){
      const q={view:'network',focus:data.focus,depth:data.state.group||data.state.selection?0:Math.max(1,data.depth)}
      for(const k of ['selection','group','edition','year','uncertain'])if(params[k])q[k]=params[k]
      for(const k of ['focus','depth','mode','basis','z','x','y'])if(params[k]!==undefined)q['tree_'+k]=params[k]
      toNetwork.href=data.tree_url+'?'+new URLSearchParams(q)
    }
    const toTree=document.getElementById('view-switch-tree')
    if(toTree&&data.tree_return)toTree.href=data.tree_url+'?'+new URLSearchParams(data.tree_return)
    const form=document.getElementById('tree-search')
    if(form) for(const [k,v] of Object.entries(params)) {
      let input=form.querySelector('input[name="'+k+'"]')
      if(!input) {input=document.createElement('input');input.type='hidden';input.name=k;form.append(input)}
      input.value=String(v)
    }
  }
  function clearSelection() {
    svg.querySelectorAll('.selected').forEach(n=>n.classList.remove('selected'))
  }
  const title=document.getElementById('tree-selection-name')
  const label=document.getElementById('tree-selection-label')
  const context=document.getElementById('tree-selection-context')
  const profile=document.getElementById('tree-selection-profile')
  const makeFocus=document.getElementById('tree-selection-focus')
  function choosePerson(id) {
    const n=byId.get(id); if(!n)return
    selected=id;selectionKind='person';clearSelection()
    const card=Array.from(cardLayer.children).find(c=>c.dataset.nodeId===id)
    if(card)card.classList.add('selected')
    label.textContent=id===data.focus?'Current focus':'Selected person'
    title.textContent=n.name; context.textContent=[n.roles.join(', '),n.status,n.historical_presence==='uncertain'?'Existence uncertain':'',n.years,n.aliases,n.term_labels?.map(t=>t.label+' · '+t.meaning+(t.family?' · '+t.family+' · '+t.language+' · Edition '+t.edition+' · Version '+t.version+' · From '+t.focus_name:'')).join(' / ')].filter(Boolean).join(' · ')
    profile.textContent='View profile';profile.href=personUrl(id)
    makeFocus.hidden=id===data.focus
    makeFocus.href=data.tree_url+'?'+query({focus:id,z:1,x:0,y:0})
  }
  function chooseEdge(e) {
    selected=e.id;selectionKind='edge';clearSelection()
    const node=Array.from(edgeLayer.children).find(c=>c.dataset.edgeId===e.id)
    if(node)node.classList.add('selected')
    label.textContent='Selected relationship'
    title.textContent=byId.get(e.from).name+' ↔ '+byId.get(e.to).name
    context.textContent=[e.label,e.uncertain?'Date uncertain':'',e.basis,e.role,e.period,network?'Ref '+e.id.slice(0,8):'',e.selected_join?'Selected join':'','Open details to inspect the recorded relationship.'].filter(Boolean).join(' · ')
    profile.textContent='Inspect connection';profile.href=edgeUrl(e.id)
    makeFocus.hidden=true
  }
  let previousClustered=null
  function apply(save=false) {
    if(!width||!height)return
    ox=clamp(ox,-100000,100000);oy=clamp(oy,-100000,100000)
    g.setAttribute('transform','translate('+(width/2+ox)+' '+(height/2+oy)+') scale('+zoom+')')
    const clustered=!(network&&data.highlight?.kind) && zoom<(network&&data.nodes.length<=10 ? .25 : .37) && data.nodes.length>3
    edgeLayer.style.display=clustered?'none':''
    cardLayer.style.display=clustered?'none':''
    clusterLayer.style.display=clustered?'':'none'
    const columns=Math.max(1,Math.min(4,Math.floor((width-18)/134)))
    const rows=Math.ceil(clusters.length/columns)
    clusters.forEach((c,i)=>{
      const row=Math.floor(i/columns), col=i%columns
      const count=Math.min(columns,clusters.length-row*columns)
      c.cluster.setAttribute('transform','translate('+(width/2+(col-(count-1)/2)*134)+' '+(height/2+(row-(rows-1)/2)*48)+')')
    })
    if(save||previousClustered!==clustered) status.textContent=Math.round(zoom*100)+'%'+(clustered?(network?' · Grouped by connection distance. Select a group to read names.':' · Grouped by generation. Select a group to read names.'):'')
    previousClustered=clustered
    if(save)syncLinks()
  }
  function fit(save=true) {
    const xSpan=Math.max(1,baseBounds.maxX-baseBounds.minX)
    const ySpan=Math.max(1,baseBounds.maxY-baseBounds.minY)
    zoom=clamp(Math.min((width-24)/xSpan,(height-24)/ySpan,1.25),.1,3)
    ox=-(baseBounds.minX+baseBounds.maxX)*zoom/2;oy=-(baseBounds.minY+baseBounds.maxY)*zoom/2
    apply(save)
  }
  function resize() {
    const rect=viewport.getBoundingClientRect()
    if(!rect.width||!rect.height)return
    const first=width===0
    width=rect.width;height=rect.height
    svg.setAttribute('viewBox','0 0 '+width+' '+height)
    if(first && data.state.z===undefined) {
      if(width<600&&!data.state.mode){zoom=.9;ox=0;oy=0;apply(true)}else fit(true)
    }else apply(false)
  }
  function scale(factor,save=true) {
    const old=zoom
    zoom=clamp(zoom*factor,.1,3);ox*=zoom/old;oy*=zoom/old;apply(save)
  }
  for(const b of document.querySelectorAll('[data-tree-action]')) b.addEventListener('click',()=>{
    const action=b.dataset.treeAction
    if(action==='zoom-in')scale(1.25)
    if(action==='zoom-out')scale(.8)
    if(action==='fit')fit()
    if(action==='center'){ox=0;oy=0;apply(true)}
    if(action==='evidence'&&data.highlight){
      const evidence=[...new Set([...data.highlight.people,...data.highlight.witness_people])].map(id=>position.get(id)).filter(Boolean)
      if(evidence.length){
        const left=Math.min(...evidence.map(p=>p.x))-120,right=Math.max(...evidence.map(p=>p.x))+120
        const top=Math.min(...evidence.map(p=>p.y))-80,bottom=Math.max(...evidence.map(p=>p.y))+80
        zoom=clamp(Math.min((width-24)/(right-left),(height-24)/(bottom-top),1.5),.1,3)
        ox=-(left+right)*zoom/2;oy=-(top+bottom)*zoom/2;apply(true)
      }
    }
  })
  viewport.addEventListener('keydown',event=>{
    if(network&&event.key==='Escape'){event.preventDefault();choosePerson(data.focus);viewport.focus();return}
    if(event.target!==viewport)return
    const deltas={ArrowLeft:[50,0],ArrowRight:[-50,0],ArrowUp:[0,50],ArrowDown:[0,-50]}
    const d=deltas[event.key]
    if(d){event.preventDefault();ox+=d[0];oy+=d[1];apply(true)}
    else if(event.key==='+'||event.key==='='){event.preventDefault();scale(1.25)}
    else if(event.key==='-'){event.preventDefault();scale(.8)}
    else if(event.key==='Home'){event.preventDefault();fit()}
  })
  const pointers=new Map()
  let dragStart=null, pinch=null
  const pt=e=>({x:e.clientX,y:e.clientY})
  const distance=(a,b)=>Math.hypot(a.x-b.x,a.y-b.y)
  viewport.addEventListener('pointerdown',e=>{
    if(e.button!==0 && e.pointerType==='mouse')return
    pointers.set(e.pointerId,pt(e));dragged=false
    if(pointers.size===1)dragStart={...pt(e),ox,oy}
    else if(pointers.size===2) {
      const [a,b]=pointers.values();pinch={distance:distance(a,b),zoom,ox,oy};dragged=true
    }
    // Preserve real card clicks; grab the background or a moving touch only.
    if(!e.target.closest('.tree-card,.tree-edge,.tree-cluster'))viewport.setPointerCapture(e.pointerId)
  })
  viewport.addEventListener('pointermove',e=>{
    if(!pointers.has(e.pointerId))return
    pointers.set(e.pointerId,pt(e))
    if(pinch&&pointers.size===2) {
      const [a,b]=pointers.values()
      zoom=clamp(pinch.zoom*distance(a,b)/Math.max(1,pinch.distance),.1,3)
      ox=pinch.ox*zoom/pinch.zoom;oy=pinch.oy*zoom/pinch.zoom;dragged=true;apply()
    } else if(dragStart&&pointers.size===1) {
      const dx=e.clientX-dragStart.x,dy=e.clientY-dragStart.y
      if(Math.hypot(dx,dy)>5)dragged=true
      if(dragged){ox=dragStart.ox+dx;oy=dragStart.oy+dy;apply()}
    }
  })
  function endPointer(e) {
    if(!pointers.has(e.pointerId))return
    pointers.delete(e.pointerId);pinch=null
    if(pointers.size===1){const [p]=pointers.values();dragStart={...p,ox,oy}}else dragStart=null
    if(dragged)apply(true)
  }
  viewport.addEventListener('pointerup',endPointer)
  viewport.addEventListener('pointercancel',endPointer)
  resize()
  if(typeof ResizeObserver!=='undefined')new ResizeObserver(resize).observe(viewport)
  choosePerson(data.focus)
  syncLinks()
  svg.dataset.ready="true"
})()
