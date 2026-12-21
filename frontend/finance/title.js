function paymentSummary(r,c,included,params){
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
