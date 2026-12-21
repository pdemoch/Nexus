const pathsToGold={
 PMR:{title:'Recebimentos',ids:[592,596,595,152,611,188],rule:'Entrada bancária R → título a receber → nota normal de saída → itens PA e ME. O cliente e a regional vêm dos cadastros oficiais.'},
 PMP:{title:'Pagamentos',ids:[592,590,589,152,614],rule:'Saída bancária P → título a pagar → nota de entrada → itens operacionais PA, ME, MP, EM, PP e SI.'}
}
function branches(sources){
 return [79,221].map((y,i)=>sources.map((source,j)=>{
  if(!pathsToGold[i?'PMP':'PMR'].ids.includes(source.id))return ''
  const h=32+j*231/Math.max(sources.length-1,1)
  const path='M520 '+h+' C640 '+h+' 650 '+(y+(i?1:-1)*j*4)+' 804 '+y
  return '<g data-destination="'+source.id+'"><path class="branch b'+i+'" d="'+path+'"/><path class="spark b'+i+'" d="'+path+'" style="animation-delay:-'+j*.39+'s"/></g>'
 }).join('')).join('')
}
function destination(k){
 const key=k.toLowerCase()
 return '<div class="destination '+key+'"><a href="#financeiro/'+key+'" data-outcome="'+k+'"><span>'+k+' · '+pathsToGold[k].title+' ↗</span><strong>—</strong><b>Consultando…</b></a><a class="origin" href="#mapa/'+k+'">Ver origem no grafo ↗</a></div>'
}
async function readOutcomes(){
 const el=$('#outputs')
 if(!el||route!=='inicio'||document.hidden)return
 try{
  const record=await api('outcomes')
  if(!el.isConnected)return
  $('#goldPeriod').textContent=brDate(record.start).slice(3)+' – '+brDate(record.end).slice(3)
  $('#goldTime').textContent=record.published?'Gold · '+fmt(record.rows)+' movimentos · '+when(record.published)+(record.pending?' · Silver com dados mais recentes':''):'Gold aguardando publicação'
  for(const link of el.querySelectorAll('[data-outcome]')){
   const m=record.metrics[link.dataset.outcome]
   link.querySelector('strong').textContent=days(m?.prazo)
   link.querySelector('b').textContent=m?money(m.total):'Sem movimentos publicados'
  }
 }catch{
  if(!el.isConnected)return
  $('#goldTime').textContent='Gold indisponível · use Atualizar para tentar novamente.'
  for(const link of el.querySelectorAll('[data-outcome]')){
   link.querySelector('strong').textContent='—'
   link.querySelector('b').textContent='Indisponível'
  }
 }
}
setInterval(readOutcomes,60000)
document.addEventListener('visibilitychange',readOutcomes)
function lineage(key){
 const routeInfo=pathsToGold[key]
 $('#lineage').innerHTML='<div class="pathTabs"><a href="#mapa">Todas as fontes</a>'+Object.keys(pathsToGold).map(k=>'<a href="#mapa/'+k+'">Gold · '+k+'</a>').join('')+'</div>'
 for(const link of all('.pathTabs a'))if(link.hash===(routeInfo?'#mapa/'+key:'#mapa'))link.setAttribute('aria-current','page')
 if(!routeInfo)return
 $('#lineage').insertAdjacentHTML('beforeend','<p>'+routeInfo.rule+'</p><div class="paths">'+routeInfo.ids.map(id=>'<button data-source="'+id+'">'+id+' · '+esc(titleFor(id))+'</button>').join('')+'<a href="#financeiro/'+key.toLowerCase()+'">Abrir '+key+' ↗</a></div>')
 all('[data-source]').forEach(b=>b.onclick=()=>selectNode(Number(b.dataset.source)))
}
