const $=s=>document.querySelector(s)
const fmt=n=>n.toLocaleString('pt-BR')
const date=s=>s.split('-').reverse().join('/')
const time=s=>new Date(s).toLocaleString('pt-BR',{timeZone:'America/Sao_Paulo',day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'})
const kinds={closing:'Fim do mês',day:'Por dia',month:'Por mês',daily:'Última do dia',current:'Somente atual'}
const bytes=n=>n<1024?n+' B':n<1048576?fmt(Math.round(n/1024))+' KiB':fmt(+(n/1048576).toFixed(2))+' MiB'
let data,loading=false,selected=0
let volumes=null,requestId=0
setupRange(async(start,end)=>{
 const seq=++requestId
 const info=$('#rangeInfo')
 volumes=start?new Map():null
 if(data)draw(data)
 if(!start)return
 const prefix=info.textContent
 info.textContent+='Consultando referências…'
 try{
   const res=await fetch('/api/engineering/volumes?start='+start+'&end='+end,{headers:{'X-Nexus':'desktop'}})
   if(!res.ok)throw Error()
   const result=await res.json()
   if(seq!==requestId)return
   volumes=new Map(result.map(x=>[x.report,x]))
   info.textContent=prefix+fmt(result.reduce((sum,x)=>sum+x.rows,0))+' linhas na Bronze. Linhas e última coleta por referência. Progresso do ciclo completo.'
   if(data)draw(data)
 }catch{if(seq===requestId)info.textContent=prefix+'Falha na consulta. Aplique novamente.'}
})
function filter(){
  const term=$('input').value.trim().toLowerCase()
  let count=0
  for(const row of $('#reports tbody').rows){
    row.hidden=!!volumes&&!volumes.has(Number(row.dataset.report))||!row.cells[0].textContent.toLowerCase().includes(term)||!!$('select').value&&row.cells[2].textContent!==$('select').value
    if(!row.hidden) count++
  }
  $('#empty').hidden=!!count
}
$('input').oninput=filter
$('select').onchange=filter

const workerText=w=>w?'Relatório '+w.report+' · '+(w.period==='snapshot'?'Snapshot':date(w.period))+' · '+Math.floor(w.elapsed/60)+'min '+w.elapsed%60+'s':'Disponível'
function matrix(workers,slots){
  const el=$('#matrix')
  const size=Math.max(27,slots,...workers.map(w=>w.worker))
  if(el.children.length!==size){
    el.innerHTML=Array.from({length:size},(_,i)=>'<button type="button">'+(i+1)+'</button>').join('')
  }
  Array.from(el.children).forEach((btn,i)=>{
    const w=workers.find(w=>w.worker===i+1)
    btn.classList.toggle('on',!!w)
    btn.title='Worker '+(i+1)+' · '+workerText(w)
    btn.setAttribute('aria-label',btn.title)
    btn.setAttribute('aria-pressed',String(selected===i+1))
    btn.onclick=()=>{selected=selected===i+1?0:i+1;matrix(workers,slots)}
  })
  $('#workerInfo').textContent=selected?el.children[selected-1].title:'Selecione um worker para ver a tarefa.'
}
function draw({reports,control:c,run:r,workers=[],eta}){
  const sum=k=>reports.reduce((v,x)=>v+(x[k]||0),0)
  const done=sum('done'),total=sum('total'),pct=total?100*done/total:0
  $('#notice').textContent=!c.alive?'Coordenador sem sinal':!c.enabled?(r?'Pausado':'Pronto para iniciar'):new Date(c.cooldown)>new Date()?'Aguardando a Gobi':r?.ended?'Ciclo encerrado':'Extração em andamento'
  $('#scheduler').setAttribute('aria-checked',String(c.scheduled))
  $('#scheduler span').textContent=c.scheduled?'Agenda ativa':'Agenda desativada'
  $('#toggle').hidden=!!r?.ended&&c.enabled
  $('#toggle').textContent=c.enabled?'Ⅱ   Pausar carga':r?'▷   Retomar carga':'Iniciar carga'
  $('#retry').hidden=!sum('failed')
  $('#percent').textContent=fmt(+pct.toFixed(2))+'%'
  drawLanes(reports)
  $('#title').textContent=({source:'Nova fonte',rolling:'Atualização',daily:'Revisão diária',weekly:'Revisão semanal',history:'Carga completa'})[r?.kind]||'Carga inicial'
  $('#cycleDates').textContent=r?date(r.first_day)+' — '+date(r.last_day):'Desde 01/01/2021'
  $('#count').textContent=fmt(done)+' de '+fmt(total)+' tarefas concluídas'
  $('#estimate').textContent=!c.enabled||!c.alive||!r||r.ended?'':eta>0?'Término estimado em '+time(new Date(Date.now()+eta*1000)):'Calculando previsão…'
  $('#capacity').textContent=sum('busy')+' / '+c.slots
  $('#rows').textContent=fmt(sum('rows'))
  const known=new Set(data.reports.map(item=>item.id))
  reports.filter(item=>!known.has(item.id)).forEach(item=>data.reports.push({...item,id:item.id,name:item.name,kind:item.kind}))
  $('#fail').textContent='Falhas definitivas · '+sum('failed')
  $('#schedule').textContent=!c.scheduled?(r&&!r.ended?'Agenda desligada · A carga atual não será interrompida':'Agenda desligada · Sem próxima execução'):'A cada 30 min · '+(!c.enabled&&r?'Aguardando retomada da carga':!c.next_run?'Primeiro ciclo 30 min após a carga inicial':new Date(c.next_run)<=new Date()?'Próximo ciclo na fila':'Próximo ciclo em '+time(c.next_run))+' · Brasília'
  $('#alerts').textContent=reports.filter(x=>x.warning||x.error).map(x=>x.id+' · '+[x.warning,x.error].filter(Boolean).join(' · ')).join(' | ')
  matrix(workers,c.slots)
  $('#workers').innerHTML=workers.map(w=>'<div>Worker '+w.worker+'<strong>'+workerText(w)+'</strong></div>').join('')||'Nenhum worker ativo.'
  $('#reuse').textContent=fmt(sum('reused'))+' arquivos reutilizados neste ciclo · '+bytes(sum('saved'))+' mantidos sem substituição.'
  for(const [i,x] of reports.entries()){
    const state=x.error||x.warning?'Atenção':x.busy?'<em>Extraindo</em>':!x.total?'Fora do ciclo':x.done===x.total?'Concluído':'Na fila'
    let row=$('#reports tbody').rows[i]
    if(!row){
      row=$('#reports tbody').insertRow()
      row.innerHTML='<td><button><code>'+x.id+'</code> <span></span> ↗</button></td>'+'<td></td>'.repeat(6)
      row.querySelector('button').onclick=()=>{
        $('dialog').dataset.id=x.id
        detail()
        $('dialog').showModal()
      }
    }
    row.querySelector('button span').textContent=x.name
    row.dataset.report=x.id
    const scope=volumes?.get(x.id)||x
    const values=[kinds[x.kind],state,fmt(x.done||0)+' / '+fmt(x.total||0),fmt(scope.rows??'—'),fmt(x.reused||0),scope.latest?time(scope.latest):'—']
    values.forEach((v,j)=>{
      const cell=row.cells[j+1]
      if(cell.innerHTML!==v){
        cell.innerHTML=v
        if(!matchMedia('(prefers-reduced-motion:reduce)').matches)cell.animate([{color:'#69f6d6',transform:'translateY(-3px)'},{transform:'none'}],{duration:500})
      }
    })
  }
  if($('dialog').open)detail()
  filter()
}
function detail(){
  const x=data.reports.find(r=>r.id===Number($('dialog').dataset.id))
  $('#code').textContent='Relatório '+x.id
  $('#detailTitle').textContent=x.name
  const scope=volumes?.get(x.id)||x
  const lines=[['Retenção',kinds[x.kind]],['Tarefas concluídas',fmt(x.done||0)+' de '+fmt(x.total||0)],[volumes?'Linhas no intervalo':'Linhas',fmt(scope.rows||0)],['Volume na Bronze',bytes(scope.bytes||0)],['Arquivos reutilizados',fmt(x.reused||0)],['Volume mantido',bytes(x.saved||0)],['Falhas',x.failed||0]]
  $('#detail').innerHTML=lines.map(([name,value])=>'<p class="line">'+name+'<strong>'+value+'</strong></p>').join('')+data.workers.filter(w=>w.report===x.id).map(w=>'<p>Worker '+w.worker+' · '+workerText(w)+'</p>').join('')
}
async function storage(){
  if($('#refresh').disabled)return
  $('#refresh').disabled=true
  $('#metrics').textContent='Medindo arquivos…'
  try{
    const res=await fetch('/api/storage',{signal:AbortSignal.timeout(45000)})
    if(!res.ok)throw Error()
    const s=await res.json()
    $('#metrics').innerHTML=[['Bronze · '+fmt(s.files)+' arquivos',s.bronze],['Downloads temporários',s.temp],['PostgreSQL',s.database],['Auditoria local',s.audit],['Sem vínculo aparente',s.unlinked]].map(([name,n])=>'<div>'+name+'<strong>'+bytes(n)+'</strong></div>').join('')
  }catch{$('#metrics').textContent='Falha ao medir. Tente novamente.'}
  finally{$('#refresh').disabled=false}
}
$('#refresh').onclick=storage
const views=document.querySelectorAll('[data-view]')
for(const btn of views)btn.onclick=()=>{
  for(const b of views){
    $('#'+b.dataset.view).hidden=b!==btn
    b.setAttribute('aria-pressed',String(b===btn))
  }
  if(btn.dataset.view==='disk')storage()
}
let pending=null
async function update(action){
  if(loading){if(action&&!pending)pending=action;return}
  loading=true
  try{
    if(action){
      $('#scheduler').disabled=$('#toggle').disabled=true
      const result=await fetch('/api/control/'+action,{method:'POST',headers:{'X-Nexus':'desktop'}})
      if(!result.ok)throw Error()
    }
    const res=await fetch('/api/status',{cache:'no-store',signal:AbortSignal.timeout(8000)})
    if(!res.ok)throw Error()
    data=await res.json()
    draw(data)
    $('#scheduler').disabled=$('#toggle').disabled=false
  }catch{
    $('#notice').textContent='Não foi possível atualizar. Tentando reconectar…'
    $('#scheduler').disabled=$('#toggle').disabled=true
   }finally{
    loading=false
    if(pending){const next=pending;pending=null;update(next)}
  }
}
$('#toggle').onclick=()=>update(data.control.enabled?'pause':'resume')
$('#scheduler').onclick=()=>update(data.control.scheduled?'schedule-off':'schedule-on')
$('#retry').onclick=()=>update('retry')
update()
setInterval(()=>update(),5000)

function drawLanes(reports){
 const el=$('#lanes')
 if(el.childElementCount!==reports.length){
  el.innerHTML=reports.map((r,i)=>{
   const y=12+256*i/Math.max(1,reports.length-1)
   const d='M8 140 C135 140 184 '+y+' 350 '+y+' S565 '+(280-y)+' 692 '+y
   return '<g style="--lag:-'+i*.34+'s"><title></title><path d="'+d+'"/><path class="done" pathLength="100" d="'+d+'"/><path class="packet" d="'+d+'"/><circle cx="350" cy="'+y+'" r="4"/></g>'
  }).join('')
 }
 reports.forEach((r,i)=>{
  const lane=el.children[i]
  lane.classList.toggle('running',!!r.busy)
  lane.classList.toggle('issue',!!r.failed)
  lane.querySelector('title').textContent=r.id+' · '+r.name+' · '+(r.done||0)+' / '+(r.total||0)
  lane.querySelector('.done').style.strokeDasharray=(r.total?100*(r.done||0)/r.total:0)+' 100'
  lane.onclick=()=>$('#reports tbody').rows[i].querySelector('button').click()
 })
}
