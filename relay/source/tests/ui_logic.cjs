// Minimal in-memory DOM harness for UI event logic. This is not a real browser/layout test.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const path=require('node:path');
const root=path.resolve(__dirname,'..');
class Element {
 constructor(tag){this.tagName=tag;this.children=[];this.events={};this.value='';this.id='';this._text='';this.className='';this.dataset={};this.disabled=false;this.hidden=false;this.checked=false;this.open=false;this.attrs={};this.classList={toggle:(c,on)=>{const s=new Set(this.className.split(' ').filter(Boolean));on?s.add(c):s.delete(c);this.className=[...s].join(' ');}};}
 get textContent(){return this._text+this.children.map(c=>c.textContent).join('');}
 set textContent(v){this._text=String(v);this.children=[];}
 append(...nodes){for(const n of nodes){n.parentNode=this;this.children.push(n);}}
 replaceChildren(...nodes){this._text='';this.children=[];this.append(...nodes);}
 setAttribute(k,v){this.attrs[k]=v;}
 addEventListener(k,fn){(this.events[k]??=[]).push(fn);}
 async fire(k){if(k==='click'&&this.disabled)return;for(const fn of this.events[k]??[])await fn({target:this});}
 click(){return this.fire('click');}
 focus(){this.focused=true;}
 select(){}
 showModal(){this.open=true;}
 close(){this.open=false;}
 scrollIntoView(){}
 contains(node){return node===this||descendants(this).includes(node);}
 querySelectorAll(tag){return descendants(this).filter(x=>x.tagName===tag);}
 querySelector(tag){return this.querySelectorAll(tag)[0]??null;}
 closest(tag){return this.tagName===tag?this:this.parentNode?.closest(tag);}
 remove(){if(this.parentNode)this.parentNode.children=this.parentNode.children.filter(x=>x!==this);}
}
const descendants=node=>node.children.flatMap(x=>[x,...descendants(x)]);
function createHarness(){
 const html=fs.readFileSync(path.join(root,'docs','Relay-Interactive-Demo.html'),'utf8');
 const elements={};const body=new Element('body');
 for(const match of html.matchAll(/<([a-z0-9]+)[^>]*\sid="([^"]+)"/g)){const [,tag,id]=match;let x=new Element(tag);x.id=id;elements[id]=x;body.append(x);}
 elements.urgency.value='normal';elements.mode.value='offline';
 elements.filters.append(...['all','custom','urgent','unplanned','pending','resume','handoff','info','fixed','reviewed'].map(filter=>{const b=new Element('button');b.dataset.filter=filter;return b;}));
 const document={body,createElement:tag=>new Element(tag),getElementById:id=>elements[id]??descendants(body).find(n=>n.id===id)??null};
 let clipboard='',files=0,lastBlob=null;
 const context={document,TextEncoder,navigator:{clipboard:{writeText:async t=>{clipboard=t;}}},setTimeout:()=>0,Blob:class{constructor(parts,options){this.parts=parts;this.type=options.type;}},URL:{createObjectURL:blob=>{lastBlob=blob;files++;return 'blob:demo';},revokeObjectURL:()=>{}},console};
 context.window=context;
 vm.createContext(context);
 const script=html.match(/<script>([\s\S]+)<\/script>/)[1];
 vm.runInContext(script,context,{filename:'Relay-Interactive-Demo.html'});
 return {context,elements,document,clipboard:()=>clipboard,files:()=>files,lastBlob:()=>lastBlob};
}
function find(parent,tag,text){const node=descendants(parent).find(x=>x.tagName===tag&&x.textContent===text);assert.ok(node,'Missing '+tag+' '+text);return node;}
async function run(){
 {
 const {context:jc,elements:je,document:jd}=createHarness();await new Promise(r=>setImmediate(r));
 const jump=je.jumpToReply, view=je.returnToPlan, original=jc.fetch;let finish;
 assert.equal(jump.hidden,true);assert.equal(view.hidden,true);await jump.click();await view.click();assert.equal(jd.getElementById('replyHeading'),null);assert.notEqual(je.planHeading.focused,true);
 jc.fetch=(url,opts)=>url==='/api/analyze'?new Promise(resolve=>{finish=async()=>resolve(await original(url,opts));}):original(url,opts);
 const work=je.analyze.click();await new Promise(r=>setImmediate(r));
 assert.equal(je.analysisStatus.textContent,'ANALYZING');assert.equal(jump.hidden,true);assert.equal(view.hidden,true);await jump.click();await view.click();assert.notEqual(je.planHeading.focused,true);
 await finish();await work;assert.equal(jump.hidden,false);assert.equal(view.hidden,false);await view.click();assert.equal(je.planHeading.focused,true);
 const draft=jd.getElementById('draft').value;
 await jump.click();assert.equal(jd.getElementById('replyHeading').focused,true);assert.equal(jd.getElementById('draft').value,draft);
 assert.equal(jd.getElementById('copyReply').disabled,true);assert.equal(jd.getElementById('reviewCheck').checked,false);
 assert.equal(jd.getElementById('stepProgress').textContent,'0 of 4 done');
 const check=jd.getElementById('reviewCheck');check.checked=true;await check.fire('change');await jd.getElementById('markReview').click();
 await jump.click();assert.equal(jd.getElementById('replyHeading').focused,true);assert.equal(jd.getElementById('copyReply').disabled,false);
 assert.equal(jd.getElementById('draft').value,draft);
 await je.tickets.children.find(n=>n.dataset.ticketId==='HD-2402').click();assert.equal(jump.hidden,true);assert.equal(view.hidden,true);await jump.click();
 await je.tickets.children.find(n=>n.dataset.ticketId==='HD-2401').click();assert.equal(jump.hidden,false);assert.equal(view.hidden,false);await view.click();
 assert.equal(jd.getElementById('copyReply').disabled,false);assert.equal(jd.getElementById('draft').value,draft);
 je.title.value='Corrected fictional title';await je.title.fire('input');assert.equal(jump.hidden,true);assert.equal(view.hidden,true);await jump.click();assert.equal(jd.getElementById('copyReply'),null);
 }
 {
 const {elements:we,document:wd,files}=createHarness();await new Promise(r=>setImmediate(r));
 const note=()=>wd.getElementById('analystNotes'), draft=()=>wd.getElementById('draft');
 const noteLimit=()=>wd.getElementById('notesWorkspaceLimit'), draftLimit=()=>wd.getElementById('draftWorkspaceLimit');
 const edit=async(field,text)=>{field.value=text;await field.fire('input');};
 const choose=async(id)=>we.tickets.children.find(n=>n.dataset.ticketId===id).click();
 const text='x'.repeat(8000), longer=text+'x';
 assert.equal(noteLimit().hidden,true);assert.equal(note().attrs['aria-describedby'],'notesWorkspaceLimit');
 await edit(note(),longer);assert.equal(noteLimit().hidden,false);assert.match(noteLimit().textContent,/8,000 characters for a workspace file/);
 await choose('HD-2402');assert.equal(noteLimit().hidden,true);
 await choose('HD-2401');assert.equal(noteLimit().hidden,false);assert.equal(note().value,longer);
 await edit(note(),text);assert.equal(noteLimit().hidden,true);
 await we.analyze.click();assert.equal(noteLimit().hidden,true);assert.equal(draftLimit().hidden,true);
 assert.equal(draft().attrs['aria-describedby'],'draftWorkspaceLimit');
 await edit(draft(),text);assert.equal(draftLimit().hidden,true);
 await wd.getElementById('addQuestion').click();assert.equal(draftLimit().hidden,false);assert.ok(draft().value.length>8000);
 const appended=draft().value;
 const check=wd.getElementById('reviewCheck');check.checked=true;await check.fire('change');await wd.getElementById('markReview').click();
 assert.equal(wd.getElementById('copyReply').disabled,false);assert.equal(draftLimit().hidden,false);
 await choose('HD-2402');await we.analyze.click();assert.equal(draftLimit().hidden,true);
 await choose('HD-2401');assert.equal(draftLimit().hidden,false);assert.equal(draft().value,appended);assert.equal(wd.getElementById('copyReply').disabled,false);
 await we.workspaceButton.click();await we.saveWorkspace.click();assert.match(we.workspaceStatus.textContent,/draft must be text of 8000 characters or fewer/);assert.equal(files(),0);await we.closeWorkspace.click();
 await edit(draft(),'Shorter fictional reply');assert.equal(draftLimit().hidden,true);assert.equal(wd.getElementById('copyReply').disabled,true);
 await edit(draft(),longer);assert.equal(draftLimit().hidden,false);
 await descendants(we.result).find(n=>n.attrs['aria-label']==='Step 2 fixed it').click();
 await find(we.result,'button','Write the closing reply').click();await we.confirmReplaceReply.click();
 assert.equal(draftLimit().hidden,true);assert.equal(wd.getElementById('copyReply').disabled,true);
 }
 {
 const {elements:qe,document:qd}=createHarness();await new Promise(r=>setImmediate(r));
 await qe.analyze.click();
 const original=qd.getElementById('draft').value;
 await qd.getElementById('addQuestion').click();
 const appended=qd.getElementById('draft').value;
 assert.notEqual(appended,original);assert.equal(qd.getElementById('copyReply').disabled,true);
 const approve=async()=>{const check=qd.getElementById('reviewCheck');check.checked=true;await check.fire('change');await qd.getElementById('markReview').click();};
 await approve();assert.equal(qd.getElementById('copyReply').disabled,false);
 await qd.getElementById('addQuestion').click();assert.equal(qd.getElementById('draft').value,appended);assert.equal(qd.getElementById('copyReply').disabled,false);
 await qe.analyze.click();assert.equal(qe.replacePlanDialog.open,true);assert.equal(qe.keepEditedPlanReplyRow.hidden,false);assert.equal(qe.keepEditedPlanReply.checked,false);
 await qe.keepPlan.click();assert.equal(qd.getElementById('draft').value,appended);assert.equal(qd.getElementById('copyReply').disabled,false);
 await qe.analyze.click();qe.keepEditedPlanReply.checked=true;await qe.confirmReplacePlan.click();
 assert.equal(qd.getElementById('draft').value,appended);assert.equal(qd.getElementById('copyReply').disabled,true);assert.equal(qd.getElementById('reviewCheck').checked,false);
 assert.ok(qd.getElementById('reviewStatus').textContent.includes('still fits the new plan'));
 await qe.analyze.click();assert.equal(qe.keepEditedPlanReply.checked,false);await qe.confirmReplacePlan.click();
 assert.equal(qd.getElementById('draft').value,original);
 await qd.getElementById('addQuestion').click();assert.equal(qd.getElementById('draft').value,appended);
 qe.title.value='Corrected fictional network ticket';await qe.title.fire('input');
 assert.equal(qe.analysisStatus.textContent,'READY');assert.equal(qd.getElementById('copyReply'),null);assert.ok(qe.result.textContent.includes('review your kept draft'));
 await qe.analyze.click();assert.equal(qd.getElementById('draft').value,appended);assert.equal(qd.getElementById('copyReply').disabled,true);assert.equal(qd.getElementById('reviewCheck').checked,false);
 }

 // The same status text shown on a queue row is searchable as work changes.
 {
 const {context:qc,elements:qe,document:qd}=createHarness(); await new Promise(r=>setImmediate(r));
 const ids=()=>qe.tickets.children.filter(n=>n.dataset.ticketId).map(n=>n.dataset.ticketId);
 const query=async(value,expected)=>{qe.search.value=value;await qe.search.fire('input');assert.deepEqual(ids(),expected);};
 await qe.analyze.click();
 const step=descendants(qe.result).find(n=>n.attrs['aria-label']==='Step 1 done');
 await query('Alex 1/4',[]);step.checked=true;await step.fire('change');assert.deepEqual(ids(),['HD-2401']);
 const fix=descendants(qe.result).find(n=>n.attrs['aria-label']==='Step 2 fixed it');
 await fix.click();assert.deepEqual(ids(),[]);assert.equal(qe.ticketId.textContent,'HD-2401');
 await query('Alex FIXED',['HD-2401']);
 await query('Alex reconnecting',['HD-2401']);
 await query('Alex new address',[]); // only the marked fix, not another planned step
 await query('Alex FIXED',['HD-2401']);
 qc.changeFilter('resume');assert.deepEqual(ids(),[]);qc.changeFilter('all');assert.deepEqual(ids(),['HD-2401']);
 await query('reviewed fixed Alex',[]);
 const review=qd.getElementById('reviewCheck');review.checked=true;await review.fire('change');
 await qd.getElementById('markReview').click();assert.deepEqual(ids(),['HD-2401']);
 assert.equal(qd.getElementById('copyReply').disabled,false);
 await fix.click();assert.deepEqual(ids(),[]);assert.equal(qe.ticketId.textContent,'HD-2401');
 assert.equal(qd.getElementById('copyReply').disabled,true);
 await query('Alex reconnecting',[]);
 await query('2/4 Alex',['HD-2401']);
 await query('',Array.from({length:20},(_,i)=>'HD-'+String(2401+i)));
 await qe.tickets.children.find(n=>n.dataset.ticketId==='HD-2402').click();await qe.analyze.click();
 await query('pass on',['HD-2402']);qc.changeFilter('reviewed');assert.deepEqual(ids(),[]);
 qc.changeFilter('all');assert.deepEqual(ids(),['HD-2402']);
 const check=qd.getElementById('reviewCheck');check.checked=true;await check.fire('change');await qd.getElementById('markReview').click();
 await query('reviewed pass on',['HD-2402']);qc.changeFilter('handoff');assert.deepEqual(ids(),['HD-2402']);
 assert.equal(qe.ticketId.textContent,'HD-2402');
 }

 // Model discovery is shared across tickets. A second mode change must
 // neither issue another request nor replace checked work.
 {
 const modelHarness=createHarness();await new Promise(r=>setImmediate(r));
 const {context:mc,elements:me}=modelHarness;
 const pending=[];const original=mc.fetch;
 mc.fetch=(url,options)=>url==='/api/models'?new Promise(resolve=>pending.push(resolve)):original(url,options);
 me.mode.value='ollama';await me.mode.fire('change');
 assert.equal(pending.length,1);assert.equal(me.refreshModels.disabled,true);
 me.mode.value='offline';await me.mode.fire('change');
 me.mode.value='ollama';await me.mode.fire('change');
 assert.equal(pending.length,1,'model discovery should be shared');
 assert.equal(me.refreshModels.disabled,true);
 pending.shift()({ok:true,json:async()=>({available:true,models:['demo:1b'],default:'demo:1b'})});
 await new Promise(r=>setImmediate(r));
 assert.equal(me.refreshModels.disabled,false);
 assert.match(me.modelStatus.textContent,/1 installed/);
 assert.equal(me.localModel.children[0].textContent,'Default (demo:1b)');
 const refresh=me.refreshModels.click();
 assert.equal(pending.length,1);
 pending.shift()({ok:true,json:async()=>({available:true,models:['new:1b'],default:'new:1b'})});
 await refresh;assert.equal(me.localModel.children[0].textContent,'Default (new:1b)');
 assert.equal(me.refreshModels.disabled,false);
 }
 // Guide availability follows the newly completed plan without replacing the open article.
 {
 const {context:kc,elements:ke,document:kd}=createHarness(); await new Promise(r=>setImmediate(r));
 const original=kc.fetch; let finish;
 kc.fetch=(url,options)=>url==='/api/analyze'?new Promise(resolve=>{finish=async()=>resolve(await original(url,options));}):original(url,options);
 const exercise=async(id, expected)=>{
   await ke.tickets.children.find(n=>n.dataset.ticketId===id).click();
   const analysis=ke.analyze.click(); await new Promise(r=>setImmediate(r));
   assert.equal(ke.analysisStatus.textContent,'ANALYZING');
   await ke.kbButton.click();ke.kbSearch.value='KB-120';await ke.kbSearch.fire('input');
   const article=ke.kbArticles.children[0], buttons=()=>descendants(article).filter(n=>n.tagName==='button');
   article.open=true; assert.equal(buttons().length,0);
   await finish(); await analysis;
   assert.equal(ke.analysisStatus.textContent,'REVIEW NEEDED');
   assert.equal(ke.kbArticles.children[0],article);assert.equal(article.open,true);
   assert.equal(ke.kbSearch.value,'KB-120');assert.equal(kd.getElementById('copyReply').disabled,true);
   assert.deepEqual(buttons().map(n=>n.textContent),expected);
   await ke.closeKb.click();
 };
 await exercise('HD-2401',['Use guide (new plan)']);
 await exercise('HD-2402',[]); // safety plan never offers an override
 }
 const {context,elements:e,document,clipboard,files,lastBlob}=createHarness();
 // Allow the app's Promise.all and init() to complete.
 await new Promise(r=>setImmediate(r));
 // Reports retain exact plan warnings, cited steps, and only recorded outcomes.
 const report={ticket_id:'HD-FICTIONAL',reviewed_at:'2026-01-01T00:00:00Z',
  analysis:{route:'Security',priority:'urgent',ticket_text:'Fictional ticket',
   headline:'Check these steps',reason:'Known safety rule',flags:['Possible security incident'],
   warning:'Local model skipped, because this ticket needs a person.',
   steps:[{id:'one',title:'First check',source:'KB-103'},{id:'two',title:'Second check',source:'KB-103'}],
   escalation:'Escalate for review',sources:[{id:'KB-103',title:'Sign-in guide'}]},
  checked_step_ids:[],solved_by_step_id:null,analyst_notes:'',reviewed_reply:'Fictional reply'};
 const markdown=()=>context.reportMarkdown(report);
 assert.ok(markdown().includes('Recorded outcome: 0 of 2 steps marked done. No fix recorded.'));
 assert.ok(markdown().includes('## Watch out\n- Possible security incident\n- Local model skipped, because this ticket needs a person.'));
 assert.ok(markdown().includes('- [ ] First check (KB-103)'));
 // The Markdown identifies the actual selection and engine, including
 // a manual guide with local AI assistance, not the user's selected mode.
 assert.ok(!markdown().includes('Guide selected by:'));
 report.analysis.question={text:'Did you start the sign-in?',source:'KB-103'};
 assert.ok(markdown().includes('## Question to ask\nDid you start the sign-in? (KB-103)'));
 assert.ok(markdown().includes('## Guides cited\n- KB-103: Sign-in guide'));
 assert.ok(!markdown().includes('## Guides used'));
 for(const [picked_by,mode,expected] of [
  ['words','offline','Built-in matching | Plan engine: Offline'],
  ['safety','offline','Safety rule | Plan engine: Offline'],
  ['you','offline','Analyst | Plan engine: Offline'],
  ['ai','ollama','Local AI | Plan engine: Local AI-assisted'],
  ['you','ollama','Analyst | Plan engine: Local AI-assisted'],
  ['words','ollama','Built-in matching | Plan engine: Local AI-assisted']
 ]) {
  Object.assign(report.analysis,{picked_by,mode});
  assert.ok(markdown().includes('Guide selected by: '+expected));
 }
 // Unrecognized values aren't presented as a known source or engine.
 Object.assign(report.analysis,{picked_by:'unknown',mode:'unknown'});
 report.analysis.question.source='unknown';
 assert.ok(!markdown().includes('Guide selected by:'));
 assert.ok(!markdown().includes('Did you start the sign-in? (unknown)'));
 Object.assign(report.analysis,{picked_by:'safety',mode:'offline'});
 report.analysis.question.source='KB-103';
 const handoffCase={ticket:{id:report.ticket_id},analysis:report.analysis,checkedSteps:new Set(),solvedBy:null,notes:'Fictional notes'};
 const handoff=()=>context.handoffNote(handoffCase);
 assert.ok(handoff().includes('Watch out:\n- Possible security incident\n- Local model skipped, because this ticket needs a person.'));
 assert.ok(handoff().includes('What I found:\nFictional notes'));
 assert.ok(handoff().includes('Question (if still unanswered):\nDid you start the sign-in? (KB-103)'));
 handoffCase.solvedBy='one';
 assert.ok(!handoff().includes('Question (if still unanswered):'));
 handoffCase.solvedBy=null;
 report.analysis.sources.push({id:'KB-104',title:'Fictional question guide'},{id:'KB-105',title:'Unrelated guide'});
 report.analysis.question.source='KB-104';
 assert.ok(handoff().includes('Did you start the sign-in? (KB-104)'));
 assert.ok(markdown().includes('## Guides cited\n- KB-103: Sign-in guide\n- KB-104: Fictional question guide'));
 assert.ok(!markdown().includes('KB-105: Unrelated guide'));
 assert.equal(report.analysis.sources.length,3); // The JSON/underlying analysis keeps all retrieved matches.
 assert.ok(handoff().includes('Guides: KB-103: Sign-in guide; KB-104: Fictional question guide'));
 assert.ok(!handoff().includes('KB-105'));
 report.analysis.question.source='unknown';
 assert.ok(handoff().includes('Question (if still unanswered):\nDid you start the sign-in?\n'));
 assert.ok(!handoff().includes('(unknown)'));
 assert.ok(!handoff().includes('KB-104'));
 report.analysis.question=null;
 assert.ok(!handoff().includes('Question (if still unanswered):'));
 assert.ok(!markdown().includes('## Question to ask'));
 assert.ok(!markdown().includes('## Plan question'));
 assert.ok(!markdown().includes('KB-104: Fictional question guide'));
 report.analysis.sources.splice(1);
 report.analysis.question={text:'Did you start the sign-in?',source:'KB-103'};

 report.checked_step_ids=['one'];report.solved_by_step_id='two'; // an unsupported fix must not be reported
 assert.ok(markdown().includes('Recorded outcome: 1 of 2 steps marked done. No fix recorded.'));
 assert.ok(!markdown().includes('**This fixed it.**'));
 report.solved_by_step_id='one';
 assert.ok(markdown().includes('Recorded outcome: 1 of 2 steps marked done. Marked fixed: First check.'));
 assert.ok(markdown().includes('- [x] First check (KB-103) **This fixed it.**'));
 report.checked_step_ids=['one','two'];report.solved_by_step_id=null;
 assert.ok(markdown().includes('Recorded outcome: 2 of 2 steps marked done. No fix recorded.'));
 // Show the next action without treating a reviewed draft as sent.
 report.analysis.decision='escalate';
 assert.ok(markdown().includes('No fix recorded. Hand off now.'));
 report.analysis.decision='triage';
 assert.ok(markdown().includes('No fix recorded. All steps tried; hand off.'));
 report.checked_step_ids=['two'];
 assert.ok(markdown().includes('No fix recorded. Next unchecked step: First check.'));
 report.analysis.decision='clarify';
 assert.ok(markdown().includes('No fix recorded. Ask for more information.'));
 report.checked_step_ids=['one'];report.solved_by_step_id='one';
 assert.ok(!markdown().includes('Ask for more information.'));
 assert.ok(markdown().includes('## Plan question\nDid you start the sign-in? (KB-103)'));
 assert.ok(!markdown().includes('## Question to ask'));
 report.analysis.decision='escalate';
 assert.ok(markdown().includes('Marked fixed: First check. Hand off now.'));
 assert.ok(markdown().includes('## Question to ask\nDid you start the sign-in? (KB-103)'));
 report.checked_step_ids=['one','two'];report.solved_by_step_id=null;

 assert.ok(markdown().includes('Relay did not send or change anything.'));
 report.analysis.flags=[];report.analysis.warning=null;
 assert.ok(!markdown().includes('## Watch out'));
 assert.ok(!handoff().includes('Watch out:'));
 assert.equal(e.queueCount.textContent,'20');
 assert.equal(e.queueCountStatus.textContent,'20 tickets');
 assert.equal(e.clearQueueFilters.hidden,true);
 assert.equal(e.unplannedCount.textContent,'20');
 context.changeFilter('unplanned');
 assert.equal(e.queueCount.textContent,'20/20');
 assert.equal(e.filters.children.find(n=>n.dataset.filter==='unplanned').attrs['aria-pressed'],'true');
 e.search.value='Alex internet';await e.search.fire('input');
 assert.equal(e.queueCount.textContent,'1/20');
 assert.equal(e.ticketId.textContent,'HD-2401');
 assert.equal(e.clearQueueFilters.hidden,false);
 e.search.value='  ';await e.search.fire('input');
 assert.equal(e.clearQueueFilters.hidden,true);
 e.search.value='Alex internet';await e.search.fire('input');
 assert.equal(e.clearQueueFilters.hidden,false);
 await e.clearQueueFilters.click();
 assert.equal(e.search.value,'');
 assert.equal(e.search.focused,true);
 assert.equal(e.queueCount.textContent,'20');
 assert.equal(e.clearQueueFilters.hidden,true);
 assert.equal(e.filters.children.find(n=>n.dataset.filter==='all').attrs['aria-pressed'],'true');
 // Count the intersection of search and filter; reset both without leaving the selected ticket.
 e.search.value='Alex internet';await e.search.fire('input');
 assert.equal(e.queueCount.textContent,'1/20');
 assert.equal(e.queueCountStatus.textContent,'1 of 20 tickets shown');
 assert.equal(e.clearQueueFilters.hidden,true);
 context.changeFilter('urgent');
 assert.equal(e.queueCount.textContent,'0/20');
 assert.equal(e.queueCountStatus.textContent,'0 of 20 tickets shown');
 assert.equal(e.clearQueueFilters.hidden,false);
 await e.clearQueueFilters.click();
 assert.equal(e.search.value,'');
 assert.equal(e.search.focused,true);
 assert.equal(e.queueCount.textContent,'20');
 assert.equal(e.clearQueueFilters.hidden,true);
 assert.equal(e.filters.children.find(n=>n.dataset.filter==='all').attrs['aria-pressed'],'true');
 assert.equal(e.ticketId.textContent,'HD-2401');
 assert.equal(e.removeTicket.hidden,true);
 assert.equal(e.urgentCount.textContent,'3');
 assert.equal(e.ticketId.textContent,'HD-2401');
 assert.equal(e.reviewPendingCount.textContent,'0');
 assert.equal(e.handoffCount.textContent,'0');
 assert.equal(e.fixedCount.textContent,'0');
 assert.equal(e.filters.children.find(n=>n.dataset.filter==='fixed').hidden,true);
 // Keyboard movement never selects a different result or starts a plan.
 e.search.value='Operations';await e.search.fire('input');
 const many=e.tickets.children;
 assert.ok(many.length>1);
 const key=(name,extra={})=>({key:name,preventDefault(){this.prevented=true;},...extra});
 const enter=key('Enter');context.queueSearchKey(enter);
 assert.equal(enter.prevented,true);assert.equal(many[0].focused,true);
 context.queueRowKey(key('End'),many[0]);assert.equal(many.at(-1).focused,true);
 context.queueRowKey(key('Home'),many.at(-1));assert.equal(many[0].focused,true);
 context.queueRowKey(key('ArrowUp'),many[0]);assert.equal(e.search.focused,true);
 assert.equal(e.ticketId.textContent,'HD-2401');assert.equal(e.analysisStatus.textContent,'READY');
 e.search.value='Alex internet';await e.search.fire('input');
 const modified=key('Enter',{shiftKey:true});context.queueSearchKey(modified);assert.equal(modified.prevented,undefined);
 context.queueSearchKey(key('Enter'));assert.equal(e.ticketHeading.focused,true);
 assert.equal(e.analysisStatus.textContent,'READY');assert.equal(e.ticketId.textContent,'HD-2401');
 e.search.value='';await e.search.fire('input');
 assert.equal(e.filters.children.find(n=>n.dataset.filter==='handoff').hidden,true);
 context.changeFilter('pending');
 assert.ok(e.tickets.textContent.includes('No plans need review'));
 assert.equal(e.queueCount.textContent,'0/20');
 assert.equal(e.clearQueueFilters.hidden,false);
 await e.analyze.click();
 assert.equal(e.reviewPendingCount.textContent,'1');
 assert.equal(e.unplannedCount.textContent,'19');
 assert.equal(e.queueCount.textContent,'1/20');
 assert.equal(e.clearQueueFilters.hidden,true);
 assert.equal(e.tickets.children.length,1);
 assert.ok(e.tickets.textContent.includes('HD-2401') && e.tickets.textContent.includes('To review'));
 // Search the actual guide and route, combined with original ticket fields.
 for (const query of ['KB-101 Alex', 'reach network Alex', 'Networking Alex']) {
  e.search.value=query;await e.search.fire('input');
  assert.equal(e.queueCount.textContent,'1/20');
  assert.equal(e.tickets.children[0].dataset.ticketId,'HD-2401');
 }
 e.search.value='KB-106';await e.search.fire('input');assert.equal(e.queueCount.textContent,'0/20');
 e.search.value='';await e.search.fire('input');
 // The return shortcut expands the current list, without rerunning analysis.
 await e.backToQueue.click();
 assert.equal(e.queueToggle.attrs['aria-expanded'],'true');
 assert.equal(e.tickets.children[0].focused,true);
 assert.equal(e.ticketId.textContent,'HD-2401');
 e.search.value='impossibleword';await e.search.fire('input');
 await e.backToQueue.click();
 assert.equal(e.queueHeading.focused,true);
 assert.equal(e.search.value,'impossibleword');
 assert.equal(e.filters.children.find(n=>n.dataset.filter==='pending').attrs['aria-pressed'],'true');
 assert.equal(e.analysisStatus.textContent,'REVIEW NEEDED');
 e.search.value='';await e.search.fire('input');
 assert.ok(e.result.textContent.includes('KB-101'));
 assert.ok(e.result.textContent.includes('Good question to ask'));
 assert.equal(e.analysisStatus.textContent,'REVIEW NEEDED');
 assert.equal(find(e.result,'button','Copy reply').disabled,true);
 assert.equal(document.getElementById('markReview').hidden,false);
 for (const id of ['copyReply','exportJson','exportMd']) {
   assert.equal(document.getElementById(id).hidden,true);
   assert.equal(document.getElementById(id).disabled,true);
 }
 // Notes are available before handoff and review, not buried inside review.
 const resultBlocks=e.result.children;
 const notesBlock=document.getElementById('analystNotes').parentNode;
 assert.ok(resultBlocks.indexOf(notesBlock)>resultBlocks.findIndex(n=>n.className==='steps'));
 assert.ok(resultBlocks.indexOf(notesBlock)<resultBlocks.indexOf(document.getElementById('handoff')));
 assert.ok(resultBlocks.indexOf(notesBlock)<resultBlocks.findIndex(n=>n.className==='review'));
 const cite=descendants(e.result).find(n=>n.attrs['aria-label']==='Guide for this question KB-101');
 const back=document.getElementById('return-KB-101');
 assert.ok(cite);assert.equal(back.hidden,true);
 await cite.click();
 assert.equal(document.getElementById('source-KB-101').open,true);
 assert.equal(back.hidden,false);assert.equal(back.textContent,'Back to question');
 back.onclick();assert.equal(cite.focused,true);assert.equal(back.hidden,true);
 const cites=descendants(e.result).filter(n=>n.attrs['aria-label']==='Open guide KB-101');
 assert.ok(cites.length>=2);
 await cites[0].click();assert.equal(back.textContent,'Back to step 1');
 await cites[1].click();assert.equal(back.textContent,'Back to step 2');
 back.onclick();assert.equal(cites[1].focused,true);
 assert.equal(back.hidden,true);assert.equal(e.analysisStatus.textContent,'REVIEW NEEDED');
 const check=document.getElementById('reviewCheck');check.checked=true;await check.fire('change');
 await find(e.result,'button','Approve it').click();
 assert.equal(e.analysisStatus.textContent,'REVIEWED');
 assert.equal(e.reviewCount.textContent,'1');
 assert.equal(e.reviewPendingCount.textContent,'0');
 assert.ok(e.tickets.textContent.includes('No plans need review'));
 assert.equal(e.ticketId.textContent,'HD-2401');
 assert.equal(find(e.result,'button','Copy reply').disabled,false);
 assert.equal(document.getElementById('markReview').hidden,true);
 for (const id of ['copyReply','exportJson','exportMd']) assert.equal(document.getElementById(id).hidden,false);
 context.changeFilter('unplanned');
 assert.equal(e.tickets.children.length,19);
 assert.ok(!e.tickets.children.some(n=>n.dataset.ticketId==='HD-2401'));
 assert.equal(e.ticketId.textContent,'HD-2401');
 assert.equal(find(e.result,'button','Copy reply').disabled,false);
 context.changeFilter('all');
 // Switch away and return: reviewed case and exact draft are preserved in memory.
 await e.tickets.children.find(n=>n.textContent.includes('HD-2402')).click();
 assert.equal(e.analysisStatus.textContent,'READY');
 await e.tickets.children.find(n=>n.textContent.includes('HD-2401')).click();
 assert.equal(e.analysisStatus.textContent,'REVIEWED');
 assert.equal(find(e.result,'button','Copy reply').disabled,false);
 assert.equal(document.getElementById('markReview').hidden,true);
 assert.equal(document.getElementById('copyReply').hidden,false);
 await find(e.result,'button','Copy reply').click();
 assert.ok(clipboard().includes('Thanks for reporting'));
 await find(e.result,'button','Save as JSON').click();
 assert.equal(files(),1);
 const step = descendants(e.result).find(n=>n.attrs['aria-label']==='Step 1 done');
 const details = document.getElementById('step-instructions-1');
 const nextDetails = document.getElementById('step-instructions-2');
 const toggle = descendants(e.result).find(n=>n.attrs['aria-controls']==='step-instructions-1');
 assert.equal(details.hidden,false);assert.equal(toggle.hidden,true);
 const nextStep=document.getElementById('nextStep');assert.equal(nextStep.hidden,true);
 step.checked=true;await step.fire('change');
 assert.equal(document.getElementById('markReview').hidden,false);
 for (const id of ['copyReply','exportJson','exportMd']) {
   assert.equal(document.getElementById(id).hidden,true);
   assert.equal(document.getElementById(id).disabled,true);
 }
 assert.equal(document.getElementById('stepProgress').textContent,'1 of 4 done');
 assert.equal(find(e.result,'button','Save as JSON').disabled,true);
 assert.equal(details.hidden,true);assert.equal(toggle.hidden,false);assert.equal(toggle.attrs['aria-expanded'],'false');
 assert.equal(nextDetails.hidden,false,'unchecked steps must stay visible');
 assert.equal(nextStep.hidden,false);
 assert.ok(e.tickets.textContent.includes('To review · 1/4'));
 assert.ok(nextStep.attrs['aria-label'].includes('step 2'));
 await nextStep.click();
 const secondStep=descendants(e.result).find(n=>n.attrs['aria-label']==='Step 2 done');
 assert.equal(secondStep.focused,true);assert.equal(secondStep.checked,false);
 assert.equal(document.getElementById('stepProgress').textContent,'1 of 4 done');
 assert.equal(find(e.result,'button','Save as JSON').disabled,true);
 await e.analyze.click();
 assert.equal(e.replacePlanDialog.open,true);
 assert.equal(e.keepPlan.focused,true);
 assert.equal(document.getElementById('stepProgress').textContent,'1 of 4 done');
 await e.keepPlan.click();
 assert.equal(e.replacePlanDialog.open,false);
 assert.equal(document.getElementById('stepProgress').textContent,'1 of 4 done');
 await toggle.click();assert.equal(details.hidden,false);assert.equal(toggle.attrs['aria-expanded'],'true');
 assert.equal(document.getElementById('stepProgress').textContent,'1 of 4 done');
 await toggle.click();assert.equal(details.hidden,true);
 step.checked=false;await step.fire('change');assert.equal(details.hidden,false);assert.equal(toggle.hidden,true);assert.equal(nextStep.hidden,true);
 step.checked=true;await step.fire('change');assert.equal(details.hidden,true);
 const notes=document.getElementById('analystNotes');notes.value='Fictional note';await notes.fire('input');
 // Find the ticket by an observation in its notes, combined with ticket text.
 e.search.value='Alex fictional';await e.search.fire('input');
 assert.equal(e.tickets.children.length,1);assert.equal(e.tickets.children[0].dataset.ticketId,'HD-2401');
 // Notes are searchable without appearing in the queue itself.
 assert.ok(!e.tickets.textContent.toLowerCase().includes('fictional note'));
 context.changeFilter('urgent');assert.equal(e.queueCount.textContent,'0/20');
 context.changeFilter('pending');assert.equal(e.queueCount.textContent,'1/20');
 notes.value='Updated observation';await notes.fire('input');assert.equal(e.queueCount.textContent,'0/20');
 e.search.value='observation Alex';await e.search.fire('input');assert.equal(e.queueCount.textContent,'1/20');
 notes.value='Fictional note';await notes.fire('input');assert.equal(e.queueCount.textContent,'0/20');
 e.search.value='';await e.search.fire('input');context.changeFilter('all');
 const checkAgain=document.getElementById('reviewCheck');checkAgain.checked=true;await checkAgain.fire('change');
 await find(e.result,'button','Approve it').click();await find(e.result,'button','Save report').click();
 assert.equal(files(),2);
 document.getElementById('draft').value='Edited';
 await document.getElementById('draft').fire('input');
 assert.equal(find(e.result,'button','Copy reply').disabled,true);
 assert.equal(e.reviewCount.textContent,'0');
 assert.equal(e.reviewPendingCount.textContent,'1');
 context.changeFilter('pending');
 assert.ok(e.tickets.textContent.includes('HD-2401'));
 assert.ok(!e.tickets.textContent.includes('HD-2402'));
 e.search.value='no matching title';await e.search.fire('input');
 assert.ok(e.tickets.textContent.includes('No tickets match'));
 assert.equal(e.reviewPendingCount.textContent,'1');
 e.search.value='';await e.search.fire('input');
 context.changeFilter('all');
 // Find tickets by words in any order across fields, including the requester.
 e.search.value='  PRINTER   operations  ';await e.search.fire('input');
 assert.ok(e.tickets.children.some(n=>n.dataset.ticketId==='HD-2406'));
 assert.ok(e.tickets.children.every(n=>n.dataset.ticketId==='HD-2406'));
 e.search.value='Alex internet';await e.search.fire('input');
 assert.equal(e.tickets.children.length,1);assert.equal(e.tickets.children[0].dataset.ticketId,'HD-2401');
 context.changeFilter('urgent');assert.ok(e.tickets.textContent.includes('No tickets match'));
 context.changeFilter('pending');assert.equal(e.tickets.children[0].dataset.ticketId,'HD-2401');
 e.search.value='Alex impossibleword';await e.search.fire('input');assert.ok(e.tickets.textContent.includes('No tickets match'));
 e.search.value='   ';await e.search.fire('input');assert.equal(e.tickets.children[0].dataset.ticketId,'HD-2401');
 e.search.value='';await e.search.fire('input');context.changeFilter('all');
 document.getElementById('analystNotes').parentNode.open=true;
 document.getElementById('handoff').open=true;
 document.getElementById('planExplanation').open=true;
 await descendants(e.result).find(n=>n.attrs['aria-controls']==='step-instructions-1').click();
 await descendants(e.result).find(n=>n.attrs['aria-label']==='Open guide KB-101').click();
 await e.tickets.children.find(n=>n.textContent.includes('HD-2402')).click();
 await e.tickets.children.find(n=>n.textContent.includes('HD-2401')).click();
 assert.equal(document.getElementById('analystNotes').parentNode.open,true);
 assert.equal(document.getElementById('handoff').open,true);
 assert.equal(document.getElementById('planExplanation').open,true);
 assert.equal(document.getElementById('step-instructions-1').hidden,false);
 assert.equal(document.getElementById('source-KB-101').open,true);
 assert.equal(document.getElementById('return-KB-101').hidden,true,'no stale return link');
 // Explicitly closed panels also stay closed on the same plan.
 document.getElementById('planExplanation').open=false;
 document.getElementById('source-KB-101').open=false;
 await descendants(e.result).find(n=>n.attrs['aria-controls']==='step-instructions-1').click();
 assert.equal(document.getElementById('draft').value,'Edited');
 assert.equal(document.getElementById('analystNotes').value,'Fictional note');
 assert.equal(document.getElementById('nextStep').hidden,false);
 assert.ok(document.getElementById('nextStep').attrs['aria-label'].includes('step 2'));
 assert.equal(find(e.result,'button','Copy reply').disabled,true);
 const second=e.tickets.children.find(n=>n.textContent.includes('HD-2402'));
 await second.click();await e.analyze.click();
 assert.ok(e.result.textContent.includes('Possible security incident'));
 assert.equal(document.getElementById('analystNotes').parentNode.open,false);
 assert.equal(document.getElementById('handoff').open,true);
 document.getElementById('handoff').open=false;
 await e.tickets.children.find(n=>n.textContent.includes('HD-2401')).click();
 assert.equal(document.getElementById('analystNotes').parentNode.open,true);
 assert.equal(document.getElementById('handoff').open,true);
 document.getElementById('analystNotes').parentNode.open=false;
 document.getElementById('handoff').open=false;
 await second.click();
 assert.equal(document.getElementById('analystNotes').parentNode.open,false);
 assert.equal(document.getElementById('handoff').open,true); // escalation remains visible
 await e.tickets.children.find(n=>n.textContent.includes('HD-2401')).click();
 assert.equal(document.getElementById('analystNotes').parentNode.open,false);
 assert.equal(document.getElementById('handoff').open,false);
 assert.equal(document.getElementById('planExplanation').open,false);
 assert.equal(document.getElementById('source-KB-101').open,false);
 assert.equal(document.getElementById('step-instructions-1').hidden,true);
 await second.click();
 await e.kbButton.click();assert.equal(e.kbDialog.open,true);
 assert.equal(e.kbArticles.children.length,21);
 for (const [query,id] of [['surprise prompts','KB-103'],['catch fire','KB-119'],['169.254 means','KB-101'],['BURNT smells','KB-119'],['fails twice','KB-116'],['backups are failing','KB-115']]) {
   e.kbSearch.value=query; await e.kbSearch.fire('input');
   assert.deepEqual(e.kbArticles.children.map(node=>node.dataset.guideId),[id]);
   assert.equal(e.kbMatchCount.textContent,'1 of 21 guides');
   assert.equal(descendants(e.kbArticles).filter(node=>node.tagName==='button').length,0);
   assert.equal(e.ticketId.textContent,'HD-2402');
 }
 e.kbSearch.value='KB-103';await e.kbSearch.fire('input');
 assert.equal(e.kbArticles.children.length,1);
 assert.ok(e.kbArticles.textContent.includes('Multi-factor authentication'));
 e.kbArticles.children[0].open=true;
 e.kbSearch.value='  KB-103   phone ';await e.kbSearch.fire('input');assert.equal(e.kbArticles.children.length,1);assert.ok(e.kbArticles.textContent.includes('Multi-factor authentication'));
 assert.equal(e.kbArticles.children[0].open,true);
 e.kbSearch.value='KB-103 impossibleword';await e.kbSearch.fire('input');assert.ok(e.kbArticles.textContent.includes('No guides match'));
 e.kbSearch.value='KB-103';await e.kbSearch.fire('input');assert.equal(e.kbArticles.children[0].open,true);
 await e.closeKb.click();assert.equal(e.kbDialog.open,false);
 await e.kbButton.click();assert.equal(e.kbSearch.value,'KB-103');assert.equal(e.kbArticles.children[0].open,true);
 e.kbArticles.children[0].open=false;
 e.kbSearch.value='  ';await e.kbSearch.fire('input');assert.equal(e.kbArticles.children.length,21);
 assert.equal(e.kbArticles.children.find(n=>n.dataset.guideId==='KB-103').open,false);
 await e.closeKb.click();assert.equal(e.kbDialog.open,false);
 const beforeEvalSave=files();await e.evalSave.click();assert.equal(files(),beforeEvalSave);
 await e.evalButton.click();assert.equal(e.evalDialog.open,true);
 assert.equal(e.evalScope.textContent,'I wrote 52 fictional tickets with expected answers. These test built-in matching only, not local AI or real-world accuracy.');
 assert.equal(e.evalSave.disabled,false);
 assert.equal(e.evalMetrics.children.length,4);
 assert.equal(e.evalCases.children.length,52);
 // The search behaves like the guide library: keyboard browsing only moves
 // focus, and Enter opens a result solely when there is one exact match.
 let summaries = e.evalCases.children.map(row => row.children[0]);
 let action = key('ArrowDown');
 context.evaluationSearchKey(action);
 assert.equal(action.prevented,true);assert.equal(summaries[0].focused,true);
 action=key('End',{target:summaries[0]});context.evaluationRowKey(action);
 assert.equal(action.prevented,true);assert.equal(summaries.at(-1).focused,true);
 context.evaluationRowKey(key('Home',{target:summaries.at(-1)}));
 assert.equal(summaries[0].focused,true);
 context.evaluationRowKey(key('ArrowUp',{target:summaries[0]}));assert.equal(e.evalSearch.focused,true);
 assert.ok(e.evalCases.children.every(row => !row.open));
 action=key('Enter',{shiftKey:true});context.evaluationSearchKey(action);assert.equal(action.prevented,undefined);
 action=key('Home');context.evaluationSearchKey(action);assert.equal(action.prevented,undefined);
 action=key('Enter');context.evaluationSearchKey(action);assert.equal(action.prevented,true);
 assert.ok(e.evalCases.children.every(row => !row.open));
 e.evalSearch.value='EV-06';await e.evalSearch.fire('input');
 assert.equal(e.evalCases.children.length,1);
 const single=e.evalCases.children[0];
 action=key('Enter',{repeat:true});context.evaluationSearchKey(action);assert.equal(action.prevented,true);assert.equal(single.open,false);
 action=key('Enter',{isComposing:true});context.evaluationSearchKey(action);assert.equal(action.prevented,undefined);assert.equal(single.open,false);
 action=key('Enter');context.evaluationSearchKey(action);assert.equal(action.prevented,true);assert.equal(single.open,true);assert.equal(single.children[0].focused,true);
 action=key('ArrowDown',{target:find(single,'button','Try ticket')});context.evaluationRowKey(action);assert.equal(action.prevented,undefined);
 assert.equal(e.queueCount.textContent,'20');
 single.open=false;
 e.evalSearch.value='never-a-case';await e.evalSearch.fire('input');
 action=key('ArrowDown');context.evaluationSearchKey(action);assert.equal(action.prevented,undefined);
 e.evalSearch.value='';await e.evalSearch.fire('input');
 assert.equal(e.evalCases.children.length,52);
 assert.equal(e.evalBreakdown.hidden,false);assert.equal(e.evalBreakdown.open,false);
 const moveButton=key=>e.evalBreakdownRows.children.map(row=>row.children[0]).find(button=>button.dataset.move===key);
 const moves=()=>e.evalBreakdownRows.children.map(row=>row.children[0].children.map(child=>child.textContent));
 const fullMoves=[['Hand it off','11/11'],['Ask for more info','2/2'],['Try these steps','39/39']];
 assert.deepEqual(moves(),fullMoves);
 assert.equal(e.evalClearMove.hidden,true);
 assert.equal(moveButton('escalate').attrs['aria-pressed'],'false');
 await moveButton('escalate').click();
 assert.equal(e.evalCount.textContent,'11 of 52 tickets');
 assert.equal(moveButton('escalate').attrs['aria-pressed'],'true');
 assert.equal(moveButton('escalate').focused,true);
 assert.equal(e.evalClearMove.hidden,false);
 assert.equal(e.evalClearMove.textContent,'Hand it off ×');
 assert.deepEqual(moves(),fullMoves);
 await moveButton('clarify').click();
 assert.equal(e.evalCount.textContent,'2 of 52 tickets');
 assert.equal(moveButton('clarify').attrs['aria-pressed'],'true');
 assert.equal(moveButton('escalate').attrs['aria-pressed'],'false');
 await moveButton('clarify').click();
 assert.equal(e.evalCount.textContent,'52 of 52 tickets');
 assert.equal(e.evalClearMove.hidden,true);
 await moveButton('triage').click();
 e.evalSearch.value='EV-06';await e.evalSearch.fire('input');
 assert.equal(e.evalCount.textContent,'0 of 52 tickets');
 assert.ok(e.evalCases.textContent.includes('No test tickets match'));
 await e.evalClearMove.click();
 assert.equal(e.evalSearch.value,'EV-06');
 assert.equal(e.evalSearch.focused,true);
 assert.equal(e.evalCount.textContent,'1 of 52 tickets');
 e.evalSearch.value='';await e.evalSearch.fire('input');
 assert.equal(e.evalCases.children.length,52);
 // If a later run has no examples of the chosen expected move, do not
 // claim "No issues" for a group that wasn't tested.
 await moveButton('clarify').click();
 e.evalFailed.checked=true;await e.evalFailed.fire('change');
 vm.runInContext('window.__savedEvaluation=state.evaluationData;state.evaluationData={...state.evaluationData,cases:state.evaluationData.cases.filter(row=>row.decision_expected!=="clarify")};renderEvaluation()',context);
 assert.equal(moveButton('clarify').disabled,true);
 assert.equal(moveButton('clarify').attrs['aria-pressed'],'true');
 assert.equal(e.evalClearMove.hidden,false);
 assert.ok(e.evalCases.textContent.includes('No test tickets match'));
 assert.ok(!e.evalCases.textContent.includes('No issues'));
 vm.runInContext('state.evaluationData=window.__savedEvaluation;renderEvaluation()',context);
 await e.evalClearMove.click();
 e.evalFailed.checked=false;await e.evalFailed.fire('change');
 const groupFixture=JSON.parse(JSON.stringify(context.evaluationBreakdown([
   {decision_expected:'escalate',decision_actual:'triage',decision_pass:false},
   {decision_expected:'triage',decision_actual:'triage',decision_pass:true}
 ])));
 assert.deepEqual(groupFixture,[{move:'escalate',total:1,matched:0},{move:'clarify',total:0,matched:0},{move:'triage',total:1,matched:1}]);
 assert.ok(e.evalCases.children[0].textContent.includes('Guide: '));
 assert.ok(e.evalCases.children[0].textContent.includes('Next move: '));
 assert.ok(e.evalCases.children[0].textContent.includes('Step sources: All found among retrieved guides'));
 e.evalCases.children[0].open=true;
 const shareCase=find(e.evalCases.children[0],'button','Copy link');
 await shareCase.click();assert.equal(clipboard(),'https://x4b4.github.io/relay/#test-results/EV-01');
 assert.equal(e.queueCount.textContent,'20');
 assert.equal(context.benchmarkCaseId('#test-results/EV-06'),'EV-06');
 assert.equal(context.benchmarkCaseId('#test-results'),'');
 assert.equal(context.benchmarkCaseId('#test-results/EV-06?private=ticket'),null);
 assert.equal(context.benchmarkCaseId('#unrelated'),null);
 // Search by case, fictional wording, expected/picked guide and next move.
 e.evalSearch.value=' EV-06   KB-103  ';await e.evalSearch.fire('input');
 assert.equal(e.evalCount.textContent,'1 of 52 tickets');
 assert.equal(e.evalCases.children.length,1);
 assert.ok(e.evalCases.textContent.includes('unexpected MFA approval'));
 e.evalSearch.value='EV-06 authentication escalate';await e.evalSearch.fire('input');
 assert.equal(e.evalCount.textContent,'1 of 52 tickets');
 e.evalSearch.value='EV-06 impossibleword';await e.evalSearch.fire('input');
 assert.equal(e.evalCount.textContent,'0 of 52 tickets');
 assert.ok(e.evalCases.textContent.includes('No test tickets match'));
 assert.deepEqual(moves(),fullMoves);
 await e.evalSave.click();assert.equal(files(),beforeEvalSave+1);
 assert.equal(lastBlob().type,'application/json');
 const downloaded=JSON.parse(lastBlob().parts.join(''));
 assert.deepEqual(downloaded,JSON.parse(vm.runInContext('JSON.stringify(state.evaluationData)',context)));
 assert.equal(downloaded.total,52);assert.equal(downloaded.cases.length,52);
 assert.match(downloaded.scope,/Synthetic.*browser deterministic engine only.*Not independent or production validation/);
 assert.equal(e.evalCount.textContent,'0 of 52 tickets');
 e.evalSearch.value='  ';await e.evalSearch.fire('input');
 assert.equal(e.evalCases.children.length,52);
 assert.equal(e.evalCases.children[0].open,true);
 const mismatch={expected:'KB-101',retrieved:['KB-102','KB-101'],top1:false,top3:true,decision_expected:'escalate',decision_actual:'triage',decision_pass:false,citations_valid:false};
 assert.deepEqual(Array.from(context.evaluationDetails(mismatch)),[
  'Guide: expected KB-101, picked KB-102 (expected in the top three)',
  'Next move: expected Hand it off, got Try these steps',
  'Step sources: Missing from retrieved guides'
 ]);
 e.evalFailed.checked=true;await e.evalFailed.fire('change');
 assert.ok(e.evalCases.textContent.includes('No issues'));
 await moveButton('escalate').click();
 assert.equal(e.evalCount.textContent,'0 of 52 tickets');
 assert.ok(e.evalCases.textContent.includes('No issues for this expected move'));
 assert.deepEqual(moves(),fullMoves);
 e.evalSearch.value='EV-06';await e.evalSearch.fire('input');
 assert.equal(e.evalCount.textContent,'0 of 52 tickets');
 assert.ok(e.evalCases.textContent.includes('No test tickets match'));
 const originalEvalFetch=context.fetch;
 let finishEval;
 context.fetch=(url,opts)=>url==='/api/evaluation'?new Promise(resolve=>{finishEval=async()=>resolve(await originalEvalFetch(url,opts));}):originalEvalFetch(url,opts);
 const rerun=e.evalRerun.click();assert.equal(e.evalSave.disabled,true);
 assert.equal(e.evalBreakdown.hidden,true);assert.equal(e.evalBreakdownRows.children.length,0);
 assert.equal(e.evalClearMove.hidden,true);
 await e.evalSave.click();context.saveEvaluation();assert.equal(files(),beforeEvalSave+1);
 await finishEval();await rerun;assert.equal(e.evalSave.disabled,false);
 assert.equal(e.evalBreakdown.hidden,false);assert.deepEqual(moves(),fullMoves);
 assert.equal(e.evalClearMove.hidden,false);assert.equal(moveButton('escalate').attrs['aria-pressed'],'true');
 context.fetch=(url,opts)=>url==='/api/evaluation'?Promise.reject(Error('Fictional evaluation outage')):originalEvalFetch(url,opts);
 await e.evalRerun.click();assert.equal(e.evalSave.disabled,true);
 await e.evalSave.click();context.saveEvaluation();assert.equal(files(),beforeEvalSave+1);
 assert.match(e.evalScope.textContent,/Fictional evaluation outage/);
 assert.equal(e.evalBreakdown.hidden,true);assert.equal(e.evalBreakdownRows.children.length,0);
 assert.equal(e.evalClearMove.hidden,true);
 context.fetch=originalEvalFetch;await e.evalRerun.click();assert.equal(e.evalSave.disabled,false);
 assert.equal(e.evalBreakdown.hidden,false);assert.deepEqual(moves(),fullMoves);
 assert.equal(e.evalClearMove.hidden,false);assert.equal(moveButton('escalate').attrs['aria-pressed'],'true');
 assert.equal(e.evalSearch.value,'EV-06');
 assert.equal(e.evalCount.textContent,'0 of 52 tickets');
 e.evalFailed.checked=false;await e.evalFailed.fire('change');
 assert.equal(e.evalCount.textContent,'1 of 52 tickets');
 await e.closeEval.click();assert.equal(e.evalDialog.open,false);
 await e.evalSave.click();context.saveEvaluation();assert.equal(files(),beforeEvalSave+1);
 await e.evalButton.click();
 assert.equal(e.evalSearch.value,'');
 assert.equal(e.evalClearMove.hidden,true);
 assert.equal(moveButton('escalate').attrs['aria-pressed'],'false');
 assert.equal(e.evalCases.children.length,52);
 await e.closeEval.click();
 await e.newTicket.click();
 assert.equal(e.ticketId.textContent,'HD-C01');
 assert.equal(e.queueCount.textContent,'21');
 assert.ok(e.tickets.children[0].textContent.includes('HD-C01'));
 e.title.value='Custom printer';await e.title.fire('input');
 e.description.value='Printer paper jam and print queue stuck';await e.description.fire('input');
 await e.analyze.click();
 assert.ok(e.result.textContent.includes('KB-106'));
 await e.tickets.children.find(n=>n.textContent.includes('HD-2401')).click();
 await e.tickets.children.find(n=>n.textContent.includes('HD-C01')).click();
 assert.equal(e.description.value,'Printer paper jam and print queue stuck');
 assert.ok(e.result.textContent.includes('KB-106'));
 // Relay picked wrong: choose another guide, and editing the ticket goes back to automatic.
 const choice=document.getElementById('guideChoice');assert.equal(document.getElementById('useGuide').disabled,true);
 assert.ok(!choice.children.some(o=>['KB-106','KB-112'].includes(o.value)));
 choice.value='KB-120';await choice.fire('change');await document.getElementById('useGuide').click();
 assert.ok(e.result.textContent.includes('You picked this guide yourself.'));assert.ok(e.result.textContent.includes('KB-120'));
 await e.analyze.click();assert.ok(e.result.textContent.includes('KB-106'));
 // Pick a different guide straight from the searchable library, with a fresh review.
 const reviewed=document.getElementById('reviewCheck');reviewed.checked=true;await reviewed.fire('change');
 await find(e.result,'button','Approve it').click();
 await e.kbButton.click();e.kbSearch.value='KB-120';await e.kbSearch.fire('input');
 await find(e.kbArticles,'button','Use guide (new plan)').click();
 assert.equal(e.kbDialog.open,false);
 assert.equal(e.replacePlanDialog.open,true);
 assert.ok(e.result.textContent.includes('KB-106'));
 assert.equal(find(e.result,'button','Copy reply').disabled,false);
 await e.keepPlan.click();
 assert.equal(find(e.result,'button','Copy reply').disabled,false);
 await e.kbButton.click();e.kbSearch.value='KB-120';await e.kbSearch.fire('input');
 await find(e.kbArticles,'button','Use guide (new plan)').click();await e.confirmReplacePlan.click();
 assert.equal(e.replacePlanDialog.open,false);
 assert.ok(e.result.textContent.includes('You picked this guide yourself.'));
 assert.ok(e.result.textContent.includes('KB-120'));
 assert.equal(find(e.result,'button','Copy reply').disabled,true);
 await e.analyze.click();assert.ok(e.result.textContent.includes('KB-106'));
 // Say which step fixed it: the banner, handoff note and closing reply follow, and approval is still required.
 const label=t=>descendants(e.result).find(n=>n.attrs['aria-label']===t);
 assert.equal(document.getElementById('handoff').open,false);
 const originalPlanReply=document.getElementById('draft').value;
 await label('Step 2 fixed it').click();
 assert.equal(document.getElementById('stepProgress').textContent,'1 of 4 done');
 assert.equal(document.getElementById('outcome').children[0].textContent,'Fixed in step 2');
 assert.equal(document.getElementById('outcome').children[1].textContent,'Review the reply before closing.');
 assert.equal(document.getElementById('nextStep').hidden,true);
 assert.ok(document.getElementById('handoffText').value.includes('(this fixed it)'));
 assert.equal(label('Step 2 fixed it — undo').textContent,'✓ This fixed it · Undo');
 const remaining=label('Step 3 done');
 assert.equal(remaining.parentNode.hidden,true);assert.equal(remaining.disabled,true);
 remaining.checked=true;await remaining.fire('change');
 assert.equal(remaining.checked,false);assert.equal(document.getElementById('stepProgress').textContent,'1 of 4 done');
 await find(e.result,'button','Write the closing reply').click();
 assert.ok(document.getElementById('draft').value.includes('clearing the error on the printer'));
 assert.equal(find(e.result,'button','Copy reply').disabled,true);
 assert.equal(e.replaceReplyDialog.open,false,'a pristine reply can be replaced directly');
 const personalDraft='Fictional customer-specific details';
 document.getElementById('draft').value=personalDraft;
 await document.getElementById('draft').fire('input');
 const outcomeButton=find(e.result,'button','Write the closing reply');
 const outcomeCheck=document.getElementById('reviewCheck');outcomeCheck.checked=true;await outcomeCheck.fire('change');
 await find(e.result,'button','Approve it').click();
 await outcomeButton.click();assert.equal(e.replaceReplyDialog.open,true);
 assert.equal(e.keepReply.focused,true);
 assert.equal(document.getElementById('draft').value,personalDraft);
 await e.keepReply.click();assert.equal(e.replaceReplyDialog.open,false);
 assert.equal(outcomeButton.focused,true);assert.equal(document.getElementById('draft').value,personalDraft);
 assert.equal(find(e.result,'button','Copy reply').disabled,false);
 await outcomeButton.click();await e.confirmReplaceReply.click();
 assert.equal(e.replaceReplyDialog.open,false);
 assert.ok(document.getElementById('draft').value.includes('clearing the error on the printer'));
 assert.equal(document.getElementById('draft').focused,true);
 assert.equal(find(e.result,'button','Copy reply').disabled,true);
 assert.equal(find(e.result,'button','Save as JSON').disabled,true);
 assert.equal(find(e.result,'button','Save report').disabled,true);
 assert.equal(document.getElementById('reviewCheck').checked,false);
 assert.equal(label('Step 1 fixed it'),undefined,'asking a question cannot be the fix');
 // Undo it, then run out of steps: Relay says to hand it off and the note lists what was tried.
 await label('Step 2 fixed it — undo').click();
 assert.equal(remaining.parentNode.hidden,false);assert.equal(remaining.disabled,false);
 assert.equal(document.getElementById('draft').value,originalPlanReply);
 assert.equal(document.getElementById('reviewStatus').textContent,'Outcome changed. Plan reply restored.');
 assert.equal(find(e.result,'button','Copy reply').disabled,true);
 assert.equal(document.getElementById('nextStep').hidden,false);
 assert.ok(document.getElementById('nextStep').attrs['aria-label'].includes('step 1'),'earliest unfinished step is always next');
 for(let i=1;i<=4;i++){const b=label('Step '+i+' done');b.checked=true;await b.fire('change');}
 assert.equal(document.getElementById('outcome').children[0].textContent,'All steps tried');
 assert.equal(document.getElementById('outcome').children[1].textContent,'Use the note below to hand off.');
 assert.equal(document.getElementById('nextStep').hidden,true);
 assert.equal(document.getElementById('handoff').open,true);
 const note=document.getElementById('handoffText').value;
 assert.ok(note.includes('Printer paper jam')&&note.includes('- Print a test page (KB-106)')&&!note.includes('Not done yet'));
 assert.ok(note.includes('Guide selected by: Built-in matching | Plan engine: Offline'));
 assert.ok(note.includes('Guides: KB-106:'));
 await document.getElementById('copyHandoff').click();assert.equal(clipboard(),note);
 const handoffButton=find(e.result,'button',"Write handoff reply");
 document.getElementById('draft').value='My own fictional handoff';
 await document.getElementById('draft').fire('input');
 const priorOutcomeDraft=document.getElementById('draft').value;
 await handoffButton.click();assert.equal(e.replaceReplyDialog.open,true);
 await e.keepReply.click();assert.equal(document.getElementById('draft').value,priorOutcomeDraft);
 await handoffButton.click();await e.confirmReplaceReply.click();
 assert.equal(document.getElementById('draft').value,"Thanks for your patience. I've tried what I can from here. The next step is to pass this to someone who can take a closer look. I'll share what we've tried so far.");
 assert.equal(find(e.result,'button','Copy reply').disabled,true);
 // Undoing a completed step cannot leave an unchanged handoff claim in the draft.
 document.getElementById('reviewCheck').checked=true;
 await document.getElementById('reviewCheck').fire('change');
 await find(e.result,'button','Approve it').click();
 assert.equal(find(e.result,'button','Copy reply').disabled,false);
 const undone=label('Step 4 done');undone.checked=false;await undone.fire('change');
 assert.equal(document.getElementById('draft').value,originalPlanReply);
 assert.equal(document.getElementById('reviewStatus').textContent,'Outcome changed. Plan reply restored.');
 assert.equal(document.getElementById('reviewCheck').checked,false);
 assert.equal(find(e.result,'button','Copy reply').disabled,true);
 assert.equal(find(e.result,'button','Save as JSON').disabled,true);
 assert.equal(find(e.result,'button','Save report').disabled,true);
 // A revised reply remains the analyst's work, even when the outcome changes.
 undone.checked=true;await undone.fire('change');
 await find(e.result,'button',"Write handoff reply").click();
 const editedHandoff=document.getElementById('draft').value+' My fictional reference.';
 document.getElementById('draft').value=editedHandoff;await document.getElementById('draft').fire('input');
 undone.checked=false;await undone.fire('change');
 assert.equal(document.getElementById('draft').value,editedHandoff);
 assert.equal(document.getElementById('reviewStatus').textContent,'Outcome changed. Check your reply.');
 assert.equal(find(e.result,'button','Copy reply').disabled,true);
 undone.checked=true;await undone.fire('change');
 // Explicit replacement clears progress and review, but preserves notes.
 document.getElementById('draft').value='Edited draft';await document.getElementById('draft').fire('input');
 document.getElementById('analystNotes').value='My fictional findings';await document.getElementById('analystNotes').fire('input');
 await e.analyze.click();assert.equal(e.replacePlanDialog.open,true);
 await e.keepPlan.click();assert.equal(document.getElementById('draft').value,'Edited draft');
 assert.equal(document.getElementById('stepProgress').textContent,'4 of 4 done');
 await e.analyze.click();await e.confirmReplacePlan.click();
 assert.equal(document.getElementById('stepProgress').textContent,'0 of 4 done');
 assert.equal(document.getElementById('analystNotes').value,'My fictional findings');
 assert.notEqual(document.getElementById('draft').value,'Edited draft');
 assert.equal(find(e.result,'button','Copy reply').disabled,true);
 // Editing the ticket clears what was tried.
 e.description.value='Printer paper jam and print queue stuck again';await e.description.fire('input');await e.analyze.click();
 assert.equal(document.getElementById('stepProgress').textContent,'0 of 4 done');
 e.description.value='Printer paper jam and print queue stuck';await e.description.fire('input');await e.analyze.click();
 // A too-long note must not download an unreadable workspace or erase live work.
 const oversized='x'.repeat(8001);document.getElementById('analystNotes').value=oversized;await document.getElementById('analystNotes').fire('input');
 const filesBefore=files();await e.workspaceButton.click();assert.equal(e.workspaceDialog.open,true);await e.saveWorkspace.click();
 assert.ok(e.workspaceStatus.textContent.includes('HD-C01: notes'));assert.equal(files(),filesBefore);
 await e.closeWorkspace.click();assert.equal(document.getElementById('analystNotes').value,oversized);
 document.getElementById('analystNotes').value='My fictional findings';await document.getElementById('analystNotes').fire('input');
 await e.workspaceButton.click();await e.saveWorkspace.click();assert.equal(files(),filesBefore+1);
 assert.ok(e.workspaceStatus.textContent.includes('downloaded'));
 assert.equal(e.saveTicketWorkspace.hidden,false);
 assert.equal(e.saveTicketWorkspace.attrs['aria-label'],'Download this ticket (HD-C01)');
 await e.saveTicketWorkspace.click();assert.equal(files(),filesBefore+2);
 assert.ok(e.workspaceStatus.textContent.includes('HD-C01 was downloaded'));
 const snapshot={format:'relay-workspace',version:1,cases:[{original_id:'HD-C22',title:'Imported VPN ticket',description:'VPN connects but internal apps unavailable',urgency:'normal',notes:'Fictional note',draft:'Imported draft',reviewed:true,analysis:{fake:true}}]};
 e.workspaceFile.files=[{size:JSON.stringify(snapshot).length,text:async()=>JSON.stringify(snapshot)}];
 await e.workspaceFile.fire('change');assert.ok(e.workspaceStatus.textContent.includes('1 ticket added'));
 assert.equal(e.ticketId.textContent,'HD-C02');assert.equal(e.analysisStatus.textContent,'READY');
 assert.equal(e.saveTicketWorkspace.attrs['aria-label'],'Download this ticket (HD-C02)');
 await e.saveTicketWorkspace.click();assert.equal(files(),filesBefore+3);
 assert.ok(e.workspaceStatus.textContent.includes('HD-C02 was downloaded'));
 assert.equal(e.analysisStatus.textContent,'READY');
 await e.closeWorkspace.click();
 context.changeFilter('unplanned');
 // Imported notes are searchable even while a fresh plan is still required.
 e.search.value='VPN Fictional note';await e.search.fire('input');
 assert.equal(e.tickets.children.length,1);assert.equal(e.tickets.children[0].dataset.ticketId,'HD-C02');
 assert.ok(e.tickets.children.some(n=>n.dataset.ticketId===e.ticketId.textContent));
 e.search.value='';await e.search.fire('input');
 await e.analyze.click();
 assert.ok(!e.tickets.children.some(n=>n.dataset.ticketId===e.ticketId.textContent));
 context.changeFilter('custom');
 assert.equal(document.getElementById('draft').value,'Imported draft');
 const addQuestion=document.getElementById('addQuestion');assert.equal(addQuestion.textContent,'Add to reply');
 await addQuestion.click();
 const importedReply=document.getElementById('draft');
 assert.ok(importedReply.value.startsWith('Imported draft\n\n'));
 assert.equal(addQuestion.textContent,'View reply');
 const withQuestion=importedReply.value;
 document.getElementById('reviewCheck').checked=true;
 await document.getElementById('reviewCheck').fire('change');
 await document.getElementById('markReview').click();
 assert.equal(document.getElementById('copyReply').disabled,false);
 await addQuestion.click();
 assert.equal(document.getElementById('replyHeading').focused,true);
 assert.equal(importedReply.value,withQuestion);
 assert.equal(document.getElementById('copyReply').disabled,false,'navigation must not invalidate approval');
 importedReply.value='Imported draft';await importedReply.fire('input');
 assert.equal(addQuestion.textContent,'Add to reply');
 assert.equal(document.getElementById('copyReply').disabled,true);
 await addQuestion.click();
 assert.equal(importedReply.value,withQuestion);
 assert.equal(addQuestion.textContent,'View reply');
 assert.equal(document.getElementById('analystNotes').value,'Fictional note');
 assert.equal(find(e.result,'button','Copy reply').disabled,true);
 // Removing an imported ticket requires confirmation and only discards that case.
 assert.equal(e.removeTicket.hidden,false);
 await e.removeTicket.click();
 assert.equal(e.removeDialog.open,true);
 assert.equal(e.removeHeading.textContent,'Remove HD-C02?');
 await e.cancelRemove.click();
 assert.equal(e.removeDialog.open,false);
 assert.equal(document.getElementById('analystNotes').value,'Fictional note');
 assert.equal(e.queueCount.textContent,'2/22');
 await e.removeTicket.click();await e.confirmRemove.click();
 assert.equal(e.queueCount.textContent,'1/21');
 assert.equal(e.ticketId.textContent,'HD-C01');
 assert.equal(vm.runInContext('state.filter',context),'custom');
 assert.ok(!e.tickets.textContent.includes('HD-C02'));
 const saved=JSON.parse(vm.runInContext('WorkspaceCodec.encode(state.cases.values())',context));
 assert.ok(saved.cases.some(c=>c.original_id==='HD-C01'));
 assert.ok(!saved.cases.some(c=>c.original_id==='HD-C02'));
 context.changeFilter('all');
 await e.tickets.children.find(n=>n.textContent.includes('HD-2401')).click();
 assert.equal(e.removeTicket.hidden,false);
 assert.equal(e.removeTicket.textContent,'Reset sample');
 await e.removeTicket.click();assert.equal(e.removeDialog.open,true);
 assert.equal(e.removeHeading.textContent,'Reset HD-2401?');
 await e.cancelRemove.click();assert.equal(e.removeDialog.open,false);
 assert.ok(e.tickets.children.some(n=>n.dataset.ticketId==='HD-2401'),'sample remains in the queue');
 // A guide chosen before analysis cannot override a security incident, and guides remain readable without a ticket.
 const safety=createHarness();await new Promise(r=>setImmediate(r));const ss=safety.elements;
 await ss.newTicket.click();await ss.kbButton.click();
 assert.ok(!descendants(ss.kbArticles).some(n=>n.tagName==='button'));
 await ss.closeKb.click();
 ss.description.value='Unexpected MFA approval push I did not request';await ss.description.fire('input');
 await ss.kbButton.click();ss.kbSearch.value='KB-106';await ss.kbSearch.fire('input');
 await find(ss.kbArticles,'button','Use this guide').click();
 assert.ok(ss.result.textContent.includes('Possible security incident'));
 assert.ok(ss.result.textContent.includes('KB-103'));
 assert.equal(find(ss.result,'button','Copy reply').disabled,true);
 await ss.kbButton.click();ss.kbSearch.value='KB-106';await ss.kbSearch.fire('input');
 assert.ok(!descendants(ss.kbArticles).some(n=>n.tagName==='button'));
 // Next ticket follows the filtered Needs plan queue without changing any plan or approval.
 const planning=createHarness();await new Promise(r=>setImmediate(r));const pl=planning.elements, pd0=planning.document;
 planning.context.changeFilter('unplanned');
 assert.deepEqual(pl.tickets.children.slice(0,3).map(n=>n.dataset.ticketId),['HD-2402','HD-2404','HD-2411']);
 await pl.tickets.children.find(n=>n.dataset.ticketId==='HD-2401').click();
 await pl.analyze.click();
 const initialPlan=pd0.getElementById('nextPlanTicket');
 assert.equal(initialPlan.hidden,false);
 const initialDraft=pd0.getElementById('draft');initialDraft.value='Fictional plan reply';await initialDraft.fire('input');
 const approval0=pd0.getElementById('reviewCheck');approval0.checked=true;await approval0.fire('change');await pd0.getElementById('markReview').click();
 pl.search.value='zz-no-match';await pl.search.fire('input');assert.equal(initialPlan.hidden,true);
 pl.search.value='Finance';await pl.search.fire('input');assert.equal(initialPlan.hidden,false);
 assert.deepEqual(pl.tickets.children.map(n=>n.dataset.ticketId),['HD-2404','HD-2418']);
 await initialPlan.click();
 assert.equal(pl.ticketId.textContent,'HD-2404');assert.equal(pl.search.value,'Finance');
 assert.equal(pl.ticketHeading.focused,true);assert.equal(pl.analysisStatus.textContent,'READY');
 assert.equal(pd0.getElementById('draft'),null);assert.equal(pl.reviewCount.textContent,'1');
 await pl.analyze.click();assert.equal(pd0.getElementById('copyReply').disabled,true);
 await pd0.getElementById('nextPlanTicket').click();
 assert.equal(pl.ticketId.textContent,'HD-2418');assert.equal(pl.analysisStatus.textContent,'READY');
 await pl.analyze.click();assert.equal(pd0.getElementById('nextPlanTicket').hidden,true);
 pl.search.value='';await pl.search.fire('input');planning.context.changeFilter('all');
 assert.equal(pd0.getElementById('nextPlanTicket').hidden,true);
 await pl.tickets.children.find(n=>n.dataset.ticketId==='HD-2401').click();
 assert.equal(pd0.getElementById('draft').value,'Fictional plan reply');assert.equal(pd0.getElementById('copyReply').disabled,false);
 assert.equal(pl.reviewCount.textContent,'1');assert.equal(planning.files(),0);assert.equal(planning.clipboard(),'');
 // Next review opens only a pending, already analyzed plan, urgent first.
 const reviews=createHarness();await new Promise(r=>setImmediate(r));const rv=reviews.elements, rd=reviews.document;
 const selectReview=async id=>rv.tickets.children.find(n=>n.dataset.ticketId===id).click();
 const approveReview=async()=>{const c=rd.getElementById('reviewCheck');c.checked=true;await c.fire('change');await find(rv.result,'button','Approve it').click();};
 await selectReview('HD-2403');await rv.analyze.click();
 await selectReview('HD-2402');await rv.analyze.click();
 await selectReview('HD-2401');await rv.analyze.click();
 reviews.context.changeFilter('pending');
 assert.deepEqual(rv.tickets.children.map(n=>n.dataset.ticketId),['HD-2402','HD-2401','HD-2403']);
 assert.equal(rv.ticketId.textContent,'HD-2401','sorting the queue must not change the active plan');
 assert.equal(rd.getElementById('nextReview').hidden,true);
 await approveReview();
 assert.equal(rd.getElementById('nextReview').hidden,false);
 const firstDraft=rd.getElementById('draft').value;
 reviews.context.changeFilter('all');
 rv.search.value='Wi-Fi';await rv.search.fire('input');
 await rd.getElementById('nextReview').click();
 assert.equal(rv.ticketId.textContent,'HD-2402');
 assert.equal(rv.search.value,'');
 assert.equal(rv.filters.children.find(b=>b.dataset.filter==='pending').attrs['aria-pressed'],'true');
 assert.equal(rv.planHeading.focused,true);
 assert.equal(find(rv.result,'button','Copy reply').disabled,true);
 assert.equal(find(rv.result,'button','Save as JSON').disabled,true);
 assert.equal(rd.getElementById('reviewCheck').checked,false);
 assert.equal(rd.getElementById('nextReview').hidden,true);
 await approveReview();await rd.getElementById('nextReview').click();
 assert.equal(rv.ticketId.textContent,'HD-2403');
 assert.equal(find(rv.result,'button','Copy reply').disabled,true);
 assert.equal(rv.reviewCount.textContent,'2');
 await approveReview();
 assert.equal(rd.getElementById('nextReview').hidden,true);
 assert.equal(rv.reviewPendingCount.textContent,'0');
 assert.equal(reviews.files(),0);assert.equal(reviews.clipboard(),'');
 reviews.context.changeFilter('all');await selectReview('HD-2401');
 assert.equal(rd.getElementById('draft').value,firstDraft);
 assert.equal(find(rv.result,'button','Copy reply').disabled,false);
 // A filtered review queue should never jump to a nonmatching pending plan.
 const scoped=createHarness();await new Promise(r=>setImmediate(r));const sv=scoped.elements,sd=scoped.document;
 const chooseScoped=async id=>sv.tickets.children.find(n=>n.dataset.ticketId===id).click();
 const approveScoped=async()=>{const c=sd.getElementById('reviewCheck');c.checked=true;await c.fire('change');await find(sv.result,'button','Approve it').click();};
 for(const id of ['HD-2402','HD-2411','HD-2406','HD-2403']){await chooseScoped(id);await sv.analyze.click();}
 sd.getElementById('draft').value='Reviewed fictional scoped reply';await sd.getElementById('draft').fire('input');
 scoped.context.changeFilter('pending');sv.search.value='Operations';await sv.search.fire('input');
 assert.deepEqual(sv.tickets.children.map(n=>n.dataset.ticketId),['HD-2411','HD-2403','HD-2406']);
 await approveScoped();assert.equal(sd.getElementById('nextReview').hidden,false);
 sv.search.value='not matching';await sv.search.fire('input');assert.equal(sd.getElementById('nextReview').hidden,true);
 sv.search.value='Operations';await sv.search.fire('input');await sd.getElementById('nextReview').click();
 assert.equal(sv.ticketId.textContent,'HD-2411');assert.equal(sv.search.value,'Operations');
 assert.equal(sd.getElementById('copyReply').disabled,true);assert.equal(sd.getElementById('reviewCheck').checked,false);
 await approveScoped();await sd.getElementById('nextReview').click();
 assert.equal(sv.ticketId.textContent,'HD-2406');assert.equal(sd.getElementById('copyReply').disabled,true);
 await approveScoped();assert.equal(sd.getElementById('nextReview').hidden,true);
 assert.equal(sv.reviewPendingCount.textContent,'1');
 sv.search.value='';await sv.search.fire('input');assert.equal(sd.getElementById('nextReview').hidden,false);
 await sd.getElementById('nextReview').click();assert.equal(sv.ticketId.textContent,'HD-2402');
 assert.equal(sd.getElementById('copyReply').disabled,true);
 scoped.context.changeFilter('all');await chooseScoped('HD-2403');
 assert.equal(sd.getElementById('draft').value,'Reviewed fictional scoped reply');
 assert.equal(sd.getElementById('copyReply').disabled,false);
 assert.equal(scoped.files(),0);assert.equal(scoped.clipboard(),'');
 // A normal-input ticket can become urgent once Relay identifies a safety issue.
 const priorities=createHarness();await new Promise(r=>setImmediate(r));const pe=priorities.elements,pd=priorities.document;
 const addCase=async text=>{await pe.newTicket.click();pe.description.value=text;await pe.description.fire('input');await pe.analyze.click();return pe.ticketId.textContent;};
 const risky=await addCase('Several authentication requests came through and none were mine');
 assert.equal(pe.urgency.value,'normal');
 assert.equal(pe.urgentCount.textContent,'4');
 priorities.context.changeFilter('urgent');
 assert.ok(pe.tickets.children.some(n=>n.dataset.ticketId===risky&&n.textContent.includes('Urgent plan')));
 const ordinary=await addCase('Printer shows a paper jam');
 const approved=await addCase('Laptop is slow');
 const originalOrder=pe.tickets.children.map(n=>n.dataset.ticketId);
 priorities.context.changeFilter('pending');
 assert.deepEqual(pe.tickets.children.map(n=>n.dataset.ticketId),[risky,approved,ordinary],'inferred urgency first, then ordinary cases in their existing order');
 pe.search.value='printer';await pe.search.fire('input');
 assert.deepEqual(pe.tickets.children.map(n=>n.dataset.ticketId),[ordinary]);
 pe.search.value='';await pe.search.fire('input');
 priorities.context.changeFilter('all');
 assert.deepEqual(pe.tickets.children.map(n=>n.dataset.ticketId),originalOrder,'All must keep its original order');
 priorities.context.changeFilter('pending');
 const approval=pd.getElementById('reviewCheck');approval.checked=true;await approval.fire('change');await find(pe.result,'button','Approve it').click();
 await pd.getElementById('nextReview').click();
 assert.equal(pe.ticketId.textContent,risky,'detected urgent plan must outrank newer ordinary pending plan');
 assert.equal(find(pe.result,'button','Copy reply').disabled,true);
 assert.equal(find(pe.result,'button','Save as JSON').disabled,true);
 // Replacing ticket text invalidates the old plan and removes its inferred urgency.
 pe.description.value='Printer shows a paper jam';await pe.description.fire('input');
 assert.equal(pe.urgentCount.textContent,'3');
 priorities.context.changeFilter('urgent');
 assert.ok(!pe.tickets.children.some(n=>n.dataset.ticketId===risky));
 priorities.context.changeFilter('pending');
 assert.ok(pe.tickets.children.some(n=>n.dataset.ticketId===ordinary));
 assert.ok(!pe.tickets.children.some(n=>n.dataset.ticketId===approved));
 // Delayed analysis must not overwrite another selected ticket; edits invalidate its response.
 const other=createHarness();await new Promise(r=>setImmediate(r));
 const base=other.context.fetch, o=other.elements;let release;
 other.context.fetch=(url,options)=>url==='/api/analyze'&&options.body.includes('Wi-Fi')?
   new Promise(resolve=>{release=async()=>resolve(await base(url,options));}):base(url,options);
 const pending=o.analyze.click();
 assert.equal(o.analysisStatus.textContent,'ANALYZING');
 await o.tickets.children.find(n=>n.textContent.includes('HD-2402')).click();
 await o.analyze.click();assert.ok(o.result.textContent.includes('KB-103'));
 assert.equal(o.reviewPendingCount.textContent,'1');
 await release();await pending;assert.ok(o.result.textContent.includes('KB-103'));
 assert.equal(o.reviewPendingCount.textContent,'2');
 await o.tickets.children.find(n=>n.textContent.includes('HD-2401')).click();
 assert.ok(o.result.textContent.includes('KB-101'));
 const pendingAgain=o.analyze.click();
 o.description.value='Printer queue stuck';await o.description.fire('input');
 await release();await pendingAgain;assert.equal(o.analysisStatus.textContent,'READY');
 other.context.fetch=base;
 o.title.value='Printer';await o.title.fire('input');
 await o.analyze.click();assert.ok(o.result.textContent.includes('KB-106'));
 // Stop waiting discards only the active request; late output cannot replace case state.
 const canceled=createHarness();await new Promise(r=>setImmediate(r));
 const cb=canceled.context.fetch, co=canceled.elements;let resolveStop;
 canceled.context.fetch=(url,options)=>url==='/api/analyze'?new Promise(resolve=>{resolveStop=async()=>resolve(await cb(url,options));}):cb(url,options);
 canceled.context.changeFilter('unplanned');
 co.search.value='Alex internet';await co.search.fire('input');
 assert.equal(co.tickets.children[0].dataset.ticketId,'HD-2401');
 // Notes can be captured without a plan or prior approval, and are saved in
 // the same workspace without leaking into planner input.
 const readyNotes=canceled.document.getElementById('analystNotes');
 readyNotes.parentNode.open=true;
 readyNotes.value='Fictional note before planning';await readyNotes.fire('input');
 assert.equal(co.analysisStatus.textContent,'READY');
 assert.equal(canceled.document.getElementById('copyReply'),null);
 assert.equal(vm.runInContext('WorkspaceCodec.decode(WorkspaceCodec.encode(state.cases.values()))[0].notes',canceled.context),readyNotes.value);
 const late=co.analyze.click();assert.equal(co.cancelAnalysis.hidden,false);
 assert.equal(co.unplannedCount.textContent,'19');
 assert.equal(co.queueCount.textContent,'0/20');
 assert.equal(co.ticketId.textContent,'HD-2401');
 await co.cancelAnalysis.click();assert.equal(co.analysisStatus.textContent,'READY');
 assert.equal(co.unplannedCount.textContent,'20');
 assert.equal(co.tickets.children[0].dataset.ticketId,'HD-2401');
 await resolveStop();await late;
 assert.equal(co.analysisStatus.textContent,'READY');
 assert.ok(co.error.textContent.includes('Stopped waiting'));
 assert.equal(canceled.document.getElementById('analystNotes').value,readyNotes.value);
 assert.equal(canceled.document.getElementById('analystNotes').parentNode.open,true);
 canceled.context.fetch=(url,opts)=>url==='/api/analyze'?Promise.reject(Error('Fictional service error')):cb(url,opts);
 await co.analyze.click();
 assert.equal(co.unplannedCount.textContent,'20');
 assert.equal(co.tickets.children[0].dataset.ticketId,'HD-2401');
 assert.equal(canceled.document.getElementById('analystNotes').value,readyNotes.value);
 assert.equal(canceled.document.getElementById('analystNotes').parentNode.open,true);
 canceled.context.fetch=cb;await co.analyze.click();
 assert.equal(co.unplannedCount.textContent,'19');
 assert.equal(co.queueCount.textContent,'0/20');
 assert.equal(canceled.document.getElementById('copyReply').disabled,true);
 assert.equal(canceled.document.getElementById('analystNotes').value,readyNotes.value);
 assert.equal(canceled.document.getElementById('analystNotes').parentNode.open,true);
 assert.ok(canceled.document.getElementById('handoffText').value.includes(readyNotes.value));
 co.description.value='Printer queue stuck';await co.description.fire('input');
 assert.equal(co.unplannedCount.textContent,'20');
 assert.equal(co.tickets.children[0].dataset.ticketId,'HD-2401');
 assert.equal(canceled.document.getElementById('analystNotes').value,readyNotes.value);
 assert.equal(canceled.document.getElementById('analystNotes').parentNode.open,true);
 // A failed or canceled replacement leaves the prior plan, progress and approval intact.
 const retry=createHarness();await new Promise(r=>setImmediate(r));
 const re=retry.elements,rdoc=retry.document,rf=retry.context.fetch;
 await re.analyze.click();
 const priorStep=descendants(re.result).find(n=>n.attrs['aria-label']==='Step 1 done');
 priorStep.checked=true;await priorStep.fire('change');
 const priorDraft='Fictional edited reply';rdoc.getElementById('draft').value=priorDraft;await rdoc.getElementById('draft').fire('input');
 const priorNotes='Fictional troubleshooting note';rdoc.getElementById('analystNotes').value=priorNotes;await rdoc.getElementById('analystNotes').fire('input');
 const priorCheck=rdoc.getElementById('reviewCheck');priorCheck.checked=true;await priorCheck.fire('change');await find(re.result,'button','Approve it').click();
 assert.equal(re.reviewCount.textContent,'1');
 retry.context.fetch=(url,opts)=>url==='/api/analyze'?Promise.reject(Error('Fictional service error')):rf(url,opts);
 await re.analyze.click();assert.equal(re.replacePlanDialog.open,true);await re.confirmReplacePlan.click();
 assert.equal(re.analysisStatus.textContent,'REVIEWED');
 assert.equal(rdoc.getElementById('draft').value,priorDraft);
 assert.equal(rdoc.getElementById('analystNotes').value,priorNotes);
 assert.equal(rdoc.getElementById('stepProgress').textContent,'1 of 4 done');
 assert.equal(rdoc.getElementById('copyReply').disabled,false);
 assert.ok(re.error.textContent.includes('Previous plan kept'));
 let resumeRetry;
 retry.context.fetch=(url,opts)=>url==='/api/analyze'?new Promise(resolve=>{resumeRetry=async()=>resolve(await rf(url,opts));}):rf(url,opts);
 await re.analyze.click();const replacement=re.confirmReplacePlan.click();
 assert.equal(re.analysisStatus.textContent,'ANALYZING');assert.equal(rdoc.getElementById('copyReply'),null);
 assert.equal(rdoc.getElementById('analystNotes').value,priorNotes);
 await re.cancelAnalysis.click();await resumeRetry();await replacement;
 assert.equal(re.analysisStatus.textContent,'REVIEWED');assert.equal(rdoc.getElementById('draft').value,priorDraft);
 assert.equal(rdoc.getElementById('stepProgress').textContent,'1 of 4 done');
 assert.ok(re.error.textContent.includes('Previous plan kept'));
 // An edited note while waiting must also revoke the recovered approval.
 await re.analyze.click();const notedReplacement=re.confirmReplacePlan.click();
 const waitingNote=rdoc.getElementById('analystNotes');
 waitingNote.value='Fictional new note while waiting';await waitingNote.fire('input');
 await re.cancelAnalysis.click();await resumeRetry();await notedReplacement;
 assert.equal(re.analysisStatus.textContent,'REVIEW NEEDED');
 assert.equal(rdoc.getElementById('draft').value,priorDraft);
 assert.equal(rdoc.getElementById('analystNotes').value,'Fictional new note while waiting');
 assert.equal(rdoc.getElementById('copyReply').disabled,true);
 assert.equal(rdoc.getElementById('stepProgress').textContent,'1 of 4 done');
 rdoc.getElementById('analystNotes').value=priorNotes;await rdoc.getElementById('analystNotes').fire('input');
 // A successful retry still resets progress and approvals, but retains notes.
 retry.context.fetch=rf;await re.analyze.click();
 assert.equal(re.keepEditedPlanReplyRow.hidden,false);
 assert.equal(re.keepEditedPlanReply.checked,false);
 re.keepEditedPlanReply.checked=true;await re.confirmReplacePlan.click();
 assert.equal(re.analysisStatus.textContent,'REVIEW NEEDED');assert.equal(rdoc.getElementById('copyReply').disabled,true);
 assert.equal(rdoc.getElementById('stepProgress').textContent,'0 of 4 done');assert.equal(rdoc.getElementById('draft').value,priorDraft);
 assert.equal(rdoc.getElementById('reviewCheck').checked,false);
 assert.equal(rdoc.getElementById('exportJson').disabled,true);
 assert.ok(rdoc.getElementById('reviewStatus').textContent.includes('still fits the new plan'));
 // The checkbox never carries over to a new confirmation.
 await re.analyze.click();assert.equal(re.keepEditedPlanReply.checked,false);await re.confirmReplacePlan.click();
 assert.notEqual(rdoc.getElementById('draft').value,priorDraft);
 assert.equal(rdoc.getElementById('analystNotes').value,priorNotes);
 // Keep a newly edited draft when explicitly choosing another guide.
 rdoc.getElementById('draft').value=priorDraft;await rdoc.getElementById('draft').fire('input');
 rdoc.getElementById('guideChoice').value='KB-106';await rdoc.getElementById('guideChoice').fire('change');await rdoc.getElementById('useGuide').click();
 assert.equal(re.keepEditedPlanReplyRow.hidden,false);assert.equal(re.keepEditedPlanReply.checked,false);
 re.keepEditedPlanReply.checked=true;await re.confirmReplacePlan.click();
 assert.ok(re.result.textContent.includes('KB-106'));assert.equal(rdoc.getElementById('draft').value,priorDraft);
 assert.equal(rdoc.getElementById('copyReply').disabled,true);assert.equal(rdoc.getElementById('reviewCheck').checked,false);
 // Restore a generated reply, then check that the option is absent for an untouched draft.
 await re.analyze.click();await re.confirmReplacePlan.click();
 const generatedCheck=descendants(re.result).find(n=>n.attrs['aria-label']==='Step 1 done');
 generatedCheck.checked=true;await generatedCheck.fire('change');await re.analyze.click();
 assert.equal(re.keepEditedPlanReplyRow.hidden,true);assert.equal(re.keepEditedPlanReply.checked,false);await re.keepPlan.click();
 await re.analyze.click();await re.confirmReplacePlan.click();
 // Editing the ticket during a retry invalidates both old and late plans.
 retry.context.fetch=(url,opts)=>url==='/api/analyze'?new Promise(resolve=>{resumeRetry=async()=>resolve(await rf(url,opts));}):rf(url,opts);
 const editing=re.analyze.click();re.description.value='Printer is jammed';await re.description.fire('input');await resumeRetry();await editing;
 assert.equal(re.analysisStatus.textContent,'READY');assert.equal(rdoc.getElementById('copyReply'),null);
 {
 // A deliberate reply edit survives a ticket correction, never its old plan or approval.
 const corrected=createHarness();await new Promise(r=>setImmediate(r));
 const ce=corrected.elements,cd=corrected.document;
 await ce.analyze.click();
 cd.getElementById('draft').value='My fictional follow-up.';await cd.getElementById('draft').fire('input');
 cd.getElementById('reviewCheck').checked=true;await cd.getElementById('reviewCheck').fire('change');
 await cd.getElementById('markReview').click();assert.equal(ce.analysisStatus.textContent,'REVIEWED');
 ce.title.value='Unexpected sign-in approval';await ce.title.fire('input');
 ce.description.value='I received an MFA approval request I never initiated';await ce.description.fire('input');
 assert.equal(ce.analysisStatus.textContent,'READY');assert.equal(cd.getElementById('copyReply'),null);
 assert.ok(ce.result.textContent.includes('review your kept draft'));
 await ce.tickets.children.find(n=>n.dataset.ticketId==='HD-2402').click();
 await ce.tickets.children.find(n=>n.dataset.ticketId==='HD-2401').click();
 assert.ok(ce.result.textContent.includes('review your kept draft'));
 const saved=vm.runInContext('WorkspaceCodec.decode(WorkspaceCodec.encode(state.cases.values()))',corrected.context);
 assert.equal(saved[0].draft,'My fictional follow-up.');
 await ce.analyze.click();
 assert.ok(ce.result.textContent.includes('Hand this off'),'fresh security routing still wins');
 assert.equal(cd.getElementById('draft').value,'My fictional follow-up.');
 assert.ok(cd.getElementById('reviewStatus').textContent.includes('still fits the new plan'));
 assert.equal(cd.getElementById('copyReply').disabled,true);assert.equal(cd.getElementById('exportJson').disabled,true);
 assert.equal(cd.getElementById('reviewCheck').checked,false);
 assert.equal(cd.getElementById('stepProgress').textContent.split(' of ')[0],'0');
 // A generated unedited reply should not survive a correction.
 const untouched=createHarness();await new Promise(r=>setImmediate(r));
 const ue=untouched.elements,ud=untouched.document;
 await ue.analyze.click();const oldGenerated=ud.getElementById('draft').value;
 ue.title.value='Printer';await ue.title.fire('input');
 ue.description.value='Printer queue stuck';await ue.description.fire('input');
 assert.ok(!ue.result.textContent.includes('kept draft'));
 await ue.analyze.click();assert.notEqual(ud.getElementById('draft').value,oldGenerated);
 assert.equal(ud.getElementById('copyReply').disabled,true);
 // Imported draft survives corrections before it has ever had a plan.
 const importedCorrection=createHarness();await new Promise(r=>setImmediate(r));
 const ie=importedCorrection.elements,idoc=importedCorrection.document;
 await ie.workspaceButton.click();
 ie.workspaceFile.files=[{size:10,text:async()=>JSON.stringify({format:'relay-workspace',version:1,cases:[{original_id:'HD-C01',title:'Imported question',description:'Printer queue stuck',urgency:'normal',notes:'',draft:'Imported fictional draft'}]})}];
 await ie.workspaceFile.fire('change');
 await ie.closeWorkspace.click();
 ie.title.value='Updated imported question';await ie.title.fire('input');
 await ie.analyze.click();assert.equal(idoc.getElementById('draft').value,'Imported fictional draft');
 assert.equal(idoc.getElementById('copyReply').disabled,true);
 }
 // An imported file belongs to the dialog visit, not to whichever ticket
 // happens to be selected when an older asynchronous file read finishes.
 {
 const h=createHarness();await new Promise(r=>setImmediate(r));
 const e=h.elements,d=h.document,ctx=h.context;
 const snapshot=title=>JSON.stringify({format:'relay-workspace',version:1,cases:[{original_id:'HD-C22',title,description:'Fictional printer jam',urgency:'normal',notes:'Fictional note',draft:'Fictional draft',reviewed:true,analysis:{fake:true}}]});
 const deferred=()=>{let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b;});return {promise,resolve,reject};};
 const start=(pending)=>{e.workspaceFile.files=[{size:200,text:()=>pending.promise}];return e.workspaceFile.fire('change');};
 // Dismissing a read leaves the selected case and filters alone.
 await e.workspaceButton.click();
 const first=deferred(), firstRead=start(first);
 assert.equal(e.importWorkspaceButton.disabled,true);
 assert.equal(e.workspaceStatus.textContent,'Opening your file…');
 await e.closeWorkspace.click();
 await e.tickets.children.find(n=>n.dataset.ticketId==='HD-2402').click();
 ctx.changeFilter('urgent');e.search.value='Operations';await e.search.fire('input');
 const count=e.queueCount.textContent;
 first.resolve(snapshot('Discarded fictional import'));
 await firstRead;
 assert.equal(e.ticketId.textContent,'HD-2402');
 assert.equal(e.search.value,'Operations');
 assert.equal(e.queueCount.textContent,count);
 assert.equal(e.filters.children.find(n=>n.dataset.filter==='urgent').attrs['aria-pressed'],'true');
 assert.equal(e.importWorkspaceButton.disabled,false);
 // A stale failure from one visit cannot replace another visit's status,
 // reset its input, enable its button, or consume its active import.
 await e.workspaceButton.click();
 const second=deferred(), secondRead=start(second);
 await e.closeWorkspace.click();await e.workspaceButton.click();
 const fresh=deferred(), freshRead=start(fresh);
 e.workspaceFile.value='fresh.json';
 let duplicateReads=0;
 e.workspaceFile.files=[{size:200,text:async()=>{duplicateReads++;return snapshot('Unexpected duplicate');}}];
 await e.workspaceFile.fire('change');
 assert.equal(duplicateReads,0);
 second.reject(Error('Stale read failed'));await secondRead;
 assert.equal(e.workspaceStatus.textContent,'Opening your file…');
 assert.equal(e.workspaceFile.value,'fresh.json');
 assert.equal(e.importWorkspaceButton.disabled,true);
 assert.equal(e.ticketId.textContent,'HD-2402');
 fresh.resolve(snapshot('Fresh fictional import'));await freshRead;
 assert.equal(e.workspaceStatus.textContent,'1 ticket added. Get a new plan for each one.');
 assert.equal(e.ticketId.textContent,'HD-C01');
 assert.equal(e.title.value,'Fresh fictional import');
 assert.equal(e.analysisStatus.textContent,'READY');
 assert.equal(d.getElementById('draft'),null);
 assert.equal(e.importWorkspaceButton.disabled,false);
 assert.equal(e.workspaceFile.value,'');
 await e.closeWorkspace.click();
 ctx.changeFilter('custom');
 assert.equal(e.tickets.children.length,1);
 }
 // Try a fictional evaluation ticket without changing another ticket or preselecting a guide.
 const bench=createHarness();await new Promise(r=>setImmediate(r));
 const be=bench.elements, bd=bench.document;
 await be.analyze.click();
 bd.getElementById('draft').value='Keep this fictional reply';await bd.getElementById('draft').fire('input');
 bd.getElementById('reviewCheck').checked=true;await bd.getElementById('reviewCheck').fire('change');
 await bd.getElementById('markReview').click();
 assert.equal(be.analysisStatus.textContent,'REVIEWED');
 await be.evalButton.click();
 be.evalSearch.value='EV-06';await be.evalSearch.fire('input');
 const security=be.evalCases.children.find(n=>n.textContent.includes('EV-06'));
 security.open=true;
 const tryTicket=find(security,'button','Try ticket');
 const benchmarkText=vm.runInContext("state.evaluationData.cases.find(row=>row.id==='EV-06').text",bench.context);
 await tryTicket.click();
 assert.equal(be.evalDialog.open,false);
 assert.equal(be.ticketId.textContent,'HD-C01');
 assert.equal(be.title.value,'');assert.equal(be.description.value,benchmarkText);assert.equal(be.urgency.value,'normal');
 assert.equal(be.analysisStatus.textContent,'READY');assert.equal(be.ticketHeading.focused,true);
 assert.equal(be.queueCount.textContent,'21');assert.ok(be.tickets.children[0].textContent.includes('Practice EV-06'));
 assert.equal(bd.getElementById('copyReply'),null);
 await tryTicket.click();assert.equal(be.queueCount.textContent,'21','stale action cannot create another ticket');
 const bf=bench.context.fetch;
 let planText;
 bench.context.fetch=(url,opts)=>{if(url==='/api/analyze')planText=JSON.parse(opts.body);return bf(url,opts);};
 await be.analyze.click();assert.deepEqual(planText,{text:benchmarkText,urgency:'normal',mode:'offline'});
 assert.ok(be.result.textContent.includes('Hand this off'));assert.equal(bd.getElementById('copyReply').disabled,true);
 assert.equal(bd.getElementById('practiceComparison').textContent,'Practice check: guide and next move match.');
 await be.evalButton.click();
 assert.equal(be.evalSearch.value,'EV-06');
 assert.equal(be.evalCases.children.length,1);
 assert.equal(be.evalCases.children[0].dataset.caseId,'EV-06');
 assert.equal(be.evalCases.children[0].open,true);
 assert.equal(be.evalCases.children[0].querySelector('summary').focused,true);
 await tryTicket.click();assert.equal(be.queueCount.textContent,'21','detached action cannot create another ticket');
 await be.closeEval.click();
 // Changed inputs are no longer the authored evaluation ticket.
 be.title.value='Extra fictional detail';await be.title.fire('input');await be.analyze.click();
 assert.equal(bd.getElementById('practiceComparison'),null);
 assert.equal(bd.getElementById('copyReply').disabled,true);
 be.title.value='';await be.title.fire('input');await be.analyze.click();
 assert.equal(bd.getElementById('practiceComparison').textContent,'Practice check: guide and next move match.');
 await be.tickets.children.find(n=>n.dataset.ticketId==='HD-2401').click();
 assert.equal(bd.getElementById('practiceComparison'),null);
 assert.equal(be.analysisStatus.textContent,'REVIEWED');assert.equal(bd.getElementById('draft').value,'Keep this fictional reply');
 assert.equal(bd.getElementById('copyReply').disabled,false);
 {
 // Reset a worked-on practice ticket without deleting it or losing another case.
 const reset=createHarness();await new Promise(r=>setImmediate(r));
 const se=reset.elements,sd=reset.document,sf=reset.context.fetch;
 const original={title:se.title.value,description:se.description.value,urgency:se.urgency.value};
 assert.equal(se.removeTicket.hidden,true);
 sd.getElementById('analystNotes').value='First fictional observation';await sd.getElementById('analystNotes').fire('input');
 assert.equal(se.removeTicket.hidden,false);assert.equal(se.removeTicket.textContent,'Reset sample');
 se.title.value='Updated Wi-Fi title';await se.title.fire('input');
 se.description.value='Wi-Fi connected but no internet';await se.description.fire('input');
 se.urgency.value='urgent';await se.urgency.fire('change');
 await se.analyze.click();
 sd.getElementById('draft').value='Fictional sample reply';await sd.getElementById('draft').fire('input');
 const checked=descendants(se.result).find(n=>n.attrs['aria-label']==='Step 1 done');
 checked.checked=true;await checked.fire('change');
 sd.getElementById('reviewCheck').checked=true;await sd.getElementById('reviewCheck').fire('change');await sd.getElementById('markReview').click();
 await se.tickets.children.find(n=>n.dataset.ticketId==='HD-2402').click();
 await se.analyze.click();
 sd.getElementById('draft').value='Keep other fictional response';await sd.getElementById('draft').fire('input');
 sd.getElementById('analystNotes').value='Keep other fictional note';await sd.getElementById('analystNotes').fire('input');
 sd.getElementById('reviewCheck').checked=true;await sd.getElementById('reviewCheck').fire('change');await sd.getElementById('markReview').click();
 await se.tickets.children.find(n=>n.dataset.ticketId==='HD-2401').click();
 assert.equal(se.reviewCount.textContent,'2');
 await se.removeTicket.click();assert.equal(se.removeDialog.open,true);
 assert.equal(se.removeHeading.textContent,'Reset HD-2401?');
 assert.equal(se.confirmRemove.textContent,'Reset sample');assert.ok(se.removeWarning.textContent.includes('Other tickets'));
 await se.cancelRemove.click();
 assert.equal(se.analysisStatus.textContent,'REVIEWED');
 assert.equal(sd.getElementById('draft').value,'Fictional sample reply');
 assert.equal(sd.getElementById('stepProgress').textContent.split(' of ')[0],'1');
 await se.removeTicket.click();await se.confirmRemove.click();
 assert.equal(se.ticketId.textContent,'HD-2401');assert.equal(se.queueCount.textContent,'20');
 assert.equal(se.title.value,original.title);assert.equal(se.description.value,original.description);assert.equal(se.urgency.value,original.urgency);
 assert.equal(se.analysisStatus.textContent,'READY');assert.equal(se.removeTicket.hidden,true);
 assert.equal(sd.getElementById('analystNotes').value,'');assert.equal(sd.getElementById('draft'),null);assert.equal(sd.getElementById('copyReply'),null);
 assert.equal(se.reviewCount.textContent,'1');assert.equal(se.ticketHeading.focused,true);
 const retained=JSON.parse(vm.runInContext('WorkspaceCodec.encode(state.cases.values())',reset.context));
 assert.deepEqual(retained.cases.map(c=>c.original_id),['HD-2402']);
 await se.tickets.children.find(n=>n.dataset.ticketId==='HD-2402').click();
 assert.equal(se.analysisStatus.textContent,'REVIEWED');assert.equal(sd.getElementById('draft').value,'Keep other fictional response');
 assert.equal(sd.getElementById('analystNotes').value,'Keep other fictional note');assert.equal(sd.getElementById('copyReply').disabled,false);
 // A late (even non-abortable) result for a reset sample never restores it.
 await se.tickets.children.find(n=>n.dataset.ticketId==='HD-2401').click();
 let lateReset;
 reset.context.fetch=(url,opts)=>url==='/api/analyze'?new Promise(resolve=>{lateReset=async()=>resolve(await sf(url,opts));}):sf(url,opts);
 const delayedSample=se.analyze.click();
 assert.equal(se.analysisStatus.textContent,'ANALYZING');assert.equal(se.removeTicket.hidden,false);
 await se.removeTicket.click();await se.confirmRemove.click();
 await lateReset();await delayedSample;
 assert.equal(se.analysisStatus.textContent,'READY');assert.equal(se.queueCount.textContent,'20');
 assert.equal(se.reviewCount.textContent,'1');assert.equal(sd.getElementById('draft'),null);
 assert.equal(se.removeTicket.hidden,true);
 await se.removeTicket.click();assert.equal(se.removeDialog.open,false);
 }
 // Deleting an analyzing ticket ignores a late response and frees a queue slot.
 const removed=createHarness();await new Promise(r=>setImmediate(r));
 const rb=removed.context.fetch, ro=removed.elements;let resolveRemoved;
 await ro.newTicket.click();
 ro.description.value='Printer stuck';await ro.description.fire('input');
 removed.context.fetch=(url,options)=>url==='/api/analyze'?new Promise(resolve=>{resolveRemoved=async()=>resolve(await rb(url,options));}):rb(url,options);
 const outstanding=ro.analyze.click();
 await ro.removeTicket.click();await ro.confirmRemove.click();
 assert.equal(ro.queueCount.textContent,'20');assert.equal(ro.ticketId.textContent,'HD-2401');
 await resolveRemoved();await outstanding;
 assert.equal(ro.queueCount.textContent,'20');assert.equal(ro.analysisStatus.textContent,'READY');
 assert.equal(ro.reviewPendingCount.textContent,'0');
 await ro.newTicket.click();assert.equal(ro.ticketId.textContent,'HD-C02');
 // At the 200-case limit a removal permits creation without reusing IDs.
 for(let i=0;i<179;i++)await ro.newTicket.click();
 assert.equal(ro.queueCount.textContent,'200');
 await ro.newTicket.click();assert.equal(ro.queueCount.textContent,'200');
 await ro.evalButton.click();
 const disabledTry=find(ro.evalCases.children[0],'button','Workspace full (200 tickets)');
 assert.equal(disabledTry.disabled,true);await disabledTry.click();
 assert.equal(ro.evalDialog.open,true);assert.equal(ro.queueCount.textContent,'200');
 await ro.closeEval.click();
 await ro.removeTicket.click();await ro.confirmRemove.click();
 assert.equal(ro.queueCount.textContent,'199');
 await ro.newTicket.click();assert.equal(ro.queueCount.textContent,'200');assert.equal(ro.ticketId.textContent,'HD-C182');
 // A reviewed reply does not mean troubleshooting is finished.
 {
 const resume=createHarness();await new Promise(r=>setImmediate(r));
 const re=resume.elements,rd=resume.document,rc=resume.context;
 rc.changeFilter('resume');assert.equal(re.queueCount.textContent,'0/20');assert.equal(re.resumeCount.textContent,'0');
 await re.analyze.click();assert.equal(re.queueCount.textContent,'0/20');assert.equal(re.resumeCount.textContent,'0');
 const step=descendants(re.result).find(n=>n.attrs['aria-label']==='Step 1 done');
 step.checked=true;await step.fire('change');
 assert.equal(re.queueCount.textContent,'1/20');assert.equal(re.resumeCount.textContent,'1');assert.ok(re.tickets.textContent.includes('To review · 1/4'));
 rd.getElementById('reviewCheck').checked=true;await rd.getElementById('reviewCheck').fire('change');
 await rd.getElementById('markReview').click();
 assert.equal(re.queueCount.textContent,'1/20');assert.equal(re.resumeCount.textContent,'1');assert.ok(re.tickets.textContent.includes('Reviewed · 1/4'));
 const fix=descendants(re.result).find(n=>n.attrs['aria-label']==='Step 2 fixed it');
 await fix.click();assert.equal(re.queueCount.textContent,'0/20');assert.equal(re.resumeCount.textContent,'0');
 assert.equal(rd.getElementById('copyReply').disabled,true);
 assert.equal(re.fixedCount.textContent,'1');
 rc.changeFilter('fixed');assert.equal(re.queueCount.textContent,'1/20');
 assert.equal(re.tickets.children[0].dataset.ticketId,'HD-2401');
 re.search.value='not a match';await re.search.fire('input');assert.equal(re.queueCount.textContent,'0/20');
 assert.equal(re.fixedCount.textContent,'1');
 re.search.value='';await re.search.fire('input');rc.changeFilter('resume');
 await fix.click();assert.equal(re.queueCount.textContent,'1/20');assert.equal(re.resumeCount.textContent,'1');
 assert.ok(re.tickets.textContent.includes('To review · 2/4'));
 rc.changeFilter('all');
 await re.tickets.children.find(n=>n.dataset.ticketId==='HD-2402').click();
 await re.analyze.click();
 const safetyStep=descendants(re.result).find(n=>n.attrs['aria-label']==='Step 1 done');
 safetyStep.checked=true;await safetyStep.fire('change');
 rc.changeFilter('resume');assert.equal(re.resumeCount.textContent,'2');
 await re.tickets.children.find(n=>n.dataset.ticketId==='HD-2401').click();
 assert.equal(rd.getElementById('nextPlanTicket').hidden,true);
 await descendants(re.result).find(n=>n.attrs['aria-label']==='Step 2 fixed it').click();
 const next=rd.getElementById('nextPlanTicket');
 assert.equal(next.textContent,'Next unfinished');assert.equal(next.hidden,false);
 re.search.value='no-match';await re.search.fire('input');assert.equal(re.resumeCount.textContent,'1');
 assert.equal(next.hidden,true);await next.click();assert.equal(re.ticketId.textContent,'HD-2401');
 re.search.value='KB-103';await re.search.fire('input');
 await next.click();assert.equal(re.ticketId.textContent,'HD-2402');assert.equal(re.search.value,'KB-103');
 assert.equal(re.planHeading.focused,true);
 assert.equal(rd.getElementById('stepProgress').textContent,'1 of 4 done');
 assert.equal(rd.getElementById('copyReply').disabled,true);
 assert.equal(rd.getElementById('nextPlanTicket').hidden,true);
 }
 // Fix browsing stays inside the current search without changing either plan's review.
 {
 const {context:fc,elements:fe,document:fd}=createHarness();await new Promise(r=>setImmediate(r));
 await fe.analyze.click();
 await descendants(fe.result).find(n=>n.attrs['aria-label']==='Step 2 fixed it').click();
 await fe.newTicket.click();fe.title.value='Fictional internet connection not working';await fe.title.fire('input');await fe.analyze.click();
 const custom=fe.ticketId.textContent;
 await descendants(fe.result).find(n=>n.attrs['aria-label']==='Step 3 fixed it').click();
 fc.changeFilter('fixed');assert.equal(fe.fixedCount.textContent,'2');
 assert.equal(fd.getElementById('nextPlanTicket').textContent,'Next fixed');
 const next=fd.getElementById('nextPlanTicket');
 fe.search.value='no match';await fe.search.fire('input');assert.equal(next.hidden,true);
 fe.search.value='reconnecting';await fe.search.fire('input');assert.equal(next.hidden,false);
 await next.click();assert.equal(fe.ticketId.textContent,'HD-2401');
 assert.equal(fe.search.value,'reconnecting');assert.equal(fd.getElementById('copyReply').disabled,true);
 assert.equal(fe.planHeading.focused,true);assert.equal(fd.getElementById('nextPlanTicket').hidden,true);
 fe.search.value='new address';await fe.search.fire('input');await fd.getElementById('nextPlanTicket').click();
 assert.equal(fe.ticketId.textContent,custom);assert.equal(fd.getElementById('copyReply').disabled,true);
 assert.equal(fd.getElementById('nextPlanTicket').hidden,true);
 await descendants(fe.result).find(n=>n.attrs['aria-label']==='Step 3 fixed it — undo').click();
 assert.equal(fe.fixedCount.textContent,'1');assert.equal(fe.queueCount.textContent,'0/21');
 }
 // Handoff membership is distinct from review and follows the recorded outcome.
 const handoffMatches=vm.runInContext(`(() => {
   const make=(decision,checked,reviewed=false,solvedBy='',busy=false) => ({
     analysis:{decision,steps:[{id:'one'},{id:'two'}]},checkedSteps:new Set(checked),reviewed,solvedBy,busy
   });
   return [needsHandoff(make('triage',['one'])),needsHandoff(make('triage',['one','two'],true)),
     needsHandoff(make('escalate',[])),needsHandoff(make('triage',['one','two'],true,'two')),
     needsHandoff(make('escalate',[],false,'',true)),needsHandoff({analysis:null})].join(',');
 })()`,context);
 assert.equal(handoffMatches,'false,true,true,false,false,false');
 {
 const handoff=createHarness();await new Promise(r=>setImmediate(r));
 const he=handoff.elements,hd=handoff.document,hc=handoff.context;
 const row=()=>he.tickets.children.find(n=>n.dataset.ticketId==='HD-2402');
 await row().click();await he.analyze.click();hc.changeFilter('handoff');
 const first=descendants(he.result).find(n=>n.attrs['aria-label']==='Step 1 done');
 first.checked=true;await first.fire('change');
 assert.ok(row().textContent.includes('To review · Pass on'));
 assert.equal(row().children[0].className,'ticket-dot urgent');
 hd.getElementById('reviewCheck').checked=true;await hd.getElementById('reviewCheck').fire('change');
 await hd.getElementById('markReview').click();
 assert.ok(row().textContent.includes('Reviewed · Pass on'));
 assert.equal(row().children[0].className,'ticket-dot urgent');
 assert.equal(hd.getElementById('copyReply').disabled,false);
 // Navigation begins after the current handoff, never wraps or marks it sent.
 assert.equal(hd.getElementById('nextPlanTicket').hidden,true);
 hc.changeFilter('all');
 await he.tickets.children.find(n=>n.dataset.ticketId==='HD-2401').click();
 await he.analyze.click();
 for(const box of descendants(he.result).filter(n=>/^Step \d+ done$/.test(n.attrs['aria-label']||''))){
   box.checked=true;await box.fire('change');
 }
 hc.changeFilter('handoff');
 assert.equal(hd.getElementById('nextPlanTicket').hidden,true);
 await row().click();
 const next=hd.getElementById('nextPlanTicket');
 assert.equal(next.textContent,'Next handoff');
 assert.equal(next.hidden,false);
 he.search.value='no-match';await he.search.fire('input');
 assert.equal(next.hidden,true);await next.click();
 assert.equal(he.ticketId.textContent,'HD-2402');
 he.search.value='Alex';await he.search.fire('input');
 assert.equal(next.hidden,false);await next.click();
 assert.equal(he.ticketId.textContent,'HD-2401');
 assert.equal(he.planHeading.focused,true);
 assert.equal(he.search.value,'Alex');
 assert.equal(hd.getElementById('nextPlanTicket').hidden,true);
 assert.equal(hd.getElementById('stepProgress').textContent,'4 of 4 done');
 he.search.value='';await he.search.fire('input');await row().click();
 assert.equal(hd.getElementById('copyReply').disabled,false);
 assert.equal(hd.getElementById('stepProgress').textContent,'1 of 4 done');
 assert.equal(he.handoffCount.textContent,'2');
 // An immediate escalation keeps its original safety instructions after
 // every check is recorded; it must not offer a generic late handoff.
 const safetyReply=hd.getElementById('draft').value;
 assert.ok(safetyReply.includes("don't share any codes"));
 for(const box of descendants(he.result).filter(n=>/^Step \d+ done$/.test(n.attrs['aria-label']||''))){
   if(!box.checked){box.checked=true;await box.fire('change');}
 }
 assert.equal(hd.getElementById('stepProgress').textContent,'4 of 4 done');
 assert.ok(hd.getElementById('outcome').textContent.includes('Hand off right away'));
 assert.ok(!descendants(hd.getElementById('outcome')).some(n=>n.tagName==='button'));
 assert.equal(hd.getElementById('draft').value,safetyReply);
 assert.equal(hd.getElementById('copyReply').disabled,true);
 assert.equal(hd.getElementById('handoff').open,true);
 assert.equal(he.handoffCount.textContent,'2');
 // Existing handoff suggestions remain available for exhausted ordinary plans.
 await he.tickets.children.find(n=>n.dataset.ticketId==='HD-2401').click();
 assert.ok(descendants(hd.getElementById('outcome')).some(n=>n.textContent==='Write handoff reply'));
 }

 // Save exactly the touched subset of the queue, not the hidden selected case.
 {
 const filtered=createHarness();await new Promise(r=>setImmediate(r));
 const fe=filtered.elements,fc=filtered.context,fd=filtered.document;
 await fe.analyze.click();
 await fe.tickets.children.find(n=>n.dataset.ticketId==='HD-2402').click();
 await fe.analyze.click();
 await fe.tickets.children.find(n=>n.dataset.ticketId==='HD-2406').click();
 fd.getElementById('analystNotes').value='Unrelated fictional note';await fd.getElementById('analystNotes').fire('input');
 fc.changeFilter('pending');await fe.workspaceButton.click();
 assert.equal(fe.saveMatchingWorkspace.hidden,false);
 assert.equal(fe.saveMatchingWorkspace.textContent,'Download matches (2)');
 const before=filtered.files();await fe.saveMatchingWorkspace.click();assert.equal(filtered.files(),before+1);
 // A change to the filtered queue while the dialog is open updates the count.
 fe.search.value='KB-101';await fe.search.fire('input');
 assert.equal(fe.saveMatchingWorkspace.textContent,'Download matches (1)');
 await fe.saveMatchingWorkspace.click();assert.equal(filtered.files(),before+2);
 fe.search.value='impossibleword';await fe.search.fire('input');
 assert.equal(fe.saveMatchingWorkspace.hidden,true);
 await fe.saveMatchingWorkspace.click();assert.equal(filtered.files(),before+2);
 }
 console.log('PASS in-memory UI workflow: sample load, analysis, citations, review lock, copy/export, edit invalidation, incident routing, KB and evaluation lab.');
}
const deadline=setTimeout(()=>{console.error('UI harness timed out before completing assertions');process.exit(1);},10000);
run().then(()=>clearTimeout(deadline)).catch(err=>{console.error(err);process.exit(1)});
