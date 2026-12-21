// One request per visible page. Keep user focus and expanded sections on refresh.
const Publication=(()=>{
 const number=n=>n==null?'—':Number(n).toLocaleString('pt-BR')
 const money=n=>n==null?'—':Number(n).toLocaleString('pt-BR',{style:'currency',currency:'BRL'})
 const date=s=>new Date(s).toLocaleString('pt-BR',{timeZone:'America/Sao_Paulo',dateStyle:'short',timeStyle:'short'})
 const period=p=>p.start.slice(5,7)+'/'+p.start.slice(0,4)+' a '+new Date(Date.parse(p.endExclusive)-86400000).toLocaleDateString('pt-BR',{month:'2-digit',year:'numeric',timeZone:'UTC'})
 let request
 async function read(){
  if(!request)request=fetch('/api/engineering/publication',{headers:{'X-Nexus':'desktop'},cache:'no-store',signal:AbortSignal.timeout(25000)})
   .then(r=>{if(!r.ok)throw Error();return r.json()}).finally(()=>{request=null})
  return request
 }
 async function update(el,draw){
  if(!el)return
  try{
   const record=await read()
   if(!el.isConnected)return
   const html=draw(record)
   if(el.innerHTML===html||(el.matches(':focus-within')&&!el.querySelector('[role=alert]')))return
   const open=[...el.querySelectorAll('details')].map(d=>d.open)
   el.innerHTML=html
   el.querySelectorAll('details').forEach((d,i)=>{if(open[i]!=null)d.open=open[i]})
  }catch{
   if(el.isConnected)el.innerHTML='<p role="alert">Publicação indisponível. <button type="button">Tentar novamente</button></p>'
   el.querySelector('button')?.addEventListener('click',async()=>{
    await update(el,draw)
    el.querySelector('a,summary,button')?.focus({preventScroll:true})
   })
  }
 }
 function stamp(g){
  return g?'Publicada em '+date(g.published)+(g.pending?' · Há dados mais recentes na Silver':''):'Aguardando a primeira publicação'
 }
 function indicators(p){
  const g=p.gold
  const items=['PMR','PMP'].map(k=>{
   const value=g?.metrics[k],pay=k==='PMP'
   return '<a class="indicator" href="#financeiro/'+k.toLowerCase()+'"><span>'+k+' · '+(pay?'Pagamentos':'Recebimentos')+' ↗</span><strong>'+
    (value?.days==null?'—':number(Math.round(value.days))+' dias')+'</strong><span>'+(value?.movements?money(value.amount):g?'Sem movimentos':'Sem publicação')+'</span></a>'
  }).join('')
  return '<div class="goldLabel">Gold financeira <span>'+period(p)+'</span></div>'+items+
   '<div class="publishStamp">'+stamp(g)+'</div>'
 }
 function integrity(p){
  const m=p.gold?.metrics
  if(!m||!Object.keys(m).length)return '<p>Sem movimentos publicados no período.</p>'
  const total=k=>Object.values(m).reduce((n,r)=>n+r[k],0)
  const ft=m.PMP?.invoices||0
  const row=(level,title,value,reason,link)=>'<details class="finding '+level+'"><summary><span>'+title+'</span><strong>'+value+'</strong></summary><p>'+reason+' '+link+'</p></details>'
  const go='<a href="#mapa/592">Ver vínculos da SE5 ↗</a>'
  return '<div class="line"><h2>Caixa e vínculos fiscais</h2><span>'+period(p)+'</span></div>'+
   row(total('invalid')?'critical':'ok','Baixas incluídas sem banco ou com direção incompatível',number(total('invalid')),'Toda baixa com peso exige banco e direção compatível com o título. Se houver ocorrências, revise o indicador antes de usá-lo.',go)+
   row('review','Faturas FT sem nota de entrada confirmada',number(ft)+' · '+money(m.PMP?.exposure||0),'Há saída de caixa. Falta identificar os itens operacionais nas notas de origem. O valor bruto fica fora do PMP.','<a href="#mapa/590">Ver contas a pagar ↗</a>')+
   row('review','Direção diferente da origem do título',number(total('conflicts')),'Uma saída pode estar ligada a um título a receber e vice-versa. Esses movimentos ficam fora dos prazos.',go)+
   row('ok','Baixas sem banco excluídas pela regra de caixa',number(total('missing')),'Apenas baixas VL ou BL barradas por falta de banco. Os demais ajustes têm classificação própria.',go)+
   row('ok','Compensações sem peso no prazo',number(total('offsets')),'As compensações CP aparecem no histórico do título e não representam uma segunda movimentação de caixa.',go)+
   '<p>'+stamp(p.gold)+' · Contagens de movimentos vinculados a uma rota financeira.</p>'
 }
 const kinds={history:'Carga completa',weekly:'Revisão semanal',daily:'Revisão diária',rolling:'Atualização',fields:'Atualização de campos'}
 function cycles(p){
  const current=p.history[0],s=p.silver
  const step=(title,body)=>'<div><b>'+title+'</b><span>'+body+'</span></div>'
  const rows=p.history.map(r=>'<tr><td>'+date(r.started)+'</td><td>'+(kinds[r.kind]||'Carga avulsa')+'</td><td>'+(!r.ended?'Em curso':r.failed?'Com falhas':'Encerrada')+'</td><td>'+number(Math.floor(r.seconds/60))+' min</td><td>'+number(r.done)+' / '+number(r.tasks)+'</td><td>'+number(r.done-r.reused)+'</td><td>'+number(r.reused)+'</td><td>'+number(r.volume)+'</td><td>'+number(Math.round(r.size/1048576))+' MiB</td></tr>').join('')
  return '<div class="stages">'+step('Bronze',current?number(current.done)+' de '+number(current.tasks)+' tarefas':'Sem carga')+
   step('Silver',s?number(s.sources)+' fontes em Parquet · '+number(s.errors)+' erros':'Verificação indisponível')+
   step('Gold · PMR e PMP',stamp(p.gold))+'</div><details class="cycleLog"><summary>Comparar últimas execuções</summary>'+
   (rows?'<p>Volume das tarefas concluídas em cada ciclo. Arquivos reutilizados não ocupam espaço adicional.</p><div class="cycleScroll" role="region" tabindex="0" aria-label="Histórico das execuções"><table><thead><tr>'+['Início','Carga','Estado','Duração','Tarefas','Gravados','Reutilizados','Linhas','Volume'].map(t=>'<th>'+t+'</th>').join('')+'</tr></thead><tbody>'+rows+'</tbody></table></div>':'<p>Sem execuções.</p>')+'</details>'
 }
 function refresh(){
  if(document.hidden)return
  for(const [id,draw] of [['goldResults',indicators],['bankChecks',integrity],['publications',cycles]]){
   const el=document.getElementById(id)
   if(el&&!el.closest('[hidden]'))update(el,draw)
  }
 }
 setInterval(refresh,60000)
 document.addEventListener('visibilitychange',refresh)
 return {refresh}
})()
if(document.getElementById('publications'))Publication.refresh()
