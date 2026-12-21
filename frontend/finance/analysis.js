function share(value){
 return Number(value).toLocaleString('pt-BR',{style:'percent',maximumFractionDigits:2})
}
function receiptAnalysis(r){
 const group=(key,title,names)=>{
  const values=names.map((name,i)=>{
   const item=r.distribution.find(x=>x[key]===i)
   const fraction=(item?.total||0)/r.summary.total
   if(!item&&key==='pontualidade'&&i===3)return ''
   return '<details class="bucket"'+(key==='pontualidade'?' open':'')+'><summary><span>'+name+'</span><i><u style="width:'+100*fraction+'%"></u></i><b>'+share(fraction)+'</b></summary><p>'+fmt(item?.movimentos||0)+' baixas · '+money(item?.total||0)+'</p></details>'
  }).join('')
  return '<article class="plot"><h2>'+title+'</h2>'+values+(key==='pontualidade'?'<p>Comparação com o vencimento real registrado hoje. As datas podem ter sido alteradas.</p>':'')+'</article>'
 }
 return '<div class="receiptAnalysis">'+group('prazo','Prazo de recebimento',['No dia da emissão','1 a 15 dias','16 a 30 dias','31 a 45 dias','46 a 60 dias','61 a 90 dias','Acima de 90 dias'])+
  group('pontualidade','Recebido em relação ao vencimento',['Antes','No vencimento','Depois','Sem data'])+'</div>'
}
function impact(groups){
 return '<details class="impact"><summary>Participação e contribuição das regionais</summary><p>O prazo de cada regional é ponderado pela participação no valor recebido. A soma das contribuições antes do arredondamento corresponde ao PMR da seleção.</p>'+
 table(['Regional','Recebido','Participação','PMR','Contribuição'],[...groups].sort((a,b)=>b.contribution-a.contribution).map(g=>[esc(g.grupo),money(g.total),share(g.share),days(g.realizado),days(g.contribution)]),'Influência das regionais')+'</details>'
}
