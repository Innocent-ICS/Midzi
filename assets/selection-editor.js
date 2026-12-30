/* Make mutually exclusive "all" choices and root selection intuitive. Server validates again. */
(() => {
  for (const name of ['bases','origins']) {
    const fields=[...document.querySelectorAll('input[name="'+name+'"]')]
    const all=fields.find(f=>f.value==='all')
    if(!all)continue
    for (const input of fields)input.addEventListener('change',()=>{
      if(input===all&&all.checked)fields.filter(f=>f!==all).forEach(f=>f.checked=false)
      else if(input!==all&&input.checked)all.checked=false
      if(!fields.some(f=>f.checked))all.checked=true
    })
  }
  for(const name of ['includes','excludes']){
    const select=document.getElementById('id_'+name),summary=document.querySelector('[data-selected-summary="'+name+'"]')
    if(!select||!summary)continue
    const update=()=>{
      const picked=[...select.selectedOptions]
      summary.textContent=picked.length?('Selected ('+picked.length+'): '+picked.slice(0,8).map(p=>p.textContent.split(' · ')[0]).join(', ')+(picked.length>8?' and '+(picked.length-8)+' others':'')):'None selected'
    }
    select.addEventListener('change',update);update()
  }
  const root=document.getElementById('id_root'),head=document.getElementById('id_head'),direction=document.getElementById('id_direction')
  if(root&&head&&direction){
    root.addEventListener('change',()=>{if(root.value)head.value=''})
    head.addEventListener('change',()=>{if(head.value)root.value=''})
    const sync=()=>{const manual=direction.value==='manual';root.disabled=head.disabled=manual}
    direction.addEventListener('change',sync);sync()
  }
})()
