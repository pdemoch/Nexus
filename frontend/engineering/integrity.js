function quality(){
 const meta=data.materializations||{}
 const dates=Object.values(meta).filter(m=>m.invalidDates!=null&&!Object.keys(m.errors).length)
 const errors=data.sync?Object.keys(data.sync.errors||{}).length+Object.values(meta).reduce((n,m)=>n+Object.keys(m.errors).length,0):null
 let equal=0
 const list=data.reports.map(r=>{
   const m=meta[r.id],s=data.silver[r.id]
   const delta=s?s.rows-(r.n||0):null
   if(delta===0)equal++
   const links=data.links.filter(l=>l.from===r.id||l.to===r.id)
   const message=!s?(m?'Verificar carga':'Aguardando'):delta===0?'Contagem igual':r.id===152&&delta<0?'Último por código':'Revisar diferença'
   return [jump(r.id,s?'silver':'bronze',r.id+' · '+esc(r.name)),fmt(r.n),fmt(s?.rows),fmt(delta),fmt(s?m?.invalidDates:null),links.length+' / '+links.filter(l=>l.candidate).length,message]
 })
 const values=[['Contagens iguais',equal+' / '+list.length],['Datas inválidas · '+dates.length+' fontes',dates.length?fmt(dates.reduce((n,m)=>n+m.invalidDates,0)):'—'],['Erros de processamento',fmt(errors)],['Relações em análise',fmt(data.links.filter(l=>l.candidate).length)]]
 $('#checks').innerHTML=values.map(([name,n])=>'<article>'+name+'<p class="num">'+n+'</p></article>').join('')
 const review=data.reports.filter(r=>{
   const s=data.silver[r.id],m=meta[r.id]
   return !s||m?.invalidDates||Object.keys(m?.errors||{}).length||(s.rows!==Number(r.n||0)&&!(r.id===152&&s.rows<r.n))
 })
 const activity=data.run&&!data.run.ended
 $('#priority').innerHTML='<div class="line"><h2>'+(review.length?fmt(review.length)+' fontes para conferir':'Conferência das fontes')+'</h2><a class="link" href="extracoes.html">Ver extrações ↗</a></div>'+
  '<p>'+(activity?'Durante a carga, a Silver pode refletir uma publicação anterior. Confira novamente ao final.':'Contagens comparadas com a última publicação da Silver.')+'</p>'+
  review.map(r=>'<div class="reviewLine">'+jump(r.id,'silver',r.id+' · '+esc(r.name))+'<span>'+(!data.silver[r.id]?'Sem publicação':Object.keys(meta[r.id]?.errors||{}).length?'Erro ao processar':meta[r.id]?.invalidDates?'Datas inválidas':'Contagens diferentes')+'</span></div>').join('')
 $('#bankChecks').textContent='Consultando a Gold…'
 Publication.refresh()
 const goals=data.links.find(l=>l.from===630&&l.to===611)
 if(goals){
  $('#priority').insertAdjacentHTML('beforeend','<details class="finding review"><summary><span>Metas · CNPJ sem loja única</span><strong>'+fmt(goals.total-goals.matched)+'</strong></summary>'+
    '<p>Histórico do 630 · '+fmt(goals.matched)+' linhas com loja única, '+fmt(goals.multiple)+' com várias lojas e '+fmt(goals.total-goals.matched-goals.multiple)+' sem correspondência. O total da meta preserva todas as linhas. <a href="#mapa/630">Ver relacionamento ↗</a></p></details>')
 }
 const q=data.quality
 const sales=[['IDs repetidos preservados',q.repeated],['Gerente na coordenação',q.manager],['Sem coordenador',q.noCoordinator],['Sem executivo',q.noExecutive],['Bonificações',q.bonus]]
 $('#validation').innerHTML='<div class="line"><h2>Reconciliação das fontes</h2><a class="link" href="#mapa">Investigar relações ↗</a></div><p>O traço indica verificação indisponível. A Silver mantém o último produto por código no 152.</p>'+table(['Relatório','Bronze','Silver','Diferença','Datas inválidas','Relações / hipóteses','Resultado'],list,'Reconciliação')+
 '<details><summary>150 · Regras de pedidos e vendas</summary>'+table(['Regra','Total'],sales.map(([label,n])=>[label,fmt(n)]),'Vendas')+'</details>'
}
