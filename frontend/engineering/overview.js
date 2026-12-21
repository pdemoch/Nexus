function home(){
 const sources=data.reports.slice().sort((a,b)=>b.n-a.n)
 const silver=Object.values(data.silver)
 const bronze=sources.reduce((total,r)=>total+(r.n||0),0)
 const published=silver.reduce((total,s)=>total+s.rows,0)
 const size=sources.reduce((total,r)=>total+(r.size||0),0)
 const active=data.run&&!data.run.ended
 const paths=sources.map((r,i)=>{

   const t=i/Math.max(1,sources.length-1)
   const width=1+19*Math.sqrt((r.n||0)/Math.max(1,bronze))
   const y=36+t*228
   const d='M 12 '+y+' C 215 '+y+' 244 '+(422-430*t)+' 504 '+(156+38*Math.sin(6*t))+' S 814 '+(20+t*220)+' 988 '+y
   const ready=!!data.silver[r.id]
   return '<g data-stream="'+r.id+'" style="--speed:'+(4+i*.28)+'s;--lag:-'+i*.78+'s"><path class="ribbon" d="'+d+'" stroke-width="'+width+'"/><title>'+esc(r.name)+'</title><path class="progress" pathLength="100" d="'+d+'" stroke-width="'+width+'"/><path class="current" d="'+d+'" stroke-width="'+Math.max(1,width*.23)+'"/><circle cx="12" cy="'+y+'" r="'+Math.max(2.5,width*.45)+'" fill="#ffbb89"/><circle cx="988" cy="'+y+'" r="'+Math.max(2.5,width*.45)+'" fill="'+(ready?'#6df6d5':'#556575')+'"/></g>'
 }).join('')
 $('#flow').innerHTML='<article class="river"><div class="line"><small id="liveStatus">Gobi · '+(active?'Extração em andamento':data.run?'Última carga encerrada':'Aguardando carga')+'</small><a class="link" href="extracoes.html">Ver extrações ↗</a></div>'+
 '<div class="pipeline"><div class="flowLayers"><div class="totals"><div><h2>Bronze</h2><strong>'+fmt(bronze)+'</strong><p>linhas de origem · '+bytes(size)+'</p></div><div><h2>Silver</h2><strong>'+fmt(published)+'</strong><p>linhas publicadas · '+bytes(data.silverBytes)+'</p></div></div>'+
 (bronze||active?'<svg aria-hidden="true" viewBox="0 -45 1000 350" preserveAspectRatio="none"><defs><linearGradient id="riverColor"><stop stop-color="#ffae76"/><stop offset=".32" stop-color="#f2a5ff"/><stop offset=".64" stop-color="#77aaff"/><stop offset="1" stop-color="#61ffe1"/></linearGradient></defs>'+paths+'</svg>':'<p>Sem dados na Bronze.</p>')+
 '</div><div id="goldResults">Consultando a Gold…</div></div>'+
 '<div class="line"><label>Destacar fluxo <select id="stream"><option value="">Todas as fontes</option>'+sources.map(r=>'<option value="'+r.id+'">'+r.id+' · '+esc(r.name)+'</option>').join('')+'</select></label><span id="streamInfo" role="status"></span></div><p id="streamActivity"></p></article>'+
 '<div class="macro"><a href="#qualidade"><strong>'+silver.length+' / '+sources.length+'</strong>Fontes na Silver ↗</a><a href="#mapa"><strong>'+fmt(data.links.length)+'</strong>Relações mapeadas ↗</a><a href="#qualidade"><strong>'+fmt(data.links.filter(l=>l.candidate).length)+'</strong>Hipóteses em análise ↗</a><a href="#qualidade"><strong>Integridade</strong>Conferir os indicadores ↗</a></div>'
 Publication.refresh()
 $('#flow .river').insertAdjacentHTML('beforeend','<details class="lineage"><summary>Como a Gold chega aos prazos?</summary>'+
  [['PMR',[592,596,595,611,152]],['PMP',[592,590,589,614,152]]].map(([key,ids])=>
  '<div><b>'+key+'</b>'+ids.map(id=>'<a href="#mapa/'+id+'">'+id+' · '+esc(sources.find(r=>r.id===id)?.name||'Fonte')+'</a>').join('')+'</div>').join('')+
  '<p>Selecione uma fonte para abrir seus vínculos. O PMR parte da emissão do título. O PMP parte da emissão da nota de entrada.</p></details>')
 const highlight=()=>{
   const id=$('#stream').value
   const r=sources.find(s=>String(s.id)===id)
   all('[data-stream]').forEach(g=>g.classList.toggle('dim',!!id&&g.dataset.stream!==id))
   const live=activity?.reports.find(x=>String(x.id)===id)
   $('#streamActivity').textContent=live?describeActivity(live):activity?.run&&!activity.run.ended?'As linhas claras mostram o avanço das tarefas. Os pulsos indicam workers em atividade.':''
   $('#streamInfo').textContent=r?fmt(r.n)+' na Bronze → '+fmt(data.silver[id]?.rows)+' na Silver':'Espessura por volume de linhas'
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
   const rows=current.reports.reduce((n,r)=>n+Number(r.rows||0),0)
   if(current.reports.length&&current.reports.every(r=>r.rows!=null))$('.totals strong').textContent=fmt(rows)
   const state=!current.run?'Aguardando carga':!running?'Última carga encerrada':!current.control.enabled?'Extração pausada':busy?'Extraindo':'Aguardando workers'
   $('#liveStatus').textContent='Gobi · '+state+(running?' · '+fmt(busy)+' workers · '+fmt(sum('done'))+' / '+fmt(total)+' tarefas':'')
   for(const r of current.reports){
     const g=$('[data-stream="'+r.id+'"]')
     if(!g)continue
     g.classList.toggle('busy',!!running&&!!r.busy)
     g.classList.toggle('inCycle',!!running&&!!r.total)
     g.style.setProperty('--speed',Math.max(.85,3.2/(1+(r.busy||0)*.35))+'s')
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
