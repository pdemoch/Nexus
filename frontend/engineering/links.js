(()=>{
 const editor=$('#linkEditor'),src=$('#sourceTable'),dst=$('#targetTable')
 const pairs=$('#pairs'),result=$('#linkResult'),save=$('#saveLink'),add=$('#addPair'),measure=$('#measure')
 let fields,version=0
 function invalidate(){
  version++
  save.disabled=true
  result.textContent=''
 }
 function pair(){
  invalidate()
  const row=document.createElement('div')
  row.className='actions'
  row.innerHTML=fields.map((cols,i)=>'<label>'+(i?'Chave de destino':'Chave de origem')+'<select>'+cols.map(k=>'<option>'+esc(k)+'</option>').join('')+'</select></label>').join('')
  if(pairs.childElementCount){
   const remove=document.createElement('button')
   remove.type='button'
   remove.textContent='Remover'
   remove.onclick=()=>{row.remove();add.disabled=false;invalidate()}
   row.append(remove)
  }
  pairs.append(row)
  add.disabled=pairs.childElementCount>=5
 }
 async function loadKeys(){
  invalidate()
  const token=version
  pairs.replaceChildren()
  measure.disabled=add.disabled=true
  result.textContent='Consultando campos…'
  try{
   const cols=await Promise.all([src,dst].map(el=>api('keys/'+el.value)))
   if(token!==version)return
   fields=cols
   pair()
   const clean=k=>k.toLowerCase().replace(/^[a-z]\d_/,'')
   const match=cols[0].find(k=>!['referencia','posicao_origem','id'].includes(k)&&cols[1].some(v=>clean(v)===clean(k)))
   if(match){
    const selects=pairs.querySelectorAll('select')
    selects[0].value=match
    selects[1].value=cols[1].find(v=>clean(v)===clean(match))
    result.textContent='Sugestão pelo nome dos campos. Verifique a cobertura antes de salvar.'
   }
   measure.disabled=false
  }catch{if(token===version)result.textContent='Não foi possível consultar os campos.'}
 }
window.editorStart=id=>{
  editor.hidden=false
  src.innerHTML=dst.innerHTML=$('#center').innerHTML
  src.value=id
  dst.value=id===611?150:id===150?611:150
  src.focus()
  loadKeys()
 }
 $('#newLink').onclick=()=>window.editorStart(selected)
 src.onchange=dst.onchange=loadKeys
 pairs.onchange=invalidate
 add.onclick=pair
 $('#cancelLink').onclick=()=>{invalidate();editor.hidden=true;$('#newLink').focus()}
 $('#measure').onclick=e=>{e.preventDefault();check(false)}
 async function check(persist){
  invalidate()
  const token=version
  const keys=i=>[...pairs.children].map(row=>row.querySelectorAll('select')[i].value)
  const body={source:+src.value,target:+dst.value,left:keys(0),right:keys(1),save:persist}
  result.textContent='Verificando as chaves na Silver…'
  try{
   const r=await api('links',body)
   if(token!==version)return
   if(persist){selected=body.source;history.replaceState(null,'','#mapa/'+selected);await load();$('#notice').textContent='Conexão salva no mapa.';return}
   result.textContent=r.cardinality+' · '+fmt(r.hits)+' de '+fmt(r.total)+' linhas com vínculo · '+fmt(r.total-r.hits)+' sem vínculo · '+fmt(r.extra)+' linhas extras em uma junção.'+(r.repeated?' Inclua mais campos para tornar o destino único.':!r.hits?' Escolha outros campos.':'')
   save.disabled=!r.hits||!!r.repeated
  }catch{if(token===version)result.textContent='Verifique os campos e a disponibilidade das tabelas. Use cada campo uma vez por lado.'}
 }
 editor.onsubmit=e=>{e.preventDefault();check(false)}
 save.onclick=()=>check(true)
})()

// Uma publicação pode terminar enquanto o mapa está aberto.
setInterval(async()=>{
 if(route!=='mapa'||document.hidden||!$('#linkEditor').hidden)return
 try{
  const fresh=await api('overview')
  if(route!=='mapa'||!$('#linkEditor').hidden||!Object.keys(fresh.silver).some(k=>!data.silver[k]))return
  data=fresh
  map()
  $('#notice').textContent='Novas tabelas disponíveis na Silver.'
 }catch{error()}
},45000)
