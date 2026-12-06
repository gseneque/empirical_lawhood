/* SPDX-License-Identifier: MPL-2.0 */
import {acceptIncoming,activeWorkPresentation,displayNumber,freshness,identityKey,INQUIRY_COLLECTIONS,inquiryRecordPresentation,safeEvidenceURL,validateIncoming} from './model.mjs';

const $=id=>document.getElementById(id);
const programme=location.pathname==='/quake'?'quake':'rubisco';
const colours=['#286f59','#9b5f32','#4667a5','#a34565','#6c802d','#845a9e','#3d7a87','#766653'];
let snapshot=null,paused=false,inflight=null,timer=null,backoff=2000,selectionToken=0,historyId='',currentVideo=null,player=null;
const contentIds=['findings','unknowns','metrics','stages','events','identity','evidence','legend','gaps','inquiry-state','inquiry-active-work','inquiry-infrastructure',...INQUIRY_COLLECTIONS.map(key=>'inquiry-'+key)];
document.querySelector(`[data-route="${programme}"]`).setAttribute('aria-current','page');
$('programme-label').textContent=programme==='quake'?'QUAKE IGUS · OPEN ENCOUNTER':'RUBISCO · MOLECULAR INQUIRY';
document.title=`${programme==='quake'?'Quake IGUS':'Rubisco'} · EL Live`;

function node(tag,text,className) {const value=document.createElement(tag);if(text!==undefined)value.textContent=text;if(className)value.className=className;return value;}
function clearSources() {for(const id of contentIds)$(id).replaceChildren();$('plot').replaceChildren();$('data-table').querySelector('tbody').replaceChildren();$('data-table').querySelector('thead').replaceChildren();$('media').hidden=true;$('molecule').hidden=true;$('plot-wrap').hidden=true;$('data-details').hidden=true;$('stage-section').hidden=true;$('inquiry-section').hidden=true;$('worldline-section').hidden=programme!=='quake';}
function dateLabel(value) {if(!value)return 'Unavailable';const date=new Date(value);return Number.isFinite(date.getTime())?date.toLocaleString(undefined,{dateStyle:'medium',timeStyle:'medium',timeZoneName:undefined}):value;}
function clockLabel(value) {return value?`${value.coordinate} ${value.unit} · ${value.clock_id}${value.event?' · '+value.event:''}`:'Native occurrence time unavailable';}
function refreshAge() {if(!snapshot)return;const age=freshness(snapshot);$('source-age').textContent=age.label;$('source-age').dataset.freshness=age.state;}
function paragraphs(target,values,empty) {$(target).replaceChildren(...(values.length?values:[empty]).map(text=>node('p',text)));}
function svg(tag,attributes={},text) {const element=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const [name,value] of Object.entries(attributes))element.setAttribute(name,String(value));if(text!==undefined)element.textContent=text;return element;}

function renderInquiry(view){
  $('inquiry-section').hidden=programme!=='quake';
  if(programme!=='quake')return;
  const learning=view.learning;
  $('inquiry-summary').textContent=learning?`Organisation status: ${learning.status}. These records describe what the participant retained, attempted and used.`:'No organisation state has been released for this display window.';
  $('inquiry-scope').textContent=learning?`Evidence ceiling: ${learning.evidence_ceiling}. Condition supply and subsequent use remain separate claims within this dependent history.`:'An absent presentation record does not establish inactivity. The original recorder owns the encounter history.';
  $('inquiry-state').replaceChildren();
  if(learning){
    const values=[['Organisation of activity',learning.selection_criterion],['Observed transitions',String(learning.transitions_observed)],['Prospective assessments',String(learning.prospective_assessments)]];
    for(const [reason,count] of Object.entries(learning.deferrals||{}))values.push([`Deferred · ${reason.replaceAll('-',' ')}`, String(count)]);
    for(const [reason,count] of Object.entries(learning.receiver_counts||{}))values.push([`Receiver · ${reason.replaceAll('-',' ')}`,String(count)]);
    for(const [label,value] of values)$('inquiry-state').append(node('dt',label),node('dd',value));
  }
  const work=activeWorkPresentation(learning),active=$('inquiry-active-work');active.replaceChildren(node('h3',work.status),node('p',work.summary));
  const dependencies=node('dl',undefined,'inquiry-state');for(const value of work.values)dependencies.append(node('dt',value.label),node('dd',value.value));active.append(dependencies);
  if(work.exact!==null){const details=node('details');details.append(node('summary','Exact selected work'),node('pre',work.exact));active.append(details);}
  const empty={procedures:'No witnessed pair has been retained.',repertoire:'No retained operation is included in this released window.',operative_records:'No operative record dependency is included in this released window.',questions:'No question is included in this released window. Ordinary contact does not require a scientific question.',predictions:'No sealed prediction is included in this released window.',assessments:'No later assessment is included in this released window.',regularities:'No local regularity is included in this released window.',prerequisites:'No prerequisite or construction record is included in this released window.',actions:'No participant-selected action is included in this released window.'};
  $('procedure-panel').hidden=learning?.version!==5;
  for(const collection of [...INQUIRY_COLLECTIONS,'procedures']){
    const target=$('inquiry-'+collection);target.replaceChildren();
    const records=learning?.[collection]||[];
    for(const record of [...records].sort((left,right)=>right.source_input_sequence-left.source_input_sequence)){
      const item=node('li'),viewRecord=inquiryRecordPresentation(record,collection);
      item.append(node('strong',viewRecord.status),node('p',viewRecord.summary));
      for(const value of viewRecord.values)item.append(node('p',`${value.label}: ${value.value}`));
      item.append(node('small',viewRecord.source));
      const details=node('details');details.append(node('summary','Exact released record'),node('pre',viewRecord.exact));item.append(details);target.append(item);
    }
    if(!records.length)target.append(node('li',empty[collection],'inquiry-empty'));
  }
  $('inquiry-infrastructure').replaceChildren();
  const infrastructure=view.infrastructure;
  $('inquiry-infrastructure').append(node('p',infrastructure?`Automatic respawn: ${infrastructure.automatic_respawn?'enabled':'disabled'}. This inherited infrastructure action is recorded separately from the participant's selected conduct.`:'The automatic respawn configuration is not supplied in this display window.'));
  if(infrastructure?.last_action){const details=node('details');details.append(node('summary','Last released infrastructure action'),node('pre',JSON.stringify(infrastructure.last_action,null,2)));$('inquiry-infrastructure').append(details);}
  $('inquiry-window').textContent='Each panel retains at most 16 released entries. These display windows do not replace primary custody. Missing observations, failed attempts and joined-use status retain their recorded meaning.';
}

function renderVisual(view) {
  const visual=view.visual;
  $('visual-title').textContent=programme==='quake'?'A continuing world, a retained history':visual.label;
  $('visual-kicker').textContent=programme==='quake'?'LATEST OBSERVED EL STATUS':'SELECTED MOLECULAR RECORD';
  $('visual-origin').textContent=visual.kind==='none'?'No samples supplied':`${visual.origin} · ${visual.kind==='series'?'model trajectory':visual.kind}`;
  $('visual-coverage').textContent=visual.coverage;
  $('molecule').hidden=programme!=='rubisco'||visual.atoms.length>0;
  $('empty-visual').hidden=visual.kind!=='none';
  if(visual.kind==='none'){
    $('empty-visual').querySelector('h3').textContent=programme==='rubisco'?'No molecular frames supplied':view.events.length?'No released spatial samples':'No recorded worldline yet';
    $('empty-visual').querySelector('p').textContent=programme==='rubisco'?'The source supplies no displayable geometry or trajectory. The dated findings retain their original scope.':view.events.length?'The released event history remains available below. No position is invented for an absent spatial sample.':'When the participant source supplies observations, this space will show its recorded history. Inactivity is a valid outcome.';
  }
  $('plot-wrap').hidden=!['series','worldline','geometry'].includes(visual.kind);
  $('data-details').hidden=!['series','worldline','geometry'].includes(visual.kind);
  $('legend').replaceChildren();$('plot').replaceChildren();
  const head=$('data-table').querySelector('thead'),body=$('data-table').querySelector('tbody');head.replaceChildren();body.replaceChildren();
  if(visual.kind==='geometry')return renderGeometry(visual);
  if(!visual.series.length)return;
  const points=visual.series.flatMap(series=>series.points).filter(p=>p.every(Number.isFinite));
  if(!points.length)return;
  const xs=points.map(p=>p[0]),ys=points.map(p=>p[1]);
  let xmin=Math.min(...xs),xmax=Math.max(...xs),ymin=Math.min(...ys),ymax=Math.max(...ys);
  if(xmin===xmax){xmin-=1;xmax+=1;}if(ymin===ymax){ymin-=1;ymax+=1;}
  const pad=(ymax-ymin)*.08;ymin-=pad;ymax+=pad;
  const X=x=>76+(x-xmin)/(xmax-xmin)*888,Y=y=>290-(y-ymin)/(ymax-ymin)*244;
  const plot=$('plot');plot.append(svg('title',{id:'plot-title'},visual.label),svg('desc',{id:'plot-description'},`${visual.coverage}. Horizontal axis: ${visual.x_unit}. Vertical axis: ${visual.unit}. Exact values follow in the table.`));
  for(let i=0;i<=4;i++){
    const y=ymin+(ymax-ymin)*i/4,x=xmin+(xmax-xmin)*i/4;
    plot.append(svg('line',{x1:76,x2:964,y1:Y(y),y2:Y(y),class:'plot-grid'}),svg('text',{x:64,y:Y(y)+4,'text-anchor':'end'},displayNumber(Number(y.toPrecision(3)))));
    plot.append(svg('text',{x:X(x),y:314,'text-anchor':'middle'},displayNumber(Number(x.toPrecision(4)))));
  }
  plot.append(svg('line',{x1:76,x2:964,y1:290,y2:290,class:'plot-axis'}),svg('text',{x:520,y:346,'text-anchor':'middle'},visual.x_unit),svg('text',{x:76,y:22},visual.unit));
  const headers=node('tr');['Source series',visual.x_unit,visual.unit,'Source reference'].forEach(label=>headers.append(node('th',label)));head.append(headers);
  visual.series.forEach((series,index)=>{
    const colour=colours[index%colours.length];let path='',wasGap=true;
    series.points.forEach(([x,y])=>{
      if(!Number.isFinite(x)||!Number.isFinite(y)){wasGap=true;return;}
      if(visual.kind==='worldline')plot.append(svg('circle',{cx:X(x),cy:Y(y),r:3,fill:colour}));
      else{path+=`${wasGap?'M':'L'}${X(x)},${Y(y)} `;wasGap=false;}
      const row=node('tr');[series.label,String(x),String(y),series.source_reference].forEach(value=>row.append(node('td',value)));body.append(row);
    });
    if(visual.kind!=='worldline')plot.append(svg('path',{d:path,class:'plot-line',stroke:colour}));
    const label=node('span');const swatch=node('i');swatch.style.backgroundColor=colour;label.append(swatch,document.createTextNode(series.label));$('legend').append(label);
  });
  if(visual.kind==='series')$('visual-coverage').textContent+=' Lines join adjacent samples for display; they do not supply observations between frames.';
}

function renderGeometry(visual){
  const plot=$('plot'),atoms=visual.atoms;if(!atoms.length)return;
  const bounds=[0,1].map(axis=>[Math.min(...atoms.map(a=>a.position[axis])),Math.max(...atoms.map(a=>a.position[axis]))]);
  const coordinate=(value,axis)=>80+(value-bounds[axis][0])/Math.max(1,bounds[axis][1]-bounds[axis][0])*(axis===0?840:220);
  const positions=new Map(atoms.map(a=>[a.id,[coordinate(a.position[0],0),coordinate(a.position[1],1)]]));
  plot.append(svg('title',{id:'plot-title'},visual.label),svg('desc',{id:'plot-description'},'Selected authentic coordinates projected onto their x/y plane. No distances or forces are calculated. Exact coordinates are in the table.'));
  for(const [a,b] of visual.bonds){const p=positions.get(a),q=positions.get(b);plot.append(svg('line',{x1:p[0],y1:p[1],x2:q[0],y2:q[1],stroke:'#84988a','stroke-width':2}));}
  const elements={C:'#596f62',O:'#b64b48',N:'#4c76b0',H:'#b5bcb1',Mg:'#759242',S:'#c3952d'};
  const headers=node('tr');['Atom','Element','Residue','x','y','z','Source'].forEach(label=>headers.append(node('th',label)));$('data-table').querySelector('thead').append(headers);
  atoms.forEach(atom=>{const p=positions.get(atom.id);const circle=svg('circle',{cx:p[0],cy:p[1],r:6,fill:elements[atom.element]||'#856c95'});circle.append(svg('title',{},`${atom.id} · ${atom.residue} · ${atom.element}`));plot.append(circle);const row=node('tr');[atom.id,atom.element,atom.residue,...atom.position.map(String),atom.source_reference].forEach(value=>row.append(node('td',value)));$('data-table').querySelector('tbody').append(row);});
  $('visual-coverage').textContent+=` Element colours identify ${[...new Set(atoms.map(a=>a.element))].join(', ')}. Positions are a static x/y projection in ${visual.unit}.`;
}

function renderMedia(media){
  if(!media?.youtube_video_id){if(player?.destroy)player.destroy();player=null;currentVideo=null;$('media').hidden=true;return;}
  $('media').hidden=false;
  const binding=JSON.stringify(media);
  if(currentVideo===binding)return;
  if(player?.destroy)player.destroy();player=null;currentVideo=binding;
  const shell=$('media');let target=$('player');if(!target){target=node('div');target.id='player';shell.prepend(target);}target.replaceChildren();
  $('video-state').textContent=`Loading selected broadcast · ${media.camera||'Camera unspecified'} · tracking ${media.camera_tracking||'unknown'}.`;
  const bind=()=>{
    if(currentVideo!==binding||!window.YT?.Player)return;
    player=new window.YT.Player('player',{width:'100%',height:'360',videoId:media.youtube_video_id,host:'https://www.youtube-nocookie.com',playerVars:{controls:1,autoplay:0,playsinline:1,origin:location.origin},events:{
      onReady:event=>{event.target.getIframe().title=`Selected Quake encounter broadcast: ${media.camera||'camera unspecified'}`;$('video-state').textContent=`Player ready. Playback is independent of latest EL status. Camera tracking: ${media.camera_tracking||'unknown'}.`;},
      onStateChange:event=>{const label=({'-1':'Video loaded; playback has not started',0:'Video ended',1:'Video playing',2:'Video paused',3:'Video buffering',5:'Video queued'})[event.data]||'Video state unknown';$('video-state').textContent=`${label}. EL status remains its own latest observed record; alignment is unknown.`;},
      onError:()=>{$('video-state').textContent='Video unavailable or embedding blocked. The recorded EL worldline remains available below.';}
    }});
  };
  if(window.YT?.Player)bind();else{
    window.onYouTubeIframeAPIReady=bind;
    if(!document.querySelector('script[data-youtube]')){const script=node('script');script.src='https://www.youtube.com/iframe_api';script.dataset.youtube='true';script.onerror=()=>{$('video-state').textContent='The video provider could not be reached. EL records remain available below.';};document.head.append(script);}
  }
  setTimeout(()=>{if(currentVideo===binding&&!player)$('video-state').textContent='Video is unavailable or still loading. EL records remain available below.';},12000);
}

function render(view, transition){
  const changed=!snapshot||identityKey(snapshot)!==identityKey(view);
  if(changed){clearSources();if(!historyId){$('history').replaceChildren(node('option','Latest observed status'));$('history').firstChild.value='';}}
  snapshot=view;
  $('question').textContent=view.question;$('activity-detail').textContent=view.activity_detail;
  $('activity').textContent=view.state.activity[0].toUpperCase()+view.state.activity.slice(1);$('activity').className='status '+view.state.activity;
  $('disposition').textContent=view.state.scientific_disposition;
  $('observation-date').textContent=view.time.source_date||dateLabel(view.time.sampled_at_utc);
  $('recording').textContent=view.state.recording;
  paragraphs('findings',view.findings,programme==='quake'?'No scientific finding is assigned to this encounter. The record shows what was available and what happened.':'No completed finding is supplied by this source.');
  paragraphs('unknowns',view.unknowns,'No additional unresolved item is supplied by this source.');
  $('metrics').replaceChildren();
  for(const quantity of view.quantities){const card=node('article',undefined,'metric');card.append(node('h3',quantity.label));const amount=node('div');amount.append(node('span',displayNumber(quantity.value),'value'),node('span',quantity.value===null?'':quantity.unit,'unit'));card.append(amount,node('p',quantity.definition));const detail=node('details');detail.append(node('summary','Scope and exact value'));detail.append(node('p',`Exact value: ${quantity.value===null?'Unavailable':String(quantity.value)} ${quantity.value===null?'':quantity.unit}. Assigned: ${quantity.assigned??'unknown'}; assessed: ${quantity.assessed??'unknown'}. Independent unit: ${quantity.independent_unit}. ${quantity.uncertainty?'Uncertainty: '+quantity.uncertainty+'. ':''}Source: ${quantity.source_reference}`));card.append(detail);$('metrics').append(card);}
  $('stages').replaceChildren();$('stage-section').hidden=!view.stages.length;
  for(const stage of view.stages){const item=node('li');item.append(node('strong',stage.label),node('p',stage.status));item.title=stage.source_reference;$('stages').append(item);}
  $('worldline-section').hidden=programme!=='quake';
  $('initiation').textContent=view.state.initiation||'Initiation information is not supplied.';
  $('coverage').textContent=view.coverage.description;
  $('gaps').replaceChildren(...view.coverage.gaps.map(value=>node('li',value)));
  $('events').replaceChildren();
  for(const event of [...view.events].reverse()){const item=node('li');item.append(node('strong',event.kind.replaceAll('-',' ')),node('time',event.available_at_utc?`Available to actor: ${dateLabel(event.available_at_utc)}`:'Actor availability time unknown'),node('p',event.summary),node('small',`${clockLabel(event.occurred_at)} · ${event.origin} · ${event.source_reference}`));$('events').append(item);}
  if(!view.events.length)$('events').append(node('li','No participant events have been released.'));
  $('identity').replaceChildren();
  const identities=[['Selected source',view.identity.selection_id],['Run / encounter',view.identity.run_id],['Actor',view.identity.actor_id||'Not applicable / unavailable'],['Dependence root',view.identity.dependence_root],['Materials',view.identity.materials.join('; ')||'Not supplied'],['Source revision',view.identity.source_revision],['Source record',view.identity.source_reference],['Source SHA-256',view.identity.source_sha256],['Publisher',`${view.identity.publisher_generation} · sequence ${view.identity.sequence}`],['Native sample',clockLabel(view.time.source)],['Actor availability',clockLabel(view.time.available)],['Collected',dateLabel(view.time.collected_at_utc)],['Published',dateLabel(view.time.published_at_utc)],['Release scope',view.publication.scope]];
  for(const [label,value] of identities)$('identity').append(node('dt',label),node('dd',value));
  $('evidence').replaceChildren();for(const reference of view.evidence){const url=safeEvidenceURL(reference.url);if(!url)continue;const item=node('li');const link=node('a',reference.label);link.href=url;link.target='_blank';link.rel='noopener noreferrer';item.append(link);if(reference.sha256)item.append(node('small',' · SHA-256 '+reference.sha256));$('evidence').append(item);}
  $('notice').textContent=historyId?'Recorded display window selected. This is not current live status.':transition.gap||'';
  renderInquiry(view);renderVisual(view);renderMedia(view.media);refreshAge();
}

async function loadHistory(){if(programme!=='quake'||historyId)return;const token=selectionToken;try{const response=await fetch('/api/history/quake',{cache:'no-store',credentials:'omit'});if(!response.ok)return;const data=await response.json();if(token!==selectionToken)return;const select=$('history');select.replaceChildren(node('option','Latest observed status'));select.firstChild.value='';for(const window of data.windows||[]){const option=node('option',`${dateLabel(window.published_at_utc)} · ${window.activity} · ${window.run_id}`);option.value=window.id;select.append(option);}}catch{}}

function unavailable(message){snapshot=null;clearSources();if(player?.destroy)player.destroy();player=null;currentVideo=null;$('question').textContent='The selected presentation is unavailable.';$('activity-detail').textContent=message;$('activity').textContent='Unavailable';$('activity').className='status unavailable';$('disposition').textContent='No current released source';$('observation-date').textContent='Unavailable';$('source-age').textContent='Source age unavailable';$('source-age').dataset.freshness='unknown';$('empty-visual').hidden=false;$('empty-visual').querySelector('h3').textContent='No source is displayed';$('empty-visual').querySelector('p').textContent='The viewer will retry. Scientific execution and primary recording have separate lifecycles.';}

async function fetchCurrent(){
  if(paused||document.hidden||inflight)return;
  const token=selectionToken;inflight=new AbortController();
  const timeout=setTimeout(()=>inflight?.abort(),8000);
  try{
    const endpoint=historyId?`/api/history/${programme}/${encodeURIComponent(historyId)}`:`/api/snapshots/${programme}`;
    const response=await fetch(endpoint,{cache:'no-store',credentials:'omit',signal:inflight.signal});
    if(token!==selectionToken)return;
    if(!response.ok){if(response.status===410||response.status===503)unavailable(response.status===410?'The selected release has expired.':'No valid released record is available.');throw Error('Feed unavailable');}
    const length=Number(response.headers.get('Content-Length'));if(length>1048576)throw Error('Feed exceeded its byte bound');
    const text=await response.text();if(text.length>1048576)throw Error('Feed exceeded its byte bound');
    const value=validateIncoming(JSON.parse(text),programme);if(token!==selectionToken)return;
    const transition=acceptIncoming(snapshot,value);
    $('contact').textContent=`Successful read · ${new Date().toLocaleTimeString()}`;
    if(!transition.duplicate)render(value,transition);
    refreshAge();backoff=2000;
    if(programme==='quake'&&!historyId)await loadHistory();
  }catch(error){if(token===selectionToken){$('contact').textContent='Feed contact unavailable';$('notice').textContent='The feed is unavailable. Any retained source above keeps its original observation time.';backoff=Math.min(30000,backoff*2);}}
  finally{clearTimeout(timeout);inflight=null;if(!paused&&!document.hidden){if(token!==selectionToken)timer=setTimeout(fetchCurrent,0);else if(!historyId)timer=setTimeout(fetchCurrent,backoff);}}
}
$('pause').addEventListener('click',()=>{paused=!paused;$('pause').textContent=paused?'Resume updates':'Pause updates';clearTimeout(timer);selectionToken++;inflight?.abort();if(!paused)fetchCurrent();refreshAge();});
$('history').addEventListener('change',()=>{historyId=$('history').value;selectionToken++;clearTimeout(timer);inflight?.abort();snapshot=null;fetchCurrent();$('notice').textContent=historyId?'Recorded display window selected. This is not current live status.':'';});
document.addEventListener('visibilitychange',()=>{selectionToken++;clearTimeout(timer);if(document.hidden)inflight?.abort();else{refreshAge();fetchCurrent();}});
window.addEventListener('pagehide',()=>{selectionToken++;clearTimeout(timer);inflight?.abort();});
setInterval(()=>{if(!document.hidden)refreshAge();},1000);
fetchCurrent();
