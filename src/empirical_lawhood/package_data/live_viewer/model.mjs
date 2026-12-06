/* SPDX-License-Identifier: MPL-2.0 */
export const SCHEMA = 'empirical-lawhood/live-view-snapshot';
export const LEGACY_INQUIRY_COLLECTIONS = ['questions','predictions','assessments','regularities','prerequisites','actions'];
export const INQUIRY_COLLECTIONS = ['repertoire','operative_records',...LEGACY_INQUIRY_COLLECTIONS];
export const MAX_OPERATIVE_RECORD_SEQUENCES = 2048;
function validRecordSequences(sequences,cutoff){
  return Number.isSafeInteger(cutoff)&&cutoff>=0&&Array.isArray(sequences)&&sequences.length<=MAX_OPERATIVE_RECORD_SEQUENCES&&sequences.every(value=>Number.isSafeInteger(value)&&value>=0&&value<=cutoff);
}
export function identityKey(snapshot) {
  const id = snapshot.identity;
  return JSON.stringify([snapshot.programme,id.selection_id,id.run_id,id.actor_id,id.materials,id.publisher_generation,snapshot.publication?.sequence_basis||'publication-ordinal']);
}
export function freshness(snapshot, nowMilliseconds=Date.now()) {
  const interval = snapshot?.time?.observation_utc_interval;
  if (!interval) return {state:'unknown',label:'Exact source age unavailable'};
  const earliest=Date.parse(interval.earliest),latest=Date.parse(interval.latest),threshold=snapshot.time.freshness_seconds;
  const low=(nowMilliseconds-latest)/1000,high=(nowMilliseconds-earliest)/1000;
  if (![low,high,threshold].every(Number.isFinite)||low>high||low<0) return {state:'unknown',label:'Source age alignment unavailable'};
  const span=low===high ? `${Math.floor(low)} s` : `${Math.floor(low)}–${Math.ceil(high)} s`;
  const state=low>threshold?'stale':high<=threshold?'fresh':'unknown';
  const basis=snapshot.time.freshness_basis==='actor-availability'?'actor availability age':'observation age';
  return {state,low,high,label:`${state==='fresh'?'Within source cadence':state==='stale'?'Stale observation':'Freshness uncertain'} · ${basis} ${span}`};
}
export function validateIncoming(snapshot,programme) {
  if (!snapshot||snapshot.schema!==SCHEMA||!['1.0.0','1.1.0','1.2.0'].includes(snapshot.version)||snapshot.programme!==programme) throw Error('Unsupported presentation record');
  if (!snapshot.identity||!Number.isSafeInteger(snapshot.identity.sequence)||snapshot.identity.sequence<0) throw Error('Invalid presentation sequence');
  if (!Array.isArray(snapshot.events)||snapshot.events.length>64||!Array.isArray(snapshot.visual.series)||snapshot.visual.series.reduce((n,s)=>n+s.points.length,0)>256) throw Error('Presentation window exceeded');
  if(snapshot.version!=='1.0.0'&&(!Object.hasOwn(snapshot,'learning')||!Object.hasOwn(snapshot,'infrastructure')))throw Error('Missing inquiry projection');
  if(snapshot.learning!==null&&snapshot.learning!==undefined){
    const revision=snapshot.learning.version;
    if(![1,2,3,4,5].includes(revision)||snapshot.learning.schema!==`el.online-inquiry-view.v${revision}`)throw Error('Unsupported inquiry projection');
    for(const key of revision>=2?INQUIRY_COLLECTIONS:LEGACY_INQUIRY_COLLECTIONS)if(!Array.isArray(snapshot.learning[key])||snapshot.learning[key].length>16)throw Error('Inquiry window exceeded');
    if(revision>=5&&(!Array.isArray(snapshot.learning.procedures)||snapshot.learning.procedures.length>12))throw Error('Invalid procedure census');
    if(revision>=3){
      const counts=snapshot.learning.deferrals;
      if(!counts||typeof counts!=='object'||Array.isArray(counts)||Object.values(counts).some(n=>!Number.isSafeInteger(n)||n<0))throw Error('Invalid inquiry deferral census');
      if(revision>=4){
        const receivers=snapshot.learning.receiver_counts;
        if(!receivers||typeof receivers!=='object'||Array.isArray(receivers)||Object.values(receivers).some(n=>!Number.isSafeInteger(n)||n<0))throw Error('Invalid receiver census');
      }
      for(const record of snapshot.learning.assessments){
        if(!['within-tolerance','outside-tolerance','out-of-scope','unevaluable','no-forecast'].includes(record.adequacy)||
           !['better','tied','worse','out-of-scope','unevaluable','no-forecast',...(revision>=4?['no-comparator']:[])].includes(record.advantage))throw Error('Missing forecast comparison disposition');
      }
    }
    if(revision>=2){
      if(!Object.hasOwn(snapshot.learning,'active_work'))throw Error('Missing active work state');
      const work=snapshot.learning.active_work;
      if(work!==null){
        if(!work||typeof work!=='object'||!validRecordSequences(work.record_sequences,work.source_input_sequence))throw Error('Invalid operative record availability');
        for(const key of ['id','kind','status','reason'])if(typeof work[key]!=='string')throw Error('Invalid active work text');
        for(const key of ['question_id','operation_id','requirement_id'])if(work[key]!==null&&typeof work[key]!=='string')throw Error('Invalid active work identity');
      }
      for(const record of snapshot.learning.operative_records){
        for(const holder of [record,record.support])if(holder&&Object.hasOwn(holder,'record_sequences')&&!validRecordSequences(holder.record_sequences,record.source_input_sequence))throw Error('Invalid operative record availability');
      }
    }
  }
  return snapshot;
}
export function exactInquiryValue(value) {
  if(value===null||value===undefined)return 'Unavailable';
  if(typeof value==='string')return value;
  if(Array.isArray(value))return '['+value.map(exactInquiryValue).join(', ')+']';
  if(typeof value==='object')return Object.entries(value).map(([key,item])=>`${key}: ${exactInquiryValue(item)}`).join('; ');
  return String(value);
}
export function inquiryRecordPresentation(record,collection) {
  const predicted=collection==='actions'?'Selected controls':collection==='predictions'?'Predicted rate at requested duration':collection==='assessments'?'Sealed-function rate at measured duration':'Predicted value';
  const observed=collection==='assessments'?'Observed response rate':'Observed value';
  const error=record.trial_id?'Forecast Brier loss':collection==='prerequisites'?'Measured condition distance':collection==='assessments'?'Normalized increment error':'Prediction error';
  const fields=[['trial_id','Sealed receiver trial'],['related_requests','Native stage requests'],['adequacy','Forecast tolerance'],['advantage',record.trial_id?'Comparison with observed frequency':'Comparison with persistence'],['gain',record.trial_id?'Frequency Brier loss minus forecast loss':'Persistence error minus forecast error'],['use','Actual selection'],['request_id','Native request'],['supplier_request_id','Condition supplier request'],['predicted',predicted],['observed',observed],['error',error],['support','Conditions and recorded support'],['proposal_id','Contact proposal'],['model_id','Retained relation'],['operation_id','Operation'],['question_id','Question'],['requirement_id','Condition'],['supplier_id','Supplier'],['consumer_id','Consumer'],['related_ids','Related retained records'],['record_sequences','Available record sequences']];
  return {
    status:record.status.replaceAll('_',' ').replaceAll('-',' '),
    summary:record.summary,
    source:`Input sequence ${record.source_input_sequence} · ${record.id}`,
    values:fields.filter(([key])=>Object.hasOwn(record,key)).map(([key,label])=>({label,value:exactInquiryValue(record[key])})),
    exact:JSON.stringify(record,null,2),
  };
}
export function activeWorkPresentation(organisation){
  if(!organisation||organisation.version<2)return {status:'Operative state unavailable',summary:'This retained projection supplies no active operation or record-dependency state.',values:[],exact:null};
  const work=organisation.active_work;
  if(work===null)return {status:'No work selected',summary:'No operation or scientific question is currently selected in this released record.',values:[],exact:null};
  return {status:`${work.kind.replaceAll('-',' ')} · ${work.status.replaceAll('-',' ')}`,summary:work.reason,
    values:[{label:'Operation',value:work.operation_id??'No established operation selected'},{label:'Question',value:work.question_id??'No scientific question assigned'},{label:'Condition',value:work.requirement_id??'No condition-supply commitment'},{label:'Available records',value:exactInquiryValue(work.record_sequences)},{label:'Input cutoff',value:String(work.source_input_sequence)}],exact:JSON.stringify(work,null,2)};
}
export function acceptIncoming(previous,next) {
  if (!previous) return {replace:true,gap:null,duplicate:false};
  if (identityKey(previous)!==identityKey(next)) return {replace:true,gap:'Source or feed generation replaced; prior values cleared.',duplicate:false};
  const a=previous.identity.sequence,b=next.identity.sequence;
  if(b<a)throw Error('Regressing feed sequence');
  if(b===a) {
    if(JSON.stringify(previous)!==JSON.stringify(next))throw Error('Conflicting feed bytes');
    return {replace:false,gap:null,duplicate:true};
  }
  const checkpoint=next.publication?.sequence_basis==='checkpoint-with-emergency-slot';
  const before=checkpoint?Math.floor(a/2):a,after=checkpoint?Math.floor(b/2):b;
  return {replace:false,gap:after>before+1?`Presentation ${checkpoint?'checkpoint':'sequence'} gap: ${before+1}–${after-1}. Primary recording is independent.`:null,duplicate:false};
}
export function safeEvidenceURL(value) {
  if(/^\/evidence\/[A-Za-z0-9._-]+$/.test(value))return value;
  try {const url=new URL(value);if(url.protocol==='https:'&&!url.username&&!url.password&&!url.port&&!url.search&&['github.com','doi.org','arxiv.org','empiricallawhood.org'].includes(url.hostname))return value;}catch{}
  return null;
}
export function displayNumber(value) {
  if(value===null||value===undefined)return 'Unavailable';
  if(!Number.isFinite(value))return 'Unavailable';
  return Number.isInteger(value)?value.toLocaleString('en-AU'):value.toLocaleString('en-AU',{maximumSignificantDigits:7});
}
