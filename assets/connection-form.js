(() => {
  const kind=document.querySelector('#id_kind')
  if(!kind)return
  const shared=document.querySelector('#id_shared')
  const groups={direction:['adoption','care'],parent_role:['adoption'],adoption_origin:['adoption'],basis_shared:['adoption'],
    care_kind:['care'],union_kind:['union'],start_year:['union','care'],end_year:['union','care'],end_state:['union','care'],
    period_shared:['union','care'],recognized_label:['recognized'],recognition_scope:['recognized']}
  function update(){
    for(const [name,kinds] of Object.entries(groups)){
      const wrapper=document.querySelector('[data-relationship-field="'+name+'"]')
      if(wrapper)wrapper.hidden=!kinds.includes(kind.value)||((name==='basis_shared'||name==='period_shared')&&!shared.checked)
    }
    const context=document.querySelector('[data-relationship-field="public_context"]')
    if(context)context.hidden=!shared.checked
  }
  kind.addEventListener('change',update);shared.addEventListener('change',update);update()
})()
