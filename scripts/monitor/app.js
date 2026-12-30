const $ = id => document.getElementById(id);
let state, active='p06ccb4', selected='', tab='prompt', detailData, requestId=0, polling=false;
const duration = seconds => {if(!Number.isFinite(seconds)||seconds<=0)return '—';const h=seconds/3600;return h<1?`${Math.max(1,Math.round(seconds/60))} min`:`${Math.round(h*10)/10} h`;};
const node = (tag, text, cls) => {const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e;};
async function get(url){const r=await fetch(url,{cache:'no-store'});if(!r.ok)throw Error(`Monitor request failed (${r.status})`);return r.json();}
function render(){
  $('total').textContent=`${state.total} / ${state.target}`;
  $('connection').textContent=state.done?'Sweep complete':state.alive?'Queue is live':'Queue is stopped';
  $('eta').textContent=state.done?'Complete':state.alive?`~ ${duration(state.eta_seconds)}`:'Paused';
  const finish=new Date((state.now+state.eta_seconds)*1000).toLocaleString([],{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'});
  $('eta-note').textContent=state.alive?`Around ${finish} · rough estimate, not a deadline`:'Estimate resumes when the queue is running';
  const live=state.runs.find(r=>r.status==='running'||r.status==='scoring');
  $('engine').textContent=live?`B=${live.batch} / ${live.workers} worker${live.workers===1?'':'s'}`:state.done?'Finished':'Idle';
  $('engine-note').textContent=live?.batch===4?'Current run batched · later runs sequential':'Sequential runs preserve the original comparison';
  $('runs').replaceChildren(...state.runs.map((r,i)=>{
    const b=node('button',undefined,`run ${r.label===active?'active':''}`);b.setAttribute('aria-pressed',String(r.label===active));
    b.append(node('div',`${String(i+1).padStart(2,'0')} / ${r.label.toUpperCase()}`,'run-index'));
    const line=node('div',undefined,'run-line');line.append(node('span',r.title,'run-name'),node('span',undefined,`dot ${r.status}`));
    const bar=node('div',undefined,'bar'),fill=node('i');fill.style.width=`${r.count/90*100}%`;bar.append(fill);
    b.append(line,bar,node('small',`${r.count}/90 saved · ${r.status}`));
    b.onclick=()=>{active=r.label;selected='';detailData=null;render();loadDetail().catch(showError);};return b;
  }));
  const r=state.runs.find(r=>r.label===active);
  $('run-code').textContent=r.label.toUpperCase();$('title').textContent=r.title;$('status').textContent=r.status;
  $('description').textContent=r.description;
  $('settings').replaceChildren(...[`Batch ${r.batch}`,`${r.workers} workers`,`Call contract ${r.contract?'ON':'OFF'}`,`Seed ${r.seed}`,'30 tasks × tiers A/B/C'].map(t=>node('span',t)));
  $('flow').replaceChildren(...r.steps.flatMap((s,i)=>{const e=node('div',undefined,'flow-step');e.append(node('small',`STEP ${i+1}`),document.createTextNode(s));return i?[node('span','→','flow-arrow'),e]:[e];}));
  const metrics=[[`${r.count}/90`,'Saved generations'],[r.scored?`${r.passed}/${r.scored}`:'Pending','Strict passes / scored'],[r.label.startsWith('p06')?`${r.in_loop_passed}/${r.count}`:'—','In-loop passes · not final scores'],[r.status==='complete'?'Done':`~ ${duration(r.eta_seconds)}`,`Run time left · ${r.eta_basis}`]];
  $('metrics').replaceChildren(...metrics.map(([value,label])=>{const e=node('div',value,'metric');e.append(node('small',label));return e;}));
  $('log').textContent=state.log||'No activity log yet.';
  $('updated').textContent=`Updated ${new Date(state.now*1000).toLocaleTimeString()}`;
}
async function loadDetail(){
  const id=++requestId,run=active;
  const [task='',tier='']=selected.split('|');
  const d=await get(`/api/detail?run=${encodeURIComponent(run)}&task=${encodeURIComponent(task)}&tier=${encodeURIComponent(tier)}`);
  if(id!==requestId||run!==active)return;
  detailData=d;
  $('records').replaceChildren(...d.items.map(r=>{const o=node('option',`${r.func_name||r.task_id} · tier ${r.tier} · ${r.verdict?(r.verdict.passed?'strict pass':'strict fail'):r.in_loop===true?'loop pass':'unscored'}`);o.value=`${r.task_id}|${r.tier}`;return o;}));
  if(d.selected){selected=`${d.selected.task_id}|${d.selected.tier}`;$('records').value=selected;$('record-meta').textContent=`${d.selected.task_id} · tier ${d.selected.tier} · ${Number(d.selected.tokens||0).toLocaleString()} generated tokens${d.selected.rounds?` · ${d.selected.rounds} generation/execution cycles`:''} · ${d.selected.finish||'saved'}`;}
  else{$('records').append(node('option','No saved results yet'));$('record-meta').textContent='This run has not saved an output yet.';}
  renderTab();
}
function renderTab(){
  const d=detailData?.selected;
  const help={prompt:'Initial generation prompt, reconstructed from the current frozen template and dataset context. Later repair/review prompts are not retained as a complete call trace.',output:'Final saved test module produced by the model for this task and tier.',feedback:'Sandbox outcomes recorded after each execution. An in-loop pass is provisional until strict scoring.',verdict:'Independent strict evaluation against the real function, including focal execution and available mutation results.'};
  $('tab-help').textContent=help[tab];
  document.querySelectorAll('[data-tab]').forEach(b=>{b.classList.toggle('selected',b.dataset.tab===tab);b.setAttribute('aria-selected',String(b.dataset.tab===tab));});
  $('code').textContent=!d?'No output saved for this run yet.':tab==='verdict'?(d.verdict?JSON.stringify(d.verdict,null,2):'Strict scoring has not reached this result yet. It runs after generation finishes.'):tab==='feedback'?(d.feedback||'No sandbox execution transcript is saved for this result. Model review patterns do not run a sandbox inside their loop.'):(d[tab]||'No saved content.');
}
function showError(e){$('error').hidden=false;$('error').textContent=`Connection issue: ${e.message}. Showing the last available data; retrying automatically.`;$('connection').textContent='Connection interrupted';}
async function refresh(){if(polling)return;polling=true;try{state=await get('/api/status');render();await loadDetail();$('error').hidden=true;}catch(e){showError(e);}finally{polling=false;}}
$('records').onchange=()=>{selected=$('records').value;loadDetail().catch(showError);};
document.querySelectorAll('[data-tab]').forEach(b=>b.onclick=()=>{tab=b.dataset.tab;renderTab();});
refresh();setInterval(refresh,10000);
