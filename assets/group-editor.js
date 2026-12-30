(() => {
  const families=document.getElementById('id_families'),summary=document.getElementById('group-selected-summary')
  if(families&&summary){
    const update=()=>{const selected=[...families.selectedOptions];summary.textContent=selected.length?'Selected ('+selected.length+'): '+selected.map(o=>o.textContent.split(' · ')[0]).join(', '):'None selected'}
    families.addEventListener('change',update);update()
  }
  const search=document.getElementById('group-join-search')
  if(search){
    const update=()=>{const q=search.value.trim().toLocaleLowerCase()
      for(const row of document.querySelectorAll('.group-candidate'))row.hidden=!(row.querySelector('input').checked||row.textContent.toLocaleLowerCase().includes(q))
    }
    search.addEventListener('input',update)
    for(const row of document.querySelectorAll('.group-candidate input, .group-edition'))row.addEventListener('change',()=>{update();const confirm=document.getElementById('group-confirm'),note=document.getElementById('group-preview-change');if(confirm)confirm.disabled=true;if(note)note.hidden=false})
  }
})()
