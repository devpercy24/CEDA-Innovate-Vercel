(() => {
  'use strict';
  const cookie = name => document.cookie.split('; ').find(row=>row.startsWith(name+'='))?.slice(name.length+1) || '';
  const csrf = () => decodeURIComponent(cookie('ceda_csrf'));

  // Client-side preview only. The server recalculates all money with Decimal.
  const fields = document.querySelector('.finance-fields');
  if (fields) {
    const format = n => Number.isFinite(n) ? 'BWP ' + n.toLocaleString('en-BW',{minimumFractionDigits:2,maximumFractionDigits:2}) : '—';
    const get = key => parseFloat(fields.querySelector(`[name="${key}"]`)?.value || '0');
    const update = () => {
      const initial=get('startup_cost'),available=get('funding_available'),sales=get('monthly_revenue'),cost=get('monthly_cost');
      document.querySelector('#preview-gap').textContent=format(Math.max(0,initial-available));
      document.querySelector('#preview-cash').textContent=format(sales-cost);
    };
    fields.addEventListener('input',update);update();
  }
  // One-form weighted evaluation: readable sliders, optional evidence, live preview.
  const scorecard=document.getElementById('batch-scorecard');
  if(scorecard){
    const lines=[...scorecard.querySelectorAll('.scorecard-line')];
    const update=()=>{
      const total=lines.reduce((sum,line)=>{
        const score=Number(line.querySelector('input[type=range]').value);
        line.querySelector('output').textContent=String(score);
        return sum+score*Number(line.dataset.weight)/100;
      },0);
      scorecard.querySelector('#weighted-total').textContent=total.toFixed(2);
    };
    lines.forEach(line=>{
      line.querySelector('input[type=range]').addEventListener('input',update);
      const toggle=line.querySelector('.comment-toggle');
      toggle.addEventListener('click',()=>{
        const box=line.querySelector('.scorecard-comment');
        box.hidden=!box.hidden;toggle.setAttribute('aria-expanded',String(!box.hidden));
        toggle.textContent=box.hidden?'Add evidence':'Hide evidence';
      });
    });
    update();
  }
  // Subtle landing preview: animate the existing stage list without changing layout.
  const tracker=document.querySelector('.tracker');
  if(tracker && !window.matchMedia('(prefers-reduced-motion: reduce)').matches){
    const steps=[...tracker.querySelectorAll('.tracker-step')];
    let active=0;
    if(steps.length>1)window.setInterval(()=>{
      steps[active].classList.remove('current');
      active=(active+1)%steps.length;
      steps[active].classList.add('current');
    },3200);
  }
  const tabs = [...document.querySelectorAll('.assessment-tab')];
  tabs.forEach(button => button.addEventListener('click',() => {
    tabs.forEach(t=>{const active=t===button;t.classList.toggle('is-active',active);t.setAttribute('aria-selected',String(active));});
    document.querySelectorAll('.assessment-tab-panel').forEach(panel=>{panel.hidden=panel.id!==button.dataset.tab;});
  }));
  document.querySelectorAll('select[data-table-filter]').forEach(select=>{
    const table=document.getElementById(select.dataset.tableFilter);
    if(!table)return;
    select.addEventListener('change',()=>{
      table.querySelectorAll('tbody tr[data-status]').forEach(row=>{row.hidden=select.value!=='all'&&row.dataset.status!==select.value;});
    });
  });
  // Lightweight near-live updates, without broad access or unsafe HTML injection.
  const badge=document.getElementById('notifications-badge');
  if(badge){
    const refreshBadge=async()=>{
      try{
        const response=await fetch('/api/v1/notifications/unread-count',{credentials:'same-origin',cache:'no-store'});
        if(!response.ok)return;
        const payload=await response.json();const unread=Number(payload.unread)||0;
        badge.hidden=unread===0;badge.textContent=unread>9?'9+':String(unread);
      }catch{};
    };
    refreshBadge();window.setInterval(refreshBadge,30000);
  }
  // Filtering never changes read state: it remains stored on the server.
  const notificationList=document.querySelector('#notification-list');
  if(notificationList){
    const filters=[...document.querySelectorAll('[data-notification-filter]')];
    const noUnread=document.querySelector('#notification-no-unread');
    const entries=[...notificationList.querySelectorAll('.notification-entry')];
    filters.forEach(button=>button.addEventListener('click',()=>{
      const mode=button.dataset.notificationFilter;
      filters.forEach(other=>{
        const chosen=button===other;
        other.classList.toggle('is-selected',chosen);
        other.setAttribute('aria-pressed',String(chosen));
      });
      let visible=0;
      entries.forEach(item=>{
        item.hidden=mode==='unread'&&item.dataset.notificationState!=='unread';
        if(!item.hidden)visible++;
      });
      if(noUnread)noUnread.hidden=!(mode==='unread'&&visible===0);
    }));
  }
  // Authenticated live support: safe text rendering, status updates and queue position.
  const chatContainer=document.getElementById('chat-messages');
  if(chatContainer){
    const refreshChat=async()=>{
      try{
        const response=await fetch(`/api/v1/chat/${chatContainer.dataset.roomId}/messages`,{credentials:'same-origin',cache:'no-store'});
        if(!response.ok)return;
        const data=await response.json();
        const messages=data.messages || [];
        const signature=messages.map(m=>m.kind+':'+m.id).join('|');
        const status=document.querySelector('#chat-state');
        const queue=document.querySelector('#queue-description');
        const badge=document.querySelector('#chat-status-indicator');
        const description=data.state==='waiting'?'In queue · Position '+data.position:
          ['active','open'].includes(data.state)?'Connected to a consultant':'Conversation closed';
        if(status)status.textContent=description;
        if(queue)queue.textContent=data.state==='waiting'?(data.position===1?'You are next in line. Leave a message while you wait.':'You are number '+data.position+' in the waiting queue. Leave a message while you wait.'):description;
        if(badge)badge.textContent=data.state==='active'?'Connected':data.state;
        if(chatContainer.dataset.signature===signature)return;
        chatContainer.dataset.signature=signature;
        chatContainer.replaceChildren();
        messages.forEach(msg=>{
          const system=msg.kind==='system';
          const mine=!system&&String(msg.sender_id)===chatContainer.dataset.currentUser;
          const bubble=document.createElement('div');bubble.className='chat-bubble'+(system?' system-message':mine?' mine':'');
          const from=document.createElement('small');from.textContent=(system?'CEDA Support':mine?'You':'Consultant / applicant')+' · '+msg.created_at.slice(11,16);
          const body=document.createElement('p');body.textContent=msg.text;
          bubble.append(from,body);chatContainer.append(bubble);
        });
        chatContainer.scrollTop=chatContainer.scrollHeight;
      }catch{/* Server enforces permissions independently. */}
    };
    refreshChat();window.setInterval(refreshChat,4000);
  }
  // Searchable account directory and two-stage role assignment.
  const accountDialog=document.querySelector('#account-dialog');
  if(accountDialog){
    const cards=[...document.querySelectorAll('.account-tile')];
    const search=document.querySelector('#account-search');
    const filter=document.querySelector('#account-role-filter');
    const confirmDialog=document.querySelector('#role-confirm-dialog');
    const roleForm=document.querySelector('#role-change-form');
    const roleRadios=roleForm?[...roleForm.querySelectorAll('input[name="role"]')]:[];
    const statusForm=document.querySelector('#account-status-form');
    const roleLabels={submitter:'Applicant',evaluator:'Evaluator',adjudicator:'Adjudicator',agent:'Consultant',admin:'Administrator'};
    let originalRole='',selectedPerson='';
    const refine=()=>{
      let visible=0;
      cards.forEach(card=>{
        const show=card.dataset.accountName.includes((search?.value||'').trim().toLowerCase())&&
          ((filter?.value||'all')==='all'||card.dataset.accountRole===filter.value);
        card.hidden=!show;
        if(show)visible++;
      });
      const empty=document.querySelector('#account-no-results');
      if(empty)empty.hidden=visible>0;
    };
    search?.addEventListener('input',refine);
    filter?.addEventListener('change',refine);
    const selectedRole=()=>roleRadios.find(r=>r.checked)?.value||'';
    const refreshRoleSelection=()=>{
      const chosen=selectedRole(),change=chosen!==originalRole;
      roleRadios.forEach(input=>{
        input.closest('.role-option-card')?.classList.toggle('is-selected',input.checked);
      });
      const newPreview=document.querySelector('#new-role-preview');
      if(newPreview)newPreview.textContent=roleLabels[chosen]||'—';
      const summary=document.querySelector('#role-change-summary');
      if(summary)summary.textContent=change?'Review the permissions before saving.':'This account already has the selected role.';
      const submit=document.querySelector('#role-change-submit');
      if(submit)submit.disabled=!change;
    };
    roleRadios.forEach(radio=>radio.addEventListener('change',refreshRoleSelection));
    document.querySelectorAll('.account-manage').forEach(button=>button.addEventListener('click',()=>{
      const id=button.dataset.accountId,role=button.dataset.accountRole;
      const superAccount=button.dataset.accountSuper==='true';
      originalRole=role;selectedPerson=button.dataset.accountLabel;
      document.querySelector('#selected-account').textContent='Manage permissions';
      document.querySelector('#selected-account-name').textContent=selectedPerson;
      document.querySelector('#selected-account-email').textContent=button.dataset.accountEmail;
      document.querySelector('#selected-account-avatar').textContent=button.dataset.accountInitials;
      const status=document.querySelector('#account-dialog-status');
      status.replaceChildren();
      [superAccount?'Super administrator':roleLabels[role],
       button.dataset.accountStatus==='yes'?'Active':'Disabled',
       button.dataset.accountVerified==='yes'?'Verified':'Unverified'].forEach(item=>{
        const chip=document.createElement('span');chip.className='status';chip.textContent=item;status.append(chip);
      });
      if(roleForm){
        roleForm.action='/admin/users/'+encodeURIComponent(id)+'/role';
        roleForm.hidden=superAccount;
        roleForm.dataset.confirmed='no';
        const note=roleForm.querySelector('#role-change-reason');
        if(note)note.value='';
        roleRadios.forEach(radio=>{radio.checked=radio.value===role;});
        document.querySelector('#current-role-preview').textContent=roleLabels[role];
        refreshRoleSelection();
      }
      if(statusForm){
        statusForm.action='/admin/users/'+encodeURIComponent(id)+'/status';
        statusForm.hidden=superAccount||button.dataset.canManage!=='yes';
        const next=button.dataset.accountStatus==='yes'?'no':'yes';
        document.querySelector('#account-status-enabled').value=next;
        const action=document.querySelector('#account-status-btn');
        action.textContent=next==='yes'?'Enable account':'Disable account';
        action.dataset.actionName=action.textContent;
      }
      accountDialog.showModal();
    }));
    if(roleForm&&confirmDialog){
      roleForm.addEventListener('submit',event=>{
        if(roleForm.dataset.confirmed==='yes')return;
        // Registered before the generic AJAX submit handler below.
        event.preventDefault();event.stopImmediatePropagation();
        if(!roleForm.checkValidity()||selectedRole()===originalRole)return;
        document.querySelector('#role-confirm-person').textContent=selectedPerson;
        document.querySelector('#confirm-role-current').textContent=roleLabels[originalRole];
        document.querySelector('#confirm-role-new').textContent=roleLabels[selectedRole()];
        confirmDialog.showModal();
      });
      document.querySelector('#confirm-role-change')?.addEventListener('click',()=>{
        if(!roleForm.reportValidity())return;
        confirmDialog.close();
        roleForm.dataset.confirmed='yes';
        roleForm.requestSubmit();
        roleForm.dataset.confirmed='no';
      });
    }
    if(statusForm){
      statusForm.addEventListener('submit',event=>{
        if(statusForm.dataset.confirmed==='yes')return;
        event.preventDefault();event.stopImmediatePropagation();
        const action=document.querySelector('#account-status-btn')?.dataset.actionName||'Change access';
        if(window.confirm(action+' for '+selectedPerson+'? This action is audited.')){
          statusForm.dataset.confirmed='yes';
          statusForm.requestSubmit();
          statusForm.dataset.confirmed='no';
        }
      });
    }
  }
  document.querySelectorAll('[data-open-dialog]').forEach(btn=>btn.addEventListener('click',()=>{
    document.getElementById(btn.dataset.openDialog)?.showModal();
  }));
  document.querySelectorAll('[data-close-dialog]').forEach(btn=>btn.addEventListener('click',()=>btn.closest('dialog')?.close()));
  document.querySelectorAll('dialog').forEach(dialog=>dialog.addEventListener('click',event=>{
    if(event.target===dialog)dialog.close();
  }));
  // Show the saved submission summary once, then clear the query flag.
  const submittedDialog=document.getElementById('idea-submitted-dialog');
  if(submittedDialog){submittedDialog.showModal();
    if(window.history?.replaceState)window.history.replaceState(null,'',window.location.pathname);
  }
  // No unexpected navigation on applicant final submission: review in a modal first.
  const reviewDialog=document.getElementById('submission-review');
  const journeyForm=reviewDialog?.previousElementSibling;
  if(reviewDialog&&journeyForm?.tagName==='FORM'){
    journeyForm.addEventListener('submit',event=>{
      if(journeyForm.dataset.confirmed==='yes')return;
      if(!journeyForm.checkValidity())return;
      event.preventDefault();event.stopImmediatePropagation();reviewDialog.showModal();
    });
    document.querySelector('#confirm-submission')?.addEventListener('click',()=>{
      reviewDialog.close();journeyForm.dataset.confirmed='yes';journeyForm.requestSubmit();
    });
  }
  // Action feedback stays visible without dragging the page down.
  const showError=(message)=>{
    let toast=document.getElementById('ceda-toast');
    if(!toast){toast=document.createElement('div');toast.id='ceda-toast';toast.className='ceda-toast';
      toast.setAttribute('role','alert');toast.setAttribute('aria-live','assertive');
      const close=document.createElement('button');close.type='button';close.className='toast-close';
      close.textContent='×';close.setAttribute('aria-label','Dismiss notification');
      close.addEventListener('click',()=>toast.remove());toast.append(close);
      document.body.append(toast);
    }
    let text=toast.querySelector('.toast-message');
    if(!text){text=document.createElement('span');text.className='toast-message';toast.prepend(text);}
    text.textContent=message;
    toast.hidden=false;
  };
  // Confirm irreversible review/decision actions BEFORE the existing CSRF-aware
  // fetch handler. Results appear only after the server redirects successfully.
  const workflowDialog=document.getElementById('confirm-workflow-dialog');
  if(workflowDialog){
    const title=workflowDialog.querySelector('#confirm-workflow-heading');
    const subtitle=workflowDialog.querySelector('#confirm-workflow-subtitle');
    const details=workflowDialog.querySelector('#confirm-workflow-details');
    const confirm=workflowDialog.querySelector('#confirm-workflow-submit');
    let pendingForm=null,pendingSubmitter=null;
    const detail=(label,value)=>{const row=document.createElement('div'),dt=document.createElement('dt'),dd=document.createElement('dd');dt.textContent=label;dd.textContent=value||'—';row.append(dt,dd);details.append(row);};
    document.querySelectorAll('form[data-review-confirm]').forEach(form=>{
      form.addEventListener('submit',event=>{
        if(form.dataset.workflowConfirmed==='yes'||!form.checkValidity())return;
        event.preventDefault();event.stopImmediatePropagation();
        pendingForm=form;pendingSubmitter=event.submitter;
        details.replaceChildren();
        if(form.dataset.reviewConfirm==='decision'){
          const choice=form.querySelector('[name="new_status"]');
          const label=choice?.selectedOptions[0]?.textContent?.trim()||'';
          const note=form.querySelector('[name="note"]')?.value.trim()||'';
          title.textContent='Confirm final decision';
          subtitle.textContent='Check the decision for this application. You cannot undo it from this screen.';
          detail('Application',form.dataset.applicationReference);
          detail('Decision',label);detail('Rationale',note||'No rationale provided');
        }else{
          title.textContent='Submit evaluator review?';
          subtitle.textContent='Your scores and recommendation will be locked after submission.';
          detail('Weighted score', (form.querySelector('#weighted-total')?.textContent||'—')+' / 10');
          detail('Recommendation',form.querySelector('[name="recommendation"]')?.selectedOptions[0]?.textContent?.trim());
          detail('Review summary',form.querySelector('[name="notes"]')?.value.trim());
        }
        if(typeof workflowDialog.showModal==='function')workflowDialog.showModal();
        else if(window.confirm(title.textContent))confirm.click();
      },true);
    });
    confirm.addEventListener('click',()=>{
      if(!pendingForm)return;
      const form=pendingForm;
      form.dataset.workflowConfirmed='yes';
      workflowDialog.close();
      // requestSubmit preserves HTML constraint validation and the portal's CSRF handler.
      if(typeof form.requestSubmit==='function')form.requestSubmit(pendingSubmitter||undefined);
      else form.dispatchEvent(new Event('submit',{bubbles:true,cancelable:true}));
      form.dataset.workflowConfirmed='no';
      pendingForm=null;pendingSubmitter=null;
    });
  }
  document.querySelectorAll('[data-result-dialog]').forEach(dialog=>{
    if(typeof dialog.showModal==='function')dialog.showModal();
    if(window.history?.replaceState){
      const url=new URL(window.location.href);
      url.searchParams.delete('decision');url.searchParams.delete('evaluation');
      window.history.replaceState(null,'',url.pathname+url.search+url.hash);
    }
  });
  // CSRF header is required for every cookie-authenticated POST.
  // Fetch leaves the user's current screen intact on validation failure.
  document.querySelectorAll('form[method="post"]').forEach(form=>{
    form.addEventListener('submit',async event=>{
      if (!form.checkValidity()) return;
      event.preventDefault();
      const submit=event.submitter || form.querySelector('button[type="submit"]');
      if(submit)submit.disabled=true;
      try {
        const response=await fetch(form.action,{method:'POST',body:new FormData(form),credentials:'same-origin',headers:{'X-CSRF-Token':csrf()},redirect:'follow'});
        if(!response.ok){
          let message='The request could not be completed.';
          try{const data=await response.json();message=typeof data.detail==='string'?data.detail:message;}catch{}
          showError(message);return;
        }
        if(response.redirected){window.location.assign(response.url);return;}
        window.location.reload();
      }catch{
        showError('Connection failed. Please try again.');
      }finally{if(submit)submit.disabled=false;}
    });
  });
  // Activity-based sliding timeout; background notification/chat polling does not renew login.
  if (document.body.classList.contains('workspace-body')) {
    const IDLE = 30 * 60 * 1000;
    const WARNING = 5 * 60 * 1000;
    let lastActivity = Date.now();
    let lastTouch = Date.now();
    let touching = false;
    const warning = document.createElement('div');
    warning.className = 'session-warning';
    warning.setAttribute('role', 'alertdialog');
    warning.setAttribute('aria-label', 'Session expiring');
    warning.hidden = true;
    const message = document.createElement('span');
    message.textContent = 'Your session will end soon due to inactivity.';
    const keep = document.createElement('button');
    keep.className = 'outline-btn';
    keep.textContent = 'Stay signed in';
    keep.type = 'button';
    warning.append(message, keep);
    document.body.append(warning);
    const touch = async () => {
      if (touching) return;
      touching = true;
      try {
        const r = await fetch('/api/v1/session/touch', {
          method: 'POST', credentials: 'same-origin', cache: 'no-store',
          headers: {'X-CSRF-Token': csrf()}
        });
        if (r.status === 401 || r.status === 403) {
          // A form security error is not equivalent to an expired session.
          if (r.status === 401) window.location.replace('/login?expired=1');
        }
      } catch { /* The server will still enforce expiry independently. */ }
      finally { touching = false; }
    };
    const markActivity = () => {
      if (document.visibilityState === 'hidden') return;
      const current = Date.now();
      // Do not revive a browser session after the 30-minute deadline.
      if (current - lastActivity >= IDLE) {
        window.location.replace('/login?expired=1');
        return;
      }
      lastActivity = current;
      warning.hidden = true;
      if (current - lastTouch >= 60_000) {lastTouch = current; void touch();}
    };
    ['pointerdown','keydown','touchstart','wheel','scroll'].forEach(name =>
      document.addEventListener(name, markActivity, {passive:true}));
    keep.addEventListener('click', () => {markActivity(); lastTouch=Date.now(); void touch();});
    window.setInterval(() => {
      const idle = Date.now() - lastActivity;
      if (idle >= IDLE) window.location.replace('/login?expired=1');
      else warning.hidden = idle < IDLE - WARNING;
    }, 5000);
  }
})();

document.querySelectorAll('[data-heat]').forEach((cell) => {
  cell.style.setProperty('--heat', cell.dataset.heat);
});
document.querySelectorAll('[data-plot-x]').forEach((point) => {
  point.style.left = point.dataset.plotX + '%';
  point.style.bottom = point.dataset.plotY + '%';
});

document.querySelectorAll('[data-left]').forEach((el) => {
  el.style.left = el.dataset.left + '%';
});
document.querySelectorAll('form[data-autosubmit]').forEach((form) => {
  form.addEventListener('change', () => form.requestSubmit());
});

// No tracking scripts: local visual animation with reduced-motion accessibility.
if (typeof IntersectionObserver !== 'undefined' && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
  document.documentElement.classList.add('js-reveals');
  const observer = new IntersectionObserver(items => { items.forEach(e => { if(e.isIntersecting) {e.target.classList.add('is-visible'); observer.unobserve(e.target);} }); }, {threshold:0.12});
  document.querySelectorAll('.reveal-on-scroll').forEach(el=>observer.observe(el));
}
(function() {
 const heatmap=document.querySelector('[data-decision-heatmap]');
 if(!heatmap)return;
 const sliders=Array.from(document.querySelectorAll('.decision-weight-range'));
 const rows=Array.from(heatmap.querySelectorAll('tbody tr[data-idea-id]'));
 const baseline=sliders.map(x=>Number(x.value));
 const sum=document.getElementById('decision-weight-sum');const note=document.getElementById('decision-weight-note');
 const update=()=>{
   const weights=sliders.map(x=>Number(x.value)); const total=weights.reduce((a,b)=>a+b,0);
   sum.textContent=total+'%';
   sliders.forEach((x,i)=>x.closest('.staff-stage').querySelector('.decision-weight-text').textContent=weights[i]+'%');
   if (total<=0) {note.textContent='Give at least one criterion a positive weight to preview ranking.';return;}
   note.textContent=(total===100?'Preview weights total 100%. ':'Preview weights are normalized from '+total+'%. ')+'No official scores or criteria have been changed.';
   const results=[];
   rows.forEach(row=>{const cells=Array.from(row.querySelectorAll('td[data-score]')).map(x=>x.dataset.score); const present=cells.every(x=>x!==''&&!isNaN(Number(x)));
     const score=present?cells.reduce((acc,x,i)=>acc+(Number(x)*(weights[i]||0)),0)/total:null;
     row.querySelector('.decision-live-total').textContent=score===null?'—':(score/2).toFixed(2);
     results.push({row,score});
   });
   results.sort((a,b)=>(b.score??-1)-(a.score??-1));
   const tbody=heatmap.querySelector('tbody'); results.forEach((a,i)=>{a.row.querySelector('.decision-rank').textContent=i+1;tbody.appendChild(a.row);});
   const shortlist=document.getElementById('live-shortlist');
   if(shortlist){
     shortlist.replaceChildren();
     const eligible=results.filter(x=>x.score!==null&&x.row.dataset.flagged==='false').slice(0,3);
     if(!eligible.length){const blank=document.createElement('p');blank.className='staff-empty';blank.textContent='No eligible cases in this preview.';shortlist.appendChild(blank);}
     eligible.forEach(x=>{const link=x.row.querySelector('td:last-child a').cloneNode(true);
       link.textContent=x.row.querySelector('td:nth-child(2) strong').textContent;
       const block=document.createElement('div');block.className='staff-case';
       const score=document.createElement('strong');score.textContent=(x.score/2).toFixed(2);block.append(link,score);shortlist.appendChild(block);});
   }
 };
 sliders.forEach(x=>x.addEventListener('input',update));document.getElementById('decision-reset-weights')?.addEventListener('click',()=>{sliders.forEach((x,i)=>x.value=baseline[i]);update();});
})();
