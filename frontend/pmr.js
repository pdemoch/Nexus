(()=>{
const fields={produtos:'Tipo de produto',filial:'Filial',especie:'Espécie do título',tipo:'Tipo de movimento',regional:'Regional',segmento:'Segmento',status_cliente:'Status',motivo:'Motivo E5',canal:'Canal',gerente_nome:'Gerente',coordenador_nome:'Coordenador',executivo_nome:'Executivo'}
const terms={realizado:'Recebimento',venc:'Vencimento real',previsto:'Contratual'}
const content=$('#pmrResults'),form=$('#pmrFilters')
let params,index=0,order='',descending=true,loaded=false
const modes={cash:'Financeiro',custom:'Liquidação',original:'Original'}
const liquidation=['VL','BL','CP','DC']
const period=d=>d.toISOString().slice(0,7)
const cash=['VL','BL']
const labels={
 tipo:{VL:'Baixa com entrada de caixa',BL:'Baixa em lote',CP:'Compensação',BA:'Baixa sem caixa',DC:'Desconto',JR:'Juros',MT:'Multa',RA:'Recebimento antecipado',ES:'Estorno de baixa',E2:'Estorno em carteira descontada',V2:'Baixa em carteira descontada',M2:'Multa em carteira descontada',J2:'Juros em carteira descontada',D2:'Desconto em carteira descontada'},
 motivo:{CMP:'Compensação',NOR:'Normal',DEV:'Devolução',NCC:'Nota de crédito do cliente',ANT:'Antecipação'},
 especie:{NF:'Nota fiscal',BOL:'Boleto',RA:'Recebimento antecipado',NCC:'Nota de crédito do cliente',FT:'Fatura'},
 produtos:{PA:'Produto acabado',MP:'Matéria-prima',EM:'Embalagem',PP:'Produto em processo',SV:'Serviço',ME:'Material de embalagem'}
}
function describe(k,v){
 if(!v||!labels[k]||v==='Sem cadastro')return v||'—'
 const label=localStorage.getItem('pmr.label.'+k+'.'+v)||labels[k][v]||'Descrição pendente'
 return v+' · '+label
}
function criteria(opts){
 const root=$('#pmrDims')
 const choices=[...new Set([...cash,...opts.tipo])].filter(t=>!['ES','E2','V2','Sem cadastro'].includes(t))
 const check=(k,value)=>'<label><input type="checkbox" name="'+k+'" value="'+esc(value)+'" '+(k==='weight'&&liquidation.includes(value)?'checked':'')+'><span>'+esc(describe(k==='weight'?'tipo':k,value))+'</span></label>'
 root.innerHTML='<section class="rules"><h2>Quais movimentos entram em Liquidação?</h2><p>O valor da baixa na data recebida representa o caixa. Marque outros tipos para simular uma média com lançamentos adicionais. Movimentos desmarcados continuam no detalhe.</p><div class="weights">'+choices.map(t=>check('weight',t)).join('')+'</div><button type="button" id="cashOnly">Restaurar caixa</button> <button type="button" id="allWeights">Marcar todos disponíveis</button><p>Em Financeiro e Liquidação, títulos com ES, E2 ou V2 ficam em revisão. Exigimos valor positivo e emissão de NF até a data do movimento.</p><h2>Quais registros analisar?</h2><p>Deixe um grupo vazio para ver todos. Tipo de produto seleciona a nota inteira se qualquer item corresponder. Cada movimento conta uma vez.</p></section>'+
 Object.entries(fields).map(([k,v])=>'<fieldset><legend>'+v+'</legend><div>'+opts[k].map(value=>check(k,value)).join('')+'</div></fieldset>').join('')+
 '<details class="rules"><summary>Editar descrições neste navegador</summary><div class="weights">'+Object.keys(labels).flatMap(k=>opts[k].filter(v=>v!=='Sem cadastro').map(v=>'<label>'+fields[k]+' · '+esc(v)+'<input type="text" maxlength="70" data-key="'+k+'" data-code="'+esc(v)+'" placeholder="'+esc(labels[k][v]||'Descrição pendente')+'" value="'+esc(localStorage.getItem('pmr.label.'+k+'.'+v)||'')+'"></label>')).join('')+'</div></details><button class="rules">Gerar PMR</button>'
 for(const el of all('#pmrDims [data-key]'))el.onchange=()=>{
  const {key,code}=el.dataset
  localStorage.setItem('pmr.label.'+key+'.'+code,el.value.trim())
  for(const box of all('#pmrDims input[type=checkbox]'))if((box.name===key||box.name==='weight'&&key==='tipo')&&box.value===code)box.nextElementSibling.textContent=describe(key,code)
 }
 for(const id of ['cashOnly','allWeights'])$('#'+id).onclick=()=>{
  all('#pmrDims [name=weight]').forEach(e=>e.checked=id==='allWeights'||cash.includes(e.value))
  form.dispatchEvent(new Event('input'))
 }
}
form.addEventListener('input',()=>{$('#pmrApplied').textContent='Alterações pendentes. Gere o PMR para atualizar o painel e o Excel.';$('#pmrExcel').disabled=true})
function defaults(){
 const now=new Date().toLocaleDateString('sv-SE',{timeZone:'America/Sao_Paulo'})
 const first=new Date(now.slice(0,7)+'-01T00:00:00Z')
 const back=n=>period(new Date(Date.UTC(first.getUTCFullYear(),first.getUTCMonth()-n,1)))
 $('#pmrFrom').value=back(6)
 $('#pmrTo').value=back(1)
 $('#pmrSearch').value=''
 all('#pmrDims input[type=checkbox]').forEach(e=>e.checked=e.name==='weight'&&liquidation.includes(e.value))
}
function apply(){
 const start=$('#pmrFrom').value,end=$('#pmrTo').value
 if(!start||!end||end<start){$('#pmrApplied').textContent='Confira o intervalo de meses.';return}
 const filters={}
 for(const e of all('#pmrDims input:checked'))(filters[e.name]??=[]).push(e.value)
 const types=loaded?(filters.weight||[]):[...liquidation]
 delete filters.weight
 if(!types.length){$('#pmrApplied').textContent='Escolha ao menos um tipo para a média.';$('#pmrExpand').focus();return}
 if(!$('#pmrDims').hidden)$('#pmrExpand').click()
 params={start,end,filters,types,mode:params&&[...types].sort().join()!==[...params.types].sort().join()?'custom':params?.mode||'cash',search:$('#pmrSearch').value.trim()}
 index=0;order='';descending=true
 render()
}
function rangeText(){
 return [modes[params.mode],params.mode==='custom'?params.types.join(' + '):'',brDate(params.start)+' a '+brDate(params.end),params.search,...Object.entries(params.filters).map(([k,v])=>fields[k]+' · '+v.map(t=>describe(k,t)).join(', '))].filter(Boolean).join('   /   ')
}
let lookupTimer
$('#pmrSearch').oninput=()=>{
 clearTimeout(lookupTimer)
 const term=$('#pmrSearch').value.trim()
 $('#pmrNames').replaceChildren()
 if(term.length<3)return
 lookupTimer=setTimeout(async()=>{
  try{
    const found=await api('pmr/clients',{term})
    if($('#pmrSearch').value.trim()===term)$('#pmrNames').replaceChildren(...found.map(c=>new Option(c.cnpj||c.nome,c.nome)))
  }catch{ /* Pesquisa livre permanece disponível. */ }
 },320)
}
form.onsubmit=e=>{e.preventDefault();apply()}
form.onreset=e=>{e.preventDefault();params=null;defaults();apply()}
$('#pmrExpand').onclick=()=>{
 const dims=$('#pmrDims')
 dims.hidden=!dims.hidden
 $('#pmrExpand').setAttribute('aria-expanded',!dims.hidden)
}
$('#pmrExcel').onclick=e=>exportSheet(e,null)
async function exportSheet(e,client){
 const b=e.currentTarget
 b.disabled=true
 b.textContent='Gerando…'
 try{
  const res=await fetch('/api/engineering/pmr',{method:'POST',headers:{'X-Nexus':'desktop','Content-Type':'application/json'},body:JSON.stringify({...params,client,excel:true})})
  if(!res.ok)throw Error()
  const a=document.createElement('a')
  a.download='PMR-'+modes[params.mode]+'-'+params.start+'-'+params.end+'.xlsx'
  a.href=URL.createObjectURL(await res.blob())
  a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),60000)
 }catch{$('#pmrApplied').textContent='Falha ao exportar. Tente novamente.'}
 finally{b.disabled=false;b.textContent='↓ Excel'}
}
function measure(v){
 return v==null?'—':'<span class="band '+(v<=30?'low':v<=60?'mid':'high')+'">'+days(v)+'</span>'
}
function chart(title,groups,key){
 if(!groups.length)return ''
 const monthly=key==='months'
 const name=g=>monthly?brDate(g.grupo):g.grupo
 const peak=Math.max(1,...groups.map(g=>g.realizado))
 const width=Math.max(420,groups.length*75)
 const step=width/groups.length
 const floor=Math.max(0,Math.min(...groups.map(g=>g.realizado))-3)
 const points=groups.map((g,i)=>[(i+.5)*step,166-132*(g.realizado-floor)/(peak-floor+2)])
 const path=points.map(([x,y],i)=>i?'C'+(x-step/2)+' '+points[i-1][1]+' '+(x-step/2)+' '+y+' '+x+' '+y:'M'+x+' '+y).join(' ')
 const line=monthly?'<svg aria-hidden="true" viewBox="0 0 '+width+' 184" preserveAspectRatio="none"><defs><linearGradient id="pmrFade" x2="0" y2="1"><stop stop-color="#62ead1" stop-opacity=".32"/><stop offset="1" stop-color="#62ead1" stop-opacity="0"/></linearGradient></defs>'+
 [35,105,174].map(y=>'<path d="M0 '+y+'H'+width+'" stroke="#234251"/>').join('')+
 '<path d="'+path+'V184H'+step/2+'Z" fill="url(#pmrFade)"/><path d="'+path+'" stroke="#74f7d7" stroke-width="3" fill="none"/>'+
 points.map(([x,y])=>'<circle cx="'+x+'" cy="'+y+'" r="4" fill="#74f7d7"/>').join('')+'</svg>':''
 const bars=groups.map((g,i)=>{
  const info=[name(g),money(g.total),...Object.entries(terms).map(([k,v])=>v+' '+days(g[k]))].join(', ')
  return '<button aria-label="'+esc(info)+'" data-'+key+'="'+i+'"><span>'+esc(name(g))+'</span>'+
  (monthly?'':'<i><u style="width:'+100*g.realizado/peak+'%"></u></i>')+
  '<b style="top:'+points[i][1]/184*180+'px">'+fmt(+g.realizado.toFixed(1))+' d</b></button>'
 }).join('')
 return '<article class="plot"><h2>'+title+'</h2><div class="plotScroll"><div class="'+(monthly?'trend':'regions')+'" style="'+(monthly?'min-width:'+width+'px':'')+'">'+line+bars+'</div></div></article>'
}
function bindCharts(r){
 const tip=$('#pmrTip')
 for(const key of ['months','regions']){
  all('[data-'+key+']').forEach((button,i)=>{
   const g=r[key][i]
   const hide=()=>tip.hidden=true
   const show=e=>{
    tip.innerHTML='<strong>'+esc(key==='months'?brDate(g.grupo):g.grupo)+'</strong>'+
    Object.entries(terms).map(([k,v])=>'<div>'+v+'<b>'+days(g[k])+'</b></div>').join('')+
    '<div>'+fmt(g.movimentos)+' mov.<b>'+money(g.total)+'</b></div>'
    tip.hidden=false
    const rect=button.getBoundingClientRect(),x=e.clientX||rect.left,y=e.clientY||rect.top
    tip.style.left=Math.max(4,Math.min(innerWidth-tip.offsetWidth-8,x+16))+'px'
    tip.style.top=Math.max(4,y+tip.offsetHeight+18>innerHeight?y-tip.offsetHeight-10:y+14)+'px'
   }
   button.onpointermove=button.onpointerenter=button.onfocus=button.onclick=show
   button.onpointerleave=button.onblur=hide
   button.onkeydown=e=>{if(e.key==='Escape')hide()}
  })
 }
}
const listCols={cliente:'Razão social',codigos:'Códigos',segmentos:'Segmento',movimentos:'Baixas',total:'Recebido',...terms}
const detailCols={nota:'NF / documento',parcela:'Parcela',dia:'Movimento',valor:'Valor E5',peso:'Peso na média',realizado:'Prazo',situacao:'Decisão na média',especie:'Espécie',produtos:'Tipos de produto',cnpj:'CNPJ',codigo:'Cliente',loja:'Loja',filial:'Filial',serie:'Série',emissao:'Emissão NF',valor_titulo:'Valor título',contratado:'Venc. contratual',vencimento:'Venc. real',venc:'Prazo real',previsto:'Prazo contratado',atraso:'Atraso (dias)',tipo:'Tipo',motivo:'Motivo E5',regional:'Regional',segmento:'Segmento',gerente_nome:'Gerente',coordenador_nome:'Coordenador',executivo_nome:'Executivo'}
function display(k,v){
 if(k==='produtos'&&v)return esc(v.split('|').map(t=>describe(k,t)).join(', '))
 if(labels[k])return esc(describe(k,v))
 if(k==='parcela'&&!v)return 'Única'
 if(v==null)return '—'
 if(['valor','total','valor_titulo','peso'].includes(k))return money(v)
 if(['emissao','dia','vencimento','contratado'].includes(k))return brDate(v)
 return Object.hasOwn(terms,k)?measure(v):esc(v)
}
function expand(b){
 const row=b.closest('tr')
 if(b.getAttribute('aria-expanded')==='true'){
  b.setAttribute('aria-expanded','false')
  row.nextElementSibling.remove()
  return
 }
 b.setAttribute('aria-expanded','true')
 const tr=document.createElement('tr'),cell=tr.insertCell(),body=document.createElement('div')
 tr.className='expanded'
 cell.colSpan=row.cells.length
 body.className='inset'
 cell.append(body)
 row.after(tr)
 body.onkeydown=e=>{
  if(e.key==='Escape'){e.stopPropagation();expand(b);b.focus()}
 }
 return body
}
async function movements(body,client,page=0,sort='',desc=true){
 body.innerHTML='<p role="status">Buscando movimentos…</p>'
 try{
  const r=await api('pmr',{...params,client,page,sort,desc})
  if(!body.isConnected)return
  body.innerHTML='<h3>'+esc(client)+' · '+fmt(r.summary.registros)+' movimentos</h3><button data-export>↓ Excel do cliente</button>'+grid(r.items,true,sort,desc)+
   '<div class="line"><button data-prev>Anterior</button><span>Página '+(page+1)+'</span><button data-next>Próxima</button></div>'
  body.querySelector('[data-export]').onclick=e=>exportSheet(e,client)
  const prev=body.querySelector('[data-prev]'),next=body.querySelector('[data-next]')
  prev.disabled=!page;next.disabled=!r.more
  prev.onclick=()=>movements(body,client,page-1,sort,desc)
  next.onclick=()=>movements(body,client,page+1,sort,desc)
  body.querySelectorAll('[data-pmrsort]').forEach(b=>b.onclick=()=>movements(body,client,0,b.dataset.pmrsort,b.dataset.pmrsort===sort?!desc:true))
  body.querySelectorAll('[data-openpmr]').forEach(b=>b.onclick=()=>{
   const region=expand(b)
   if(region)detail(r.items[+b.dataset.openpmr].chave,region,client)
  })
 }catch{body.innerHTML='<p role="alert">Falha ao buscar movimentos. Reabra a linha para tentar novamente.</p>'}
}
function grid(items,client=false,sorted=order,down=descending){
 const cols=client?detailCols:listCols
 const heads=Object.entries(cols).map(([k,v])=>'<button data-pmrsort="'+k+'">'+v+(k===sorted?(down?' ↓':' ↑'):' ↕')+'</button>')
 return table(heads,items.map((r,i)=>Object.keys(cols).map((k,j)=>j?display(k,r[k]):'<button class="link" aria-expanded="false" data-openpmr="'+i+'">'+esc(r[k])+'</button>')),client?'Movimentos':'Clientes')
}
async function detail(key,body,client){
 body.textContent='Consultando nota e baixas…'
 try{
  const {history:h,products}=await api('pmr/title',{key,query:{...params,client}})
  if(!body.isConnected)return
  const r=h[0]
  const sum=rows=>rows.reduce((a,x)=>a+Math.round(Number(x.valor)*100),0)/100
  const vl=sum(h.filter(x=>cash.includes(x.tipo)&&x.motivo!=='CMP'))
  const cp=sum(h.filter(x=>x.tipo==='CP'||x.tipo==='BA'&&x.motivo==='CMP'))
  const dc=sum(h.filter(x=>x.tipo==='DC'))
  const included=sum(h.filter(x=>x.peso!=null))
  const balance=r.valor_titulo-vl-cp-dc
  const breakdown='<h3>Histórico completo do título</h3><p>Baixas VL/BL '+money(vl)+' · Compensações CP e BA/CMP '+money(cp)+' · Descontos DC '+money(dc)+'</p>'+
   (r.revisar?'<p>Título em revisão por estorno ou carteira descontada. Valores brutos antes de reversões.</p>':r.valor_titulo!=null?'<p>Diferença a conferir '+money(balance)+' · Título menos os três grupos acima. Outros lançamentos podem existir. Essa diferença não comprova saldo em aberto.</p>':'')+
   '<p>O desconto informado na baixa é uma referência. Somamos apenas o lançamento DC no resumo de descontos, sem descontá-lo novamente do valor recebido.</p>'+
   '<h3>'+money(included)+' na média · '+brDate(params.start)+' a '+brDate(params.end)+'</h3>'
  body.innerHTML='<h3>'+esc(r.nome)+' · '+esc(r.cnpj)+'</h3><p>Cliente '+esc(r.codigo)+' / '+esc(r.loja)+' · Filial '+esc(r.filial)+' · Série '+esc(r.serie)+' · Documento '+esc(r.documento)+' · Parcela '+esc(r.parcela||'Única')+'</p>'+
  '<p>Título '+money(r.valor_titulo)+' · Emissão '+brDate(r.titulo)+' · Contratual '+brDate(r.contratado)+' · Vencimento real '+brDate(r.vencimento)+'</p>'+
  breakdown+
  table(['Data','Seq.','Tipo','Motivo','Valor do movimento','Desconto informado','Peso na média','Dias desde NF','Decisão na média'],h.map(x=>[brDate(x.dia),esc(x.sequencia),display('tipo',x.tipo),display('motivo',x.motivo),money(x.valor),Number(x.desconto_informado)?money(x.desconto_informado):'—',display('peso',x.peso),days(x.dias),esc(x.situacao)]),'Movimentos do título')+
  '<h3>Nota fiscal '+esc(r.nf||'—')+' · '+brDate(r.emissao)+' · '+money(r.valor_nf)+'</h3>'+
  (products.length?table(['Item','Código','Descrição · 152','Tipo','Lote','Un.','Quantidade','Unitário calculado','Total'],products.map(x=>[esc(x.item),esc(x.codigo),esc(x.descricao||'Sem cadastro'),display('produtos',x.produto),esc(x.lote),esc(x.unidade),fmt(x.quantidade),x.unitario==null?'—':x.unitario.toLocaleString('pt-BR',{maximumFractionDigits:8}),money(x.total)]),'Itens da nota'):'<p>Sem itens vinculados com segurança.</p>')

 }catch{body.textContent='Não foi possível abrir o documento.'}
}
async function render(){
 const token=++serial
 $('#pmrExcel').disabled=true
 $('#pmrApplied').textContent=rangeText()
 content.innerHTML='<p role="status">Calculando os prazos…</p>'
 try{
  if(!loaded){
   const opts=await api('pmr/options')
   if(token!==serial)return
   criteria(opts)
   loaded=true
  }
  const r=await api('pmr',{...params,page:index,sort:order,desc:descending})
  if(token!==serial)return
  const s=r.summary,impact=s.total/s.days,simulation=params.mode!=='cash'
  terms.realizado=simulation?'Prazo simulado':'Recebimento'
  listCols.realizado=terms.realizado
  listCols.total=simulation?'Base simulada':'Recebido'
  detailCols.peso='Peso na média'
  $('#pmrExcel').disabled=!s.registros
  content.innerHTML='<div class="pmrModes" role="group" aria-label="Cenário de cálculo">'+Object.entries(modes).map(([k,v])=>'<button data-mode="'+k+'" aria-pressed="'+(params.mode===k)+'">'+v+'<strong>'+days(r.comparison[k])+'</strong></button>').join('')+'</div>'+
   '<p class="policy">'+({cash:'Entradas de caixa · VL e BL',custom:'Simulação de liquidação · '+esc(params.types.map(t=>describe('tipo',t)).join(', ')),original:'Simulação das regras históricas sobre a base fiscal atual · inclui movimentos sem caixa e limita prazos negativos a zero.'})[params.mode]+'</p>'+
   '<div class="pmrMetrics">'+Object.entries({delta:'Diferença vs. contrato',venc:terms.venc,previsto:terms.previsto}).map(([k,v],i)=>'<div><span class="c'+i+'">'+v+'</span><strong>'+days(k==='delta'?(s.previsto==null||s.realizado==null?null:s.realizado-s.previsto):s[k])+'</strong></div>').join('')+
   '<div><span>'+listCols.total+'</span><strong>'+money(s.total)+'</strong></div></div>'+
   '<div class="line"><p>'+fmt(s.notas)+' NFs · '+fmt(s.movimentos)+' lançamentos incluídos · '+fmt(s.registros)+' movimentos · Gold '+when(r.updated*1000)+'</p><small>Prévia · dias corridos</small></div>'+
   '<details><summary>Critérios e exclusões</summary><p>Médias desde a emissão da NF, ponderadas pelo valor de cada movimento incluído. Vencimento real usa a data ajustada do título e contratual usa a original. Consideramos apenas vínculos únicos. Status atual consolidado por CNPJ, com prioridade para inativo.</p>'+table(['Decisão na média','Movimentos'],r.reasons.map(x=>[esc(x.situacao),fmt(x.n)]),'Critérios')+'</details>'+
   (s.movimentos?'<div class="plots">'+chart('Prazo por mês',r.months,'months')+chart('Prazo por regional',r.regions.sort((a,b)=>b.realizado-a.realizado),'regions')+'</div><div id="pmrTip" hidden></div>'+
   (simulation?'':'<details><summary>Capital de giro estimado</summary><p>1 dia · '+money(impact)+' / 5 dias · '+money(impact*5)+' · Recebido dividido por '+s.days+' dias de calendário.</p></details>'):'')+
   '<div class="line"><h2>'+'Ranking por razão social'+'</h2><p><span class="low">Até 30 dias</span> · <span class="mid">Mais de 30 até 60</span> · <span class="high">Acima de 60</span></p></div>'+
   (r.items.length?grid(r.items):'<p role="status">Sem movimentos para os filtros selecionados.</p>')+
   '<div class="line"><button id="pPrev">← Anterior</button><span>Página '+(index+1)+'</span><button id="pNext">Próxima →</button></div>'
  if(s.movimentos)bindCharts(r)
  all('[data-mode]').forEach(b=>b.onclick=()=>{
   params.mode=b.dataset.mode;index=0
   render().then(()=>content.querySelector('[aria-pressed=true]')?.focus({preventScroll:true}))
  })
  const again=()=>{
   const before=content.querySelector('[data-pmrsort]').getBoundingClientRect().top
   render().then(()=>{
    const header=content.querySelector('[data-pmrsort]')
    if(header)window.scrollBy(0,header.getBoundingClientRect().top-before)
   })
  }
  $('#pPrev').disabled=!index
  $('#pNext').disabled=!r.more
  $('#pPrev').onclick=()=>{index--;again()}
  $('#pNext').onclick=()=>{index++;again()}
  all('[data-pmrsort]').forEach(b=>b.onclick=()=>{
    descending=order===b.dataset.pmrsort?!descending:false
    order=b.dataset.pmrsort;index=0;again()
  })
  all('[data-openpmr]').forEach(b=>b.onclick=()=>{
   const body=expand(b)
   if(body)movements(body,r.items[+b.dataset.openpmr].cliente)
  })
 }catch(e){if(token===serial)content.innerHTML='<p role="alert">Falha ao consultar o PMR. Confira o período e tente novamente.</p>'}
}
window.renderPMR=()=>{if(!params){defaults();apply()}else render()}
})()
