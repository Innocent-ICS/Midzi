(() => {
 const svg=document.querySelector('#place-map');if(!svg)return
 let lat=Number(svg.dataset.lat),lon=Number(svg.dataset.lon),zoom=Number(svg.dataset.zoom)
 const pins=[...svg.querySelectorAll('[data-pin-key]')]
 const clamp=(v,a,b)=>Math.max(a,Math.min(b,v))
 const fmt=v=>Number(v.toFixed(3)).toString()
 function sync(){
   const width=360/zoom,height=180/zoom
   lon=clamp(lon,-180+width/2,180-width/2);lat=clamp(lat,-90+height/2,90-height/2)
   svg.setAttribute('viewBox',[lon+180-width/2,90-lat-height/2,width,height].join(' '))
   const scale=svg.clientWidth/width || 1,r=12/scale
   pins.forEach(p=>{
     p.querySelector('circle').setAttribute('r',r)
     p.querySelector('.map-count').style.fontSize=(11/scale)+'px'
     const label=p.querySelector('.map-pin-label')
     label.style.fontSize=(11/scale)+'px'
     label.setAttribute('y',Number(p.dataset.pinY)+r+12/scale)
     label.style.display=pins.length<=12?'':'none'
   })
   const step=zoom>=5?5:zoom>=2.5?10:30
   const grid=svg.querySelector('#map-grid')
   grid.setAttribute('width',step);grid.setAttribute('height',step)
   grid.querySelector('path').setAttribute('d','M '+step+' 0 H0 V'+step)
   const labels=svg.querySelector('#map-grid-labels'),ns='http://www.w3.org/2000/svg'
   labels.replaceChildren()
   const left=lon+180-width/2,top=90-lat-height/2
   function tick(x,y,text,anchor='start'){
     const e=document.createElementNS(ns,'text');e.setAttribute('x',x);e.setAttribute('y',y)
     e.setAttribute('text-anchor',anchor);e.style.fontSize=(10/scale)+'px';e.textContent=text;labels.append(e)
   }
   for(let x=Math.ceil(left/step)*step;x<left+width;x+=step){
     const v=x-180;if(x-left>12/scale&&left+width-x>12/scale)tick(x,top+height-6/scale,Math.abs(v)+'°'+(v<0?'W':v>0?'E':''),'middle')
   }
   for(let y=Math.ceil(top/step)*step;y<top+height;y+=step){
     const v=90-y;if(y-top>12/scale&&top+height-y>12/scale)tick(left+6/scale,y-4/scale,Math.abs(v)+'°'+(v<0?'S':v>0?'N':''))
   }
   const state={map_lat:fmt(lat),map_lon:fmt(lon),map_zoom:fmt(zoom)}
   document.querySelectorAll('[data-map-return]').forEach(a=>{const u=new URL(a.getAttribute('href'),location.href);Object.entries(state).forEach(([k,v])=>u.searchParams.set(k,v));a.setAttribute('href',u.pathname+u.search)})
   document.querySelectorAll("[data-map-tree]").forEach(a=>{const u=new URL(a.getAttribute("href"),location.href);const origin=new URLSearchParams(u.searchParams.get("map_back"));Object.entries(state).forEach(([k,v])=>origin.set(k,v));u.searchParams.set("map_back",origin.toString());a.setAttribute("href",u.pathname+u.search)})
   document.querySelectorAll('#map-filters,[data-map-form]').forEach(f=>Object.entries(state).forEach(([k,v])=>{const input=f.querySelector('input[name="'+k+'"]');if(input)input.value=v}))
   const u=new URL(location.pathname+'?'+svg.dataset.stateQuery,location.origin);Object.entries(state).forEach(([k,v])=>u.searchParams.set(k,v));history.replaceState(null,'',u.pathname+u.search)
   document.querySelector('#map-extent').textContent='Centre '+fmt(lat)+'° latitude, '+fmt(lon)+'° longitude · '+fmt(zoom)+'× zoom'
 }
 function action(name){
   switch(name){
      case 'zoom-in':zoom=Math.min(8,zoom*1.5);break
      case 'zoom-out':zoom=Math.max(1,zoom/1.5);break
      case 'left':lon-=60/zoom;break
      case 'right':lon+=60/zoom;break
      case 'up':lat+=30/zoom;break
      case 'down':lat-=30/zoom;break
      case 'reset':zoom=1;lon=0;lat=0;break
      case 'fit':{
        if(!pins.length){zoom=1;lon=0;lat=0;break}
        const xs=pins.map(p=>Number(p.dataset.pinX)),ys=pins.map(p=>Number(p.dataset.pinY))
        lon=(Math.max(...xs)+Math.min(...xs))/2-180;lat=90-(Math.max(...ys)+Math.min(...ys))/2
        zoom=clamp(Math.min(360/Math.max(45,Math.max(...xs)-Math.min(...xs)+20),180/Math.max(22.5,Math.max(...ys)-Math.min(...ys)+10)),1,8)
        break
      }
   }
   sync()
 }
 document.querySelectorAll('[data-map-action]').forEach(b=>b.addEventListener('click',()=>action(b.dataset.mapAction)))
 svg.addEventListener('keydown',e=>{const a={ArrowLeft:'left',ArrowRight:'right',ArrowUp:'up',ArrowDown:'down','+':'zoom-in','-':'zoom-out'}[e.key];if(a&&e.target===svg){e.preventDefault();action(a)}})
 svg.setAttribute('tabindex','0');window.addEventListener('resize',sync)
 document.querySelector('#map-scope')?.addEventListener('change',()=>{document.querySelector('#map-term').value='';document.querySelector('#map-ref').value=''})
 sync()
})()
