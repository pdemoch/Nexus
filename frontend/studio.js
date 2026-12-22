const $=s=>document.querySelector(s)
const all=s=>[...document.querySelectorAll(s)]
const fmt=n=>n==null?'—':Number(n).toLocaleString('pt-BR')
const bytes=n=>n==null?'—':fmt(+(n/1048576).toFixed(2))+' MiB'
const when=s=>s?new Date(s).toLocaleString('pt-BR',{timeZone:'America/Sao_Paulo',dateStyle:'short',timeStyle:'short'}):'—'
const esc=v=>String(v??'').replace(/[&<>"']/g,k=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[k]))
function cell(value,field){
 if(value==null||value==='')return '<span class="warm">—</span>'
 if(field.type==='DATE')return esc(brDate(value))
 if(field.type.startsWith('DECIMAL'))return esc(value.replace('.',','))
 return esc(value)
}
const table=(head,rows,label)=>'<div class="scroll" role="region" tabindex="0" aria-label="'+label+'"><table><thead><tr>'+head.map(h=>'<th>'+h+'</th>').join('')+'</tr></thead><tbody>'+rows.map(row=>'<tr>'+row.map(v=>'<td>'+v+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>'
const jump=(id,layer,text)=>'<button class="link" data-open="'+id+'" data-layer="'+layer+'">'+text+' ↗</button>'
const pages={financeiro:'Financeiro',inicio:'Visão geral',explorar:'Explorador',mapa:'Relações'}
let data,route,serial=0,page=0,sort=-1,desc=false,fieldMode=false,compare=false,selected=150
async function api(path,body){
  const res=await fetch('/api/engineering/'+path,{method:body?'POST':'GET',headers:{'X-Nexus':'desktop','Content-Type':'application/json'},body:body?JSON.stringify(body):null,cache:'no-store',signal:AbortSignal.timeout(180000)})
  if(!res.ok)throw Error()
  return res.json()
}
function error(){ $('#notice').textContent='Dados indisponíveis. Clique em Atualizar para tentar novamente.' }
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
const goldReports=[
 {id:'movimentos',name:'Movimentos financeiros',grain:'Todos os movimentos da Gold por data, inclusive ajustes e exclusões. A coluna situacao informa o tratamento.'},
 {id:'pmr',name:'PMR · Recebimentos',grain:'Uma linha por recebimento que entra no PMR. O intervalo considera a data da baixa.'},
 {id:'pmp',name:'PMP · Pagamentos',grain:'Uma linha por pagamento que entra no PMP. O intervalo considera a data da baixa.'}
]
let lastSource=150
async function explore(id,layer){
 const gold=layer==='gold'
 const options=gold?goldReports:data.reports
 if(!gold)lastSource=id
 interval=defaultInterval=null
 $('#dateRange').hidden=true
 $('#rangeInfo').hidden=true
 const seq=++serial
 resetSearch()
 $('#records').replaceChildren()
 $('#comparison').replaceChildren()
 $('#count').textContent='Buscando períodos…'
 $('#report').innerHTML=options.map(r=>'<option value="'+r.id+'">'+(gold?'':r.id+' · ')+esc(r.name)+'</option>').join('')
 $('#report').value=id
 $('#layer').value=gold||data.silver[id]?layer:'bronze'
 $('#layer').options[1].disabled=!data.silver[gold?lastSource:id]
 $('#compare').hidden=gold
 $('#compare').disabled=gold||!data.silver[id]
 compare=false
 $('#compare').setAttribute('aria-pressed','false')
 $('#grain').textContent=options.find(r=>r.id===id).grain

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
   const limit=gold?day(available[0].period):data.completedThrough||day(available[0].period)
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
 const layer=$('#layer').value,period=interval?.period,end=interval?.end
 const report=layer==='gold'?$('#report').value:Number($('#report').value)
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
$('#report').onchange=()=>{
 const id=$('#report').value,layer=$('#layer').value
 location.hash='explorar/'+id+'/'+(layer==='gold'||data.silver[id]?layer:'bronze')
}
$('#layer').onchange=()=>{
 const layer=$('#layer').value
 const current=$('#report').value
 const id=layer==='gold'?'movimentos':lastSource
 history.replaceState(null,'','#explorar/'+id+'/'+layer)
 if(String(id)!==current||!interval)explore(id,layer)
 else{resetSearch();records()}
}
$('#term').oninput=clearExport
$('#column').onchange=clearExport
$('#find').onsubmit=e=>{e.preventDefault();page=0;records()}
$('#prev').onclick=()=>{page--;records()}
$('#next').onclick=()=>{page++;records()}
$('#fields').onclick=()=>{fieldMode=!fieldMode;$('#fields').setAttribute('aria-pressed',fieldMode);records()}
$('#compare').onclick=()=>{compare=!compare;$('#compare').setAttribute('aria-pressed',compare);records()}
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
 const ids=data.reports.filter(r=>data.silver[r.id])
 if(!ids.some(r=>r.id===selected))selected=ids.find(r=>r.id===150)?.id||ids[0]?.id||150
 const extra=ids.filter(r=>!positions[r.id])
 extra.forEach((r,i)=>positions[r.id]=[120+(i%5)*190,650+Math.floor(i/5)*140])
 const custom=data.links.filter(l=>!positions[l.from]||!positions[l.to]).flatMap(l=>[l.from,l.to])
 for(const id of [...new Set(custom)]){
  if(positions[id])continue
  const i=extra.findIndex(r=>r.id===id)
  if(i<0)continue
  positions[id]=[120+(i%5)*190,650+Math.floor(i/5)*140]
 }
 $('#scene').style.height=Math.max(560,...ids.map(r=>positions[r.id][1]+68))+'px'
 $('#linkEditor').hidden=true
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
 (link?'<p>'+esc(link.left)+' → '+esc(link.right)+'</p>'+fmt(link.matched)+' de '+fmt(link.total)+' linhas de origem com vínculo'+(link.multiple!=null?' · '+fmt(link.multiple)+' com múltiplas linhas de destino':'')+(link.candidate?' · Hipótese em validação':''):'')+
 '<div class="actions">'+matches.map(l=>'<button data-path="'+data.links.indexOf(l)+'">'+(l.route||'')+' '+l.from+' → '+l.to+(l.from===591?' · '+(l.left==='g1_cod'?'Pai':'Componente'):'')+'</button>').join('')+(data.reports.some(r=>r.id===selected)?jump(selected,'silver','Explorar '+selected):'')+
 ($('#linkEditor').hidden?'<button id="createLink">＋ Criar conexão</button>':'')+'</div>'
 $('#createLink')?.addEventListener('click',()=>{editorStart(selected);$('#linkEditor').scrollIntoView({behavior:matchMedia('(prefers-reduced-motion:reduce)').matches?'instant':'smooth'})})
 all('[data-path]').forEach(b=>b.onclick=()=>{const g=$('[data-edge="'+b.dataset.path+'"]');g.onclick();g.focus({preventScroll:true})})
 $('#edges').innerHTML=matches.length?table(['Origem','Destino','Vínculos','Cobertura'],matches.map(l=>[jump(l.from,'silver',(l.candidate?'Hipótese · ':'')+l.from+' · '+esc(l.left)),jump(l.to,'silver',l.to+' · '+esc(l.right)),fmt(l.matched)+' / '+fmt(l.total),l.total?fmt(+(100*l.matched/l.total).toFixed(3))+'%':'—']),'Vínculos da tabela'):'<p>Sem vínculos publicados nesta camada.</p>'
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
 if(route==='explorar'&&layer==='gold')explore(goldReports.some(r=>r.id===id)?id:'movimentos','gold')
 else if(route==='explorar')explore(data.reports.some(r=>r.id===Number(id))?Number(id):150,layer==='silver'?'silver':'bronze')
 if(route==='mapa'){if(data.silver[id])selected=Number(id);map()}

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
const roundedDays=n=>Math.sign(n)*Math.round(Math.abs(n))||0
const days=n=>n==null?'—':fmt(roundedDays(n))+(Math.abs(roundedDays(n))===1?' dia':' dias')
function finance(){
 $('#pmrPanel').hidden=false
 window.renderFinance(location.hash==='#financeiro/pmp'?'PMP':'PMR')
}

window.onhashchange=show
document.addEventListener('DOMContentLoaded',load)
