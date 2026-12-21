const pathsToGold={
 PMR:{title:'Recebimentos',ids:[592,596,595,152,611,188]},
 PMP:{title:'Pagamentos',ids:[592,590,589,152,614]}
}
const silverY=(i,count)=>32+i*231/Math.max(count-1,1)
function branches(sources){
 return Object.entries(pathsToGold).map(([key,{ids}],i)=>{
  const y=i?225:75
  const paths=sources.map((source,j)=>{
   if(!ids.includes(source.id)||!data.silver[source.id])return ''
   const h=silverY(j,sources.length)
   const d='M470 '+h+' C615 '+h+' 648 '+(y+(h-150)*.65)+' 810 '+y
   return '<g data-destination="'+source.id+'"><path class="branch" d="'+d+'"/><path class="spark" d="'+d+'" style="animation-delay:-'+j*.39+'s"/></g>'
  }).join('')
  return '<g class="fork '+key.toLowerCase()+'">'+paths+'</g>'
 }).join('')
}
function destination(k){
 const key=k.toLowerCase()
 return '<a class="destination '+key+'" href="#financeiro/'+key+'" data-outcome="'+k+'"><span>'+k+' · '+pathsToGold[k].title+' ↗</span><strong>—</strong><b>Consultando…</b><small></small></a>'
}
async function readOutcomes(){
 const el=$('#outputs')
 if(!el||route!=='inicio'||document.hidden)return
 try{
  const record=await api('outcomes')
  if(!el.isConnected)return
  $('#goldRows').textContent=record.published?fmt(record.rows):'—'
  $('#goldPeriod').textContent='Indicadores · '+brDate(record.start).slice(3)+' a '+brDate(record.end).slice(3)
  $('#goldTime').textContent=record.published?'Gold publicada em '+when(record.published)+(record.pending?' · Silver com dados mais recentes':''):'Gold aguardando publicação'
  for(const link of el.querySelectorAll('[data-outcome]')){
   const m=record.metrics[link.dataset.outcome]
   link.querySelector('strong').textContent=days(m?.prazo)
   link.querySelector('small').textContent=m?fmt(m.movimentos)+' baixas no período':''
   link.querySelector('b').textContent=m?money(m.total):'Sem movimentos publicados'
  }
 }catch{
  if(!el.isConnected)return
  $('#goldRows').textContent='—'
  $('#goldPeriod').textContent='Indicadores indisponíveis'
  $('#goldTime').textContent='Gold indisponível · use Atualizar para tentar novamente.'
  for(const link of el.querySelectorAll('[data-outcome]')){
   link.querySelector('strong').textContent='—'
   link.querySelector('b').textContent='Indisponível'
   link.querySelector('small').textContent=''
  }
 }
}
setInterval(readOutcomes,60000)
document.addEventListener('visibilitychange',readOutcomes)
