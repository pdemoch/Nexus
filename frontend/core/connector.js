(()=>{
 const dialog=$('#connector'),form=$('#sourceForm'),fields=form.elements
 const message=$('#sample'),save=$('#register')
 let revision=0
 function invalidate(){
  revision++
  message.textContent=''
  save.disabled=true
  $('#historyStart').hidden=['current','daily'].includes(fields.kind.value)
 }
 $('#addSource').onclick=()=>{form.reset();invalidate();dialog.showModal()}
 $('#closeSource').onclick=()=>dialog.close()
 form.oninput=invalidate
 async function submit(test){
  const version=++revision
  const body=Object.fromEntries(new FormData(form))
  if($('#historyStart').hidden)body.start='2021-01-01'
  $('#probe').disabled=save.disabled=true
  message.textContent=test?'Consultando a Gobi…':'Registrando a fonte…'
  try{
   const res=await fetch('/api/engineering/sources'+(test?'/test':''),{method:'POST',headers:{'Content-Type':'application/json','X-Nexus':'desktop'},body:JSON.stringify(body)})
   const result=await res.json()
   if(version!==revision)return
   if(!res.ok)throw Error(typeof result.detail==='string'?result.detail:'Confira os campos e o nome do relatório.')
   if(!test){dialog.close();update();return}
   message.textContent=result.fields.length+' campos na amostra · Até cinco linhas verificadas\n'+result.sample.map(([k,v])=>k+' · '+v).join('\n')
   save.disabled=!data||data.reports.some(r=>r.id===Number(body.report))
   if(save.disabled)message.textContent+='\nRelatório já cadastrado.'
  }catch(e){if(version===revision)message.textContent=e.message}
  finally{$('#probe').disabled=false}
 }
 form.onsubmit=e=>{e.preventDefault();submit(true)}
 save.onclick=()=>submit(false)
})()
