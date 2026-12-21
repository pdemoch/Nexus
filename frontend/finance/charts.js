function monthSeries(rows,params){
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
function financeCharts({terms,pay,labelsUI,dimension,hint}){
const seriesNames={volume:labelsUI.amount+' (R$)',...terms}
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
return {monthlyChart,regionalChart,bindCharts}
}
