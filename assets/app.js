if ('serviceWorker' in navigator && window.isSecureContext) {
  navigator.serviceWorker.register('/sw.js').catch(() => {
    console.warn('Midzi offline support is unavailable.')
  })
}

// A back/forward restoration may be older than the current membership.
addEventListener('pageshow', event => {
  if (event.persisted) location.reload()
})

const install = document.querySelector('.install')
if (install && !matchMedia('(display-mode: standalone)').matches && !navigator.standalone) {
  let invitation
  install.hidden = false
  addEventListener('beforeinstallprompt', event => {
    event.preventDefault()
    invitation = event
  })
  install.addEventListener('click', async () => {
    if (invitation) {
      const prompt = invitation
      invitation = undefined
      await prompt.prompt()
    } else {
      document.querySelector('#install-help').showModal()
    }
  })
  addEventListener('appinstalled', () => { install.hidden = true })
}

const reveal = document.querySelector('.reveal')
if (reveal) {
  reveal.hidden = false
  const password = document.querySelector('#id_password')
  password.placeholder = 'Enter your password'
  reveal.addEventListener('click', () => {
    const show = password.type === 'password'
    password.type = show ? 'text' : 'password'
    reveal.setAttribute('aria-label', show ? 'Hide password' : 'Show password')
    reveal.querySelector('use').setAttribute('href', '/assets/icons.svg#' + (show ? 'hide' : 'eye'))
  })
}

const unnamed = document.querySelector('#id_placeholder')
if (unnamed) {
  const name = document.querySelector('#id_name')
  const syncName = () => { name.disabled = unnamed.checked }
  unnamed.addEventListener('change', syncName)
  syncName()
}
document.querySelector('[aria-invalid="true"]')?.focus()

// Never let browser image reuse outlive a page's authorized family read.
// Initials remain visible until freshly fetched JPEG bytes decode successfully.
const avatarObjects = new Map()
window.midziReleasePortraits = root => {
  for (const [img,url] of avatarObjects) {
    if(root===document || root.contains(img)) {
      URL.revokeObjectURL(url);avatarObjects.delete(img);img.hidden=true
    }
  }
}
window.midziLoadPortraits = root => {
  for (const img of root.querySelectorAll('img[data-portrait-src]')) {
    if(img.dataset.loading)continue
    img.dataset.loading='1'
    ;(async()=>{
      try {
        const response=await fetch(img.dataset.portraitSrc,{cache:'no-store',credentials:'same-origin',redirect:'error'})
        if(!response.ok||response.headers.get('content-type')?.split(';')[0]!=='image/jpeg')return
        const blob=await response.blob()
        if(!img.isConnected||!blob.size||blob.size>262144)return
        const url=URL.createObjectURL(blob);avatarObjects.set(img,url)
        img.addEventListener('load',()=>{if(img.isConnected)img.hidden=false},{once:true})
        img.addEventListener('error',()=>{img.hidden=true;URL.revokeObjectURL(url);avatarObjects.delete(img)},{once:true})
        img.src=url
      } catch (_) { /* stable initials stay */ }
    })()
  }
}
window.midziLoadPortraits(document)
addEventListener('pagehide',()=>window.midziReleasePortraits(document))
