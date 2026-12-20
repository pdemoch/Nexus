(()=>{
const fields={produtos:'Tipo de produto',filial:'Filial',especie:'Espécie do título',tipo:'Tipo de movimento',regional:'Regional',segmento:'Segmento',status_cliente:'Status',motivo:'Motivo E5',canal:'Canal',gerente_nome:'Gerente',coordenador_nome:'Coordenador',executivo_nome:'Executivo'}
const terms={realizado:'Recebimento',venc:'Vencimento real',previsto:'Contratual'}
const content=$('#pmrResults'),form=$('#pmrFilters')
let params,client=null,index=0,order='',descending=true,saved,loaded=false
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
 const check=(k,value)=>'<label><input type="checkbox" name="'+k+'" value="'+esc(value)+'" '+(k==='weight'&&cash.includes(value)?'checked':'')+'><span>'+esc(describe(k==='weight'?'tipo':k,value))+'</span></label>'
 root.innerHTML='<section class="rules"><h2>Quais movimentos entram na média?</h2><p>O valor da baixa na data recebida representa o caixa. Marque outros tipos para simular uma média com lançamentos adicionais. Movimentos desmarcados continuam no detalhe.</p><div class="weights">'+choices.map(t=>check('weight',t)).join('')+'</div><button type="button" id="cashOnly">Restaurar caixa</button> <button type="button" id="allWeights">Marcar todos disponíveis</button><p>Títulos com ES, E2 ou V2 ficam em revisão. Exigimos valor positivo e emissão de NF até a data do movimento.</p><h2>Quais registros analisar?</h2><p>Deixe um grupo vazio para ver todos. Tipo de produto seleciona a nota inteira se qualquer item corresponder. Cada movimento conta uma vez.</p></section>'+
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
 all('#pmrDims input[type=checkbox]').forEach(e=>e.checked=e.name==='weight'&&cash.includes(e.value))
}
function apply(){
 const start=$('#pmrFrom').value,end=$('#pmrTo').value
 if(!start||!end||end<start){$('#pmrApplied').textContent='Confira o intervalo de meses.';return}
 const filters={}
 for(const e of all('#pmrDims input:checked'))(filters[e.name]??=[]).push(e.value)
 const types=loaded?(filters.weight||[]):cash
 delete filters.weight
 if(!types.length){$('#pmrApplied').textContent='Escolha ao menos um tipo para a média.';$('#pmrExpand').focus();return}
 if(!$('#pmrDims').hidden)$('#pmrExpand').click()
 params={start,end,filters,types,search:$('#pmrSearch').value.trim()}
 client=null;index=0;order='';descending=true
 render()
}
function rangeText(){
 return [params.types.some(t=>!cash.includes(t))?'Simulação · pode incluir valores sem caixa':'PMR de caixa',params.types.join(' + '),brDate(params.start)+' a '+brDate(params.end),params.search,...Object.entries(params.filters).map(([k,v])=>fields[k]+' · '+v.map(t=>describe(k,t)).join(', '))].filter(Boolean).join('   /   ')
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
form.onreset=e=>{e.preventDefault();defaults();apply()}
$('#pmrExpand').onclick=()=>{
 const dims=$('#pmrDims')
 dims.hidden=!dims.hidden
 $('#pmrExpand').setAttribute('aria-expanded',!dims.hidden)
}
$('#pmrExcel').onclick=async e=>{
 const b=e.currentTarget
 b.disabled=true
 b.textContent='Gerando…'
 try{
  const res=await fetch('/api/engineering/pmr',{method:'POST',headers:{'X-Nexus':'desktop','Content-Type':'application/json'},body:JSON.stringify({...params,client,excel:true})})
  if(!res.ok)throw Error()
  const a=document.createElement('a')
  a.download='PMR-'+params.start+'-'+params.end+'.xlsx'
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
 const width=Math.max(450,groups.length*(key==='months'?69:51)),step=width/groups.length
 const max=Math.max(1,...groups.map(g=>Number(g.total)))
 const values=groups.flatMap(g=>Object.keys(terms).map(k=>g[k])).filter(v=>v!=null)
 const min=Math.min(0,...values),peak=Math.max(1,...values)
 const x=i=>(i+.5)*step,y=v=>184-154*(v-min)/(peak-min)
 const bars=groups.map((g,i)=>{
  const h=Number(g.total)*152/max
  return '<rect x="'+(x(i)-18)+'" y="'+(184-h)+'" width="36" height="'+h+'" rx="5" fill="url(#bar'+key+')"/>'
 }).join('')
 const lines=Object.keys(terms).map((k,n)=>{
  let points='',dots=''
  groups.forEach((g,i)=>{
   if(g[k]==null)return
   points+=(i&&groups[i-1][k]!=null?'L':'M')+x(i)+' '+y(g[k])+' '
   dots+='<circle cx="'+x(i)+'" cy="'+y(g[k])+'" r="4"/>'
  })
  return '<g class="curve c'+n+'"><path d="'+points+'" fill="none"/>'+dots+'</g>'
 }).join('')
 return '<article class="plot"><h2>'+title+'</h2><div class="plotScroll"><div style="min-width:'+width+'px"><div class="line scale"><span>'+money(max)+'</span><span>'+days(peak)+'</span></div><svg aria-hidden="true" preserveAspectRatio="none" viewBox="0 0 '+width+' 195"><defs><linearGradient id="bar'+key+'" x2="0" y2="1"><stop stop-color="#348699"/><stop offset="1" stop-color="#163449"/></linearGradient></defs>'+
 [30,81,132,184].map(v=>'<path stroke="#263b50" d="M0 '+v+'H'+width+'"/>').join('')+bars+lines+'</svg><div class="line scale"><span>R$ 0</span><span>'+days(min)+'</span></div><div class="plotLabels">'+groups.map((g,i)=>'<button data-'+key+'="'+i+'">'+esc(key==='months'?brDate(g.grupo):g.grupo)+'</button>').join('')+'</div></div></div><p id="read'+key+'"></p></article>'
}
const listCols={cliente:'Razão social',codigos:'Códigos',segmentos:'Segmento',movimentos:'Baixas',total:'Recebido',...terms}
const detailCols={nota:'NF / documento',parcela:'Parcela',dia:'Movimento',valor:'Valor E5',peso:'Recebido incluído',realizado:'Prazo',situacao:'Decisão na média',especie:'Espécie',produtos:'Tipos de produto',cnpj:'CNPJ',codigo:'Cliente',loja:'Loja',filial:'Filial',serie:'Série',emissao:'Emissão NF',valor_titulo:'Valor título',contratado:'Venc. contratual',vencimento:'Venc. real',venc:'Prazo real',previsto:'Prazo contratado',atraso:'Atraso (dias)',tipo:'Tipo',motivo:'Motivo E5',regional:'Regional',segmento:'Segmento',gerente_nome:'Gerente',coordenador_nome:'Coordenador',executivo_nome:'Executivo'}
function display(k,v){
 if(k==='produtos'&&v)return esc(v.split('|').map(t=>describe(k,t)).join(', '))
 if(labels[k])return esc(describe(k,v))
 if(k==='parcela'&&!v)return 'Única'
 if(v==null)return '—'
 if(['valor','total','valor_titulo','peso'].includes(k))return money(v)
 if(['emissao','dia','vencimento','contratado'].includes(k))return brDate(v)
 return Object.hasOwn(terms,k)?measure(v):esc(v)
}
function grid(items){
 const cols=client?detailCols:listCols
 const heads=Object.entries(cols).map(([k,v])=>'<button data-pmrsort="'+k+'">'+v+(k===order?(descending?' ↓':' ↑'):' ↕')+'</button>')
 return table(heads,items.map((r,i)=>Object.keys(cols).map((k,j)=>j?display(k,r[k]):'<button class="link" data-openpmr="'+i+'">'+esc(r[k])+' ↗</button>')),client?'Movimentos':'Clientes')
}
async function detail(key){
 const dialog=$('#titleDialog'),body=$('#titleHistory')
 dialog.dataset.selected=key
 dialog.showModal()
 body.textContent='Consultando nota e baixas…'
 try{
  const {history:h,products}=await api('pmr/title',{key,query:{...params,client}})
  if(dialog.dataset.selected!==key)return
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
  dialog.scrollTop=0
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
  const r=await api('pmr',{...params,client,page:index,sort:order,desc:descending})
  if(token!==serial)return
  const s=r.summary,impact=s.total/s.days,simulation=params.types.some(t=>!cash.includes(t))
  terms.realizado=simulation?'Prazo simulado':'Recebimento'
  listCols.realizado=terms.realizado
  listCols.total=simulation?'Base simulada':'Recebido'
  detailCols.peso='Peso na média'
  $('#pmrExcel').disabled=!s.registros
  content.innerHTML=(client?'<button class="link" id="pmrBack">← Todos os clientes</button><h2>'+esc(client)+'</h2>':'')+
   '<div class="pmrMetrics">'+Object.entries(terms).map(([k,v],i)=>'<div><span class="c'+i+'">'+v+'</span><strong>'+days(s[k])+'</strong></div>').join('')+
   '<div><span>'+listCols.total+'</span><strong>'+money(s.total)+'</strong></div></div>'+
   '<div class="line"><p>'+fmt(s.notas)+' NFs · '+fmt(s.movimentos)+' lançamentos incluídos · '+fmt(s.registros)+' movimentos · Gold '+when(r.updated*1000)+'</p><small>Prévia · dias corridos</small></div>'+
   '<details><summary>Critérios e exclusões</summary><p>Médias desde a emissão da NF, ponderadas pelo valor de cada movimento incluído. Vencimento real usa a data ajustada do título e contratual usa a original. Consideramos apenas vínculos únicos. Status atual consolidado por CNPJ, com prioridade para inativo.</p>'+table(['Decisão na média','Movimentos'],r.reasons.map(x=>[esc(x.situacao),fmt(x.n)]),'Critérios')+'</details>'+
   (s.movimentos?(simulation?'<p>Simulação com tipos adicionais. A soma pode incluir lançamentos sem entrada de dinheiro.</p>':'<div class="impact">Capital de giro estimado · 1 dia <b>'+money(impact)+'</b> · 5 dias <b>'+money(impact*5)+'</b><p>Recebido dividido por '+s.days+' dias de calendário. Meses parciais podem reduzir a estimativa.</p></div>')+
   '<div class="series"><span>▮ '+listCols.total+' em R$</span>'+Object.values(terms).map((v,i)=>'<span class="c'+i+'">● '+v+' (dias)</span>').join('')+'</div><div class="plots">'+chart('Evolução mensal',r.months,'months')+chart('Por regional',r.regions,'regions')+'</div>':'')+
   '<div class="line"><h2>'+(client?'Notas e baixas':'Ranking por razão social')+'</h2><p><span class="low">Até 30 dias</span> · <span class="mid">Mais de 30 até 60</span> · <span class="high">Acima de 60</span></p></div>'+
   (r.items.length?grid(r.items):'<p role="status">Sem movimentos para os filtros selecionados.</p>')+
   '<div class="line"><button id="pPrev">← Anterior</button><span>Página '+(index+1)+'</span><button id="pNext">Próxima →</button></div>'
  for(const key of ['months','regions']){
   const buttons=all('[data-'+key+']')
   buttons.forEach((b,i)=>{
    b.onfocus=b.onmouseenter=b.onclick=()=>{
     const g=r[key][i]
     $('#read'+key).textContent=(key==='months'?brDate(g.grupo):g.grupo)+' · '+money(g.total)+' · '+Object.keys(terms).map(k=>days(g[k])).join(' / ')
     buttons.forEach(x=>x.setAttribute('aria-pressed',x===b))
    }
   })
   if(buttons.length){
    const svg=buttons[0].closest('article').querySelector('svg')
    const choose=e=>{
      const bounds=svg.getBoundingClientRect()
      const pos=Math.floor((e.clientX-bounds.left)*buttons.length/bounds.width)
      buttons[pos]?.onclick()
    }
    svg.onpointermove=choose
    svg.onclick=choose
    buttons.at(-1).onclick()
   }
  }
  const again=()=>{render().then(()=>$('#pmrResults .line h2')?.scrollIntoView({block:'start'}))}
  $('#pPrev').disabled=!index
  $('#pNext').disabled=!r.more
  $('#pPrev').onclick=()=>{index--;again()}
  $('#pNext').onclick=()=>{index++;again()}
  all('[data-pmrsort]').forEach(b=>b.onclick=()=>{
    descending=order===b.dataset.pmrsort?!descending:false
    order=b.dataset.pmrsort;index=0;again()
  })
  all('[data-openpmr]').forEach(b=>b.onclick=()=>{
   const row=r.items[+b.dataset.openpmr]
   if(client)return detail(row.chave)
   saved={index,order,descending};client=row.cliente;index=0;order='';descending=true
   render();content.scrollIntoView()
  })
  if(client)$('#pmrBack').onclick=()=>{client=null;({index,order,descending}=saved);again()}
 }catch(e){if(token===serial)content.innerHTML='<p role="alert">Falha ao consultar o PMR. Confira o período e tente novamente.</p>'}
}
window.renderPMR=()=>{if(!params){defaults();apply()}else render()}
})()
