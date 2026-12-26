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
const languageNames={en:'English',hinglish:'Hinglish',hi:'Hindi',ta:'Tamil'};
const actionNames={reattempt:'Reschedule',address_update:'Address update',prepaid:'Prepaid switch',rto:'Return to sender'};
let policyBrand='default';
function settingsHeading(name,description) {
  const box=$('infoView');box.replaceChildren();
  const title=el('div','heading'),h=el('div');
  h.append(el('div','eyebrow','WORKSPACE SETTINGS'),el('h1','',name),el('p','',description));
  title.append(h);box.append(title);return box;
}
function choiceGroup(title,values,names,checked) {
  const group=el('fieldset','setting-group');group.append(el('legend','',title));
  values.forEach(value=>{
    const label=el('label','choice'),input=el('input');input.type='checkbox';input.value=value;
    input.checked=checked.includes(value);label.append(input,el('span','',names[value]||value));group.append(label);
  });
  return group;
}
async function showBrands() {
  const data=await api('/api/policy-settings');
  if(view!=='brands')return;
  const box=settingsHeading('Brand policies','Manage conversation preferences for each brand.');
  const card=el('div','info-card settings-card');box.append(card);
  const label=el('label','setting-label','Brand'),select=el('select','setting-select');
  const brands=['default',...data.brands.filter(b=>b!=='default')];
  if(!brands.includes(policyBrand))policyBrand='default';
  brands.forEach(b=>{const opt=el('option','',b==='default'?'Default policy':b);opt.value=b;select.append(opt);});
  select.value=policyBrand;label.append(select);card.append(label);
  const form=el('form','settings-form');card.append(form);
  function draw() {
    form.replaceChildren();
    const brand=select.value;policyBrand=brand;
    const cfg=data.policies[brand]||data.policies.default||{tone:data.tones[0],languages:data.languages,allowed_actions:data.actions};
    const source=data.overrides.includes(brand)?'Saved override':data.policies[brand]?'Configured policy':'Uses default policy';
    form.append(el('span','policy-badge',source));
    const toneLabel=el('label','setting-label','Tone'),tone=el('select','setting-select');
    [...new Set([...data.tones,cfg.tone])].forEach(t=>{const opt=el('option','',t);opt.value=t;tone.append(opt);});
    tone.value=cfg.tone;toneLabel.append(tone);form.append(toneLabel);
    const langs=choiceGroup('Supported languages',data.languages,languageNames,cfg.languages||data.languages);
    const actions=choiceGroup('Allowed actions',data.actions,actionNames,cfg.allowed_actions||data.actions);
    form.append(langs,actions);
    const buttons=el('div','setting-buttons'),save=el('button','primary','Save changes');
    save.type='submit';buttons.append(save);
    if(data.overrides.includes(brand)){
      const reset=el('button','outline','Reset override');reset.type='button';
      reset.onclick=async()=>{try{await api('/api/policies/reset',{brand});await showBrands();error('Policy override reset.');}catch(e){error(e.message);}};
      buttons.append(reset);
    }
    form.append(buttons);
    form.onsubmit=async e=>{
      e.preventDefault();
      const checked=g=>[...g.querySelectorAll('input:checked')].map(x=>x.value);
      const languages=checked(langs);
      if(!languages.length){error('Choose at least one language.');return;}
      save.disabled=true;
      try{await api('/api/policies',{brand,policy:{tone:tone.value,languages,allowed_actions:checked(actions)}});
        await showBrands();error('Policy saved.');
      }catch(e){error(e.message);save.disabled=false;}
    };
  }
  select.onchange=draw;draw();
  box.append(el('p','settings-note','Actions and languages apply to subsequent messages. Tone applies to new conversation greetings. STOP remains available for every policy.'));
}
function dateLabel(value) {return value?new Date(value*1000).toLocaleString():'—';}
async function showIntegration() {
  const d=await api('/api/integration');
  if(view!=='integration')return;
  const box=settingsHeading('Integration','Monitor the TMS connection, sync and write-backs.');
  const card=el('div','info-card settings-card'),head=el('div','setting-header');
  head.append(el('h2','','Dellivery TMS'));
  const refresh=el('button','outline','Refresh');refresh.onclick=()=>showIntegration().catch(e=>error(e.message));
  head.append(refresh);card.append(head);box.append(card);
  const state=d.mode==='demo'?'Demo simulator':!d.configured?'Not configured':
    ({connected:'Connected',syncing:'Syncing',error:'Sync failed',waiting:'Waiting for first sync',stopped:'Stopped'})[d.sync.state]||'Waiting';
  const badge=el('span','connection-badge '+(state==='Connected'?'connected':state==='Sync failed'?'failed':''),state);
  card.append(badge);
  const grid=el('div','status-grid');
  const fields=[['Environment',d.mode==='demo'?'Demo':'Sandbox'],['Last successful full sync',dateLabel(d.sync.last_success)],
    ['Last sync started',dateLabel(d.sync.last_started)],['Last sync failure',dateLabel(d.sync.last_failure)],
    ['Events in current / last scan',d.sync.events_seen],['Pages in current / last scan',d.sync.pages_seen],
    ['Local conversations',d.conversations],['Customer channel',d.channel]];
  fields.forEach(([k,v])=>{const item=el('div','status-item');item.append(el('span','',k),el('strong','',v));grid.append(item);});
  card.append(grid,el('h3','','Write-back queue'));
  const writes=el('div','status-grid');
  [['Completed',d.writes.done],['Pending',d.writes.pending],['Failed',d.writes.failed]].forEach(([k,v])=>{
    const item=el('div','status-item');item.append(el('span','',k),el('strong','',v));writes.append(item);
  });
  card.append(writes);
  box.append(el('p','settings-note','Sync status reflects this server session. A connection is confirmed after a full successful scan. Configure TMS_API_KEY and DEMO_MODE=0 in the launch environment for sandbox mode.'));
}
async function info(which) {
  try {if(which==='brands')await showBrands();else await showIntegration();}
  catch(e){error(e.message);}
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
setInterval(()=>{if(view==='integration')showIntegration().catch(e=>error(e.message));},15000);
