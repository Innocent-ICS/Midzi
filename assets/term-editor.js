(() => {
  'use strict'
  const form=document.getElementById('term-editor'),host=document.getElementById('term-routes')
  if(!form||!host)return
  const read=id=>JSON.parse(document.getElementById(id).textContent)
  const empty=()=>({go:'parent',role:'',sex:'',shared_parents:1,ref:'',recognition:''})
  let branches=read('midzi-term-branches'),defs=read('midzi-term-definitions'),disabled=read('midzi-term-disabled')
  const recognized=read('midzi-recognition-options'),defHost=document.getElementById('term-definitions')
  if(!branches.length)branches=[[empty()]]
  let enabled=branches.map((_,i)=>!disabled.includes(i+1))
  const hidden=form.querySelector('[name=branches]'),defHidden=form.querySelector('[name=definitions]'),disabledHidden=form.querySelector('[name=disabled_branches]')
  const bt=document.getElementById('term-branch-template'),st=document.getElementById('term-step-template'),button=document.getElementById('term-add-route'),focus=form.querySelector('[name=focus]')
  const clone=steps=>steps.map(s=>({...s}))
  const sync=()=>{hidden.value=JSON.stringify(branches);defHidden.value=JSON.stringify(defs);disabledHidden.value=JSON.stringify(enabled.flatMap((yes,i)=>yes?[]:[i+1]));button.disabled=branches.length>=8}
  function addOptions(select,items,selected,unknown){
    for(const d of items){const o=new Option(d.name,d.id);select.add(o)}
    if(selected&&!items.some(d=>d.id===selected))select.add(new Option(unknown,selected))
    select.value=selected||''
  }
  function stepLabel(s){
    if(s.go==='use')return defs.find(d=>d.id===s.ref)?.name||'Reusable path unavailable'
    const type=s.go==='recognized'&&s.recognition?(recognized.find(r=>r.id===s.recognition)?.name||'Category unavailable'):''
    const filters=[s.role,s.sex,type,s.go==='sibling'&&s.shared_parents===2?'2 parents':''].filter(Boolean)
    return s.go.replaceAll('_',' ')+(filters.length?' · '+filters.join(' · '):'')
  }
  function pathLabel(steps){return steps.map(stepLabel).join(' → ')}
  function drawDefinitions(){
    defHost.replaceChildren()
    if(!defs.length){const p=document.createElement('p');p.className='muted';p.textContent='No reusable paths yet.';defHost.append(p);return}
    for(const d of defs){
      const card=document.createElement('div');card.className='reusable-card'
      const title=document.createElement('strong');title.textContent=d.name;card.append(title)
      d.branches.forEach((steps,i)=>{
        const p=document.createElement('p');p.className='meta';p.textContent='Way '+(i+1)+' · '+pathLabel(steps);card.append(p)
      })
      const remove=document.createElement('button');remove.type='button';remove.className='quiet';remove.textContent='Remove '+d.name
      const inUse=branches.some(b=>b.some(s=>s.go==='use'&&s.ref===d.id))||defs.some(other=>other.id!==d.id&&other.branches.some(b=>b.some(s=>s.go==='use'&&s.ref===d.id)))
      remove.disabled=inUse;remove.onclick=()=>{defs=defs.filter(x=>x.id!==d.id);draw(-1)}
      card.append(remove);defHost.append(card)
    }
  }
  function draw(activeIndex=0){
    host.replaceChildren();drawDefinitions()
    branches.forEach((steps,i)=>{
      const node=bt.content.firstElementChild.cloneNode(true);node.open=i===activeIndex
      const summary=node.querySelector('.branch-summary'),title=node.querySelector('.branch-title')
      const describe=()=>{title.textContent='Route '+(i+1)+(enabled[i]?'':' · Disabled');summary.textContent=pathLabel(steps)}
      const toggle=node.querySelector('.enable-route');toggle.checked=enabled[i];toggle.setAttribute('aria-label','Use route '+(i+1));toggle.onchange=()=>{enabled[i]=toggle.checked;describe();sync()}
      const remove=node.querySelector('.remove-route'),duplicate=node.querySelector('.duplicate-route')
      remove.disabled=branches.length===1;remove.onclick=()=>{branches.splice(i,1);enabled.splice(i,1);draw(Math.max(0,i-1))}
      duplicate.disabled=branches.length>=8;duplicate.onclick=()=>{branches.splice(i+1,0,clone(steps));enabled.splice(i+1,0,true);draw(i+1)}
      steps.forEach((step,j)=>{
        const row=st.content.firstElementChild.cloneNode(true);row.querySelector('.step-number').textContent='Step '+(j+1)
        const go=row.querySelector('.step-go'),role=row.querySelector('.step-role'),sex=row.querySelector('.step-sex'),count=row.querySelector('.step-count'),ref=row.querySelector('.step-ref'),recognition=row.querySelector('.step-recognition')
        go.value=step.go;role.value=step.role||'';sex.value=step.sex||'';count.value=String(step.shared_parents||1)
        addOptions(ref,defs,step.ref,'Path unavailable');addOptions(recognition,recognized,step.recognition,'Category unavailable')
        for(const [element,label] of [[go,'Relationship'],[role,'Parent role'],[sex,"Reached person's reported descriptor"],[count,'Distinct shared parents'],[ref,'Reusable path'],[recognition,'Recognition category']])element.setAttribute('aria-label','Route '+(i+1)+' step '+(j+1)+' '+label)
        const field=(selector,control,show)=>{row.querySelector(selector).hidden=!show;control.disabled=!show}
        const reflect=()=>{
          const parent=['parent','child'].includes(go.value),sibling=go.value==='sibling',use=go.value==='use',rec=go.value==='recognized'
          field('.role-field',role,parent);field('.siblings-field',count,sibling);field('.sex-field',sex,!use)
          field('.reference-field',ref,use);field('.recognition-field',recognition,rec)
          Object.assign(step,{go:go.value,role:parent?role.value:'',sex:use?'':sex.value,shared_parents:sibling?Number(count.value):1,ref:use?ref.value:'',recognition:rec?recognition.value:''})
          describe();sync()
        }
        ;[go,role,sex,count,ref,recognition].forEach(e=>e.addEventListener('change',reflect));reflect()
        const r=row.querySelector('.remove-step');r.disabled=steps.length===1;r.onclick=()=>{steps.splice(j,1);draw(i)}
        node.querySelector('.branch-steps').append(row)
      })
      const add=node.querySelector('.add-step');add.disabled=steps.length>=8;add.onclick=()=>{steps.push(empty());draw(i);host.children[i].querySelector(".branch-steps .term-step:last-child select").focus()}
      const reuse=node.querySelector('.reuse-existing'),name=node.querySelector('.reuse-name'),status=node.querySelector('.reuse-status')
      addOptions(reuse,defs,'','')
      node.querySelector('.reuse-new').disabled=defs.length>=8
      node.querySelector('.reuse-new').onclick=()=>{
        const value=name.value.trim()
        if(!value||defs.some(d=>d.name.toLowerCase()===value.toLowerCase())){status.textContent='Enter a distinct reusable path name.';return}
        defs.push({id:crypto.randomUUID(),name:value,branches:[clone(steps)]});draw(i)
      }
      node.querySelector('.reuse-add').onclick=()=>{
        const d=defs.find(d=>d.id===reuse.value)
        if(!d||d.branches.length>=8){status.textContent='Choose a reusable path with room for another way.';return}
        d.branches.push(clone(steps));draw(i)
      }
      describe();host.append(node)
    });sync();updateStart()
  }
  button.onclick=()=>{if(branches.length<8){branches.push([empty()]);enabled.push(true);draw(branches.length-1);host.lastElementChild.querySelector("select").focus()}}
  function updateStart(){const name=focus?.selectedOptions[0]?.textContent?.split(' · ')[0]||'Selected person';host.querySelectorAll('.term-start').forEach(n=>n.textContent='Start · '+name)}
  focus?.addEventListener('change',updateStart)
  const boxes=[...form.querySelectorAll('[name=bases]')]
  function normalizeBase(e){if(e.target.value==='all'&&e.target.checked)boxes.filter(b=>b!==e.target).forEach(b=>b.checked=false);else if(e.target.checked)boxes.find(b=>b.value==='all').checked=false}
  boxes.forEach(b=>b.addEventListener('change',normalizeBase));form.addEventListener('submit',sync);draw(form.dataset.preview==='1'?-1:0)
})()
