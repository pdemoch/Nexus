function bankPanel(data,metric){
 if(!data?.totals.movements)return ''
 const {banks,totals,scoped}=data
 const direction=metric==='PMP'?'pagamento (P)':'recebimento (R)'
 const column=(label,value,tone='')=>'<span class="'+tone+'"><small>'+label+'</small>'+money(value)+'</span>'
 const line=b=>{
  const reasons=b.reasons.map(r=>'<li><span>'+esc(r.reason)+' · '+fmt(r.movements)+' mov.</span><b>'+money(r.excluded)+'</b></li>').join('')
  return '<details class="bankLine"><summary><b>Banco '+esc(b.code)+'<small>'+fmt(b.movements)+' baixas</small></b>'+
   column('Bruto',b.gross)+column('No '+metric,b.included,'counted')+column('Fora do prazo médio',b.excluded,'outside')+
   '</summary>'+(reasons?'<ul>'+reasons+'</ul>':'<p>Todas as baixas deste banco entraram no cálculo.</p>')+'</details>'
 }
 return '<details class="cashBridge"><summary>Baixas por banco <span>'+money(totals.gross)+' em baixas · '+money(totals.excluded)+' fora do '+metric+'</span></summary>'+
  '<p>Baixas positivas VL e BL com banco informado e direção de '+direction+'. O bruto inclui baixas que podem ter sido estornadas. Não representa o saldo líquido do extrato.</p>'+
  '<p>'+(scoped?'Recorte dos títulos identificados pelos filtros. Limpe os filtros para incluir baixas sem vínculo.':'Todas as baixas nessa direção no período, inclusive as sem vínculo fiscal.')+' Abra um banco para conferir os motivos da diferença.</p>'+
  '<div class="bankBar" aria-hidden="true"><i style="width:'+100*totals.included/totals.gross+'%"></i></div>'+banks.map(line).join('')+'</details>'
}
