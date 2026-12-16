function reviewDone(review){return (review?.rows||[]).filter(r=>!r.single).length} // moves reviewed in order (single-move reviews ahead of the review do not count)
let enginePageOpen=false,engineListKey='',passiveSuggestions=true;
try{passiveSuggestions=!document.cookie.split('; ').includes('foulbrood_passive_suggestions=off')}catch(e){}
function passiveSuggestionMode(s,players=s.players){return !!s.game_review||(s.mode==='play'&&players?.length===2&&players.every(p=>p!=='Human'))}
window.insightSuggestionsVisible=(s,players=s.players)=>s.mode==='analysis'||(passiveSuggestionMode(s,players)?passiveSuggestions:!!s.hints);
$('hints').onchange=()=>{
 try{localStorage.setItem('foulbrood_show_suggestions',$('hints').checked?'1':'0')}catch(e){} // kept for next time
 const s=serverState||state,enabled=$('hints').checked;
 if(s&&passiveSuggestionMode(s,seatPreviewPlayers||s.players)){
  passiveSuggestions=enabled;
  try{document.cookie=`foulbrood_passive_suggestions=${enabled?'on':'off'}; Max-Age=31536000; Path=/; SameSite=Strict`}catch(e){}
  lastBoardKey='';render(s);
 }else action({action:'hints',enabled,milliseconds:Number($('analysisTime').value)});
};
window.syncEnginePlayers=s=>{
 // Saved human names come right after Human; "Edit names…" at the end manages them.
 const names=(window.savedPlayerNames?.()||[]).map(n=>({id:'name:'+n,name:n}));
 const choices=[{id:'Human',name:'Human'},...names,...(s.engines||[]).filter(e=>e.connected),...(names.length?[{id:'__names',name:'Edit names…'}]:[])];
 const key=JSON.stringify(choices.map(e=>[e.id,e.name]));
 for(const id of ['whitePlayer','blackPlayer']){const select=$(id);if(select.dataset.engines===key)continue;const value=select.value;select.replaceChildren();for(const e of choices){const option=document.createElement('option');option.value=e.id;option.textContent=e.name;select.append(option)}select.value=choices.some(e=>e.id===value)?value:'Human';select.dataset.engines=key;}
 for(const [i,id] of [[0,'whitePlayer'],[1,'blackPlayer']]){const select=$(id),n=s.mode==='play'&&s.players?.[i]==='Human'?s.player_names?.[i]:null;if(select.value==='Human'&&n&&choices.some(e=>e.id==='name:'+n))select.value='name:'+n} // the seat's name shows in its menu
 if(seatPreviewPlayers)seatPreviewPlayers=seatPreviewPlayers.map(p=>p.startsWith('name:')?'Human':choices.some(e=>e.id===p)?p:'Human');
};
window.renderEngines=s=>{
 $('engineInsightContent').hidden=false;$('insightEngineStatus').hidden=false;
 $('enginePage').hidden=!enginePageOpen;document.querySelector('main').hidden=enginePageOpen;
 $('engineTab').classList.toggle('active',enginePageOpen);
 if(enginePageOpen){$('playTab').classList.remove('active');$('analysisTab').classList.remove('active');}
 const connected=[...(s.engines||[]).filter(e=>e.connected)];
 const arranged=String(s.review_game||s.game||'').split(';')[0].includes('~'),canReview=e=>!!e?.review_supported&&(!arranged||e.setup_supported===true); // an arranged position needs an engine that can start from one
 const selectedEngine=connected.find(e=>e.id===s.analysis_engine),available=!!selectedEngine,reviewUnsupported=!!s.game_review&&!canReview(selectedEngine);
 const startsArranged=e=>!!e&&(e.id==='Computer'||e.setup_supported===true),positionUnsupported=s.mode==='analysis'&&!s.game_review&&arranged&&available&&!startsArranged(selectedEngine); // Position page: this engine can't start from the arranged position
 const choices=s.game_review?connected.filter(canReview):connected;
 const select=$('insightEngine'),choiceKey=JSON.stringify([!!s.game_review,arranged,s.mode,reviewUnsupported?selectedEngine?.id:null,choices.map(e=>[e.id,e.name])]);
 if(select.dataset.choices!==choiceKey){select.replaceChildren();if(s.game_review&&selectedEngine&&!canReview(selectedEngine)){const option=document.createElement('option');option.value=selectedEngine.id;option.textContent=selectedEngine.name+(selectedEngine.review_supported?' · no arranged positions':' · no game review');option.disabled=true;select.append(option)}for(const e of choices){const option=document.createElement('option');option.value=e.id;option.textContent=e.name;select.append(option)}if(!choices.length){const option=document.createElement('option');option.textContent=s.game_review?'No game review engine connected':'No engine connected';select.append(option)}select.dataset.choices=choiceKey;}select.disabled=!choices.length;if(available&&document.activeElement!==select&&select.value!==s.analysis_engine)select.value=s.analysis_engine;
 $('insightEngineChoice').hidden=!(choices.length>1||s.game_review&&choices.length>0&&!canReview(selectedEngine));
 $('insightEngineName').hidden=!$('insightEngineChoice').hidden||!selectedEngine;$('insightEngineName').textContent=selectedEngine?.name||'';
 const panel=$('engineInsightContent');panel.classList.toggle('engine-disconnected',!available||reviewUnsupported||positionUnsupported);
 let notice=$('engineDisconnectedNotice');if(!notice){notice=document.createElement('div');notice.id='engineDisconnectedNotice';notice.setAttribute('role','status');panel.append(notice)}
 if(positionUnsupported||s.mode==='analysis'&&!s.game_review&&['WhiteWins','BlackWins','Draw'].includes(s.state)&&s.insight_job!=='hint')$('analyze').disabled=true; // nothing to analyze: this engine can't start here, or the game is over
 notice.hidden=available&&!reviewUnsupported&&!positionUnsupported;notice.textContent=reviewUnsupported&&available?(selectedEngine.review_supported?'This engine can\'t review an arranged position.':'Current engine does not support game review.'):positionUnsupported?'This engine can\'t start from an arranged position.':'No engine connected. Connect an engine in the Engine tab.';
 if(s.game_review&&(!available||reviewUnsupported&&!choices.length))notice.textContent+=' Verified for game review: Mzinga and Nokamute.';
 $('engineReviewWarning').hidden=s.mode==='analysis'||!!s.game_review||!available||!!selectedEngine?.review_supported;$('engineReviewWarning').textContent='This engine does not support game review.';
 $('bookEnabled').closest('label').hidden=!!s.game_review||s.analysis_engine!=='Computer';
 if(s.analysis_engine!=='Computer')$('calculateInstead').hidden=true;
 if(available){$('calculateInstead').disabled=false;}
 for(const id of ['hints','bookEnabled','calculateInstead','analyze'])if(!available||reviewUnsupported)$(id).disabled=true;
 if(!available||reviewUnsupported){$('insight').textContent='';$('stopAnalysis').hidden=true;}
 syncThinkingTimeSelector(s,available,reviewUnsupported);
 const entries=s.engines||[];
 const key=JSON.stringify(entries);if(key===engineListKey)return;engineListKey=key;
 $('engineList').replaceChildren();
 {const on=entries.filter(e=>e.connected).length;$('engineCount').textContent=entries.length?on+' of '+entries.length+' connected':''}
 for(const e of entries)$('engineList').append(engineCard(e));
};
// One engine = one card: hive-cell badge, name, where it lives, what it can do, its resources.
const builtInEngine=e=>/^FoulBrood Engine( v\d+\.\d+)?( Book)?$/.test(e.name||'');
function engineCard(e){
 const mk=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!=null)n.textContent=text;return n};
 const card=mk('article','engine-entry eng-card'+(e.connected?' is-on':' is-off')+(builtInEngine(e)?' is-builtin':''));
 const head=mk('div','eng-card-head'),badge=mk('span','eng-badge',(e.name||'?').trim().charAt(0).toUpperCase()),who=mk('div','eng-who');
 const name=mk('strong','eng-name',e.name),path=mk('small','eng-path',e.path);path.title=e.path||'';who.append(name,path);head.append(badge,who);
 if(builtInEngine(e))head.append(mk('span','eng-stamp','Built in'));
 const chips=mk('div','eng-chips'),chip=(text,ok,cls='')=>{const c=mk('span','eng-chip '+(ok?'yes':'no')+(cls?' '+cls:''));c.append(mk('i','',ok?'✓':'✕'),document.createTextNode(text));return c};
 const state=mk('span','eng-chip eng-state '+(e.connected?'on':'off'),e.connected?'Connected':'Disconnected');
 chips.append(state,chip('Game review',!!e.review_supported),chip('Rearrange positions',e.setup_supported===true));
 card.append(head,chips,engineResourcesBox(e));
 if(!builtInEngine(e)){
  const controls=mk('div','engine-entry-controls eng-actions');
  const toggle=mk('button','',e.connected?'Disconnect':'Connect');toggle.onclick=()=>engineRequest({action:'engine_toggle',id:e.id,connected:!e.connected});
  const remove=mk('button','eng-remove','Remove');remove.disabled=e.connected;remove.title=e.connected?'Disconnect before removing':'';remove.onclick=()=>engineRequest({action:'engine_remove',id:e.id});
  controls.append(toggle,remove);card.append(controls);
 }
 return card;
}
// A row of hive cells: one per core of this computer; `lit` cells filled (fractions fill part of a cell), `over` adds a +N tag.
function hexMeter(total,lit,{over=0,dim=false,eff=0}={}){
 const m=document.createElement('span');m.className='eng-meter'+(dim?' dim':'');m.setAttribute('aria-hidden','true');
 const n=Math.max(0,Math.min(32,Math.round(total||0)));
 for(let i=0;i<n;i++){const c=document.createElement('i');const f=Math.max(0,Math.min(1,(lit||0)-i));if(f>=.999)c.className='full';else if(f>0){c.className='part';c.style.setProperty('--f',Math.round(f*100)+'%')}m.append(c)}
 if(eff>0)[...m.children].slice(-eff).forEach(c=>c.classList.add('eff')); // efficiency cores: the lighter cells at the end
 if(over>0){const t=document.createElement('b');t.textContent='+'+over;m.append(t)}
 return m;
}
// Resources: what the engine may use (its own thread/memory options, and any the viewer sets) and what it is using
// on this computer right now. Opens on request and refreshes while open.
const resourcesOpen=new Set();
function engineResourcesBox(e){
 const box=document.createElement('details');box.className='engine-resources';
 const sum=document.createElement('summary');sum.textContent='Resources';const body=document.createElement('div');body.className='engine-resources-body';box.append(sum,body);
 let timer=null;
 const line=(label,value,meter)=>{const r=document.createElement('div');r.className='eng-res-row';const a=document.createElement('span');a.className='caption';a.textContent=label;const data=document.createElement('span');data.className='eng-res-data';const b=document.createElement('span');b.className='eng-res-value';b.textContent=value;if(meter)data.append(meter);data.append(b);r.append(a,data);return r};
 const load=async()=>{
  try{
   const res=await fetch('/api/action',{method:'POST',headers:{'Content-Type':'application/json','X-Board-Token':window.BOARD_TOKEN},body:JSON.stringify({action:'engine_resources',id:e.id})});
   const d=await res.json();if(!res.ok||d.error){body.replaceChildren(line('',d.error||'Not available'));return}
   const m=d.machine||{},rows=[],opts=d.options||[],cores=m.cores||0;
   rows.push(line('This computer',[m.cores?m.cores+' cores'+(m.performance_cores?' ('+m.performance_cores+' performance)':''):'',m.memory_gb?m.memory_gb+' GB memory':'',...(m.gpus||[]).map(g=>g+' graphics')].filter(Boolean).join(' · ')||'—',cores?hexMeter(cores,cores,{eff:m.performance_cores&&m.performance_cores<cores?cores-m.performance_cores:0}):null));
   // What the engine is programmed to use (its own settings; the viewer leaves them as they are).
   const thr=opts.find(o=>/thread|worker|parallel/i.test(o.name)||/(^|[a-z0-9_])(Cores?|CPUs?)$/.test(o.name)),mem=opts.find(o=>o!==thr);
   const pThreads=thr&&/^\d+$/.test(String(thr.value))?+thr.value:null,pMem=mem&&/^\d+$/.test(String(mem.value))?+mem.value:null;
   const pT=pThreads||d.seen_cores||null;
   // A hash/table setting is the engine's search table, not all the memory the program takes.
   const memWord=mem&&/hash|table|tt|cache/i.test(mem.name)?' MB search table':' MB memory';
   rows.push(line('Programmed to use',[pThreads?pThreads+' threads':thr&&thr.value&&!/^\d+$/.test(String(thr.value))?(/^none$/i.test(thr.value)?'1 thread':/^auto/i.test(thr.value)?'Threads chosen automatically':'Threads: '+String(thr.value).toLowerCase())+(d.seen_cores?' ('+d.seen_cores+' seen while running)':''):(d.seen_cores?d.seen_cores+' thread'+(d.seen_cores>1?'s':'')+' (seen while running)':''),pMem?pMem+memWord:''].filter(Boolean).join(' · ')||'Not stated by the engine',cores&&pT?hexMeter(cores,Math.min(pT,cores),{over:pT>cores?pT-cores:0}):null));
   // How much of that this computer can give it: never more than it is programmed for, less where the computer is smaller.
   const cT=pT&&cores?Math.min(pT,cores):pT,cM=pMem&&m.memory_gb?Math.min(pMem,m.memory_gb*1024):pMem;
   rows.push(line('Can use here',!(cT||cM)?'Not stated by the engine':[cT?cT+' thread'+(cT>1?'s':'')+(pT&&cT<pT?' (this computer has '+m.cores+' cores)':''):'',cM?cM+memWord:''].filter(Boolean).join(' · '),cores&&cT?hexMeter(cores,cT):null));
   // How much of that it is using right now.
   const run=d.running||[];
   if(!run.length)rows.push(line('Using now','Not running',cores?hexMeter(cores,0):null));
   else{const cpu=run.reduce((a,r)=>a+(r.cpu||0),0),mb=run.reduce((a,r)=>a+(r.memory_mb||0),0),anyCpu=run.some(r=>r.cpu!=null);
    // Several copies of the same program can run at once (two engine players, tests): say so and give totals.
    const many=run.length>1;
    const row=line('Using now',[many?run.length+' copies running':'',anyCpu?(many?(cpu/100).toFixed(1)+' threads busy in all':pT?(cpu/100).toFixed(1)+' of '+(cores?Math.min(pT,cores):pT)+' threads busy':(cpu/100).toFixed(1)+' cores busy'):'',mb+' MB memory'+(many?' in all':''),run.some(r=>r.gpu!=null)?'graphics '+Math.min(100,run.reduce((a,r)=>a+(r.gpu||0),0))+'% busy':d.gpu_whole!=null?'graphics '+d.gpu_whole+'% busy (whole computer)':''].filter(Boolean).join(' · '),cores&&anyCpu?hexMeter(cores,Math.min(cores,cpu/100)):null);
    row.classList.add('live');rows.push(row)}
   body.replaceChildren(...rows);
  }catch(err){body.replaceChildren(line('','Not available'))}
 };
 box.ontoggle=()=>{clearInterval(timer);timer=null;if(box.open){resourcesOpen.add(e.id);body.replaceChildren(line('','Checking…'));load();timer=setInterval(()=>{if(!box.isConnected){clearInterval(timer);return}load()},3000)}else resourcesOpen.delete(e.id)};
 if(resourcesOpen.has(e.id))setTimeout(()=>{box.open=true},0);
 return box;
}
async function engineRequest(payload){
 if(busy)return;busy=true;actionEpoch++;const status=$(payload.action==='engine_select'?'insightEngineStatus':'engineStatus');status.textContent=(payload.action==='engine_add'||payload.action==='engine_toggle'&&payload.connected)?'Checking connection and game review support…':payload.action==='engine_discover'?'Looking in Downloads, Applications and your other common folders…':'';
 for(const id of ['browseEngine','addEngine','discoverEngines'])$(id).disabled=true;
 try{const response=await fetch('/api/action',{method:'POST',headers:{'Content-Type':'application/json','X-Board-Token':window.BOARD_TOKEN},body:JSON.stringify(payload)});const data=await response.json();if(!response.ok)throw Error(data.error);
 if(data.review_confirmation){busy=false;status.textContent='';confirmViewerAction('Clear review results?',data.review_confirmation,'Continue',{...payload,confirm_review_clear:true});return;}
 if(payload.action==='engine_browse'){if(data.path)$('enginePath').value=data.path;}
 else if(payload.action==='engine_discover'){renderDiscoveredEngines(data);status.textContent='';}
 else{render(data);if(payload.action==='engine_add'){$('enginePath').value='';status.textContent='Engine connected.';}}
 }catch(e){status.textContent=e.message}finally{busy=false;for(const id of ['browseEngine','addEngine','discoverEngines'])$(id).disabled=false}
}
$('engineTab').onclick=async()=>{if(state?.game_review?.status==='running'){/* a running review carries on while the Engine page is open */}else if(state?.running)await action({action:'toggle'});else if(state?.job)await action({action:'stop_analysis'});enginePageOpen=true;render(serverState||state)};
for(const id of ['playTab','analysisTab'])$(id).addEventListener('click',()=>{enginePageOpen=false;if(state)renderEngines(state)});
$('browseEngine').onclick=()=>engineRequest({action:'engine_browse'});
$('addEngine').onclick=()=>engineRequest({action:'engine_add',path:$('enginePath').value.trim()});
$('insightEngine').onchange=()=>engineRequest({action:'engine_select',id:$('insightEngine').value});
$('discoverEngines').setAttribute('aria-controls','discoveredEngines');
$('discoverEngines').setAttribute('aria-expanded','false');
$('discoverEngines').onclick=()=>{
 if(!$('discoveredEngines').hidden){$('discoveredEngines').hidden=true;$('discoverEngines').setAttribute('aria-expanded','false');return;}
 engineRequest({action:'engine_discover'});
};
if(state){syncEnginePlayers(state);renderEngines(state)}

$('findEngines').onclick=()=>{const section=$('engineCatalog');section.hidden=!section.hidden;$('findEngines').setAttribute('aria-expanded',String(!section.hidden));if(!section.hidden)section.scrollIntoView({block:'nearest'})};

// Viewer-only retirement policy. No executable is opened to infer its version.
// Hotfrass/Antarchy and other engine families stay discoverable. Unknown raw
// Foulbrood builds are hidden; Browse remains available for deliberate selection.
function retiredFoulbroodDiscoveryCandidate(candidate, registeredEntries=[]) {
 const normalize=value=>{
  if(typeof value!=='string')return '';
  const parts=value.split(String.fromCharCode(92)).join('/').split('/');
  while(parts.length&&parts.at(-1)==='')parts.pop();
  return parts.join('/');
 };
 const path=normalize(candidate?.path),name=typeof candidate?.name==='string'?candidate.name.trim():'';
 if(/hotfrass|antarchy/i.test(path+' '+name))return false;
 const base=path.split('/').at(-1)||'';
 if(!/^foulbrood(?:[ _.-]|$)/i.test(name)&&!/^foulbrood(?:[_.-]|$)/i.test(base))return false;
 const modernName=value=>{
  if(typeof value!=='string')return false;
  const label=value.trim();
  const version=/^foulbrood[ _-]+v?([0-9]+)(?:[.][0-9]+)*(?:$|[ _-])/i.exec(label);
  return !!version&&Number(version[1])>=5;
 };
 const modernPath=path.split('/').some(part=>{
  return modernName(part);
 });
 if(modernName(name)||modernPath)return false;
 if(registeredEntries.some(entry=>normalize(entry?.path)===path&&modernName(entry?.name)))return false;
 return true;
}

function renderDiscoveredEngines(data){
 $('discoveredEngines').hidden=false;$('discoverEngines').setAttribute('aria-expanded','true');$('discoveryList').replaceChildren();
 const incoming=data.candidates||[],registered=serverState?.engines||state?.engines||[];
 // Old Foulbrood builds are left out quietly; Browse can still add any program.
 const candidates=incoming.filter(entry=>!retiredFoulbroodDiscoveryCandidate(entry,registered));
 $('discoveryCount').textContent=candidates.length===1?'1 engine':candidates.length+' engines';
 const note=!candidates.length?'None found. Use Browse, or get one below.':(data.limited||data.skipped)?'Some folders weren’t searched. Use Browse for the rest.':'';
 $('discoverySummary').textContent=note;$('discoverySummary').hidden=!note;
 const mk=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!=null)n.textContent=text;return n};
 for(const e of candidates){
  const existing=registered.find(saved=>saved.path===e.path),on=!!existing?.connected;
  const card=mk('article','eng-find'+(on?' is-on':'')),badge=mk('span','eng-badge',(e.name||'?').trim().charAt(0).toUpperCase());
  const parts=(e.path||'').split(/[\\/]/).filter(Boolean),short=parts.length>2?'…/'+parts.slice(-2).join('/'):e.path; // the end of the path is what tells engines apart
  const who=mk('div','eng-who'),name=mk('strong','eng-name',e.name),path=mk('small','eng-path',short);path.title=e.path||'';who.append(name,path);
  card.append(badge,who);
  if(on)card.append(mk('span','eng-stamp','Connected'));
  else{const add=mk('button','primary',existing?'Connect':'Add');add.onclick=async()=>{await engineRequest(existing?{action:'engine_toggle',id:existing.id,connected:true}:{action:'engine_add',path:e.path});renderDiscoveredEngines(data)};card.append(add)}
  $('discoveryList').append(card);
 }
}

// Free engines to download. One short line each; the download link and its note follow this computer's system.
const onWindows=/Windows/i.test(navigator.userAgent);
// Weakest to strongest.
const FREE_ENGINES=[
 {name:'MzingaCpp',about:'Test engine: plays the first legal move.',review:false,setup:false,
  get:'https://github.com/jonthysell/MzingaCpp/releases/latest',home:'https://github.com/jonthysell/MzingaCpp',note:onWindows?'Windows download':'Intel Mac build (Rosetta)'},
 {name:'Mzinga',about:'Strategic engine from the maker of UHP.',review:true,setup:false,
  get:'https://github.com/jonthysell/Mzinga/releases/latest',home:'https://github.com/jonthysell/Mzinga',note:onWindows?'Windows download':'Mac download'},
 {name:'Nokamute',about:'Strong, fast engine.',review:true,setup:false,
  get:onWindows?'https://github.com/edre/nokamute/releases/latest':'https://github.com/edre/nokamute',home:'https://github.com/edre/nokamute',note:onWindows?'Windows download':'Mac: build from source'}
];
function renderCatalog(){
 const list=$('catalogList');if(!list)return;list.replaceChildren();
 const mk=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!=null)n.textContent=text;return n};
 const link=(cls,text,href)=>{const a=mk('a',cls,text);a.href=href;a.target='_blank';a.rel='noopener noreferrer';return a};
 for(const f of FREE_ENGINES){
  const card=mk('article','eng-free'),head=mk('div','eng-free-head');
  head.append(mk('span','eng-badge',f.name.charAt(0)),mk('strong','eng-name',f.name));
  // The same two checks as an added engine's card. Rearranged positions need the FoulBrood setup command, which
  // these engines don't have.
  const chips=mk('div','eng-chips'),chip=(text,ok)=>{const c=mk('span','eng-chip '+(ok?'yes':'no'));c.append(mk('i','',ok?'✓':'✕'),document.createTextNode(text));return c};
  chips.append(chip('Game review',f.review),chip('Rearrange positions',f.setup),mk('span','eng-chip plain',f.note));
  const links=mk('div','eng-free-links');links.append(link('eng-get',f.note.startsWith('Mac: build')?'Build steps ↗':'Download ↗',f.get),link('eng-about','About ↗',f.home));
  card.append(head,mk('p','eng-free-about',f.about),chips,links);list.append(card);
 }
}
renderCatalog();

function botThoughtGame(s,thought){
 const parts=(s.live_game||s.game||'').split(';'),total=parts.length-3,before=thought.ply-1;
 if(!Number.isInteger(before)||before<0||before>total)return null;
 if(before===total)return parts.join(';');
 const turn=parts[2]?.match(/^(White|Black)\[(\d+)\]$/);if(!turn)return null;
 // Played thoughts belong to an earlier board. Rewind both history and turn;
 // setup roots can start at a later turn, so history length alone is not enough.
 const ply=2*(Number(turn[2])-1)+(turn[1]==='Black'?1:0)-(total-before);
 if(ply<0)return null;
 parts[1]=ply===0&&!parts[0].includes('~')?'NotStarted':'InProgress';
 parts[2]=(ply%2?'Black':'White')+'['+(Math.floor(ply/2)+1)+']';
 return parts.slice(0,before+3).join(';');
}
function insightMoveText(game,move,followBoard=true){
 if(!move)return '—';
 const traditional=followBoard?orientMove(move):move;
 if(notationMode!=='analytic')return traditional;
 if(!game)return traditional+' (traditional)';
 const key=game+'|'+move;
 if(!hintNotationCache.has(key)&&!hintNotationPending.has(key))loadHintNotation(game,move);
 const translated=hintNotationCache.get(key);
 return translated===move+' (traditional)'?traditional+' (traditional)':translated||'Translating…';
}
function botThoughtMove(s,thought){return insightMoveText(thought?botThoughtGame(s,thought):null,thought?.evaluation?.move)}
function botThoughtFields(strip){
 if(strip.thoughtFields)return strip.thoughtFields;
 const field=(className,label)=>{
  const box=document.createElement('div'),caption=document.createElement('span'),value=document.createElement(className==='bot-move'?'button':'strong');
  box.className=className;caption.className='bot-field-label';caption.textContent=label;value.className='bot-field-value';box.append(caption,value);strip.append(box);return {box,caption,value};
 };
 const move=field('bot-move','Suggested move'),score=createPositionScore();score.box.classList.add('bot-position');strip.append(score.box);
 move.value.type='button';move.value.onclick=()=>restoreSuggestionPreview();
 const depth=field('bot-depth','Depth'),time=field('bot-time','Thinking');
 return strip.thoughtFields={move,score,depth,time};
}
const retainedInsights=new Map();
function insightMemory(s,players){
 const engine=s.engines?.find(e=>e.id===s.analysis_engine);
 const key=JSON.stringify([players,s.analysis_engine,engine?.path,engine?.connected]);
 const game=(s.mode==='play'?s.live_game:null)||s.game,parts=game.split(';'),moves=parts.slice(3);
 let memory=retainedInsights.get(s.mode);
 const previous=memory?.game.split(';'),before=previous?.slice(3);
 if(!memory||memory.key!==key||previous[0]!==parts[0]||before.length>moves.length||before.some((move,i)=>move!==moves[i])){
  memory={key,rows:[null,null]};retainedInsights.set(s.mode,memory);
 }
 memory.game=game;
 return memory;
}
// A player's own insight switch, where the page has one per player: Local (Suggestions for White / for Black) and a
// watched game Online (Engine insight for White / for Black). null elsewhere: one switch for both.
function sideInsightSwitch(side){
 const body=typeof document!=='undefined'?document.body:null,has=c=>!!body?.classList?.contains(c);
 if(has('local-split')&&$(side?'hintsB':'hintsW'))return $(side?'hintsB':'hintsW').checked;
 const row=$('tvInsightWRow');if(has('hb-live')&&row&&!row.hidden&&$(side?'tvInsightB':'tvInsightW'))return $(side?'tvInsightB':'tvInsightW').checked;
 // The bot's game Online: Engine insight on the bot / on the opponent, one per player.
 const botSide=has('hb-live')&&typeof window!=='undefined'?window.foulbroodLive?.botSide?.():null;
 if(botSide===0||botSide===1){const b=$('hbInsightBot'),o=$('hbInsight');if(b&&o)return side===botSide?b.checked:o.checked}
 return null;
}
function insightSideData(s,side,players){
 if(s.use_recorded_analysis){
  const record=s.recorded_analysis?.[side],identity=record?.engine;
  const engine=identity?{name:identity.name,score_adapter:identity.adapter,connected:true}:null;
  return {engine,evaluation:record?.evaluation,thinking:false,caption:record?`Before move ${record.ply+1}`:'No recorded analysis',moveText:record?insightMoveText(record.game,record.evaluation.move,notationFollowsBoard()):'—',seconds:record?.evaluation.seconds,preview:false};
 }
 const duel=s.mode==='play'&&players.every(p=>p!=='Human');
 const engine=s.engines?.find(e=>e.id===(duel?players[side]:s.analysis_engine));
 if(duel){
  const thought=!s.reviewing&&players[side]===s.players[side]?s.engine_thoughts?.[side]:null;
  const status=s.reviewing?'History':thought?.status==='thinking'?'Thinking':thought?.status==='played'?'Played':thought?.status==='stopped'?'Paused':'Waiting';
  return {engine,evaluation:thought?.evaluation,thinking:thought?.status==='thinking',caption:status+(thought?.ply?' · Move '+thought.ply:''),moveText:botThoughtMove(s,thought),seconds:thought?.elapsed};
 }
 const memory=insightMemory(s,players),active=side===s.side&&!s.reviewing&&!!engine?.connected;
 const evaluation=active&&s.hints?s.hint:null,thinking=active&&s.insight_job==='hint';
 const seconds=thinking?s.search_elapsed:evaluation?.seconds;
 const caption=s.reviewing?'History':!engine?.connected?'No engine connected':!active?'Waiting':thinking?'Thinking':evaluation?'Suggested move':s.hints?'Ready to analyze':'Suggestions off';
 if(evaluation)memory.rows[side]={evaluation:{...evaluation},game:s.game,seconds,caption};
 // An engine player's bar on the other side's turn: what it played and its own numbers for that move (as on Online).
 const own=s.mode==='play'&&!active&&!s.reviewing&&players[side]!=='Human'&&players[side]===s.players[side]?s.engine_thoughts?.[side]:null;
 if(own&&own.status==='played'&&own.evaluation&&own.ply===s.ply)return {engine:s.engines?.find(e=>e.id===players[side])||engine,evaluation:own.evaluation,thinking:false,caption:'Played · Move '+own.ply,moveText:botThoughtMove(s,own),seconds:own.elapsed,preview:false};
 const sideOn=sideInsightSwitch(side)??s.hints; // a player's own switch keeps its last suggestion on its bar
 const previous=!active&&!s.reviewing&&engine?.connected&&sideOn?memory.rows[side]:null;
 if(previous)return {engine,evaluation:previous.evaluation,thinking:false,caption:previous.caption==='Thinking'?'Suggested move':previous.caption,moveText:insightMoveText(previous.game,previous.evaluation.move,notationFollowsBoard()),seconds:previous.seconds,preview:false};
 return {engine,evaluation,thinking,caption,moveText:insightMoveText(s.game,evaluation?.move,notationFollowsBoard()),seconds,preview:!!evaluation&&canMove()&&!!s.legal?.some(m=>m.move===evaluation.move&&m.to)};
}
function reviewThoughtFields(strip){
 if(strip.reviewFields)return strip.reviewFields;
 const summary=document.createElement('div'),heading=document.createElement('div');
 summary.className='review-thought-summary';heading.className='review-thought-heading';summary.append(heading);strip.append(summary);
 const fields={heading};
 for(const [key,label]of [['played','Played'],['preferred','Preferred']]){
  const box=document.createElement('div'),caption=document.createElement('span'),move=document.createElement('strong'),depth=document.createElement('small');
  box.className='review-thought-cell';caption.className='bot-field-label';caption.textContent=label;move.className='bot-field-value';depth.className='review-thought-depth';
  const score=createPositionScore();box.append(caption,move,score.box,depth);strip.append(box);fields[key]={box,move,score,depth};
 }
 return strip.reviewFields=fields;
}
function pendingReviewSide(s){
 const review=s.game_review,ply=review?.working_ply;
 if(review?.status!=='running'||ply<=reviewDone(review)||ply>review.total||![ply-1,ply].includes(s.ply))return null;
 const root=(s.review_game||s.game).split(';')[0],first=root.includes('~')?Number(root.split('~')[1]):0;
 return (first+ply-1)%2;
}
function renderReviewThought(strip,s,side,engine){
 const fields=reviewThoughtFields(strip),review=s.game_review;
 const pending=pendingReviewSide(s)===side;
 const available=!!(reviewDone(review)||review.points.length)||!!engine?.connected&&engine.review_supported;
 const row=(available?review.rows.find(r=>r.side===side&&r.ply===s.ply):null)||(window.reviewInGameRow?window.reviewInGameRow(s,side):null)||null; // only the move being looked at, in its own player's bar (the bot's in-game rating until it is reviewed)
 const otherTurn=(()=>{if(!s.ply)return false;const root=(s.review_game||s.game).split(';')[0],first=root.includes('~')?Number(root.split('~')[1]):0;return (first+s.ply-1)%2!==side})();
 const point=available&&s.ply===0?review.points.find(p=>p.ply===0):null;
 fields.heading.textContent=pending?`Move ${review.working_ply}\nReviewing…`:!available?'Game review unavailable':row?`Move ${row.ply}\n${row.label}`:s.ply===0?'Starting position':otherTurn?'':review.single_working===s.ply?'Reviewing…':'Not reviewed yet';
 fields.heading.classList.toggle('has-reviewed-move',!!row&&!pending);
 {const verdict=row&&!pending?({'Best move':'good','Book move':'good','No clear error':'good','Inaccuracy':'mid','Uncertain':'mid','Mistake':'poor','Blunder':'bad','Missed win':'bad'})[row.label]||'':'';fields.heading.dataset.verdict=verdict;fields.played.box.dataset.verdict=verdict;}
 {const short={'No clear error':'Fine','Not reviewed yet':'No review','Game review unavailable':'No review','Starting position':'Start','Reviewing…':'Reviewing','Book move':'Book','Missed win':'Missed win','Uncertain':'Unclear'};const parts=fields.heading.textContent.split('\n').map(t=>short[t]||t);if(parts.length===1)fields.heading.textContent=parts[0];if(parts.length===2){const top=document.createElement('small'),main=document.createElement('span');top.textContent=parts[0];main.textContent=parts[1];fields.heading.replaceChildren(top,main)}}
 { // How long each player's latest move took (when the game recorded it), where the clock sits on Local and Online:
  // this move on the bar of the player who made it, the move before on the other bar.
  const all=window.foulbroodOpenedTimes?window.foulbroodOpenedTimes(s):null,i=!s.ply?-1:otherTurn?s.ply-2:s.ply-1,t=all&&i>=0?all[i]:null;
  const bar=strip.closest('.player');let slot=bar&&bar.querySelector('.review-move-clock');
  if(bar&&!slot){slot=document.createElement('div');slot.className='review-move-clock';slot.innerHTML='<small>Move time</small><b></b>';bar.append(slot)}
  if(slot){const ok=t!=null&&t>=0&&!pending;slot.hidden=!ok;
   if(ok){const spent=t<60?(t<10?t.toFixed(1):Math.round(t))+'s':Math.floor(t/60)+':'+String(Math.round(t%60)).padStart(2,'0');slot.lastChild.textContent=spent;slot.firstChild.textContent='Move '+(i+1)+' time';slot.title='Time spent on move '+(i+1)}}
 }
 fields.heading.classList.toggle('search-activity',pending);
 fields.heading.title=row?.label==='Uncertain'?'Comparison inconclusive at this depth.':row?.label==='Missed win'?'The preferred line retains a forced win.':'';
 const game=row?botThoughtGame({game:s.review_game||s.game},row):null;
 for(const [key,move,score,depth]of [['played',row?.move,row?.score??point?.score,row?.depth??point?.depth],['preferred',row?.alternative,row?.best_score,row?.best_depth]]){
  const field=fields[key];field.move.textContent=row&&move?insightMoveText(game,move,notationFollowsBoard()):'—';field.move.title=field.move.textContent;
  updatePositionScore(field.score,{score,side:0},null,{side});field.depth.textContent=depth==null?'Depth —':'Depth '+depth;field.depth.dataset.d=depth==null?'':'D'+depth;
  const book=row?.label==='Book move';field.box.hidden=pending||((book||row?.ingame)&&key==='preferred')||(otherTurn&&!row);field.score.box.hidden=book;field.depth.hidden=book;
 }
 return !pending&&!!row&&row.ply===s.ply;
}
window.renderBotThoughts=s=>{
 const players=seatPreviewPlayers||s.players,duel=s.mode==='play'&&players?.length===2&&players.every(p=>p!=='Human');
 const visibleAll=window.insightSuggestionsVisible(s,players)&&!editorDraft,review=!!s.game_review&&s.game_review.source!=='in_game'&&!document.body.classList.contains('hb-live');
 if(!duel&&!review&&!editorDraft)insightMemory(s,players);
 $('hints').checked=window.insightSuggestionsVisible(s,players);
 $('engineInsightPanel').hidden=!!editorDraft;
 $('analysisControls').hidden=duel;
 $('hintsLabel').hidden=s.mode==='analysis';
 if(duel||review)$('hints').disabled=!!editorDraft;
 for(const id of ['insightEngineChoice','insightEngineName','engineReviewWarning','insightEngineStatus','engineInsightContent'])if(duel)$(id).hidden=true;
 $('engineInsightContent').hidden=duel;
 $('insight').hidden=true;$('insightSuggestion').hidden=true;
 // Each player's bar follows its own switch where there is one per player (Local; a watched game Online), whoever is to move.
 for(let side=0;side<2;side++){
  const color=side===0?'white':'black',strip=$(color+'Thought'),reviewStrip=$(color+'ReviewThought'),bar=$(color+'Clock').closest('.player'),source=$(color+'InsightSource');
  // Online with no game on the board (the bot not playing, nothing watched): no engine stats, as with suggestions off.
  const idle=typeof document!=='undefined'&&!!document.body?.classList?.contains('hb-live')&&!(window.foulbroodLive?.hasGame?.(s));
  const own=review||editorDraft?null:sideInsightSwitch(side),visible=!idle&&(own??visibleAll);
  strip.hidden=!visible||review;reviewStrip.hidden=!visible||!review;
  bar.classList.toggle('bot-duel',!editorDraft);bar.classList.toggle('review-insight',!editorDraft&&review);
  // Game review: the bar of the player whose move is being reviewed (the side that just moved) carries the live stripe.
  bar.classList.toggle('review-turn',!editorDraft&&!!review&&(s.ply||0)>0&&1-s.side===side);bar.classList.toggle('analysis-insight',s.mode==='analysis');
  source.hidden=!!editorDraft||duel;source.style.visibility=visible?'':'hidden';
  if(!visible){bar.classList.remove('bot-thinking');continue;}
  const data=insightSideData(s,side,players);
  source.textContent='Insight: '+(review?(s.game_review.engine||data.engine?.name||'No engine connected'):(data.engine?.connected?data.engine.name:'No engine connected'));source.title=source.textContent;
  if(review){bar.classList.toggle('bot-thinking',renderReviewThought(reviewStrip,s,side,data.engine));continue;}
  const {engine,evaluation,thinking}=data,fields=botThoughtFields(strip);
  bar.classList.toggle('bot-thinking',thinking);
  fields.move.caption.textContent=data.caption;fields.move.value.textContent=data.moveText;
  fields.move.value.title=evaluation?.move?'Suggested move: '+data.moveText:'Waiting for a suggested move';fields.move.value.disabled=!data.preview;
  fields.depth.value.textContent=evaluation?.score_status==='book'?'Book':evaluation?.depth==null?'—':String(evaluation.depth)+(evaluation.score_status==='last_complete'?' +partial':'');fields.depth.value.title=evaluation?.score_status==='last_complete'?'Completed search depth. The chosen move came from the unfinished next depth.':evaluation?.score_status==='unverified'?'The older report cannot establish a valid final depth.':'Last fully completed search depth';fields.time.value.textContent=data.seconds==null?'—':Number(data.seconds||0).toFixed(1)+'s';
  const value=positionScoreValue(evaluation,engine),forced=value===100||value===-100;
  updatePositionScore(fields.score,evaluation,engine,{side,label:'Position'}); // a forced win is shown by the number (with the move count when the engine gives one), never by a long caption
 }
};

function syncThinkingTimeSelector(s,available,reviewUnsupported){
 const select=$('analysisTime'),matchTiming=select.querySelector('option[value="-1"]');
 const busy=s.insight_job==='hint'||s.game_review?.status==='running';
 const disabled=!available||reviewUnsupported||!!s.reviewing||busy;
 if(select.disabled!==disabled)select.disabled=disabled;
 const noMatchTiming=(s.mode!=='play'&&!(typeof document!=='undefined'&&document.body?.classList?.contains('hb-live')))||!!s.game_review,noClock=s.mode==='play'&&(s.time_control==='untimed'||$('time')?.value==='untimed'); // no clock: no time strategy, so no Match timing
 if(matchTiming.disabled!==(noMatchTiming||noClock))matchTiming.disabled=noMatchTiming||noClock;
 if(matchTiming.hidden!==(noMatchTiming||noClock))matchTiming.hidden=noMatchTiming||noClock; // Local with a clock, and Online (the hivegame.com game's clocks)
 const untilStop=select.querySelector('option[value="86400000"]'),noUntil=!!s.game_review; // a review needs a time per move
 if(untilStop&&untilStop.hidden!==noUntil){untilStop.hidden=noUntil;untilStop.disabled=noUntil}
 const value=String(s.analysis_ms??2000);
 // Native menus must keep the user's pending choice between server polls.
 if(document.activeElement!==select&&select.value!==value)select.value=value;
 const title=busy?'Stop analysis before changing the thinking time.':'';
 if(select.title!==title)select.title=title;
}

// Local: Suggestions for White / for Black. The engine's suggestion shows when a chosen side is to move; the single
// Show suggestions switch stays for Analysis and Game review. Both choices are remembered.
(()=>{
 const W=$('hintsW'),B=$('hintsB');if(!W||!B)return;
 const load=k=>{try{const v=localStorage.getItem(k);return v!==null?v==='1':localStorage.getItem('foulbrood_show_suggestions')==='1'}catch(e){return false}};
 W.checked=load('foulbrood_hints_w');B.checked=load('foulbrood_hints_b');
 const save=()=>{try{localStorage.setItem('foulbrood_hints_w',W.checked?'1':'0');localStorage.setItem('foulbrood_hints_b',B.checked?'1':'0');localStorage.setItem('foulbrood_show_suggestions',W.checked||B.checked?'1':'0')}catch(e){}};
 let at=0;
 const sync=()=>{
  const s=serverState||state,local=!!s&&s.mode==='play'&&!document.body.classList.contains('hb-live')&&!s.game_review&&!enginePageOpen;
  document.body.classList.toggle('local-split',local);$('hintsWRow').hidden=!local;$('hintsBRow').hidden=!local;
  if(!local||$('hints').disabled||typeof editorDraft!=='undefined'&&editorDraft)return;
  const want=(s.side===1?B:W).checked;
  if(passiveSuggestionMode(s,seatPreviewPlayers||s.players)){if(passiveSuggestions!==want){passiveSuggestions=want;lastBoardKey='';render(s)}return}
  if(!!s.hints!==want&&Date.now()-at>1200&&!busy){at=Date.now();action({action:'hints',enabled:want,milliseconds:Number($('analysisTime').value)})}
 };
 W.onchange=B.onchange=()=>{save();at=0;sync();try{lastBoardKey='';const t=serverState||state;if(t)render(t)}catch(e){}}; // each bar shows or hides at once
 if(typeof setInterval==='function')setInterval(()=>{try{sync()}catch(e){}},400);
})();
