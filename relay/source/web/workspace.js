'use strict';
/* Explicit portable fictional work snapshots. Imported approvals and analysis are
   never trusted. No file is written until the user clicks Save workspace. */
const WorkspaceCodec = (() => {
  const FORMAT = 'relay-workspace', VERSION=1, MAX_CASES=100, MAX_BYTES=500000, MAX_NOTE_DRAFT_CHARS=8000;
  const validText=(v,max)=>typeof v==='string' && v.length<=max;
  const bytes=text=>new TextEncoder().encode(text).length;
  const touched=c=>c.custom || !!c.analysis || !!c.notes || !!c.reply || !!c.pendingReply
    || c.title!==c.ticket.title || c.description!==c.ticket.text || c.urgency!==c.ticket.severity;
  function reviewSafeEntry(c){
    return {original_id:c.ticket.id,title:c.title,description:c.description,urgency:c.urgency,notes:c.notes||'',draft:c.reply||c.pendingReply||''};
  }
  // Use the same field constraints for writing and reading a portable file.
  // A download must never silently contain data that Relay cannot reopen.
  function entryError(item, seen){
    if(!item||typeof item!=='object'||!validText(item.original_id,32)||!/^HD-(?:C\d{1,5}|\d{4})$/.test(item.original_id)||seen.has(item.original_id))
      return 'Invalid or duplicate ticket';
    for(const [field,limit] of [['title',120],['description',4000],['notes',MAX_NOTE_DRAFT_CHARS],['draft',MAX_NOTE_DRAFT_CHARS]]){
      if(!validText(item[field],limit)) return item.original_id+': '+field+' must be text of '+limit+' characters or fewer';
    }
    if(!['normal','urgent'].includes(item.urgency)) return item.original_id+': invalid urgency';
    return '';
  }
  function encode(cases,createdAt=new Date().toISOString()){
    const entries=[...cases].filter(touched).map(reviewSafeEntry);
    if(entries.length>MAX_CASES)throw Error('A workspace can contain up to 100 touched tickets.');
    const seen=new Set();
    for(const item of entries){
      const error=entryError(item,seen);
      if(error)throw Error(error+'. Edit the ticket and try again.');
      seen.add(item.original_id);
    }
    const text=JSON.stringify({format:FORMAT,version:VERSION,created_at:createdAt,cases:entries},null,2);
    if(bytes(text)>MAX_BYTES)throw Error('Workspace is too large. Export a smaller set of fictional cases.');
    return text;
  }
  function decode(text){
    if(!validText(text,MAX_BYTES)||bytes(text)>MAX_BYTES)throw Error('Workspace file must be 500 KB or smaller.');
    let data;try{data=JSON.parse(text);}catch{throw Error('This is not a valid workspace JSON file.');}
    if(!data||typeof data!=='object'||data.format!==FORMAT||data.version!==VERSION||!Array.isArray(data.cases)||data.cases.length>MAX_CASES)
      throw Error('Unsupported Relay workspace format or more than 100 tickets.');
    const seen=new Set();
    return data.cases.map((item,i)=>{
      if(entryError(item,seen))
        throw Error('Invalid or duplicate ticket at row '+(i+1)+'. No cases were imported.');
      seen.add(item.original_id);
      // Explicit allowlist: never import prior analysis, IDs, approval, model options, or scripts.
      return {title:item.title,description:item.description,urgency:item.urgency,notes:item.notes,draft:item.draft};
    });
  }
  return {encode,decode,touched,reviewSafeEntry,MAX_CASES,MAX_BYTES,MAX_NOTE_DRAFT_CHARS};
})();
if(typeof module!=='undefined')module.exports=WorkspaceCodec;
