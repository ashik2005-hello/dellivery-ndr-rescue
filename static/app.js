const $ = id => document.getElementById(id);
const icons = {
  grid: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  chat: '<path d="M21 11.5a8.5 8.5 0 0 1-8.5 8.5H5l1.5-3.5A8.5 8.5 0 1 1 21 11.5Z"/>',
  layers: '<path d="m12 3 9 5-9 5-9-5 9-5Zm-9 9 9 5 9-5M3 16l9 5 9-5"/>',
  plug: '<path d="M8 3v6m8-6v6M5 9h14v3a7 7 0 0 1-7 7v3m-7-10a7 7 0 0 0 7 7"/>',
  refresh: '<path d="M20 8a8 8 0 0 0-14-2L3 9m0-5v5h5m-4 7a8 8 0 0 0 14 2l3-3m0 5v-5h-5"/>'
};
document.querySelectorAll('[data-icon]').forEach(el => {
  el.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">' + icons[el.dataset.icon] + '</svg>';
});
const labels = {CUSTOMER_NOT_REACHABLE:'Unreachable',ADDRESS_ISSUE:'Address issue',FUTURE_DELIVERY_REQUESTED:'Later delivery',CUSTOMER_REFUSED:'Refused',COD_NOT_READY:'COD not ready',active:'Active',handoff:'Human queue',resolved:'Resolved',closed:'Closed',opted_out:'Opted out',write_pending:'Write pending'};
let selected = null, detail = null, tab = 'chat', view = 'overview', loading = false, limitPages = 1;
let errorTimer;
function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text !== undefined) n.textContent = text;
  return n;
}
function error(msg) {
  $('error').textContent = msg; $('error').classList.remove('hidden');
  clearTimeout(errorTimer); errorTimer = setTimeout(() => $('error').classList.add('hidden'), 4000);
}
async function api(path, body) {
  const r = await fetch(path, body === undefined ? {} : {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  const data = await r.json();
  if (!r.ok) throw new Error(data.error || 'Request failed');
  return data;
}
function pill(status) { return el('span','pill '+status,labels[status] || status); }
function renderMetrics(m) {
  const items = [
    ['Contacted',m.contacted,'Shipments reached'],
    ['Resolved',m.resolved,'All closed outcomes'],
    ['Rescued',m.rescued_pct+'%','Rescued / contacted'],
    ['Median resolution',m.median_minutes == null ? '—' : m.median_minutes+' min','From first contact'],
    ['Cost / rescue',m.estimated_cost_per_rescue == null ? '—' : '₹'+m.estimated_cost_per_rescue,'Configured pilot cost']
  ];
  $('metrics').replaceChildren(...items.map(([name,value,sub],i) => {
    const n=el('div','metric'+(i===2?' accent':''));
    n.append(el('div','label',name),el('div','value',value),el('div','sub',sub)); return n;
  }));
}
async function refresh() {
  if (loading) return;
  loading = true;
  try {
    const q = new URLSearchParams();
    for (const id of ['status','brand','reason']) if ($(id).value) q.set(id,$(id).value);
    if ($('search').value) q.set('q',$('search').value);
    const data = await api('/api/conversations?'+q);
    if (limitPages > 1) {
      for (let i=1;i<limitPages && data.next_offset!=null;i++) {
        const extraQ=new URLSearchParams(q);extraQ.set('offset',data.next_offset);
        const extra=await api('/api/conversations?'+extraQ);
        data.items.push(...extra.items);data.next_offset=extra.next_offset;
      }
    }
    $('more').classList.toggle('hidden',data.next_offset==null);
    $('mode').textContent = data.demo ? 'Demo workspace' : 'Live workspace';
    renderMetrics(data.metrics);
    const oldBrand=$('brand').value;
    if (JSON.stringify([...$('brand').options].slice(1).map(x=>x.value)) !== JSON.stringify(data.brands)) {
      $('brand').replaceChildren(el('option','','All brands'));
      $('brand').firstChild.value='';
      data.brands.forEach(b=>{const o=el('option','',b);o.value=b;$('brand').append(o);});
      $('brand').value=oldBrand;
    }
    $('count').textContent=data.total;
    $('foot').textContent='Showing '+data.items.length+' of '+data.total+' shipments';
    const rows = data.items.map(r => {
      const tr=el('tr',r.id===selected?'chosen':'');
      const a=el('td'); a.append(el('div','awb',r.awb),el('span','muted',r.brand));
      const b=el('td','reason',labels[r.reason]||r.reason);
      const c=el('td'); c.append(pill(r.status)); tr.append(a,b,c);
      tr.tabIndex=0; tr.addEventListener('click',()=>select(r.id));
      tr.addEventListener('keydown',e=>{if(e.key==='Enter')select(r.id);});
      return tr;
    });
    $('rows').replaceChildren(...rows);
    if (!rows.length) {const tr=el('tr');const td=el('td','empty','No matching shipments');td.colSpan=3;tr.append(td);$('rows').append(tr);}
    if (!selected && data.items.length) selected=data.items[0].id;
    if (selected) await loadDetail();
  } catch(e) { error(e.message); }
  finally { loading=false; }
}
async function select(id) {
  selected=id; tab='chat'; await loadDetail(); await refresh();
}
async function loadDetail() {
  const id=selected;
  try {
    const d=await api('/api/conversations/'+id);
    if (id!==selected) return;
    detail=d;
    $('detailTitle').textContent=d.awb;
    $('channelLink').href='/chat/'+id;
    $('detailStatus').replaceChildren(pill(d.status));
    $('owner').textContent=d.status==='handoff'?'Human handling':d.status==='active'?'Agent handling':'Conversation closed';
    $('takeover').textContent=d.status==='handoff'?'Resume agent':'Take over';
    $('takeover').disabled=!['active','handoff'].includes(d.status);
    $('message').disabled=!['active','handoff'].includes(d.status);
    $('sendForm').querySelector('button').disabled=$('message').disabled;
    $('message').placeholder=d.status==='handoff'?'Write an operator message…':'Simulate a customer reply…';
    $('hint').textContent=d.status==='handoff'?'Human takeover · Agent is paused.':'Customer simulator · Confirm a proposal to write to TMS.';
    const signature=JSON.stringify(d.timeline);
    if ($('chat').dataset.signature!==signature) {
      $('chat').dataset.signature=signature;
      const chat=d.timeline.filter(x=>['agent','customer','human'].includes(x.kind)).map(x=>{
        const b=el('div','bubble '+x.kind,x.text);
        b.append(el('small','',({agent:'Rescue agent',customer:'Customer',human:'Operator'})[x.kind]+' · '+new Date(x.at*1000).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'})));
        return b;
      });
      $('chat').replaceChildren(...chat); $('chat').scrollTop=$('chat').scrollHeight;
      $('timeline').replaceChildren(...d.timeline.map(x=>{
        const n=el('div','event');
        n.append(el('b','',x.kind.replaceAll('_',' ')),el('div','',x.text),el('span','muted',new Date(x.at*1000).toLocaleString()));
        return n;
      }));
    }
    renderTab();
  } catch(e) { error(e.message); }
}
function renderTab() {
  $('chat').classList.toggle('hidden',tab!=='chat');
  $('timeline').classList.toggle('hidden',tab!=='timeline');
  $('chatTab').classList.toggle('selected',tab==='chat');
  $('timelineTab').classList.toggle('selected',tab==='timeline');
}
$('chatTab').onclick=()=>{tab='chat';renderTab();};
$('timelineTab').onclick=()=>{tab='timeline';renderTab();};
$('takeover').onclick=async()=>{
  if (!detail) return;
  try {await api('/api/conversations/'+selected+'/'+(detail.status==='handoff'?'resume':'takeover'),{});await refresh();}
  catch(e){error(e.message);}
};
$('sendForm').onsubmit=async e=>{
  e.preventDefault(); const text=$('message').value.trim(); if(!text||!selected)return;
  const btn=$('sendForm').querySelector('button');btn.disabled=true;
  try {await api('/api/conversations/'+selected+'/messages',{text,human:detail?.status==='handoff'});$('message').value='';await refresh();}
  catch(e){error(e.message);}
  finally{btn.disabled=false;}
};
let searchTimer;
$('search').oninput=()=>{limitPages=1;clearTimeout(searchTimer);searchTimer=setTimeout(refresh,250);};
for (const id of ['status','brand','reason']) $(id).onchange=()=>{limitPages=1;refresh();};
$('more').onclick=()=>{limitPages++;refresh();};
$('refresh').onclick=refresh;
async function info(which) {
  const box=$('infoView'); box.replaceChildren();
  const title=el('div','heading');const h=el('div');h.append(el('div','eyebrow','WORKSPACE SETTINGS'),el('h1','',which==='brands'?'Brand policies':'Integration'));title.append(h);box.append(title);
  const card=el('div','info-card');box.append(card);
  if (which==='brands') {
    card.append(el('h2','','Conversation policy'),el('p','','Brand policies control allowed actions and preferred languages. Edit brands.json and restart the service to apply changes.'));
    try {const cfg=await api('/api/policies');card.append(el('pre','',JSON.stringify(cfg,null,2)));}catch(e){error(e.message);}
  } else {
    card.append(el('h2','','Dellivery TMS'),el('p','','The rescue worker polls the open NDR feed, checks pincodes and sends idempotent write-backs. The customer channel is a local WhatsApp-style simulator.'),el('p','','Configure TMS_API_KEY and DEMO_MODE=0 to connect a sandbox tenant. The integration guide is in README.md.'));
  }
}
document.querySelectorAll('.nav').forEach(b=>b.onclick=()=>{
  view=b.dataset.view;
  document.querySelectorAll('.nav').forEach(n=>n.classList.toggle('active',n===b));
  const main=view==='overview'||view==='conversations';
  $('mainView').classList.toggle('hidden',!main);$('infoView').classList.toggle('hidden',main);
  $('crumb').textContent=({overview:'NDR Rescue',conversations:'Conversations',brands:'Brand policies',integration:'Integration'})[view];
  $('title').textContent=view==='conversations'?'Conversations':'NDR Rescue';
  if(main)refresh();else info(view);
});
refresh();setInterval(()=>{if(view==='overview'||view==='conversations')refresh();},5000);
