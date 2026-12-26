const cid=location.pathname.split('/').pop();
const box=document.getElementById('messages'), form=document.getElementById('compose');
let signature='';
async function load(){
  const response=await fetch('/api/channel/'+cid);
  if(!response.ok) throw new Error('Conversation unavailable');
  const data=await response.json();
  document.getElementById('shipment').textContent='Shipment '+data.awb;
  const sig=JSON.stringify(data.messages);
  if(sig!==signature){
    signature=sig;
    box.replaceChildren(...data.messages.map(m=>{
      const b=document.createElement('div');b.className='bubble '+m.kind;b.textContent=m.text;
      const small=document.createElement('small');small.textContent=m.kind==='customer'?'You':'Dellivery support';b.append(small);return b;
    }));
    box.scrollTop=box.scrollHeight;
  }
  const active=['active','handoff'].includes(data.status);
  form.querySelector('input').disabled=!active;form.querySelector('button').disabled=!active;
  document.getElementById('state').textContent=active?(data.status==='handoff'?'An operator is helping you.':'Reply STOP to end messages.'):'Conversation closed.';
}
form.onsubmit=async e=>{
  e.preventDefault();const input=form.querySelector('input');const text=input.value.trim();if(!text)return;
  form.querySelector('button').disabled=true;
  try{
    const r=await fetch('/api/channel/'+cid,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text})});
    if(!r.ok)throw new Error('Message could not be sent. Please try again.');
    input.value='';await load();
  }catch(err){document.getElementById('state').textContent=err.message;}
  finally{form.querySelector('button').disabled=input.disabled;}
};
load().catch(e=>document.getElementById('state').textContent=e.message);
setInterval(()=>load().catch(()=>{}),3000);
