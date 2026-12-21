const financialSources=new Set([592,596,595,590,589,152,611,188,614])
function home(){
 const sources=data.reports.slice().sort((a,b)=>b.n-a.n)
 const active=data.run&&!data.run.ended
 const linked=sources.filter(r=>data.silver[r.id]&&financialSources.has(r.id))
 const total=sources.reduce((sum,r)=>sum+(r.n||0),0)
 const paths=sources.map((r,i)=>{
   const t=i/Math.max(1,sources.length-1)
   const y=30+t*240
   const wave=Math.sin(t*Math.PI*2)*37
   const width=1.6+14*Math.sqrt((r.n||0)/Math.max(1,total))
   const j=linked.indexOf(r)
   const end=35+230*j/Math.max(1,linked.length-1)
   // O pulso atravessa a Silver sem reiniciar.
   const mid=150+wave*.62
   let d='M12 '+y+' C130 '+y+' 172 '+(300-y)+' 256 '+mid+' S407 '+y+' 500 '+y
   if(j>=0)d+=' C608 '+y+' 651 '+(300-end)+' 744 '+(300-mid)+' S890 '+end+' 988 '+end
   const point=(x,h,color)=>'<circle cx="'+x+'" cy="'+h+'" r="'+Math.max(3,width*.46)+'" fill="'+color+'"/>'
   return '<g data-stream="'+r.id+'" style="--pace:'+(5+i*.26)+'s;--lag:-'+i*.78+'s"><title>'+esc(r.name)+'</title>'+
    '<path class="ribbon" d="'+d+'" stroke-width="'+width+'"/><path class="progress" pathLength="100" d="'+d+'" stroke-width="'+width+'"/>'+
    '<path class="current" d="'+d+'" stroke-width="'+Math.max(1.4,width*.29)+'"/>'+
    point(12,y,'#ffb783')+point(500,y,data.silver[r.id]?'#6df6d5':'#556575')+(j>=0?point(988,end,'#ceb3ff'):'')+'</g>'
 }).join('')
 $('#flow').innerHTML='<article class="river"><div class="line"><small id="liveStatus">Gobi · '+(active?'Extração em andamento':data.run?'Última carga encerrada':'Aguardando carga')+'</small><a class="link" href="extracoes.html">Ver extrações ↗</a></div>'+
 '<div class="flowHeads"><h2>Bronze</h2><h2>Silver</h2><h2>Gold</h2></div>'+
 '<div class="flowScene"><svg aria-hidden="true" viewBox="0 0 1000 300" preserveAspectRatio="none"><defs><linearGradient id="riverColor" gradientUnits="userSpaceOnUse" x1="0" x2="1000"><stop stop-color="#ffa86e"/><stop offset=".23" stop-color="#e59dff"/><stop offset=".5" stop-color="#61ffe1"/><stop offset=".76" stop-color="#739cff"/><stop offset="1" stop-color="#c7a1ff"/></linearGradient></defs>'+paths+'</svg></div>'+
 '<div class="line"><label>Destacar fluxo <select id="stream"><option value="">Todas as fontes</option>'+sources.map(r=>'<option value="'+r.id+'">'+r.id+' · '+esc(r.name)+'</option>').join('')+'</select></label><span id="streamInfo" role="status"></span></div><p id="streamActivity"></p></article>'+
 '<div class="publicationLine"><a href="#explorar">Explorar as fontes ↗</a><a href="#mapa">'+fmt(data.links.length)+' relações ↗</a></div>'
 const highlight=()=>{
   const id=$('#stream').value
   const r=sources.find(s=>String(s.id)===id)
   all('[data-stream]').forEach(g=>g.classList.toggle('dim',!!id&&g.dataset.stream!==id))
   const live=activity?.reports.find(x=>String(x.id)===id)
   $('#streamActivity').textContent=live?describeActivity(live):activity?.run&&!activity.run.ended?'As linhas claras mostram o avanço das tarefas. Os pulsos indicam workers em atividade.':''
   $('#streamInfo').textContent=r?fmt(r.n)+' na Bronze → '+(data.silver[id]?fmt(data.silver[id].rows)+' na Silver':'Silver pendente')+' · '+(financialSources.has(r.id)?'Fonte da Gold financeira':'Até a Silver'):'Espessura por volume de linhas'
 }
 $('#stream').onchange=highlight
 all('[data-stream]').forEach(g=>g.onclick=()=>{
   $('#stream').value=$('#stream').value===g.dataset.stream?'':g.dataset.stream
   highlight()
 })
 highlight()
 pollActivity()
}
let activity=null,polling=false
function describeActivity(r){
 return r.id+' · '+r.name+' · '+fmt(r.done||0)+' de '+fmt(r.total||0)+' tarefas · '+fmt(r.busy||0)+' workers ativos'+(r.failed?' · '+fmt(r.failed)+' falhas':'')
}
async function pollActivity(){
 if(polling||route!=='inicio'||document.hidden)return
 polling=true
 try{
   const res=await fetch('/api/status',{cache:'no-store',signal:AbortSignal.timeout(8000)})
   if(!res.ok)throw Error()
   const current=await res.json()
   if(route!=='inicio')return
   activity=current
   const running=current.run&&!current.run.ended
   const sum=k=>current.reports.reduce((n,r)=>n+(r[k]||0),0)
   const busy=sum('busy'),total=sum('total')
   const state=!current.run?'Aguardando carga':!running?'Última carga encerrada':!current.control.enabled?'Extração pausada':busy?'Extraindo':'Aguardando workers'
   $('#liveStatus').textContent='Gobi · '+state+(running?' · '+fmt(busy)+' workers · '+fmt(sum('done'))+' / '+fmt(total)+' tarefas':'')
   for(const r of current.reports){
     const g=$('[data-stream="'+r.id+'"]')
     if(!g)continue
     g.classList.toggle('busy',!!running&&!!r.busy)
     g.classList.toggle('inCycle',!!running&&!!r.total)
     if(running&&r.busy)g.style.setProperty('--speed',Math.max(.85,3.2/(1+r.busy*.35))+'s')
     else g.style.removeProperty('--speed')
     g.querySelector('.progress').style.strokeDasharray=(r.total?100*r.done/r.total:0)+' 100'
     g.querySelector('title').textContent=describeActivity(r)
   }
   $('#stream').onchange()
 }catch{
   if(route==='inicio'){
     activity=null
     $('#liveStatus').textContent='Gobi · Atividade indisponível'
     all('[data-stream]').forEach(g=>g.classList.remove('busy','inCycle'))
     $('#stream').onchange()
   }
 }finally{polling=false}
}
setInterval(pollActivity,5000)
document.addEventListener('visibilitychange',pollActivity)
