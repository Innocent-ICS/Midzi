/* Conditional fields reflect the chosen purpose and precision. Validation remains server-side. */
(() => {
 const form=document.querySelector('#place-form');if(!form)return
 const kind=form.querySelector('#id_kind'), precision=form.querySelector('#id_precision')
 function toggle(box,on){if(!box)return;box.hidden=!on;box.querySelectorAll('input,select,textarea').forEach(e=>e.disabled=!on)}
 function date(side,active){
   const p=form.querySelector('#id_'+side+'_precision').value
   for(const key of ['day','low','high']){
      const show=key==='day'?p==='day':key==='low'?['year','approximate','range'].includes(p):p==='range'
      toggle(form.querySelector('[data-place-date="'+side+'_'+key+'"]'),active&&show)
   }
 }
 function update(){
   const residence=kind.value==='residence'
   toggle(form.querySelector('#place-end'),residence);date('start',true);date('end',residence)
   form.querySelectorAll('[data-place-sharing]').forEach(box=>toggle(box,box.dataset.placeSharing==='country'?precision.value!=='private':precision.value==='area'))
 }
 form.addEventListener('change',update);update()
})()
