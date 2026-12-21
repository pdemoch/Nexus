function receiptComparison(groups,scope){
 const values=new Map(groups.map(row=>[row.category,row]))
 const total=values.get('total')
 const heading='<h3>'+esc(scope)+'</h3>'
 if(!total.previous&&!total.current_value)return heading+'<p>Sem movimentos para comparar nesta seleção.</p>'
 const line=(label,old,now,format)=>{
  const delta=old==null||now==null?null:now-old
  return [label,format(old),format(now),(delta>0?'+':'')+format(delta)]
 }
 const term=n=>n==null?null:roundedDays(n)
 const rows=[line('PMR',term(total.previous_days),term(total.current_days),days),
  line('Valor que compõe a média',total.previous,total.current_value,money)]
 const labels={cash:'Baixas de título e em lote (VL e BL)',compensation:'Compensações (CP)',discount:'Descontos (DC)',fees:'Juros e multas (JR e MT)',other:'Outros movimentos'}
 for(const [key,label] of Object.entries(labels)){
  const item=values.get(key)
  if(item)rows.push(line(label,item.previous,item.current_value,money))
 }
 return heading+table(['Indicador e composição','Nexus original','Nexus atual','Atual − original'],rows,'Comparação dos valores e prazos')+
  '<p>A diferença em dias compara os prazos exibidos, arredondados. O traço indica ausência de base para calcular o prazo. Os valores por tipo somam o total de cada versão.</p>'
}
