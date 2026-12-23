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
 elements.filters.append(...['all','custom','urgent','pending','reviewed'].map(filter=>{const b=new Element('button');b.dataset.filter=filter;return b;}));
 const document={body,createElement:tag=>new Element(tag),getElementById:id=>elements[id]??descendants(body).find(n=>n.id===id)??null};
 let clipboard='',files=0;
 const context={document,TextEncoder,navigator:{clipboard:{writeText:async t=>{clipboard=t;}}},setTimeout:()=>0,Blob:class{},URL:{createObjectURL:()=>{files++;return 'blob:demo';},revokeObjectURL:()=>{}},console};
 context.window=context;
 vm.createContext(context);
 const script=html.match(/<script>([\s\S]+)<\/script>/)[1];
 vm.runInContext(script,context,{filename:'Relay-Interactive-Demo.html'});
 return {context,elements,document,clipboard:()=>clipboard,files:()=>files};
}
function find(parent,tag,text){const node=descendants(parent).find(x=>x.tagName===tag&&x.textContent===text);assert.ok(node,'Missing '+tag+' '+text);return node;}
async function run(){
 const {context,elements:e,document,clipboard,files}=createHarness();
 // Allow the app's Promise.all and init() to complete.
 await new Promise(r=>setImmediate(r));
 assert.equal(e.queueCount.textContent,'20');
 assert.equal(e.queueCountStatus.textContent,'20 tickets');
 assert.equal(e.clearQueueFilters.hidden,true);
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
 context.changeFilter('pending');
 assert.ok(e.tickets.textContent.includes('No plans need review'));
 assert.equal(e.queueCount.textContent,'0/20');
 assert.equal(e.clearQueueFilters.hidden,false);
 await e.analyze.click();
 assert.equal(e.reviewPendingCount.textContent,'1');
 assert.equal(e.queueCount.textContent,'1/20');
 assert.equal(e.clearQueueFilters.hidden,true);
 assert.equal(e.tickets.children.length,1);
 assert.ok(e.tickets.textContent.includes('HD-2401') && e.tickets.textContent.includes('To review'));
 assert.ok(e.result.textContent.includes('KB-101'));
 assert.ok(e.result.textContent.includes('Good question to ask'));
 assert.equal(e.analysisStatus.textContent,'REVIEW NEEDED');
 assert.equal(find(e.result,'button','Copy reply').disabled,true);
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
 context.changeFilter('all');
 // Switch away and return: reviewed case and exact draft are preserved in memory.
 await e.tickets.children.find(n=>n.textContent.includes('HD-2402')).click();
 assert.equal(e.analysisStatus.textContent,'READY');
 await e.tickets.children.find(n=>n.textContent.includes('HD-2401')).click();
 assert.equal(e.analysisStatus.textContent,'REVIEWED');
 assert.equal(find(e.result,'button','Copy reply').disabled,false);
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
 await e.tickets.children.find(n=>n.textContent.includes('HD-2402')).click();
 await e.tickets.children.find(n=>n.textContent.includes('HD-2401')).click();
 assert.equal(document.getElementById('draft').value,'Edited');
 assert.equal(document.getElementById('analystNotes').value,'Fictional note');
 assert.equal(document.getElementById('nextStep').hidden,false);
 assert.ok(document.getElementById('nextStep').attrs['aria-label'].includes('step 2'));
 assert.equal(find(e.result,'button','Copy reply').disabled,true);
 const second=e.tickets.children.find(n=>n.textContent.includes('HD-2402'));
 await second.click();await e.analyze.click();
 assert.ok(e.result.textContent.includes('Possible security incident'));
 await e.kbButton.click();assert.equal(e.kbDialog.open,true);
 assert.equal(e.kbArticles.children.length,20);
 e.kbSearch.value='KB-103';await e.kbSearch.fire('input');
 assert.equal(e.kbArticles.children.length,1);
 assert.ok(e.kbArticles.textContent.includes('Multi-factor authentication'));
 e.kbSearch.value='  KB-103   phone ';await e.kbSearch.fire('input');assert.equal(e.kbArticles.children.length,1);assert.ok(e.kbArticles.textContent.includes('Multi-factor authentication'));
 e.kbSearch.value='KB-103 impossibleword';await e.kbSearch.fire('input');assert.ok(e.kbArticles.textContent.includes('No guides match'));
 e.kbSearch.value='  ';await e.kbSearch.fire('input');assert.equal(e.kbArticles.children.length,20);
 await e.closeKb.click();assert.equal(e.kbDialog.open,false);
 await e.evalButton.click();assert.equal(e.evalDialog.open,true);
 assert.equal(e.evalMetrics.children.length,4);
 assert.equal(e.evalCases.children.length,52);
 e.evalFailed.checked=true;await e.evalFailed.fire('change');
 assert.ok(e.evalCases.textContent.includes('No issues'));
 await e.evalRerun.click();
 assert.ok(e.evalCases.textContent.includes('No issues'));
 await e.closeEval.click();assert.equal(e.evalDialog.open,false);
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
 await label('Step 2 fixed it').click();
 assert.equal(document.getElementById('stepProgress').textContent,'1 of 4 done');
 assert.ok(document.getElementById('outcome').textContent.includes('you fixed it'));
 assert.equal(document.getElementById('nextStep').hidden,true);
 assert.ok(document.getElementById('handoffText').value.includes('(this fixed it)'));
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
 await label('Step 2 fixed it').click();
 assert.equal(document.getElementById('nextStep').hidden,false);
 assert.ok(document.getElementById('nextStep').attrs['aria-label'].includes('step 1'),'earliest unfinished step is always next');
 for(let i=1;i<=4;i++){const b=label('Step '+i+' done');b.checked=true;await b.fire('change');}
 assert.ok(document.getElementById('outcome').textContent.includes('time to hand it off'));
 assert.equal(document.getElementById('nextStep').hidden,true);
 assert.equal(document.getElementById('handoff').open,true);
 const note=document.getElementById('handoffText').value;
 assert.ok(note.includes('Printer paper jam')&&note.includes('- Print a test page')&&!note.includes('Not done yet'));
 await document.getElementById('copyHandoff').click();assert.equal(clipboard(),note);
 const handoffButton=find(e.result,'button',"Tell the person it's being passed on");
 const priorOutcomeDraft=document.getElementById('draft').value;
 await handoffButton.click();assert.equal(e.replaceReplyDialog.open,true);
 await e.keepReply.click();assert.equal(document.getElementById('draft').value,priorOutcomeDraft);
 await handoffButton.click();await e.confirmReplaceReply.click();
 assert.ok(document.getElementById('draft').value.includes('passing this to someone'));
 assert.equal(find(e.result,'button','Copy reply').disabled,true);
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
 const snapshot={format:'relay-workspace',version:1,cases:[{original_id:'HD-C22',title:'Imported VPN ticket',description:'VPN connects but internal apps unavailable',urgency:'normal',notes:'Fictional note',draft:'Imported draft',reviewed:true,analysis:{fake:true}}]};
 e.workspaceFile.files=[{size:JSON.stringify(snapshot).length,text:async()=>JSON.stringify(snapshot)}];
 await e.workspaceFile.fire('change');assert.ok(e.workspaceStatus.textContent.includes('1 ticket added'));
 assert.equal(e.ticketId.textContent,'HD-C02');assert.equal(e.analysisStatus.textContent,'READY');
 await e.closeWorkspace.click();await e.analyze.click();
 assert.equal(document.getElementById('draft').value,'Imported draft');
 const addQuestion=document.getElementById('addQuestion');assert.equal(addQuestion.disabled,false);
 await addQuestion.click();
 assert.ok(document.getElementById('draft').value.startsWith('Imported draft\n\n'));
 assert.equal(addQuestion.disabled,true);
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
 assert.equal(e.queueCount.textContent,'21');
 assert.equal(e.ticketId.textContent,'HD-C01');
 assert.ok(!e.tickets.textContent.includes('HD-C02'));
 const saved=JSON.parse(vm.runInContext('WorkspaceCodec.encode(state.cases.values())',context));
 assert.ok(saved.cases.some(c=>c.original_id==='HD-C01'));
 assert.ok(!saved.cases.some(c=>c.original_id==='HD-C02'));
 await e.tickets.children.find(n=>n.textContent.includes('HD-2401')).click();
 assert.equal(e.removeTicket.hidden,true);
 await e.removeTicket.click();assert.equal(e.removeDialog.open,false);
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
 const late=co.analyze.click();assert.equal(co.cancelAnalysis.hidden,false);
 await co.cancelAnalysis.click();assert.equal(co.analysisStatus.textContent,'READY');
 await resolveStop();await late;
 assert.equal(co.analysisStatus.textContent,'READY');
 assert.ok(co.error.textContent.includes('Stopped waiting'));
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
 await re.cancelAnalysis.click();await resumeRetry();await replacement;
 assert.equal(re.analysisStatus.textContent,'REVIEWED');assert.equal(rdoc.getElementById('draft').value,priorDraft);
 assert.equal(rdoc.getElementById('stepProgress').textContent,'1 of 4 done');
 assert.ok(re.error.textContent.includes('Previous plan kept'));
 // A successful retry still resets progress and approvals, but retains notes.
 retry.context.fetch=rf;await re.analyze.click();await re.confirmReplacePlan.click();
 assert.equal(re.analysisStatus.textContent,'REVIEW NEEDED');assert.equal(rdoc.getElementById('copyReply').disabled,true);
 assert.equal(rdoc.getElementById('stepProgress').textContent,'0 of 4 done');assert.notEqual(rdoc.getElementById('draft').value,priorDraft);
 assert.equal(rdoc.getElementById('analystNotes').value,priorNotes);
 // Editing the ticket during a retry invalidates both old and late plans.
 retry.context.fetch=(url,opts)=>url==='/api/analyze'?new Promise(resolve=>{resumeRetry=async()=>resolve(await rf(url,opts));}):rf(url,opts);
 const editing=re.analyze.click();re.description.value='Printer is jammed';await re.description.fire('input');await resumeRetry();await editing;
 assert.equal(re.analysisStatus.textContent,'READY');assert.equal(rdoc.getElementById('copyReply'),null);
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
 await ro.removeTicket.click();await ro.confirmRemove.click();
 assert.equal(ro.queueCount.textContent,'199');
 await ro.newTicket.click();assert.equal(ro.queueCount.textContent,'200');assert.equal(ro.ticketId.textContent,'HD-C182');
 console.log('PASS in-memory UI workflow: sample load, analysis, citations, review lock, copy/export, edit invalidation, incident routing, KB and evaluation lab.');
}
const deadline=setTimeout(()=>{console.error('UI harness timed out before completing assertions');process.exit(1);},10000);
run().then(()=>clearTimeout(deadline)).catch(err=>{console.error(err);process.exit(1)});
