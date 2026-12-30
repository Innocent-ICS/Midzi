(() => {
  for (const side of ['start','end']) {
    const select=document.querySelector('#id_'+side+'_precision')
    if (!select) continue
    const fields={day:['day'],low:['year','range','approximate'],high:['range']}
    function update(){
      for (const [name,options] of Object.entries(fields)) {
        const wrap=document.querySelector('[data-timing-field="'+side+'_'+name+'"]')
        if (!wrap) continue
        const shown=options.includes(select.value)
        wrap.hidden=!shown
        wrap.querySelector('input').disabled=!shown
      }
    }
    select.addEventListener('change',update);update()
  }
})()
