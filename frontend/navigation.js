{
const $=s=>document.querySelector(s)
document.body.insertAdjacentHTML('afterbegin', `<aside>
<div class="brand"><svg width="38" viewBox="0 0 44 40" aria-hidden="true"><path fill="#62f9dd" d="M1 34 10 5h9L10 34zm13 0 6-19 7 10-3 9Z"/><path fill="#659aff" d="M13 5h10l10 16-4 13zM34 5h9l-8 25-6-10z"/></svg><span>NEXUS</span></div>
<button id="collapse" aria-label="Recolher menu" aria-expanded="true">‹</button>
<div role="navigation" aria-label="Navegação principal">
<button id="group" aria-label="Engenharia de dados" title="Engenharia de dados" aria-controls="steps" aria-expanded="true"><svg viewBox="0 0 24 24"><path d="M2 7 12 2 22 7 12 12Z M2 12 12 17 22 12 M2 17 12 22 22 17"/></svg><span>Engenharia de dados</span></button><div id="steps">
<a href="#inicio" title="Visão geral"><svg viewBox="0 0 24 24"><path d="M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z"/></svg><span>Visão geral</span></a>
<a href="extracoes.html" title="Extrações"><svg viewBox="0 0 24 24"><path d="M12 2v13m-5-5 5 5 5-5M3 15v5h18v-5"/></svg><span>Extrações</span></a>
<a href="#explorar" title="Explorador"><svg viewBox="0 0 24 24"><path d="M3 4h18v16H3zM3 9h18M3 14h18M9 9v11"/></svg><span>Explorador</span></a>
<a href="#mapa" title="Relações"><svg viewBox="0 0 24 24"><path d="M3 9h6v6H3zM15 3h6v6h-6zM15 15h6v6h-6zM9 12h3V6h3M12 12v6h3"/></svg><span>Relações</span></a>
<a href="#qualidade" title="Qualidade"><svg viewBox="0 0 24 24"><path d="M12 2 3 6v6q1 6 9 10 8-4 9-10V6zM8 12l3 3 5-6"/></svg><span>Qualidade</span></a></div></div>
<a class="graf" href="http://127.0.0.1:3000/d/nexus-bronze" target="_blank" rel="noopener" title="Grafana"><span>Grafana</span> ↗</a>
</aside>`)
if(location.pathname.endsWith('/extracoes.html')){
  for(const a of document.querySelectorAll('#steps a')){
    if(a.hash) a.href='./'+a.hash
    else a.setAttribute('aria-current','page')
  }
}
const group=$('#group')
group.onclick=()=>{
  const hidden=$('#steps').hidden=!$('#steps').hidden
  group.setAttribute('aria-expanded',!hidden)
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
