function setupRange(apply){
 const form=document.querySelector('#dateRange')
 const button=document.querySelector('#dates')
 const start=document.querySelector('#startDate')
 const end=document.querySelector('#endDate')
 const info=document.querySelector('#rangeInfo')
 const toggle=open=>{
   form.hidden=!open
   button.setAttribute('aria-expanded',open)
 }
 button.onclick=()=>{toggle(form.hidden);if(!form.hidden)start.focus()}
 start.oninput=()=>{end.min=start.value}
 form.onsubmit=e=>{
   e.preventDefault()
   if(start.value>end.value)return
   toggle(false)
   button.textContent='Alterar intervalo'
   info.hidden=false
   const br=s=>s.split('-').reverse().join('/')
   info.textContent=br(start.value)+' a '+br(end.value)+' · '
   button.focus()
   apply(start.value,end.value)
 }
 form.onreset=()=>{
   toggle(false)
   button.textContent='Intervalo'
   info.hidden=true
   end.min=''
   apply(null,null)
 }
}
