/* Progressive, cancellable same-origin POST search; never store private search terms. */
(() => {
  const form=document.getElementById('directory-live-search')
  const input=document.getElementById('person-search')
  if(!form||!input)return
  let timer=null, controller=null, sequence=0, began=0
  async function update() {
    const id=++sequence, started=began||performance.now()
    if(controller)controller.abort()
    controller=new AbortController()
    const results=document.getElementById('directory-results')
    if(!results)return
    results.setAttribute('aria-busy','true')
    try {
      const r=await fetch(location.pathname,{method:'POST',body:new FormData(form),
        credentials:'same-origin',signal:controller.signal,cache:'no-store'})
      if(id!==sequence)return
      const doc=new DOMParser().parseFromString(await r.text(),'text/html')
      const content=doc.getElementById('directory-results')
      if(!r.ok || r.redirected || !content)throw new Error('unavailable')
      // This projection is escaped on the authorized server; import the result subtree only.
      const replacement=document.importNode(content,true)
      window.midziReleasePortraits?.(results)
      results.replaceWith(replacement)
      window.midziLoadPortraits?.(replacement)
      requestAnimationFrame(()=>{if(id===sequence)replacement.dataset.elapsedMs=String(performance.now()-started)})
    } catch(err) {
      if(id!==sequence||err.name==='AbortError')return
      const message=document.createElement('p')
      message.setAttribute('role','status');message.textContent='Search unavailable. Reconnect or refresh to check access.'
      results.replaceChildren(message);results.removeAttribute('aria-busy')
    }
  }
  input.addEventListener('input',()=>{
    began=performance.now();clearTimeout(timer); if(controller)controller.abort(); sequence++
    timer=setTimeout(update,80)
  })
  document.querySelector('[data-history-form]')?.addEventListener('submit',e=>{const q=e.currentTarget.querySelector('[name=q]');if(q)q.value=input.value})
  form.addEventListener('submit',event=>{event.preventDefault();began=performance.now();clearTimeout(timer);update()})
})()
