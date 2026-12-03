/* Live agents: connects the town to real Claude Code sessions run by serve.py.
   Adds an "Agents" panel to the page and feeds the lower-screen session list
   (X menu) from /api/sessions. Without serve.py's API the panel says so and
   the town keeps its built-in sample sessions. */
(function(){
  'use strict';
  const W=window.TownWorld, POLL_MS=3000, HEADERS={'X-Twinleaf':'1','Content-Type':'application/json'};
  const COLORS={running:'#2f7d4f',done:'#3b6fb5',failed:'#b5462a',stopped:'#67768b',interrupted:'#b5762a'};
  let status=null, sessions=[], openId=null;

  const css=document.createElement('style');
  css.textContent=`
#agents-panel{line-height:1.5;background:#1a2430;border:1px solid #536579;padding:16px;border-radius:6px;margin:16px 0;overflow-wrap:anywhere}
#agents-panel h2{font-size:1rem;margin:0 0 .25rem}
#agents-panel .agents-sub{font-size:.8rem;color:#aebac8;margin:0 0 .75rem}
#agents-form{display:grid;gap:.5rem;margin-bottom:1rem}
#agents-form select,#agents-form textarea,.agent-reply textarea{width:100%;font:inherit;font-size:.9rem;color:#e9edf2;background:#10151b;border:1px solid #536579;border-radius:5px;padding:.5rem}
#agents-form textarea,.agent-reply textarea{min-height:4.5rem;resize:vertical}
#agents-error{color:#ff9b85;font-size:.85rem;margin:0}
.agent{border-top:1px solid #34475c;padding:.6rem 0}
.agent-head{display:flex;gap:.5rem;align-items:baseline;flex-wrap:wrap}
.agent-head b{font-size:.95rem}.agent-head small{color:#aebac8}
.agent-state{font-size:.75rem;font-weight:650;text-transform:uppercase;letter-spacing:.04em}
.agent-update{font-size:.85rem;color:#c9d4e0;margin:.2rem 0}
.agent-prompt{font-size:.8rem;color:#8fa0b4;margin:.2rem 0}
.agent-result{white-space:pre-wrap;font-size:.85rem;background:#10151b;border-radius:5px;padding:.6rem;margin:.4rem 0;max-height:24rem;overflow:auto}
.agent-actions{display:flex;gap:.4rem;flex-wrap:wrap;margin-top:.3rem}
.agent-actions button{font-size:.8rem;padding:.3rem .6rem}
.agent-reply{display:grid;gap:.4rem;margin-top:.4rem}`;
  document.head.append(css);

  const panel=document.createElement('section');
  panel.id='agents-panel';panel.setAttribute('aria-label','Live agents');
  panel.innerHTML=`<h2>Agents</h2><p class="agents-sub" id="agents-sub">Connecting…</p>
<form id="agents-form" hidden><select id="agents-project" aria-label="Project"></select>
<textarea id="agents-prompt" placeholder="What should this agent do? e.g. Find why the tests fail and fix it." aria-label="Task"></textarea>
<button type="submit" id="agents-start">Start agent</button><p id="agents-error" role="alert" hidden></p></form>
<div id="agents-list" aria-live="polite"></div>`;
  const anchor=document.querySelector('.controls');
  (anchor?anchor.parentNode:document.querySelector('main')).insertBefore(panel,anchor?anchor.nextSibling:null);
  const $=id=>document.getElementById(id);

  function api(path,body){
    return fetch(path,body===undefined?{headers:HEADERS}:{method:'POST',headers:HEADERS,body:JSON.stringify(body)})
      .then(r=>r.json().then(j=>{if(!r.ok)throw Error(j.error||('HTTP '+r.status));return j;}));
  }
  function showError(msg){const e=$('agents-error');e.textContent=msg||'';e.hidden=!msg;}
  function ago(ms){const s=Math.max(0,Math.round((Date.now()-ms)/1000));return s<60?s+'s':s<3600?Math.floor(s/60)+'m':Math.floor(s/3600)+'h '+Math.floor(s%3600/60)+'m';}
  function el(tag,cls,text){const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n;}

  // Lower screen (X menu) draws W.sessions; keep the same array, swap its contents.
  function feedLowerScreen(){
    if(!W||!Array.isArray(W.sessions))return;
    const rows=sessions.slice(0,5).map(s=>({name:s.name,project:s.project,
      state:s.state==='running'?'running '+ago(s.startedAt):s.state,minutes:0,seconds:0,
      color:COLORS[s.state]||'#67768b',update:String(s.update||'').slice(0,58)}));
    if(!rows.length)rows.push({name:'No agents yet',project:'',state:'idle',minutes:0,seconds:0,color:'#67768b',update:'Start one from the Agents panel below.'});
    W.sessions.splice(0,W.sessions.length,...rows);
    const running=sessions.filter(s=>s.state==='running').length;
    const tag=$('scene-tag');if(tag&&tag.textContent.startsWith('TWINLEAF TOWN'))tag.innerHTML='TWINLEAF TOWN <span></span>',tag.querySelector('span').textContent=status.model+' · '+running+' running · '+sessions.length+' sessions';
  }

  function render(){
    const list=$('agents-list');
    const focused=document.activeElement&&list.contains(document.activeElement)&&document.activeElement.tagName==='TEXTAREA';
    if(focused)return; // do not wipe a reply someone is typing
    list.replaceChildren();
    if(!sessions.length){list.append(el('p','agent-prompt','No agents yet. Pick a project, describe the task, and start one.'));return;}
    for(const s of sessions){
      const box=el('article','agent');
      const head=el('div','agent-head');
      const st=el('span','agent-state',s.state);st.style.color=COLORS[s.state]||'#aebac8';
      head.append(el('b','',s.name),el('small','',s.project+' · '+(s.state==='running'?ago(s.startedAt):'started '+ago(s.createdAt)+' ago')+(s.costUsd!=null?' · $'+Number(s.costUsd).toFixed(2)+' equiv.':'')),st);
      box.append(head,el('p','agent-prompt','Task: '+s.prompt.slice(0,240)+(s.prompt.length>240?'…':'')),el('p','agent-update',s.update||''));
      const actions=el('div','agent-actions');
      if(s.state==='running'){const b=el('button','','Stop');b.type='button';b.onclick=()=>api('/api/sessions/'+s.id+'/stop',{}).then(poll,e=>showError(e.message));actions.append(b);}
      if(s.result){const b=el('button','',openId===s.id?'Hide result':'Show result');b.type='button';b.onclick=()=>{openId=openId===s.id?null:s.id;render();};actions.append(b);}
      if(s.state!=='running'&&s.claudeSessionId){const b=el('button','','Reply');b.type='button';b.onclick=()=>{
        if(box.querySelector('.agent-reply'))return;const f=el('form','agent-reply'),t=el('textarea');t.placeholder='Follow-up for '+s.name+'…';const go=el('button','','Send');go.type='submit';
        f.append(t,go);f.onsubmit=ev=>{ev.preventDefault();if(!t.value.trim())return;go.disabled=true;api('/api/sessions/'+s.id+'/reply',{prompt:t.value}).then(()=>{t.blur();poll();},e=>{go.disabled=false;showError(e.message);});};
        box.append(f);t.focus();};actions.append(b);}
      box.append(actions);
      if(openId===s.id&&s.result)box.append(el('div','agent-result',s.result));
      list.append(box);
    }
  }

  function poll(){
    return api('/api/sessions').then(j=>{sessions=j.sessions;render();feedLowerScreen();},()=>{});
  }

  $('agents-form').addEventListener('submit',ev=>{
    ev.preventDefault();showError('');
    const prompt=$('agents-prompt').value.trim();if(!prompt)return showError('Describe the task first.');
    $('agents-start').disabled=true;
    api('/api/sessions',{project:$('agents-project').value,prompt}).then(()=>{$('agents-prompt').value='';return poll();},e=>showError(e.message)).finally(()=>{$('agents-start').disabled=false;});
  });

  api('/api/status').then(s=>{
    status=s;
    $('agents-sub').textContent=s.claude?`${s.model} orchestrates Claude Code sessions on this server's computer. Up to ${s.maxRunning} at once · permission mode: ${s.permissionMode}.`:'Claude Code is not installed on the server computer, so agents cannot start.';
    const sel=$('agents-project');for(const p of s.projects){const o=el('option','',p);o.value=p;sel.append(o);}
    $('agents-form').hidden=!s.claude||!s.projects.length;
    if(s.claude&&!s.projects.length)$('agents-sub').textContent+=' No git repos found in the code folder.';
    poll();setInterval(poll,POLL_MS);
  },()=>{$('agents-sub').textContent='Live agents are offline: this page is not being served by serve.py. Showing sample sessions.';});
})();
