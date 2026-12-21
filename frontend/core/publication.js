// One request per visible page. Keep user focus and expanded sections on refresh.
const Publication=(()=>{
 const number=n=>n==null?'—':Number(n).toLocaleString('pt-BR')
 const date=s=>new Date(s).toLocaleString('pt-BR',{timeZone:'America/Sao_Paulo',dateStyle:'short',timeStyle:'short'})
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
  update(document.getElementById('publications'),cycles)
 }
 setInterval(refresh,60000)
 document.addEventListener('visibilitychange',refresh)
 return {refresh}
})()
if(document.getElementById('publications'))Publication.refresh()
