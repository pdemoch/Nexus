const $=s=>document.querySelector(s)
const all=s=>[...document.querySelectorAll(s)]
const fmt=n=>n==null?'—':Number(n).toLocaleString('pt-BR')
const bytes=n=>n==null?'—':fmt(+(n/1048576).toFixed(2))+' MiB'
const when=s=>s?new Date(s).toLocaleString('pt-BR',{timeZone:'America/Sao_Paulo',dateStyle:'short',timeStyle:'short'}):'—'
const esc=v=>String(v??'').replace(/[&<>"']/g,k=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[k]))
function cell(value,field){
 if(value==null||value==='')return '<span class="warm">—</span>'
 if(field.type.startsWith('DECIMAL'))return esc(value.replace('.',','))
 return esc(value)
}
const table=(head,rows,label)=>'<div class="scroll" role="region" tabindex="0" aria-label="'+label+'"><table><thead><tr>'+head.map(h=>'<th>'+h+'</th>').join('')+'</tr></thead><tbody>'+rows.map(row=>'<tr>'+row.map(v=>'<td>'+v+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>'
const jump=(id,layer,text)=>'<button class="link" data-open="'+id+'" data-layer="'+layer+'">'+text+' ↗</button>'
const pages={financeiro:'Financeiro',inicio:'Visão geral',explorar:'Explorador',mapa:'Relações',qualidade:'Qualidade'}
let data,route,serial=0,page=0,sort=-1,desc=false,fieldMode=false,compare=false,selected=150
async function api(path,body){
  const res=await fetch('/api/engineering/'+path,{method:body?'POST':'GET',headers:{'X-Nexus':'desktop','Content-Type':'application/json'},body:body?JSON.stringify(body):null,cache:'no-store',signal:AbortSignal.timeout(180000)})
  if(!res.ok)throw Error()
  return res.json()
}
function error(){ $('#notice').textContent='Dados indisponíveis. Clique em Atualizar para tentar novamente.' }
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
 '<div class="totals"><div><h2>Bronze</h2><strong>'+fmt(bronze)+'</strong><p>linhas de origem · '+bytes(size)+'</p></div><div><h2>Silver</h2><strong>'+fmt(published)+'</strong><p>linhas publicadas · '+bytes(data.silverBytes)+'</p></div></div>'+
 (bronze||active?'<svg aria-hidden="true" viewBox="0 -45 1000 350" preserveAspectRatio="none"><defs><linearGradient id="riverColor"><stop stop-color="#ffae76"/><stop offset=".32" stop-color="#f2a5ff"/><stop offset=".64" stop-color="#77aaff"/><stop offset="1" stop-color="#61ffe1"/></linearGradient></defs>'+paths+'</svg>':'<p>Sem dados na Bronze.</p>')+
 '<div class="line"><label>Destacar fluxo <select id="stream"><option value="">Todas as fontes</option>'+sources.map(r=>'<option value="'+r.id+'">'+r.id+' · '+esc(r.name)+'</option>').join('')+'</select></label><span id="streamInfo" role="status"></span></div><p id="streamActivity"></p></article>'+
 '<div class="macro"><a href="#qualidade"><strong>'+silver.length+' / '+sources.length+'</strong>Fontes na Silver ↗</a><a href="#mapa"><strong>'+fmt(data.links.length)+'</strong>Relações mapeadas ↗</a><a href="#qualidade"><strong>'+fmt(data.links.filter(l=>l.candidate).length)+'</strong>Hipóteses em análise ↗</a><a href="#financeiro"><strong>PMR</strong>Painel Financeiro ↗</a></div>'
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
document.addEventListener('click',e=>{
 const btn=e.target.closest('[data-open]')
 if(!btn)return
 location.hash='explorar/'+btn.dataset.open+'/'+btn.dataset.layer
})
let exportArgs,downloading=false
function clearExport(){
 exportArgs=null
 $('#excel').disabled=true
 if(!downloading)$('#downloadStatus').textContent=''
}
$('#excel').onclick=async()=>{
 if(!exportArgs||downloading)return
 const arg=exportArgs
 downloading=true
 $('#excel').disabled=true
 $('#downloadStatus').textContent='Preparando planilha…'
 try{
   const response=await fetch('/api/engineering/excel',{method:'POST',headers:{'X-Nexus':'desktop','Content-Type':'application/json'},body:JSON.stringify(arg)})
   if(!response.ok)throw Error()
   const url=URL.createObjectURL(await response.blob())
   const link=document.createElement('a')
   link.href=url
   link.download=['Nexus',arg.report,arg.layer,arg.period+(arg.end?'-a-'+arg.end:'')].join('-')+'.xlsx'
   link.click()
   setTimeout(()=>URL.revokeObjectURL(url),60000)
   $('#downloadStatus').textContent='Download iniciado · '+arg.report
 }catch{$('#downloadStatus').textContent='Falha ao exportar. Tente novamente.'}
 finally{downloading=false;$('#excel').disabled=!exportArgs}
}
function resetSearch(){
 clearExport()
 page=0;sort=-1;desc=false
 $('#term').value=''
 $('#column').innerHTML='<option value="-1">Todos os campos</option>'
}
let interval=null,defaultInterval=null
function applyInterval(value){
 interval=value
 $('#startDate').value=value.period
 $('#endDate').value=value.end
 $('#endDate').min=value.period
 $('#rangeInfo').hidden=true
 resetSearch()
 records()
}
$('#startDate').oninput=()=>{$('#endDate').min=$('#startDate').value}
$('#dateRange').oninput=()=>{
 clearExport()
 $('#rangeInfo').hidden=false
 $('#rangeInfo').textContent='Aplique o intervalo para atualizar os resultados.'
}
$('#dateRange').onsubmit=e=>{
 e.preventDefault()
 applyInterval({period:$('#startDate').value,end:$('#endDate').value})
}
$('#dateRange').onreset=e=>{
 e.preventDefault()
 if(defaultInterval)applyInterval(defaultInterval)
}
$('#analysisToggle').onclick=()=>{
 const tools=$('#analysisTools')
 tools.hidden=!tools.hidden
 $('#analysisToggle').setAttribute('aria-expanded',!tools.hidden)
}
async function explore(id,layer){
 interval=defaultInterval=null
 $('#dateRange').hidden=true
 $('#rangeInfo').hidden=true
 const seq=++serial
 resetSearch()
 $('#records').replaceChildren()
 $('#comparison').replaceChildren()
 $('#count').textContent='Buscando períodos…'
 $('#report').innerHTML=data.reports.map(r=>'<option value="'+r.id+'">'+r.id+' · '+esc(r.name)+'</option>').join('')
 $('#report').value=id
 $('#layer').value=data.silver[id]?layer:'bronze'
 $('#layer').options[1].disabled=!data.silver[id]
 $('#compare').disabled=!data.silver[id]
 compare=false
 $('#compare').setAttribute('aria-pressed','false')
 $('#grain').textContent=data.reports.find(r=>r.id===id).grain

 try{
   const available=await api('periods/'+id)
   if(seq!==serial)return
   if(!available.length){await records();return}
   if(available[0].period==='current'){
     interval={period:'current'}
     await records()
     return
   }
   const day=s=>s.length===7?s+'-01':s
   const limit=data.completedThrough||day(available[0].period)
   const last=available.find(p=>day(p.period)<=limit)||available[0]
   const end=last.period.length===7&&last.period===limit.slice(0,7)?limit:day(last.period)
   defaultInterval={period:end.slice(0,7)+'-01',end}
   $('#dateRange').hidden=false
   applyInterval(defaultInterval)
 }catch{if(seq===serial){error();$('#count').textContent='Sem períodos disponíveis.'}}
}
async function records(){
 const seq=++serial
 clearExport()
 const report=Number($('#report').value),layer=$('#layer').value,period=interval?.period,end=interval?.end
 $('#records').replaceChildren()
 $('#comparison').replaceChildren()
 $('#prev').disabled=$('#next').disabled=true
 $('#notice').textContent=''
 $('#count').textContent=period?'Consultando…':'Sem partições disponíveis.'
 if(!period)return
 const arg={report,layer,period,end,page,sort,desc,query:$('#term').value.trim(),column:Number($('#column').value)}
 try{
   const [res,other,clean]=await Promise.all([api('page',arg),compare?api('page',{report,period,end,layer:layer==='silver'?'bronze':'silver'}):null,compare&&arg.query?api('page',{report,period,end,layer}):null])
   if(seq!==serial)return
   if(res.total){exportArgs=arg;$('#excel').disabled=downloading}
   if(other){
     const pair=layer==='bronze'?[clean||res,other]:[other,clean||res]
     const cols=pair.map(v=>new Map(v.fields.map(f=>[f.name,f])))
     const names=[...new Set(cols.flatMap(m=>[...m.keys()]))]
     const rows=names.map(name=>[esc(name),...cols.flatMap(m=>{
       const f=m.get(name)
       return f?[esc(f.type),fmt(f.blank)]:['—','—']
     })])
     $('#comparison').innerHTML=pair.map((v,i)=>'<article class="panel"><small>'+(i?'Silver':'Bronze')+'</small><h2>'+fmt(v.total)+' linhas</h2><p>'+v.fields.length+' campos de leitura · '+(i?'Transformação local':'Origem Gobi')+'</p></article>').join('')+
       '<details><summary>Comparar campos do período inteiro</summary><p>A Bronze é lida como texto para preservar códigos. A posição no arquivo é indicada por ordinality. O traço indica campo ausente.</p>'+table(['Campo','Bronze','Vazios','Silver','Vazios'],rows,'Comparação por campo')+'</details>'
   }
   $('#column').innerHTML='<option value="-1">Todos os campos</option>'+res.fields.map((f,i)=>'<option value="'+i+'">'+esc(f.name)+'</option>').join('')
   $('#column').value=arg.column
   if(fieldMode){
     $('#records').innerHTML=res.fields.length?table(['Campo','Descrição','Tipo de leitura','Vazios no filtro'],res.fields.map(f=>[esc(f.name),esc(f.label),esc(f.type),fmt(f.blank)]),'Campos e tipos'):'<p>Referência sem campos.</p>'
   }else if(res.rows.length){
     const head=res.fields.map((f,i)=>'<button data-sort="'+i+'" title="'+esc(f.type)+'">'+esc(f.name)+(sort===i?(desc?' ↓':' ↑'):' ↕')+'</button>')
     $('#records').innerHTML=table(head,res.rows.map(row=>row.map((v,i)=>cell(v,res.fields[i]))),'Registros')
     all('[data-sort]').forEach(b=>b.onclick=()=>{const i=Number(b.dataset.sort);desc=i===sort?!desc:false;sort=i;page=0;records()})
   }else $('#records').innerHTML='<p>Nenhum registro encontrado para esta seleção.</p>'
   $('#count').textContent=fmt(res.total)+' registros'+(res.total&&!fieldMode?' · Página '+(page+1)+' de '+fmt(Math.ceil(res.total/25)):'')
   $('#prev').disabled=fieldMode||page===0
   $('#next').disabled=fieldMode||(page+1)*25>=res.total
 }catch{if(seq===serial){error();$('#count').textContent='Consulta interrompida.'}}
}
$('#report').onchange=()=>{location.hash='explorar/'+$('#report').value+'/'+(data.silver[$('#report').value]?$('#layer').value:'bronze')}

$('#layer').onchange=()=>{history.replaceState(null,'','#explorar/'+$('#report').value+'/'+$('#layer').value);resetSearch();records()}
$('#term').oninput=clearExport
$('#column').onchange=clearExport
$('#find').onsubmit=e=>{e.preventDefault();page=0;records()}
$('#prev').onclick=()=>{page--;records()}
$('#next').onclick=()=>{page++;records()}
$('#fields').onclick=()=>{fieldMode=!fieldMode;$('#fields').setAttribute('aria-pressed',fieldMode);records()}
$('#compare').onclick=()=>{compare=!compare;$('#compare').setAttribute('aria-pressed',compare);records()}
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
 const q=data.quality
 const sales=[['IDs repetidos preservados',q.repeated],['Gerente na coordenação',q.manager],['Sem coordenador',q.noCoordinator],['Sem executivo',q.noExecutive],['Bonificações',q.bonus]]
 $('#validation').innerHTML='<div class="line"><h2>Reconciliação das fontes</h2><a class="link" href="#mapa">Investigar relações ↗</a></div><p>O traço indica verificação indisponível. A Silver mantém o último produto por código no 152.</p>'+table(['Relatório','Bronze','Silver','Diferença','Datas inválidas','Relações / hipóteses','Resultado'],list,'Reconciliação')+
 '<details><summary>150 · Regras de pedidos e vendas</summary>'+table(['Regra','Total'],sales.map(([label,n])=>[label,fmt(n)]),'Vendas')+'</details>'
}
let scale=1,x=0,y=0,drag
const canvas=$('#canvas')
function move(){
 $('#scene').style.transform='translate(-50%,-50%) translate('+x+'px,'+y+'px) scale('+scale+')'
 $('#reset').textContent=Math.round(scale*100)+'%'
}
function reset(){x=y=0;scale=Math.min(1,canvas.clientWidth/1100,canvas.clientHeight/$('#scene').offsetHeight);move()}
$('#reset').onclick=reset
$('#plus').onclick=()=>{scale=Math.min(1.8,scale+.15);move()}
$('#minus').onclick=()=>{scale=Math.max(.35,scale-.15);move()}
canvas.onpointerdown=e=>{if(!e.target.closest('button,[data-edge]')){drag=[e.clientX-x,e.clientY-y];canvas.setPointerCapture(e.pointerId)}}
canvas.onpointermove=e=>{if(drag){x=e.clientX-drag[0];y=e.clientY-drag[1];move()}}
canvas.onlostpointercapture=()=>drag=null
canvas.onkeydown=e=>{
 const delta={ArrowUp:[0,-25],ArrowDown:[0,25],ArrowLeft:[-25,0],ArrowRight:[25,0]}[e.key]
 if(delta){e.preventDefault();x+=delta[0];y+=delta[1];move()}
}
// Stable positions keep the same paths in view as the selection changes.
const positions={
  152:[325,273],591:[95,90],624:[85,240],625:[100,402],619:[246,478],
  630:[266,60],617:[420,65],629:[415,492],150:[523,180],188:[670,65],
  611:[726,193],595:[563,318],596:[750,325],589:[560,475],614:[812,427],
  590:[983,462],592:[979,215]
}
let chosen=-1
const titleFor=id=>data.reports.find(r=>r.id===id)?.name||String(id)
function wire(l,i){
 const [a,b]=positions[l.from], [c,d]=positions[l.to]
 const bend=l.from===591?(l.left==='g1_cod'?48:-48):l.from===592&&l.to===614?-40:l.from===590&&l.to===589?-96:(i%2?1:-1)*Math.min(98,Math.hypot(c-a,d-b)*.26)
 const dx=c-a,dy=d-b,len=Math.hypot(dx,dy)||1
 const arc=k=>'M'+a+' '+b+' Q'+[(a+c)/2-k*dy/len,(b+d)/2+k*dx/len,c,d].join(' ')
 const path=arc(bend)
 const strands=[-2,-1,1,2].map(n=>'<path class="filament" style="animation-delay:-'+(i+n*.3)+'s" d="'+arc(bend+n*len*.044)+'"/>').join('')
 const label=(l.route||'')+' '+l.from+' '+l.left+' para '+l.to+' '+l.right
 return '<g role="button" tabindex="0" data-edge="'+i+'" aria-label="'+esc(label)+'">'+strands+'<path class="hit" d="'+path+'"/><path class="strand" d="'+path+'"/><circle class="signal" r="3" style="offset-path:path(\''+path+'\');animation-delay:-'+(i*.71)+'s;animation-duration:'+(3+i%5*.65)+'s"/></g>'
}
function map(){
 const ids=data.reports.filter(r=>data.silver[r.id]&&positions[r.id])
 $('#center').innerHTML=ids.map(r=>'<option value="'+r.id+'">'+r.id+' · '+esc(r.name)+'</option>').join('')
 $('#scene').innerHTML='<svg aria-label="Caminhos"><defs><linearGradient id="flux" x2="1" y2=".3"><stop stop-color="#6ceaff"/><stop offset=".55" stop-color="#a2a4ff"/><stop offset="1" stop-color="#eeafff"/></linearGradient></defs>'+data.links.map(wire).join('')+'</svg>'+ids.map(r=>{
   const [left,top]=positions[r.id]
   const rows=data.silver[r.id].rows
   const halo=5+63*Math.cbrt(rows/Math.max(1,...ids.map(x=>data.silver[x.id].rows)))
   return '<button class="node" title="'+fmt(rows)+' linhas na Silver" style="--halo:'+halo+'px;--hue:'+Math.round(175+left/10)+';--delay:-'+(left%11)+'s;left:'+left+'px;top:'+top+'px" data-node="'+r.id+'">'+r.id+'<span>'+esc(r.name)+'</span></button>'
 }).join('')
 all('[data-node]').forEach(b=>b.onclick=()=>selectNode(Number(b.dataset.node)))
 all('[data-edge]').forEach(g=>{
   g.onclick=()=>{chosen=Number(g.dataset.edge);selected=data.links[chosen].from;edges()}
   g.onkeydown=e=>{if(['Enter',' '].includes(e.key)){e.preventDefault();g.onclick()}}
 })
 chosen=-1
 reset();edges()
}
function selectNode(id){selected=id;chosen=-1;edges()}
$('#center').onchange=()=>selectNode(Number($('#center').value))
new ResizeObserver(()=>{if(canvas.clientWidth)reset()}).observe(canvas)
function edges(){
 $('#center').value=selected
 const related=new Set([selected])
 const matches=data.links.filter((l,i)=>{
   const active=chosen===-1?(l.from===selected||l.to===selected):chosen===i
   const g=$('[data-edge="'+i+'"]')
   g.setAttribute('aria-pressed',active)
   if(active){related.add(l.from);related.add(l.to)}
   return active
 })
 all('[data-node]').forEach(b=>{
   b.setAttribute('aria-pressed',Number(b.dataset.node)===selected)
   b.classList.toggle('related',related.has(Number(b.dataset.node)))
 })
 const h=data.materializations?.[591]?.hierarchy
 const detail=h&&selected===591?'<p>Estrutura em '+h.day+' · '+fmt(h.parents)+' pais · '+fmt(h.intermediate)+' componentes também são pais · '+(h.cycles?'Ciclo detectado':'até '+h.depth+' ligações sucessivas · sem ciclos')+'</p>':''
 const link=data.links[chosen]
 $('#inspect').innerHTML='<strong>'+ (link?((link.route||'Vínculo')+' · '+titleFor(link.from)+' → '+titleFor(link.to)):selected+' · '+titleFor(selected)+' · '+fmt(data.silver[selected]?.rows)+' linhas · '+(100*(data.silver[selected]?.rows||0)/Math.max(1,Object.values(data.silver).reduce((n,r)=>n+r.rows,0))).toLocaleString('pt-BR',{maximumFractionDigits:3})+'% da Silver')+'</strong>'+detail+
 (link?'<p>'+esc(link.left)+' → '+esc(link.right)+'</p>'+fmt(link.matched)+' de '+fmt(link.total)+' linhas de origem com vínculo'+(link.multiple!=null?' · '+fmt(link.multiple)+' com múltiplas linhas de destino · Documento sem zeros iniciais':'')+(link.candidate?' · Hipótese em validação':''):'')+
 '<div class="actions">'+matches.map(l=>'<button data-path="'+data.links.indexOf(l)+'">'+(l.route||'')+' '+l.from+' → '+l.to+(l.from===591?' · '+(l.left==='g1_cod'?'Pai':'Componente'):'')+'</button>').join('')+jump(selected,'silver','Explorar '+selected)+'</div>'
 all('[data-path]').forEach(b=>b.onclick=()=>{const g=$('[data-edge="'+b.dataset.path+'"]');g.onclick();g.focus({preventScroll:true})})
 $('#edges').innerHTML=matches.length?table(['Origem','Destino','Vínculos','Cobertura'],matches.map(l=>[jump(l.from,'silver',(l.candidate?'Hipótese · ':'')+l.from+' · '+l.left),jump(l.to,'silver',l.to+' · '+l.right),fmt(l.matched)+' / '+fmt(l.total),l.total?fmt(+(100*l.matched/l.total).toFixed(3))+'%':'—']),'Vínculos da tabela'):'<p>Sem vínculos publicados nesta camada.</p>'
}
function show(){
 if(!data)return
 ++serial
 const [key,id,layer]=location.hash.slice(1).split('/')
 route=Object.hasOwn(pages,key)?key:'inicio'
 $('#notice').textContent=''
 for(const name of Object.keys(pages))$('#'+name).hidden=name!==route
 const financial=route==='financeiro'
 const pmp=financial&&id==='pmp'
 const active=financial?'#financeiro/'+(pmp?'pmp':'pmr'):'#'+route
 all('#steps a,.finNav').forEach(a=>a.hash===active?a.setAttribute('aria-current','page'):a.removeAttribute('aria-current'))
 const title=financial?(pmp?'PMP · Prazo médio de pagamento':'PMR · Prazo médio de recebimento'):pages[route]
 $('#stamp').hidden=financial
 $('h1').textContent=title
 document.title='Nexus · '+title
 if(route==='financeiro')finance()
 if(route==='inicio')home()
 if(route==='explorar')explore(data.reports.some(r=>r.id===Number(id))?Number(id):150,layer==='silver'?'silver':'bronze')
 if(route==='mapa')map()
 if(route==='qualidade')quality()
 window.scrollTo(0,0)
}
async function load(){
 $('#reload').disabled=true
 try{
   data=await api('overview')
   $('#stamp').textContent='Consulta · '+when(Date.now())
   show()
 }catch{error()}finally{$('#reload').disabled=false}
}
$('#reload').onclick=()=>route==='explorar'&&interval?records():load()
const money=n=>n==null?'—':Number(n).toLocaleString('pt-BR',{style:'currency',currency:'BRL'})
const brDate=d=>d?d.split('-').reverse().join('/'):'—'
const days=n=>n==null?'—':fmt(+Number(n).toFixed(2))+' dias'
let party=null,finPage=0
async function finance(){
 const pmr=location.hash!=='#financeiro/pmp'
 $('#finFilter').hidden=pmr
 $('#pmrPanel').hidden=!pmr
 for(const el of all('#payMonth,#paySearch,#finFilter button,#finResults'))el.hidden=pmr
 if(pmr){await window.renderPMR();return}
 const token=++serial,kind='PMP'
 const out=$('#finResults')
 out.innerHTML='<p role="status">Consultando a Gold…</p>'
 try{
   const result=await api('finance',{route:kind,month:$('#month').value||null,page:finPage,search:$('#finTerm').value.trim(),code:party?.codigo,store:party?.loja})
   if(token!==serial)return
   $('#month').value=result.month
   const {summary:s,items,reasons}=result
   const label=kind==='PMR'?'Clientes':'Fornecedores'
   const rows=items.map((r,i)=>{
     const button=text=>'<button class="link" data-fin="'+i+'">'+esc(text)+' ↗</button>'
     return party?[button(r.documento+' / '+(r.parcela||'Única')),brDate(r.emissao),brDate(r.dia),esc(r.tipo),money(r.valor),r.situacao==='Incluído'?days(r.dias):'—',esc(r.situacao)]:
     [button(r.nome||r.codigo),esc(r.codigo),esc(r.loja),fmt(r.movimentos),money(r.total),days(r.prazo)]
   })
   const columns=party?['Documento / parcela','Emissão NF','Movimento','Tipo','Valor registrado','Prazo','Tratamento']:[label,'Código','Loja','Baixas incluídas','Valor incluído',kind]
   out.innerHTML='<div class="finHero"><div><small>'+kind+' · prévia</small><strong>'+days(s.prazo)+'</strong></div><div><p>Valor incluído</p><b>'+money(s.total)+'</b></div><div><p>Baixas incluídas</p><b>'+fmt(s.movimentos)+'</b></div></div>'+
    '<p>Da emissão da nota ao movimento de caixa, em dias corridos, ponderados pelo valor. '+(kind==='PMP'?'Somente PA, ME, MP, EM e PP. Notas mistas aguardam identificação dos itens pagos.':'Recebimentos sem nota ficam fora da média.')+'</p>'+
    '<details><summary>Conferir inclusão e exclusões · '+when(result.updated*1000)+'</summary><p>Somente vínculos com título único nesta rota. Compensações, estornos e movimentos sem caixa ficam fora. Títulos com possível estorno ou carteira descontada aguardam confirmação.</p>'+table(['Tratamento','Movimentos'],reasons.map(r=>[esc(r.situacao),fmt(r.n)]),'Regras do período')+'</details>'+
    (party?'<button class="link" id="backParty">← '+label+'</button><h2>'+esc(party.nome||party.codigo)+' · Loja '+esc(party.loja)+'</h2>':'')+
    (items.length?table(columns,rows,label):'<p role="status">Nenhum movimento encontrado.</p>')+
    '<div class="line"><button id="finPrev">← Anterior</button><span>Página '+(finPage+1)+'</span><button id="finNext">Próxima →</button></div>'
   if(party)$('#backParty').onclick=()=>{party=null;finPage=0;finance()}
   $('#finPrev').disabled=!finPage
   $('#finNext').disabled=!result.more
   $('#finPrev').onclick=()=>{finPage--;finance()}
   $('#finNext').onclick=()=>{finPage++;finance()}
   all('[data-fin]').forEach(b=>b.onclick=()=>{
     const r=items[Number(b.dataset.fin)]
     if(!party){party=r;finPage=0;finance()}
     else historyTitle(r.chave,kind)
   })
 }catch{if(token===serial)out.innerHTML='<p role="alert">Gold indisponível. Tente atualizar em instantes.</p>'}
}
async function historyTitle(key,kind){
 const dialog=$('#titleDialog'),body=$('#titleHistory')
 dialog.dataset.selected=key
 dialog.showModal()
 body.textContent='Buscando histórico…'
 try{
   const {history:h}=await api('finance',{route:kind,key})
   if(dialog.dataset.selected!==key)return
   const r=h[0]
   body.innerHTML='<h3>'+esc(r.filial)+' · '+esc(r.serie)+' / '+esc(r.documento)+' · Parcela '+esc(r.parcela||'Única')+'</h3><p>Emissão da NF '+brDate(r.emissao)+' · Título '+brDate(r.titulo)+' · Vencimento '+brDate(r.vencimento)+'</p><p>Histórico completo do título. A média mensal usa somente os movimentos incluídos no mês selecionado.</p>'+
     table(['Data','Seq.','Tipo','Motivo','Valor registrado','Dias','Tratamento'],h.map(x=>[brDate(x.dia),esc(x.sequencia),esc(x.tipo),esc(x.motivo),money(x.valor),x.situacao==='Incluído'?fmt(x.dias):'—',esc(x.situacao)]),'Baixas do título')
 }catch{body.textContent='Histórico indisponível.'}
}
$('#finFilter').onsubmit=e=>{e.preventDefault();party=null;finPage=0;finance()}

$('#month').onchange=()=>{party=null;finPage=0;finance()}

window.onhashchange=show
load()
