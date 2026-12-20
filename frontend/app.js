const $=s=>document.querySelector(s)
const fmt=n=>n.toLocaleString('pt-BR')
const date=s=>s.split('-').reverse().join('/')
const time=s=>new Date(s).toLocaleString('pt-BR',{timeZone:'America/Sao_Paulo',day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'})
const kinds={closing:'Fim do mês',day:'Por dia',month:'Por mês',daily:'Última do dia',current:'Somente atual'}
let data,loading=false
function filter(){
  const term=$('input').value.trim().toLowerCase()
  let count=0
  for(const row of $('tbody').rows){
    row.hidden=!row.cells[0].textContent.toLowerCase().includes(term)
    if(!row.hidden) count++
  }
  $('#empty').hidden=!!count
}
$('input').oninput=filter
function draw({reports,control:c,run:r,workers=[],eta}){
  $('#estimate').textContent=!c.enabled||!c.alive||!r||r.ended?'':eta>0?'Previsão de término às '+time(new Date(Date.now()+eta*1000))+' · Brasília · estimativa baseada nas durações por relatório':'Calculando previsão…'
  $('#workers').innerHTML=workers.map(w=>'<div><b>'+String(w.worker).padStart(2,'0')+'</b> Relatório '+w.report+' · '+(w.period==='snapshot'?'Snapshot':date(w.period))+'<br>'+Math.floor(w.elapsed/60)+' min '+w.elapsed%60+' s</div>').join('')||'Nenhum worker ativo.'
  $('#alerts').textContent=reports.filter(x=>x.warning||x.error).map(x=>x.id+' · '+[x.warning,x.error].filter(Boolean).join(' · ')).join(' | ')

  const sum=k=>reports.reduce((v,x)=>v+(x[k]||0),0)
  const done=sum('done'),total=sum('total')
  $('#notice').textContent=!c.alive?'Coordenador sem sinal':!c.enabled?(r?'Pausado. Tarefas em andamento podem terminar.':'Pronto para iniciar'):new Date(c.cooldown)>new Date()?'Aguardando limite da Gobi':r?.ended?'Ciclo encerrado':'Extração em andamento'
  $('#toggle').textContent=c.enabled?'Pausar extrações':r?'Retomar extrações':'Iniciar carga'
  $('#retry').hidden=!sum('failed')
  if(r){
    $('#title').textContent=(r.kind==='history'?'Carga inicial':'Atualização')+' · '+date(r.first_day)+' a '+date(r.last_day)
    $('progress').value=100*done/total
    $('#percent').textContent=fmt(+($('progress').value.toFixed(2)))+'%'
    $('#schedule').textContent='A cada 30 min · '+(!c.enabled?'Agenda pausada':!c.next_run?'Primeiro ciclo 30 min após a carga inicial':new Date(c.next_run)<=new Date()?'Próximo ciclo na fila':'Próximo ciclo em '+time(c.next_run))+' · Brasília'
  }
  $('#stats').innerHTML=[['Tarefas concluídas',fmt(done)+' / '+fmt(total)],['Workers ativos',sum('busy')+' / '+c.slots],['Linhas na Bronze',fmt(sum('rows'))],['Falhas definitivas',sum('failed')]].map(([k,v])=>'<div>'+k+'<strong>'+v+'</strong></div>').join('')
  $('tbody').innerHTML=reports.map(x=>'<tr><td><code>'+x.id+'</code> '+x.name+'</td><td>'+kinds[x.kind]+'</td><td>'+(x.error||(x.busy?'<em>Extraindo</em>':x.total&&x.done===x.total?'Concluído':'Na fila'))+'</td><td>'+fmt(x.done||0)+' / '+fmt(x.total||0)+'</td><td>'+fmt(x.rows??'—')+'</td><td>'+(x.latest?time(x.latest):'—')+'</td></tr>').join('')
  filter()
}
async function update(action){
  if(loading)return
  loading=true
  try{
    if(action){
      $('#toggle').disabled=true
      const result=await fetch('/api/control/'+action,{method:'POST',headers:{'X-Nexus':'desktop'}})
      if(!result.ok)throw Error()
    }
    const res=await fetch('/api/status',{cache:'no-store',signal:AbortSignal.timeout(8000)})
    if(!res.ok)throw Error()
    data=await res.json()
    draw(data)
    $('#toggle').disabled=false
  }catch{
    $('#notice').textContent='Não foi possível atualizar. Tentando reconectar…'
    $('#toggle').disabled=true
  }finally{loading=false}
}
$('#toggle').onclick=()=>update(data.control.enabled?'pause':'resume')
$('#retry').onclick=()=>update('retry')
update()
setInterval(()=>update(),5000)
