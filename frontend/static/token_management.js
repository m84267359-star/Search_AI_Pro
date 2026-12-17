(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const workspace = $('workspace');
  const fmt = n => Number(n ?? 0).toLocaleString('en-IN');
  const el = (tag, value, cls) => {
    const node = document.createElement(tag);
    if (value !== undefined) node.textContent = String(value ?? '');
    if (cls) node.className = cls;
    return node;
  };
  async function req(url, method = 'GET', data) {
    const headers = {'Accept': 'application/json'};
    if (method !== 'GET') {
      headers['X-CSRF-Token'] = document.querySelector('meta[name="csrf-token"]').content;
      headers['Content-Type'] = 'application/json';
    }
    const res = await fetch(url, {method, credentials:'same-origin', cache:'no-store', headers,
      ...(data !== undefined ? {body:JSON.stringify(data)} : {})});
    const result = await res.json().catch(() => ({}));
    if (!res.ok) throw Error(result.error || `Request failed (${res.status})`);
    return result;
  }
  function button(label, handler, cls) {
    const b = el('button', label, cls); b.type = 'button'; b.addEventListener('click', handler); return b;
  }
  function field(label, input) {
    const wrapper = el('label', undefined, 'nt-field');
    wrapper.append(el('span', label), input); return wrapper;
  }
  function number(value='', min=1) {
    const n = el('input'); n.type='number'; n.min=String(min); n.step='1'; n.required=true; n.value=value; return n;
  }
  function integer(input, min=1) {
    const value = Number(input.value);
    if (input.value.trim()==='' || !Number.isSafeInteger(value) || value<min) throw Error('Enter a valid whole number.');
    return value;
  }
  function reason() { const t=el('textarea'); t.maxLength=500; t.rows=2; t.required=true; t.placeholder='Explain the reason'; return t; }
  function note(value) { const v=value.value.trim(); if (!v) throw Error('Enter a reason.'); return v; }
  function cards(values) {
    const grid=el('div',undefined,'nt-cards');
    for(const [label,value] of values) { const c=el('div',undefined,'nt-card'); c.append(el('span',label),el('strong',value)); grid.append(c); }
    return grid;
  }
  function table(title, headings, rows) {
    const box=el('section',undefined,'nt-sub'); box.append(el('h3',title));
    if(!rows.length){box.append(el('p','No records yet.','nt-muted'));return box;}
    const wrap=el('div',undefined,'nt-table-wrap'), t=el('table'), head=el('thead'), h=el('tr'), body=el('tbody');
    headings.forEach(x=>{const cell=el('th',x);cell.scope='col';h.append(cell);});head.append(h);
    rows.forEach(row=>{const tr=el('tr');row.forEach(value=>{const td=el('td'); if(value instanceof Node)td.append(value);else td.textContent=String(value??'—');tr.append(td);});body.append(tr);});
    t.append(head,body);wrap.append(t);box.append(wrap);return box;
  }
  function page(id,title,render,admin=false) {
    const parent=$(id); if(!parent || !workspace)return;
    const root=el('section',undefined,'nt-root'), bar=el('div',undefined,'nt-bar'), content=el('div'), status=el('p','','nt-status');
    status.setAttribute('role','status'); root.hidden=true;
    bar.append(el('h2',title),button('Refresh',()=>{if(!writing)load();}));root.append(bar,status,content);
if (parent.id === 'usage-page') {
    parent.prepend(root);
} else {
    parent.append(root);
}

    let epoch=0,writing=false,wasVisible=false;
    const visible=()=>!workspace.hidden && !parent.hidden && (!admin || !$('admin-tab').hidden);
    function clear(){epoch++;content.replaceChildren();status.textContent='';root.hidden=true;}
    async function load(message='') {
      if(!visible())return;
      const ticket=++epoch;root.hidden=false;content.replaceChildren();status.textContent='Loading token information…';
      const valid=()=>epoch===ticket && visible();
      async function act(fn,confirmation) {
        if(writing || !valid())return;
        try {
          // Validate and confirm before making any changes.
          if(confirmation && !window.confirm(confirmation))return;
          writing=true;
          const controls=[...content.querySelectorAll('button,input,textarea,select')].filter(x=>!x.disabled);
          controls.forEach(x=>x.disabled=true);status.textContent='Saving…';
          try { await fn(); if(valid())await load('Saved successfully.'); }
          catch(e){if(valid())status.textContent=e.message+' Check the current state before retrying.';}
          finally{controls.forEach(x=>x.disabled=false);}
        } finally {writing=false;}
      }
      try {
        const node=await render(act,valid,()=>load());
        if(valid()){content.replaceChildren(node);status.textContent=message;}
      } catch(e){if(valid())status.textContent=e.message;}
    }
    function observe(){const now=visible();if(now&&!wasVisible)load();if(!now&&wasVisible)clear();wasVisible=now;}
    const observer=new MutationObserver(observe);
    [parent,workspace,$('admin-tab')].filter(Boolean).forEach(x=>observer.observe(x,{attributes:true,attributeFilter:['hidden']}));
    $('logout')?.addEventListener('click',()=>{clear();wasVisible=false;});
    observe();
  }
  async function userView(act) {
    const [b,h,dr,legacy]=await Promise.all([req('/api/tokens/balance'),req('/api/tokens/history'),req('/api/tokens/daily-requests'),req('/api/tokens/requests')]);
    const view=el('div',undefined,'nt-stack nt-user-v2');
    view.append(el('p',b.enforcement_enabled?'Token enforcement is active.':b.chat_test_enabled?'Chatbot token enforcement is active for this test account. Other AI features are not yet enforced.':'Global token enforcement is disabled. Usage here reflects metered requests only.','nt-notice'));
    const hero=el('section',undefined,'nt-hero');
    const total=Number(b.effective_daily_limit)||0, used=Number(b.consumed)||0, held=Number(b.reserved)||0;
    hero.append(el('span','Available tokens today','nt-muted'),el('strong',fmt(b.daily_remaining),'nt-hero-value'),el('p',`${fmt(total)} tokens allocated for ${b.day_ist} (IST)`,'nt-muted'));
    if(total>0){
      const track=el('div',undefined,'nt-meter');track.setAttribute('role','img');track.setAttribute('aria-label',`Consumed ${used}, reserved ${held}, available ${b.daily_remaining}`);
      const consumed=Math.min(100,used/total*100),reserved=Math.min(100-consumed,held/total*100);
      for(const [cls,pct] of [['nt-used',consumed],['nt-held',reserved],['nt-free',100-consumed-reserved]]){const part=el('span',undefined,cls);part.style.width=Math.max(0,pct)+'%';track.append(part);}
      hero.append(track);
      const legend=el('div',undefined,'nt-legend');legend.append(el('span',`Consumed ${fmt(used)}`,'nt-used-label'),el('span',`Reserved ${fmt(held)}`,'nt-held-label'),el('span',`Available ${fmt(b.daily_remaining)}`,'nt-free-label'));hero.append(legend);
    }
    hero.append(el('p','Unused daily tokens expire at midnight IST. A fresh base allocation is available the next day.','nt-muted'));
    if(!b.initialized)hero.append(el('p','Default daily allocation applies automatically on your first metered request.','nt-muted'));
    view.append(hero,cards([['Daily allocation',fmt(b.base_daily_limit)],['Consumed today',fmt(used)],['Additional approved today',fmt(b.temporary_daily_tokens)],['Reserved',fmt(held)]]));
    if(b.ai_blocked)view.append(el('p','AI access is blocked wherever token enforcement is active.','nt-notice'));
    const form=el('form',undefined,'nt-sub nt-form nt-compact'),amount=number(),why=reason(),submit=el('button','Submit request','primary');submit.type='submit';
    const pending=dr.requests.some(x=>x.status==='pending');submit.disabled=amount.disabled=why.disabled=pending;
    const presets=el('div',undefined,'nt-presets');
    function sync(){for(const btn of presets.children)btn.setAttribute('aria-pressed',String(amount.value!==''&&Number(amount.value)===Number(btn.dataset.amount)));}
    for(const n of [1000,5000,10000,25000]){const btn=button(fmt(n),()=>{amount.value=String(n);sync();});btn.dataset.amount=String(n);btn.disabled=pending;presets.append(btn);}
    amount.addEventListener('input',sync);sync();
    const fields=el('div',undefined,'nt-form-fields');fields.append(field('Amount',amount),field('Reason',why));
    form.append(el('h3','Request additional tokens'),el('p','Approved tokens can be used today only. They do not carry forward.','nt-muted'),presets,fields,submit);
    if(pending)form.append(el('p','A request is already pending today.','nt-muted'));
    form.addEventListener('submit',e=>{e.preventDefault();if(!pending)act(()=>req('/api/tokens/daily-requests','POST',{amount:integer(amount),reason:note(why)}));});
    function badge(status){return el('span',status,'nt-state nt-state-'+(['pending','approved','rejected','cancelled'].includes(status)?status:'other'));}
    const histories=el('div',undefined,'nt-histories');
    histories.append(table('Token request history - latest 100',['IST date','Requested','Approved','Status','Reason'],dr.requests.map(x=>[x.day_ist,fmt(x.requested_tokens),fmt(x.approved_tokens),badge(x.status),x.reason])),table('Historical transactions - latest 100',['Date','Type','Tokens','Reason'],h.history.map(x=>[x.created_at,x.kind,fmt(x.amount),x.reason])));
    view.append(form,histories);
    if(legacy.requests.length){const archive=el('details',undefined,'nt-sub');archive.append(el('summary','Previous permanent-balance requests (read only)'),table('Archived requests',['Date','Requested','Approved','Status','Reason'],legacy.requests.map(x=>[x.created_at,fmt(x.requested_tokens),fmt(x.approved_tokens),x.status==='pending'?'Archived - not actionable':x.status,x.reason])));view.append(archive);}
    return view;
  }
  async function adminView(act,valid) {
    const [u,p,r,a,dr]=await Promise.all([req('/api/admin/tokens/users'),req('/api/admin/tokens/policy'),req('/api/admin/tokens/requests?status=all'),req('/api/admin/tokens/audit'),req('/api/admin/tokens/daily-requests')]);
    const view=el('div',undefined,'nt-stack nt-admin-v2'), policy=p.policy;
    function state(label,kind){return el('span',label,'nt-admin-state nt-admin-'+kind);}
    const overview=el('div',undefined,'nt-admin-overview');
    const pendingCount=dr.requests.filter(x=>x.status==='pending').length;
    overview.append(state(policy.enforcement_enabled?'Enforcement active':'Enforcement disabled',policy.enforcement_enabled?'active':'neutral'),el('span',`${fmt(pendingCount)} pending in loaded requests`,'nt-muted'));view.append(overview);
    view.append(el('p',policy.enforcement_enabled?'Token enforcement is active.':'Global token enforcement is disabled. Scoped chatbot testing may still be active. Account changes are stored.','nt-notice'),cards([['Registered users',fmt(u.total_users)],['Initialized accounts',fmt(u.initialized_accounts)],['Default daily limit',fmt(policy.default_daily_limit)],['Concurrent requests',fmt(policy.max_concurrent)],['Requests / minute',fmt(policy.requests_per_minute)]]));
    const users=el('div',undefined,'nt-sub nt-admin-users'), search=el('input'), selection=el('select'), daily=number('',0), block=el('input');block.type='checkbox';search.placeholder='Search users by email';search.setAttribute('aria-label','Filter loaded users');selection.setAttribute('aria-label','Select user');
    let offset=0, rows=u.users, more=u.has_more, loading=false;
    const list=el('div',undefined,'nt-admin-list'), pager=el('div',undefined,'nt-actions nt-admin-pager'), summary=el('span','','nt-muted');
    function selected(){const found=rows.find(x=>String(x.user_id)===selection.value);if(!found)throw Error('Select a user first.');return found;}
    function populate(){const filtered=rows.filter(x=>x.email.toLowerCase().includes(search.value.toLowerCase()));const prior=selection.value;selection.replaceChildren(new Option('Select a user',''));filtered.forEach(x=>selection.add(new Option(x.email+(x.initialized?'':' (not initialized)'),x.user_id)));if(filtered.some(x=>String(x.user_id)===prior))selection.value=prior;list.replaceChildren(table('User accounts',['Email','Daily allocation','Extra today','Consumed today','Reserved','Available today','AI block'],filtered.map(x=>[button(x.email,()=>{selection.value=String(x.user_id);selection.dispatchEvent(new Event('change'));selection.focus();},'nt-user-pick'),fmt(x.base_daily_limit),fmt(x.temporary_daily_tokens),fmt(x.consumed),fmt(x.reserved),fmt(x.daily_remaining),state(x.ai_blocked?'Blocked setting':'Allowed setting',x.ai_blocked?'blocked':'active')])));summary.textContent=`Showing ${rows.length} users from offset ${offset}`;prev.disabled=offset===0||loading;next.disabled=!more||loading;sync();}
    const dailySummary=el('div',undefined,'nt-admin-selected-summary');
    const selectedCaption=el('span','Choose a user to manage tokens.','nt-admin-selection');
    function sync(){
      const x=rows.find(y=>String(y.user_id)===selection.value);
      daily.value=x?x.base_daily_limit:'';block.checked=!!x?.ai_blocked;
      selectedCaption.textContent=x?x.email:'Choose a user to manage tokens.';
      dailySummary.replaceChildren(...cards([['Daily allocation',x?fmt(x.base_daily_limit):'—'],['Extra today',x?fmt(x.temporary_daily_tokens):'—'],['Consumed today',x?fmt(x.consumed):'—'],['Available today',x?fmt(x.daily_remaining):'—']]).children);
      for(const c of [daily,block,saveButton,tempAmount,tempReason,tempGrant,tempRevoke,...presets.children])c.disabled=!x;
      for(const b of list.querySelectorAll('.nt-user-pick')){const active=!!x&&b.textContent===x.email;b.closest('tr')?.classList.toggle('nt-selected-row',active);}
    }
    async function changePage(n){if(loading)return;loading=true;prev.disabled=next.disabled=true;try{const d=await req('/api/admin/tokens/users?offset='+n);if(!valid())return;offset=n;rows=d.users;more=d.has_more;selection.value='';}catch(e){if(valid())alert(e.message);}finally{loading=false;if(valid())populate();}}
    const prev=button('Previous',()=>changePage(Math.max(0,offset-100))),next=button('Next',()=>changePage(offset+100));pager.append(prev,summary,next);
    search.addEventListener('input',populate);selection.addEventListener('change',()=>{tempAmount.value='';tempReason.value='';syncPresets();sync();});
    function operation(label,prepare){return button(label,()=>{try{const x=selected();const [url,method,data,message]=prepare(x);act(()=>req(url,method,data),message);}catch(e){alert(e.message);}},label==='Revoke tokens'?'danger':undefined);}
    const saveButton=operation('Save account settings',x=>['/api/admin/tokens/users/'+x.user_id,'PATCH',{daily_limit:integer(daily,0),ai_blocked:block.checked},`Set recurring daily allocation and AI block setting for ${x.email}?`]);
    const controls=el('section',undefined,'nt-admin-controls');
    const heading=el('div',undefined,'nt-admin-section-title');heading.append(el('h3','Manage selected account'),selectedCaption);
    controls.append(heading,dailySummary);
    const settings=el('div',undefined,'nt-sub nt-admin-settings');
    const blockField=field('Block AI access',block);blockField.classList.add('nt-admin-check');
    settings.append(el('h3','Account settings'),el('p','Set the number of tokens this user receives each day.','nt-admin-help'),field('Recurring daily allocation',daily),blockField,el('p','AI blocking applies when token enforcement is active for this user and feature.','nt-admin-help'),saveButton);saveButton.classList.add('primary');
    const controlGrid=el('div',undefined,'nt-admin-control-grid');
    const temp=el('div',undefined,'nt-sub nt-admin-extra'),tempAmount=number(),tempReason=reason(),tempActions=el('div',undefined,'nt-actions');
    function tempOperation(revoke){return operation(revoke?'Revoke extra tokens':'Grant additional tokens',x=>{const n=integer(tempAmount);return ['/api/admin/tokens/daily-'+(revoke?'revoke':'grant'),'POST',{user_id:x.user_id,amount:n,reason:note(tempReason)},`${revoke?'Revoke':'Grant'} ${fmt(n)} additional tokens for ${x.email} for the current IST day only? Recurring daily allocation will not change.`];});}
    const tempGrant=tempOperation(false),tempRevoke=tempOperation(true);tempGrant.classList.add('nt-admin-grant');tempRevoke.classList.add('nt-admin-revoke');tempActions.append(tempGrant,tempRevoke);
    const presets=el('div',undefined,'nt-admin-presets');
    function syncPresets(){for(const b of presets.children)b.setAttribute('aria-pressed',String(tempAmount.value!==''&&Number(tempAmount.value)===Number(b.dataset.amount)));}
    for(const n of [1000,5000,10000,25000]){const b=button('+'+fmt(n),()=>{tempAmount.value=String(n);syncPresets();});b.dataset.amount=String(n);presets.append(b);}
    tempAmount.addEventListener('input',syncPresets);syncPresets();
    temp.append(el('h3','Additional tokens for today'),el('p','Extra tokens expire at midnight IST. The regular daily allocation stays unchanged.','nt-admin-help'),presets,field('Token amount',tempAmount),field('Reason',tempReason),tempActions);
    controlGrid.append(temp,settings);controls.append(controlGrid);
    const picker=el('div',undefined,'nt-admin-picker');picker.append(field('Search users',search),field('Selected user',selection));
    users.append(el('h3','Manage user accounts'),picker,controls,list,pager);populate();view.append(users);
    const dailyRows=dr.requests.map(x=>{const controls=el('div',undefined,'nt-actions');if(x.status==='pending'){const n=number(x.requested_tokens);n.max=String(x.requested_tokens);n.setAttribute('aria-label','Daily approval amount');controls.append(n,button('Approve today',()=>{try{const value=integer(n);if(value>x.requested_tokens)throw Error('Amount exceeds request.');act(()=>req('/api/admin/tokens/daily-requests/'+encodeURIComponent(x.id)+'/decision','POST',{approved:true,amount:value}),`Approve ${fmt(value)} daily tokens for ${x.email} on ${x.day_ist} IST only?`);}catch(e){alert(e.message);}}),button('Reject',()=>act(()=>req('/api/admin/tokens/daily-requests/'+encodeURIComponent(x.id)+'/decision','POST',{approved:false}),`Reject daily request from ${x.email}?`)));}else controls.textContent=x.status==='expired'?'Expired':'Reviewed';return [x.email,x.day_ist,fmt(x.requested_tokens),x.reason,state(x.status,x.status==='pending'?'pending':x.status==='approved'?'active':x.status==='rejected'?'blocked':'neutral'),fmt(x.approved_tokens),controls];});
    view.append(table('Additional token requests - current pending first, up to 100',['User','IST date','Requested','Reason','Status','Approved','Review'],dailyRows));
    if(r.requests.length){const archive=el('details',undefined,'nt-sub');archive.append(el('summary','Previous permanent-balance requests (read only)'),table('Archived requests',['User','Requested','Reason','Status','Approved'],r.requests.map(x=>[x.email,fmt(x.requested_tokens),x.reason,x.status==='pending'?'Archived - not actionable':x.status,fmt(x.approved_tokens)])));view.append(archive);}
    view.append(table('Admin audit logs - latest 100',['Date','Actor ID','User ID','Action','Details'],a.logs.map(x=>[x.created_at,x.actor_id,x.target_user_id,x.action,typeof x.details==='string'?x.details:JSON.stringify(x.details)])));
    return view;
  }
  page('usage-page','My Tokens',userView);
  page('admin-page','Token Management',adminView,true);
})();

// NEXUS_DAILY_ADMIN_UI_V3
