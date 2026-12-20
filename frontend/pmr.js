(()=>{
const fields={regional:'Regional',segmento:'Segmento',status_cliente:'Status',motivo:'Motivo E5',canal:'Canal',gerente_nome:'Gerente',coordenador_nome:'Coordenador',executivo_nome:'Executivo'}
const terms={realizado:'Recebimento',venc:'Vencimento real',previsto:'Contratual'}
const content=$('#pmrResults'),form=$('#pmrFilters')
let params,client=null,index=0,order='',descending=true,saved,loaded=false
const period=d=>d.toISOString().slice(0,7)
function defaults(){
 const now=new Date().toLocaleDateString('sv-SE',{timeZone:'America/Sao_Paulo'})
 const first=new Date(now.slice(0,7)+'-01T00:00:00Z')
 const back=n=>period(new Date(Date.UTC(first.getUTCFullYear(),first.getUTCMonth()-n,1)))
 $('#pmrFrom').value=back(6)
 $('#pmrTo').value=back(1)
 $('#pmrSearch').value=''
 all('#pmrDims input').forEach(e=>e.checked=false)
}
function apply(){
 const start=$('#pmrFrom').value,end=$('#pmrTo').value
 if(!start||!end||end<start){$('#pmrApplied').textContent='Confira o intervalo de meses.';return}
 const filters={}
 for(const e of all('#pmrDims input:checked'))(filters[e.name]??=[]).push(e.value)
 params={start,end,filters,search:$('#pmrSearch').value.trim()}
 client=null;index=0;order='';descending=true
 render()
}
function rangeText(){
 return [brDate(params.start)+' a '+brDate(params.end),params.search,...Object.entries(params.filters).map(([k,v])=>fields[k]+' · '+v.join(', '))].filter(Boolean).join('   /   ')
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
const detailCols={nota:'NF / documento',parcela:'Parcela',dia:'Movimento',valor:'Valor E5',peso:'Recebido incluído',realizado:'Prazo',situacao:'Tratamento',cnpj:'CNPJ',codigo:'Cliente',loja:'Loja',filial:'Filial',serie:'Série',emissao:'Emissão NF',valor_titulo:'Valor título',contratado:'Venc. contratual',vencimento:'Venc. real',venc:'Prazo real',previsto:'Prazo contratado',atraso:'Atraso (dias)',tipo:'Tipo',motivo:'Motivo E5',regional:'Regional',segmento:'Segmento',gerente_nome:'Gerente',coordenador_nome:'Coordenador',executivo_nome:'Executivo'}
function display(k,v){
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
  const {history:h,products}=await api('pmr/title',{key})
  if(dialog.dataset.selected!==key)return
  const r=h[0]
  body.innerHTML='<h3>'+esc(r.nome)+' · '+esc(r.cnpj)+'</h3><p>Cliente '+esc(r.codigo)+' / '+esc(r.loja)+' · Filial '+esc(r.filial)+' · Série '+esc(r.serie)+' · Documento '+esc(r.documento)+' · Parcela '+esc(r.parcela||'Única')+'</p>'+
  '<p>Título '+money(r.valor_titulo)+' · Emissão '+brDate(r.titulo)+' · Contratual '+brDate(r.contratado)+' · Vencimento real '+brDate(r.vencimento)+'</p>'+
  '<h3>Histórico completo do título</h3><p>A situação indica elegibilidade. A média considera apenas o recorte aplicado.</p>'+
  table(['Data','Seq.','Tipo','Motivo','Valor E5','Prazo','Tratamento'],h.map(x=>[brDate(x.dia),esc(x.sequencia),esc(x.tipo),esc(x.motivo),money(x.valor),x.situacao==='Incluído'?days(x.dias):'—',esc(x.situacao)]),'Movimentos do título')+
  '<h3>Nota fiscal '+esc(r.nf||'—')+' · '+brDate(r.emissao)+' · '+money(r.valor_nf)+'</h3>'+
  (products.length?table(['Item','Código','Descrição · 152','Lote','Un.','Quantidade','Unitário calculado','Total'],products.map(x=>[esc(x.item),esc(x.codigo),esc(x.descricao||'Sem cadastro'),esc(x.lote),esc(x.unidade),fmt(x.quantidade),x.unitario==null?'—':x.unitario.toLocaleString('pt-BR',{maximumFractionDigits:8}),money(x.total)]),'Itens da nota'):'<p>Sem itens vinculados com segurança.</p>')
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
   $('#pmrDims').innerHTML=Object.entries(fields).map(([k,v])=>'<fieldset><legend>'+v+'</legend><div>'+opts[k].map(value=>'<label><input type="checkbox" name="'+k+'" value="'+esc(value)+'">'+esc(value)+'</label>').join('')+'</div></fieldset>').join('')
   loaded=true
  }
  const r=await api('pmr',{...params,client,page:index,sort:order,desc:descending})
  if(token!==serial)return
  const s=r.summary,impact=s.total/s.days
  $('#pmrExcel').disabled=!s.registros
  content.innerHTML=(client?'<button class="link" id="pmrBack">← Todos os clientes</button><h2>'+esc(client)+'</h2>':'')+
   '<div class="pmrMetrics">'+Object.entries(terms).map(([k,v],i)=>'<div><span class="c'+i+'">'+v+'</span><strong>'+days(s[k])+'</strong></div>').join('')+
   '<div><span>Recebido</span><strong>'+money(s.total)+'</strong></div></div>'+
   '<div class="line"><p>'+fmt(s.notas)+' NFs · '+fmt(s.movimentos)+' baixas incluídas · '+fmt(s.registros)+' movimentos · Gold '+when(r.updated*1000)+'</p><small>Prévia · dias corridos</small></div>'+
   '<details><summary>Critérios e exclusões</summary><p>Médias desde a emissão da NF, ponderadas pelo caixa recebido. Vencimento real usa a data ajustada do título e contratual usa a original. Consideramos apenas vínculos únicos. Status atual consolidado por CNPJ, com prioridade para inativo.</p>'+table(['Tratamento','Movimentos'],r.reasons.map(x=>[esc(x.situacao),fmt(x.n)]),'Critérios')+'</details>'+
   (s.movimentos?'<div class="impact">Capital de giro estimado · 1 dia <b>'+money(impact)+'</b> · 5 dias <b>'+money(impact*5)+'</b><p>Recebido dividido por '+s.days+' dias de calendário. Meses parciais podem reduzir a estimativa.</p></div>'+
   '<div class="series"><span>▮ Recebido em R$</span>'+Object.values(terms).map((v,i)=>'<span class="c'+i+'">● '+v+' (dias)</span>').join('')+'</div><div class="plots">'+chart('Evolução mensal',r.months,'months')+chart('Por regional',r.regions,'regions')+'</div>':'')+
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
