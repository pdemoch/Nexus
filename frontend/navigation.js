{
const $=s=>document.querySelector(s)
document.body.insertAdjacentHTML('afterbegin', `<aside>
<div class="brand"><svg width="48" viewBox="0 0 56 52" aria-hidden="true">
<defs><linearGradient id="brandStream" x2="1" y2=".6"><stop stop-color="#74fff0"/><stop offset=".5" stop-color="#52caff"/><stop offset="1" stop-color="#a298ff"/></linearGradient></defs>
<g fill="none" stroke="url(#brandStream)" stroke-linecap="round" stroke-width="5">
<path d="M9 37V15C9 5 19 4 25 14L34 30Q45 50 49 35V15"/>
<path d="M9 37Q12 50 23 32L34 14Q45 -2 49 15" stroke-width="3"/>
</g><g fill="#80fff0" stroke="#091623" stroke-width="2"><circle cx="9" cy="37" r="6"/><circle cx="49" cy="15" r="6"/><circle cx="28.5" cy="22" r="5"/></g></svg><span>nexus</span></div>
<button id="collapse" aria-label="Recolher menu" aria-expanded="true">‹</button>
<div role="navigation" aria-label="Navegação principal">
<button id="group" aria-label="Engenharia de dados" title="Engenharia de dados" aria-controls="steps" aria-expanded="true"><svg viewBox="0 0 24 24"><path d="M2 7 12 2 22 7 12 12Z M2 12 12 17 22 12 M2 17 12 22 22 17"/></svg><span>Engenharia de dados</span></button><div id="steps">
<a href="#inicio" title="Visão geral"><svg viewBox="0 0 24 24"><path d="M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z"/></svg><span>Visão geral</span></a>
<a href="extracoes.html" title="Extrações"><svg viewBox="0 0 24 24"><path d="M12 2v13m-5-5 5 5 5-5M3 15v5h18v-5"/></svg><span>Extrações</span></a>
<a href="#explorar" title="Explorador"><svg viewBox="0 0 24 24"><path d="M3 4h18v16H3zM3 9h18M3 14h18M9 9v11"/></svg><span>Explorador</span></a>
<a href="#mapa" title="Relações"><svg viewBox="0 0 24 24"><path d="M3 9h6v6H3zM15 3h6v6h-6zM15 15h6v6h-6zM9 12h3V6h3M12 12v6h3"/></svg><span>Relações</span></a>
<a href="#qualidade" title="Integridade"><svg viewBox="0 0 24 24"><path d="M12 2 3 6v6q1 6 9 10 8-4 9-10V6zM8 12l3 3 5-6"/></svg><span>Integridade</span></a></div>
<button id="financeGroup" title="Painel Financeiro" aria-label="Painel Financeiro" aria-controls="financeSteps" aria-expanded="true"><svg viewBox="0 0 24 24"><path d="M2 19h20M4 15l6-7 5 4 6-9M15 3h6v6"/></svg><span>Painel Financeiro</span></button>
<div id="financeSteps">
<a class="finNav" href="#financeiro/pmr" aria-label="PMR · Prazo médio de recebimento" title="Prazo médio de recebimento"><svg viewBox="0 0 24 24"><path d="M19 5 5 19M5 8v11h11"/></svg><span>PMR</span></a>
<a class="finNav" href="#financeiro/pmp" aria-label="PMP · Prazo médio de pagamento" title="Prazo médio de pagamento"><svg viewBox="0 0 24 24"><path d="M5 19 19 5M8 5h11v11"/></svg><span>PMP</span></a>
</div></div>
<a class="graf" href="http://127.0.0.1:3000/d/nexus-bronze" target="_blank" rel="noopener" title="Grafana"><span>Grafana</span> ↗</a>
</aside>`)
if(location.pathname.endsWith('/extracoes.html')){
  for(const a of document.querySelectorAll('#steps a,.finNav')){
    if(a.hash) a.href='./'+a.hash
    else a.setAttribute('aria-current','page')
  }
}
for(const group of document.querySelectorAll('aside button[aria-controls]')){
 const list=document.getElementById(group.getAttribute('aria-controls'))
 group.onclick=()=>{
  list.hidden=!list.hidden
  group.setAttribute('aria-expanded',String(!list.hidden))
 }
}
$('#collapse').onclick=()=>{
 const mini=document.body.classList.toggle('mini')
 $('#collapse').setAttribute('aria-expanded',!mini)
 $('#collapse').setAttribute('aria-label',mini?'Expandir menu':'Recolher menu')
 sessionStorage.setItem('mini',String(mini))
 $('#collapse').textContent=mini?'›':'‹'
}

if(sessionStorage.getItem('mini')==='true')$('#collapse').click()
}
