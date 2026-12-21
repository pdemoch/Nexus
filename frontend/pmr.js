(()=>{
const terms={realizado:'PMR',venc:'Vencimento real',previsto:'Contratual'}
const content=$('#pmrResults'),form=$('#pmrFilters')
let params,index=0,order='',descending=true
const period=d=>d.toISOString().slice(0,7)
const cash=['VL','BL']
const labels={
 tipo:{PA:'Inclusão de pagamento antecipado',CM:'Correção monetária',VL:'Baixa com entrada de caixa',BL:'Baixa em lote',CP:'Compensação',BA:'Baixa sem caixa',DC:'Desconto',JR:'Juros',MT:'Multa',RA:'Recebimento antecipado',ES:'Estorno de baixa',E2:'Estorno em carteira descontada',V2:'Baixa em carteira descontada',M2:'Multa em carteira descontada',J2:'Juros em carteira descontada',D2:'Desconto em carteira descontada'},
 motivo:{FAT:'Geração de fatura',DEB:'Débito em conta corrente',DAC:'Dação em pagamento',CEC:'Compensação entre carteiras',STP:'Substituição de título provisório',AGL:'Aglutinação de impostos',LIQ:'Liquidação',CDD:'Cessão de direitos',CMP:'Compensação',NOR:'Normal',DEV:'Devolução',NCC:'Nota de crédito do cliente',ANT:'Antecipação'},
 especie:{NDF:'Nota de débito ao fornecedor',PA:'Pagamento antecipado',PR:'Título provisório',TX:'Imposto',ISS:'Imposto sobre serviços',INS:'INSS',IRF:'Imposto de renda retido',EMP:'Empréstimo',FOL:'Folha de pagamento',RC:'Recibo',RDV:'Relatório de despesas de viagem','R$':'Dinheiro',NF:'Nota fiscal',BOL:'Boleto',RA:'Recebimento antecipado',NCC:'Nota de crédito do cliente',FT:'Fatura'},
 produtos:{SI:'Serviço de industrialização',PA:'Produto acabado',MP:'Matéria-prima',EM:'Embalagem',PP:'Produto em processo',SV:'Serviço',ME:'Mercadoria para revenda',SP:'Subproduto',PI:'Produto intermediário',AI:'Ativo imobilizado',MC:'Material de uso e consumo',OI:'Outros insumos',MO:'Mão de obra',KT:'Kit'}
}
function describe(k,v){
 if(pay&&k==='tipo'&&v==='BL')return 'BL · Pagamento em lote'
 if(pay&&k==='tipo'&&v==='VL')return 'VL · Pagamento com saída de caixa'
 if(!v||!labels[k]||v==='Sem cadastro')return v||'—'
 const source={tipo:'Tipo de movimento SE5',motivo:'Motivo de baixa',especie:'Espécie de título',produtos:'Tipo de material'}
 const label=labels[k][v]||localStorage.getItem('pmr.label.'+k+'.'+v)||source[k]+' · confirmar no cadastro Protheus'
 return v+' · '+label
}
form.addEventListener('input',()=>{$('#pmrApplied').textContent='Alterações pendentes. Gere o '+metric+' para atualizar o painel e o Excel.';$('#pmrExcel').disabled=true})
const regional=$('#pmrRegional')
const selection=()=>all('#pmrRegions input:checked').map(el=>el.value)
function regionLabel(){
 const selected=selection()
 regional.querySelector('summary').textContent=selected.length>1?selected.length+' '+labelsUI.groups:selected.length?selected[0].replaceAll('|',' + '):labelsUI.all
 $('#pmrNames').replaceChildren()
}
function regionOptions(options,selected=selection()){
 $('#pmrRegions').innerHTML=[...new Set([...options,...selected])].map(v=>'<label><input type="checkbox" value="'+esc(v)+'" '+(selected.includes(v)?'checked':'')+'>'+esc(dimension(v))+'</label>').join('')
 regionLabel()
}
regional.onchange=regionLabel
$('#pmrAllRegions').onclick=()=>{
 all('#pmrRegions input').forEach(el=>el.checked=false)
 regionLabel()
 form.dispatchEvent(new Event('input'))
}
document.addEventListener('click',e=>{if(!regional.contains(e.target))regional.open=false})
regional.onkeydown=e=>{if(e.key==='Escape'){regional.open=false;regional.querySelector('summary').focus()}}
function defaults(){
 const now=new Date().toLocaleDateString('sv-SE',{timeZone:'America/Sao_Paulo'})
 const first=new Date(now.slice(0,7)+'-01T00:00:00Z')
 const back=n=>period(new Date(Date.UTC(first.getUTCFullYear(),first.getUTCMonth()-n,1)))
 $('#pmrFrom').value=back(6)
 $('#pmrTo').value=back(1)
 $('#pmrSearch').value=''
 all('#pmrRegions input').forEach(el=>el.checked=false)
 regionLabel()

}
function apply(){
 const start=$('#pmrFrom').value,end=$('#pmrTo').value
 if(!start||!end||end<start){$('#pmrApplied').textContent='Confira o intervalo de meses.';return}
 regional.open=false
 params={start,end,filters:{regional:selection()},search:$('#pmrSearch').value.trim()}
 index=0;order='';descending=true
 render()
}
function rangeText(){
 return [brDate(params.start)+' a '+brDate(params.end),params.filters.regional.map(dimension).join(', ')||labelsUI.all,params.search].filter(Boolean).join(' · ')
}
let lookupTimer
$('#pmrSearch').oninput=()=>{
 clearTimeout(lookupTimer)
 const term=$('#pmrSearch').value.trim()
 $('#pmrNames').replaceChildren()
 if(term.length<3)return
 lookupTimer=setTimeout(async()=>{
  try{
    const found=await api(labelsUI.api+'/clients',{term,regions:selection(),start:$('#pmrFrom').value,end:$('#pmrTo').value})
    if($('#pmrSearch').value.trim()===term)$('#pmrNames').replaceChildren(...found.map(c=>new Option(c.cnpj||c.nome,c.nome)))
  }catch{ /* Pesquisa livre permanece disponível. */ }
 },320)
}
form.onsubmit=e=>{e.preventDefault();apply()}
form.onreset=e=>{e.preventDefault();params=null;defaults();apply()}
$('#pmrExcel').onclick=e=>exportSheet(e,null)
async function exportSheet(e,client){
 const b=e.currentTarget
 b.disabled=true
 b.textContent='Gerando…'
 try{
  const res=await fetch('/api/engineering/'+labelsUI.api,{method:'POST',headers:{'X-Nexus':'desktop','Content-Type':'application/json'},body:JSON.stringify({...params,client,excel:true})})
  if(!res.ok)throw Error()
  const a=document.createElement('a')
  a.download=metric+'-'+params.start+'-'+params.end+'.xlsx'
  a.href=URL.createObjectURL(await res.blob())
  a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),60000)
 }catch{$('#pmrApplied').textContent='Falha ao exportar. Tente novamente.'}
 finally{b.disabled=false;b.textContent='↓ Excel'}
}
function measure(v){
 return v==null?'—':'<span class="band '+(v<=30?'low':v<=60?'mid':'high')+'">'+days(v)+'</span>'
}
function monthSeries(rows){
 const found=new Map(rows.map(g=>[g.grupo,g]))
 const out=[]
 for(let m=params.start;m<=params.end;){
  out.push(found.get(m)||{grupo:m,realizado:null,movimentos:0})
  if(m===params.end)break
  const [y,n]=m.split('-').map(Number)
  m=n===12?(y+1)+'-01':y+'-'+String(n+1).padStart(2,'0')
 }
 return out
}
const seriesNames={volume:'Recebido (R$)',realizado:'PMR',venc:'Vencimento real',previsto:'Contratual'}
const compactMoney=new Intl.NumberFormat('pt-BR',{notation:'compact',maximumFractionDigits:1})
function niceScale(max){
 if(max<=0)return 1
 const unit=10**Math.floor(Math.log10(max))
 return Math.ceil(max/unit*2)*unit/2
}
function lineSeries(groups,key,y){
 let path='',last=null
 groups.forEach((g,i)=>{
  const value=g[key]
  if(value==null){last=null;return}
  const x=100*i+50,top=y(value)
  path+=last==null?'M'+x+' '+top:'L'+x+' '+top
  last=top
 })
 return '<path class="'+key+'" d="'+path+'" fill="none" vector-effect="non-scaling-stroke"/>'
}
function monthlyChart(groups){
 const keys=['previsto','venc','realizado']
 const values=groups.flatMap(g=>keys.map(k=>g[k])).filter(v=>v!=null)
 const maxDays=niceScale(Math.max(...values)),minDays=Math.min(0,...values)
 const maxCash=niceScale(Math.max(...groups.map(g=>Number(g.total)||0)))
 const y=v=>240*(maxDays-v)/(maxDays-minDays)
 const width=100*groups.length
 const ticks=[0,.25,.5,.75,1].map(p=>'<div class="tick" style="top:'+p*240+'px"><span>'+compactMoney.format((1-p)*maxCash)+'</span><span>'+fmt(roundedDays(maxDays-(maxDays-minDays)*p))+'</span></div>').join('')
 const curves='<svg aria-hidden="true" viewBox="0 0 '+width+' 240" preserveAspectRatio="none">'+keys.map(k=>lineSeries(groups,k,y)).join('')+'</svg>'
 const columns=groups.map((g,i)=>{
  const missing=g.realizado==null
  const info=missing?'Sem '+labelsUI.events:[money(g.total),...Object.entries(terms).map(([k,v])=>v+' '+days(g[k]))].join(', ')
  const markers=keys.map(k=>g[k]==null?'':'<i class="'+k+'" style="top:'+y(g[k])+'px"></i>').join('')
  return '<button data-months="'+i+'" aria-label="'+esc(brDate(g.grupo)+' · '+info)+'">'+
   (missing?'':'<u style="height:'+240*Number(g.total)/maxCash+'px"></u>')+markers+
   '<b>'+(missing?'—':fmt(roundedDays(g.realizado))+' d')+'</b><span>'+brDate(g.grupo)+'</span></button>'
 }).join('')
 return '<article class="plot monthly"><h2>'+(pay?'Pagamentos':'Recebimentos')+' e prazos por mês</h2>'+
 '<div class="comboKey" role="group" aria-label="Séries visíveis">'+Object.entries(seriesNames).map(([k,v])=>'<button class="'+k+'" data-series="'+k+'" aria-pressed="true" title="Mostrar ou ocultar '+v+'">'+v+'</button>').join('')+'</div>'+
 '<div class="plotScroll"><div class="combo" style="min-width:'+(groups.length*78+104)+'px"><div class="trend"><div class="axis"><span>R$</span><span>Dias</span></div>'+ticks+curves+columns+'</div></div></div></article>'
}
function regionalChart(groups){
 const peak=Math.max(1,...groups.map(g=>g.realizado))
 return '<article class="plot"><h2>Prazo por '+labelsUI.group+'</h2><div class="regions">'+groups.map((g,i)=>{
  const info=[dimension(g.grupo),money(g.total),...Object.entries(terms).map(([k,v])=>v+' '+days(g[k]))].join(', ')
  return '<button aria-label="'+esc(info)+'" data-regions="'+i+'"><span>'+esc(dimension(g.grupo))+'</span><i><u style="width:'+100*g.realizado/peak+'%"></u></i><b>'+fmt(roundedDays(g.realizado))+' d</b></button>'
 }).join('')+'</div></article>'
}
function hint(button,html){
 const tip=$('#pmrTip')
 const hide=()=>{if(tip.anchor===button)tip.hidden=true}
 const show=e=>{
  if(tip.anchor!==button)tip.innerHTML=html
  tip.anchor=button
  tip.hidden=false
  const rect=button.getBoundingClientRect(),x=e.clientX||rect.left,y=e.clientY||rect.top
  tip.style.left=Math.max(4,Math.min(innerWidth-tip.offsetWidth-8,x+16))+'px'
  tip.style.top=Math.max(4,y+tip.offsetHeight+18>innerHeight?y-tip.offsetHeight-10:y+14)+'px'
 }
 button.onpointermove=button.onpointerenter=button.onfocus=button.onclick=show
 button.onpointerleave=button.onblur=hide
 button.onkeydown=e=>{if(e.key==='Escape'){hide();e.stopPropagation()}}
}
document.addEventListener('scroll',()=>{
 const tip=$('#pmrTip')
 if(tip&&!tip.hidden&&!tip.anchor?.matches(':hover,:focus-visible'))tip.hidden=true
},true)
function bindCharts(r){
 const legend=all('[data-series]')
 legend.forEach(button=>button.onclick=()=>{
  const active=button.getAttribute('aria-pressed')==='true'
  button.setAttribute('aria-pressed',String(!active))
  const key=button.dataset.series
  const selector=key==='volume'?'.trend u':'.trend .'+key+(key==='realizado'?',.trend b':'')
  all(selector).forEach(el=>el.classList.toggle('seriesOff',active))
  const visible=legend.filter(el=>el.getAttribute('aria-pressed')==='true')
  legend.forEach(el=>el.disabled=visible.length===1&&visible[0]===el)
 })
 for(const key of ['months','regions']){
  all('[data-'+key+']').forEach((button,i)=>{
   const g=r[key][i]
   hint(button,'<strong>'+esc(key==='months'?brDate(g.grupo):dimension(g.grupo))+'</strong>'+
    (g.realizado==null?'<p>Sem '+labelsUI.events+' neste mês. O prazo não é zero.</p>':
     Object.entries(terms).map(([k,v])=>'<div>'+v+'<b>'+days(g[k])+'</b></div>').join('')+
     '<div>'+fmt(g.movimentos)+' mov.<b>'+money(g.total)+'</b></div>'))
  })
 }
}
const listCols={cliente:'Razão social',codigos:'Códigos',segmentos:'Segmento',movimentos:'Baixas',total:'Recebido',...terms}
const detailCols={nota:'Documento',parcela:'Parcela',dia:'Movimento',valor:'Valor lançado',peso:'No PMR',realizado:'Prazo',titulo:'Emissão do título',especie:'Espécie',produtos:'Tipos de produto',cnpj:'CNPJ',codigo:'Cliente',loja:'Loja',filial:'Filial',serie:'Série',emissao:'Emissão NF',valor_titulo:'Valor título',contratado:'Venc. contratual',vencimento:'Venc. real',venc:'Prazo real',previsto:'Prazo contratado',atraso:'Atraso (dias)',tipo:'Tipo',motivo:'Motivo E5',regional:'Regional',segmento:'Segmento',gerente_nome:'Gerente',coordenador_nome:'Coordenador',executivo_nome:'Executivo'}
function display(k,v){
 if(k==='produtos'&&v)return esc(v.split('|').map(t=>describe(k,t)).join(', '))
 if(labels[k])return esc(describe(k,v))
 if(k==='parcela'&&!v)return 'Única'
 if(v==null)return '—'
 if(['valor','total','valor_titulo','peso'].includes(k))return money(v)
 if(['emissao','titulo','dia','vencimento','contratado'].includes(k))return brDate(v)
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
function reason(g){
 if(pay){
  if(g.included)return 'Pagamento operacional'
  if(g.tipo==='JR'||g.tipo==='MT')return 'Encargo detalhado · sem peso adicional'
  if(g.tipo==='BA'&&g.motivo==='FAT')return 'Título transferido para fatura, sem pagamento nesta baixa'
  if(g.tipo==='CP'||g.motivo==='CMP')return 'Compensação sem novo pagamento'
  if(['ES','E2'].includes(g.tipo))return 'Estorno'
  if(g.tipo==='DC')return 'Desconto sem saída de caixa'
  if(g.tipo==='BA')return 'Baixa sem saída de caixa'
  return g.decisoes
 }
 if(g.included)return 'Entrada de caixa'
 if(['ES','E2'].includes(g.tipo))return 'Estorno'
 if(g.tipo==='CP'||g.motivo==='CMP')return 'Compensação sem nova entrada'
 if(g.tipo==='DC')return 'Desconto sem entrada de caixa'
 if(g.tipo==='BA')return 'Baixa sem entrada de caixa'
 return g.decisoes
}
function explanation(g){
 if(pay){
  if(g.included)return 'Pagamento positivo vinculado ao título e à nota de entrada com itens operacionais. O valor pago pondera os dias desde a emissão da nota até a baixa.'
  const pending=g.pendentes?' Há '+fmt(g.pendentes)+' lançamentos sem vínculo único. Os dados não identificam um único título a pagar com segurança.':''
  if(['JR','MT'].includes(g.tipo)){
   const paired=g.com_baixa?(g.quantidade===1?'Este lançamento tem ':fmt(g.com_baixa)+' de '+fmt(g.quantidade)+' lançamentos têm ')+'uma baixa elegível do mesmo título, na mesma data e sequência. ':''
   return paired+'O PMP usa o valor do pagamento uma única vez. Juros e multas não têm peso separado. Abra o documento para conferir se os valores fecham.'+pending
  }
  const mixed=g.decisoes.includes('Mista')?' A nota contém itens de naturezas diferentes. Sem atribuição direta, a parte operacional não pode ser calculada com segurança.':''
  return reason(g)+'. Estes lançamentos ficam fora do PMP.'+mixed+pending
 }
 if(g.included)return 'O dinheiro entrou na empresa. A baixa tem valor positivo, título e nota fiscal identificados. O valor recebido pondera os dias entre a emissão do título e a baixa.'
 let text
 if(['ES','E2'].includes(g.tipo))text='O estorno desfaz uma operação anterior. Ele não representa um novo recebimento.'
 else if(g.tipo==='CP'||g.motivo==='CMP')text='A compensação usa um crédito para abater uma obrigação. Não houve nova entrada de dinheiro nessa baixa.'
 else if(g.tipo==='DC')text='O desconto reduz o valor a receber. O PMR já usa o valor efetivamente recebido, sem deduzir o desconto novamente.'
 else if(g.tipo==='BA')text='Esta baixa movimenta o saldo do título sem registrar dinheiro novo em caixa.'
 else if(['VL','BL'].includes(g.tipo))text='A baixa está fora do cálculo. '+g.decisoes+'.'
 else text='O movimento não comprova uma entrada de caixa elegível. '+g.decisoes+'.'
 if(g.sem_titulo)text+=' Em '+fmt(g.sem_titulo)+(g.sem_titulo===1?' movimento':' movimentos')+', nenhum título corresponde aos dados da baixa.'
 if(g.varios_titulos)text+=' Em '+fmt(g.varios_titulos)+(g.varios_titulos===1?' movimento':' movimentos')+', mais de um título corresponde à mesma baixa.'
 if(g.pendentes>g.sem_titulo+g.varios_titulos)text+=' Há movimentos com mais de uma origem financeira possível.'
 if(g.pendentes)text+=' Sem vínculo único significa que o Nexus não consegue atribuir a baixa a um título com segurança. Isso não comprova inadimplência.'
 return text
}
async function dossier(body,client){
 body.innerHTML='<p role="status">Conferindo os movimentos…</p>'
 try{
  const {summary:s,groups}=await api(labelsUI.api+'/dossier',{...params,client})
  if(!body.isConnected)return
  const lines=groups.map((g,i)=>[
   '<button class="link" data-group="'+i+'" aria-expanded="false">'+display('tipo',g.tipo)+'</button>',
   display('motivo',g.motivo),display('especie',g.especie),fmt(g.quantidade),money(g.bruto),
   '<button class="decision" data-decision="'+i+'" aria-label="'+(g.included?'Entra':'Fora')+'. '+esc(explanation(g))+'">'+(g.included?'Entra':'Fora')+'</button>'
  ])
  body.innerHTML='<div class="line"><h3>'+esc(client)+'</h3><button data-export>↓ Excel dos '+labelsUI.events+'</button></div>'+
   '<div class="dossierLead"><strong>'+days(s.realizado)+'</strong><div><b>'+money(s.total)+' '+labelsUI.verb+'s</b><p>'+fmt(s.movimentos)+' de '+fmt(s.registros)+' movimentos entram no '+metric+' · '+fmt(s.titulos)+' títulos · '+fmt(s.notas)+' notas</p></div></div>'+
   '<p>O '+metric+' pondera os dias entre a emissão '+labelsUI.origin+' e a baixa pelo valor '+labelsUI.verb+'. Abra um tipo de baixa para conferir os documentos.</p>'+
   table(['Tipo de baixa','Motivo','Espécie do título','Movimentos','Valor lançado','Efeito no '+metric],lines,'Auditoria por tipo e motivo de baixa')+
   '<p class="auditNote">Os lançamentos podem representar os dois lados da mesma compensação. Apenas as '+labelsUI.direction+'s de caixa elegíveis têm peso no '+metric+'.</p>'
  body.querySelectorAll('[data-decision]').forEach(b=>hint(b,'<strong>'+b.textContent+' no '+metric+'</strong><p>'+esc(explanation(groups[+b.dataset.decision]))+'</p>'))
  body.querySelector('[data-export]').onclick=e=>exportSheet(e,client)
  body.querySelectorAll('[data-group]').forEach(b=>b.onclick=()=>{
   const region=expand(b)
   if(region)movements(region,client,groups[+b.dataset.group])
  })
 }catch{body.innerHTML='<p role="alert">Não foi possível consultar o dossiê. Reabra a linha para tentar novamente.</p>'}
}
function pending(body,r){
 body.innerHTML='<h4>Movimento sem vínculo único · SE5</h4><p>Não foi possível identificar com segurança um único título para esta baixa. Isso não comprova inadimplência.</p><p>'+esc(r.classe)+' · '+fmt(r.vinculos_se1||0)+' títulos candidatos na '+labelsUI.ledger+'. Este lançamento fica fora do '+metric+'.</p>'+
 '<p>Filial '+esc(r.filial)+' · Série '+esc(r.serie)+' · Documento '+esc(r.documento)+' · Parcela '+esc(r.parcela||'Única')+' · Sequência '+esc(r.sequencia)+' · '+labelsUI.party+' '+esc(r.codigo)+' / '+esc(r.loja)+'</p>'+
 '<p>'+brDate(r.dia)+' · '+money(r.valor)+' · '+display('tipo',r.tipo)+' · '+display('motivo',r.motivo)+'</p>'
}
async function movements(body,client,group,page=0,sort='',desc=true){
 body.innerHTML='<p role="status">Buscando movimentos…</p>'
 try{
  const r=await api(labelsUI.api+'/dossier',{...params,client,group,page,sort,desc})
  if(!body.isConnected)return
  body.innerHTML='<h4>'+display('tipo',group.tipo)+' · '+fmt(group.quantidade)+' movimentos · '+esc(reason(group))+'</h4>'+grid(r.items,true,sort,desc)+
   '<div class="line"><button data-prev>Anterior</button><span>Página '+(page+1)+'</span><button data-next>Próxima</button></div>'
  const prev=body.querySelector('[data-prev]'),next=body.querySelector('[data-next]')
  prev.disabled=!page;next.disabled=!r.more
  prev.onclick=()=>movements(body,client,group,page-1,sort,desc)
  next.onclick=()=>movements(body,client,group,page+1,sort,desc)
  body.querySelectorAll('[data-pmrsort]').forEach(b=>b.onclick=()=>movements(body,client,group,0,b.dataset.pmrsort,b.dataset.pmrsort===sort?!desc:true))
  body.querySelectorAll('[data-openpmr]').forEach(b=>b.onclick=()=>{
   const region=expand(b)
   if(!region)return
   const row=r.items[+b.dataset.openpmr]
   if(row.chave)detail(row.chave,region,client)
   else pending(region,row)
  })
 }catch{body.innerHTML='<p role="alert">Falha ao buscar movimentos. Reabra a linha para tentar novamente.</p>'}
}
function grid(items,client=false,sorted=order,down=descending){
 const cols=client?{...detailCols}:listCols
 if(client&&pay)for(const k of ['regional','segmento','gerente_nome','coordenador_nome','executivo_nome'])delete cols[k]
 const heads=Object.entries(cols).map(([k,v])=>'<button data-pmrsort="'+k+'">'+v+(k===sorted?(down?' ↓':' ↑'):' ↕')+'</button>')
 return table(heads,items.map((r,i)=>Object.keys(cols).map((k,j)=>j?display(k,r[k]):'<button class="link" aria-expanded="false" data-openpmr="'+i+'">'+esc(r[k]||'Sem número')+(client&&!r.chave?'<small>Conferir vínculo</small>':'')+'</button>')),client?'Movimentos':pay?'Fornecedores':'Clientes')
}
function paymentSummary(r,c,included){
 const amounts='<h3>Composição do título · histórico completo</h3><p>Valor original '+money(r.valor_titulo)+' · Juros '+money(c.juros)+' · Multas '+money(c.multa)+' · Descontos '+money(c.descontos)+' · Compensações CP '+money(c.compensacoes)+'</p>'
 const checked=c.conciliado
  ? '<p class="low">O total pago de '+money(c.baixas)+' confere com o título após os acréscimos e abatimentos.</p>'
  : c.diferenca!=null?'<p>Diferença a conferir '+money(c.diferenca)+' após juros, multas, descontos e compensações. Essa diferença não comprova saldo em aberto.</p>'
  : '<p>Conferência inconclusiva. Verifique os lançamentos e os vínculos do título antes de interpretar o saldo.</p>'
 const note=c.com_encargos?'<p>'+(c.conciliado?'Os encargos já estão no valor das baixas. Somá-los novamente duplicaria o valor dos encargos.':'Não foi possível confirmar o pagamento dos encargos. Juros (JR) e multas (MT) isolados ficam fora do PMP.')+'</p>':''
 return amounts+checked+note+(!r.nf?'<p>Sem nota fiscal de entrada vinculada. Este título fica fora do PMP operacional.</p>':'')+
  '<h3>'+money(included)+' considerados no PMP · '+brDate(params.start)+' a '+brDate(params.end)+'</h3>'
}
function bankMovement(x){
 const direction=x.recpag==='R'?'Recebimento (R)':x.recpag==='P'?'Pagamento (P)':'Direção não informada'
 const bank=x.banco?.trim()
 return esc(direction)+'<small>'+(bank?'Banco '+esc(bank):'Sem banco informado')+'</small>'
}
async function detail(key,body,client){
 body.textContent='Consultando nota e baixas…'
 try{
  const {history:h,products,reconciliation}=await api(labelsUI.api+'/title',{key,query:{...params,client}})
  if(!body.isConnected)return
  const r=h[0]
  const sum=rows=>rows.reduce((a,x)=>a+Math.round(Number(x.valor)*100),0)/100
  const vl=sum(h.filter(x=>cash.includes(x.tipo)&&x.motivo!=='CMP'&&x.banco?.trim()&&x.recpag===(pay?'P':'R')))
  const cp=sum(h.filter(x=>x.tipo==='CP'||x.tipo==='BA'&&x.motivo==='CMP'))
  const dc=sum(h.filter(x=>x.tipo==='DC'))
  const included=sum(h.filter(x=>x.peso!=null))
  const balance=r.valor_titulo-vl-cp-dc
  const breakdown=pay?paymentSummary(r,reconciliation,included):'<h3>Histórico completo do título</h3><p>Baixas VL/BL com banco e direção R '+money(vl)+' · Compensações CP e BA/CMP '+money(cp)+' · Descontos DC '+money(dc)+'</p>'+
   (!r.nf?'<p>Sem nota fiscal de '+labelsUI.invoice+' vinculada. Este título não entra no '+metric+'.</p>':r.revisar?'<p>Título em revisão por estorno ou carteira descontada. Valores brutos antes de reversões.</p>':r.valor_titulo!=null?'<p>Diferença a conferir '+money(balance)+' · Título menos os três grupos acima. Outros lançamentos podem existir. Essa diferença não comprova saldo em aberto.</p>':'')+
   '<p>O desconto informado na baixa é uma referência. Somamos apenas o lançamento DC no resumo de descontos, sem descontá-lo novamente do valor '+labelsUI.verb+'.</p>'+
   '<h3>'+money(included)+' '+labelsUI.verb+'s no período · '+brDate(params.start)+' a '+brDate(params.end)+'</h3>'
  body.innerHTML='<h3>'+esc(r.nome)+' · '+esc(r.cnpj)+'</h3><p>'+labelsUI.party+' '+esc(r.codigo)+' / '+esc(r.loja)+' · Filial '+esc(r.filial)+' · Série '+esc(r.serie)+' · Documento '+esc(r.documento)+' · Parcela '+esc(r.parcela||'Única')+'</p>'+
  '<p>Título '+money(r.valor_titulo)+' · Emissão '+brDate(r.titulo)+' · Contratual '+brDate(r.contratado)+' · Vencimento real '+brDate(r.vencimento)+'</p>'+
  breakdown+
  table(['Data','Seq.','Direção e banco','Tipo','Motivo','Valor do movimento','Desconto informado','Caixa no período','Dias desde a emissão '+labelsUI.origin,'Situação'],h.map(x=>[brDate(x.dia),esc(x.sequencia),bankMovement(x),display('tipo',x.tipo),display('motivo',x.motivo),money(x.valor),Number(x.desconto_informado)?money(x.desconto_informado):'—',display('peso',x.peso),days(x.dias),esc(x.peso!=null?labelsUI.amount:pay&&['JR','MT'].includes(x.tipo)&&x.situacao!=='Fora do período'?'Encargo · sem peso adicional':x.situacao)]),'Movimentos do título')+
  (r.nf?'<h3>Nota fiscal '+esc(r.nf||'—')+' · '+brDate(r.emissao)+' · '+money(r.valor_nf)+'</h3>'+
  (products.length?table(['Item','Código','Descrição · 152',pay?'Tipo SD1':'Tipo','Lote','Un.','Quantidade','Unitário calculado','Total'],products.map(x=>[esc(x.item),esc(x.codigo),esc(x.descricao||'Sem cadastro'),display('produtos',x.produto)+(pay?(x.operacional?' · Operacional':' · Fora do escopo'):''),esc(x.lote),esc(x.unidade),fmt(x.quantidade),x.unitario==null?'—':x.unitario.toLocaleString('pt-BR',{maximumFractionDigits:8}),money(x.total)]),'Itens da nota'):'<p>Sem itens vinculados com segurança.</p>'):'')

 }catch{body.textContent='Não foi possível abrir o documento.'}
}
async function render(){
 const token=++serial
 $('#pmrExcel').disabled=true
 $('#pmrApplied').textContent=rangeText()
 content.innerHTML='<p role="status">Calculando os prazos…</p>'
 try{
  const r=await api(labelsUI.api,{...params,page:index,sort:order,desc:descending})
  if(token!==serial)return
  const s=r.summary
  regionOptions(r.region_options)
  if(s.movimentos)r.months=monthSeries(r.months)
  $('#pmrExcel').disabled=!s.movimentos
  content.innerHTML='<div class="pmrMetrics">'+Object.entries(terms).map(([k,v],i)=>'<div><span class="c'+i+'">'+v+'</span><strong>'+days(s[k])+'</strong></div>').join('')+
   '<div><span>'+listCols.total+'</span><strong>'+money(s.total)+'</strong></div></div>'+

   (s.movimentos?'<div class="plots">'+monthlyChart(r.months)+regionalChart(r.regions.sort((a,b)=>b.realizado-a.realizado))+'</div>':'')+'<div id="pmrTip" role="tooltip" hidden></div>'+
   '<div class="line"><h2>'+(pay?'Fornecedores':'Ranking por razão social')+'</h2><p><span class="low">Até 30 dias</span> · <span class="mid">Mais de 30 até 60</span> · <span class="high">Acima de 60</span></p></div>'+
   (r.items.length?grid(r.items):'<p role="status">Sem '+labelsUI.events+' no período para esta consulta.</p>')+
   '<div class="line"><button id="pPrev">← Anterior</button><span>Página '+(index+1)+'</span><button id="pNext">Próxima →</button></div>'
  if(s.movimentos)bindCharts(r)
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
   if(body)dossier(body,r.items[+b.dataset.openpmr].cliente)
  })
 }catch(e){if(token===serial)content.innerHTML='<p role="alert">Falha ao consultar o '+metric+'. Confira o período e tente novamente.</p>'}
}
const profiles={
 PMR:{api:'pmr',party:'Cliente',amount:'Recebido',verb:'recebido',events:'recebimentos',group:'regional',groups:'regionais',all:'Todas as regionais',origin:'do título',direction:'entrada',invoice:'saída',ledger:'SE1'},
 PMP:{api:'pmp',party:'Fornecedor',amount:'Pago',verb:'pago',events:'pagamentos',group:'tipo de produto',groups:'tipos',all:'Todos os tipos',origin:'da nota',direction:'saída',invoice:'entrada',ledger:'SE2'}
}
let pay=false,metric='PMR',labelsUI=profiles.PMR
const dimension=v=>pay?v.split('|').map(code=>describe('produtos',code)).join(' + '):v
const byRoute=new Map()
window.renderFinance=kind=>{
 if(kind!==metric||!params){
  clearTimeout(lookupTimer)
  if(params)byRoute.set(metric,{params,index,order,descending})
  metric=kind;pay=kind==='PMP';labelsUI=profiles[kind]
  terms.realizado=seriesNames.realizado=listCols.realizado=kind
  seriesNames.volume=labelsUI.amount+' (R$)'
  listCols.total=labelsUI.amount
  listCols.segmentos=pay?'Filiais':'Segmento'
  detailCols.codigo=labelsUI.party
  detailCols.peso='No '+kind
  $('#pmrConcept').hidden=pay
  $('#pmpConcept').hidden=!pay
  $('#pmrSearchLabel').textContent=labelsUI.party+' ou documento'
  $('#pmrApply').textContent='Gerar '+kind
  $('#pmrAllRegions').textContent=labelsUI.all
  regional.querySelector('legend').textContent=pay?'Tipos na nota':'Regionais'
  regional.open=false
  $('#pmrRegions').replaceChildren()
  const state=byRoute.get(kind)
  if(!state){params=null;defaults();apply();return}
  ;({params,index,order,descending}=state)
  $('#pmrFrom').value=params.start
  $('#pmrTo').value=params.end
  $('#pmrSearch').value=params.search
  regionOptions(params.filters.regional,params.filters.regional)
 }
 render()
}
})()
