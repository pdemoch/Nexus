function share(value){
 return Number(value).toLocaleString('pt-BR',{style:'percent',maximumFractionDigits:2})
}
function impact(groups){
 return '<details class="impact"><summary>Participação e contribuição das regionais</summary><p>O prazo de cada regional é ponderado pela participação no valor recebido. A soma das contribuições antes do arredondamento corresponde ao PMR da seleção.</p>'+
 table(['Regional','Recebido','Participação','PMR','Contribuição'],[...groups].sort((a,b)=>b.contribution-a.contribution).map(g=>[esc(g.grupo),money(g.total),share(g.share),days(g.realizado),days(g.contribution)]),'Influência das regionais')+'</details>'
}
