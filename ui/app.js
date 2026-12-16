const $=id=>document.getElementById(id), NS='http://www.w3.org/2000/svg';
let editorDraft=null,editorVersion=0,editorTool=null,serverState=null;
let pendingMove=null,pieceDrag=null,dragGhost=null,ignoreDropClick=false;
let suggestionPreviewContext=null,suggestionPreviewDismissed=false;
let state=null,selected=null,lastRevision=-1,busy=false,actionEpoch=0,lastBoardKey='',toastTimer;
let notationMode='traditional',notationCache=new Map(),notationPending=new Set(),hintNotationCache=new Map(),hintNotationPending=new Set();
const names={Q:'Queen',A:'Ant',B:'Beetle',G:'Grasshopper',S:'Spider',M:'Mosquito',L:'Ladybug',P:'Pillbug'};
const colors={Q:'#e9a411',A:'#159ed0',B:'#a38bc8',G:'#4eac42',S:'#844627',M:'#9ca1ac',L:'#d81949',P:'#4bc4bb'};
const shortMessages={"Connect every piece into one hive before analyzing.": "Connect all pieces into one hive.", "Keep the position within 100 hexes of the center.": "Keep pieces within 100 hexes of center.", "Stack levels must be consecutive, with no gaps.": "Remove gaps in the stack.", "Only Beetles and Mosquitoes can be above another piece.": "Only Beetles and Mosquitoes can stack.", "Increase the turn number to allow all the placed pieces.": "Increase the turn number for these pieces.", "The last moved piece must be on the board.": "Choose a last-moved bug on the board.", "The last moved piece must be on top of its stack.": "Choose the top bug as last moved.", "Choose a different previous hex for the last moved piece.": "Choose a different previous hex.", "Choose the previous hex of the last moved piece.": "Choose the bug’s previous hex.", "Choose a side and a turn number from 1 to 200.": "Choose a side and turn number (1–200).", "This game is still in progress. Import it once it has finished.": "Import this game after it finishes.", "Could not read this game link. Check the link, or import its PGN/JSON download instead.": "The viewer can’t open this game from its link. Try its PGN or JSON file.", "Could not reach that hivegame.com game. Try again or import its PGN/JSON file.": "Can’t reach hivegame.com right now. Try again, or open the game’s PGN file.", "Paste a saved game or enter one move per line.": "Paste a game or enter moves, one per line.", "Resume play on a human turn to make a move.": "Resume on a human turn to move.", "Only a human player can resign a game.": "Only human players can resign.", "FoulBrood is already calculating its turn.": "FoulBrood is already thinking.", "Please use a game file smaller than 150 KB.": "Choose a game file under 150 KB."};
const plainMessages={"Engine did not respond in time.": "The engine took too long to answer. Try again, or give it more thinking time.", "Engine closed unexpectedly.": "The engine stopped unexpectedly. Reconnect it on the Engine tab.", "Engine response exceeded its limit.": "The engine sent back more than the viewer can read. Try again.", "Invalid engine command.": "The viewer couldn’t talk to that engine. Reconnect it on the Engine tab.", "Choose an executable UHP engine program.": "That file isn’t a program the viewer can run. Choose the engine’s program file.", "This program did not identify itself as a UHP engine.": "That program isn’t a Hive engine the viewer understands.", "This engine did not return legal moves.": "That engine didn’t list any moves, so it can’t be used.", "Engine returned an unavailable move.": "The engine suggested a move that isn’t possible here. Try again.", "Review returned an unavailable move.": "The engine suggested a move that isn’t possible here. Try again.", "Book returned an unavailable move.": "The engine suggested a move that isn’t possible here. Try again.", "Engine returned no move.": "The engine didn’t suggest a move. Try a longer thinking time.", "Engine not found.": "That engine isn’t installed any more.", "That engine is no longer available.": "That engine isn’t installed any more.", "Engine program changed. Connect it again.": "That engine’s file has changed. Connect it again on the Engine tab.", "Arbitrary board positions can't be analyzed with this engine.": "This engine can’t analyze a set-up position. Pick another engine.", "Missing replay history.": "This file’s move list is damaged, so the game can’t be opened.", "Invalid replay history.": "This file’s move list is damaged, so the game can’t be opened.", "Invalid analytic replay data.": "This file’s move list is damaged, so the game can’t be opened.", "Broken or cyclic JSON move history.": "This file’s move list is damaged, so the game can’t be opened.", "Invalid JSON node list.": "This file’s move list is damaged, so the game can’t be opened.", "Invalid or duplicate JSON node ID.": "This file’s move list is damaged, so the game can’t be opened.", "The root or selected JSON node is missing.": "This file’s move list is damaged, so the game can’t be opened.", "Unsupported JSON root position.": "This file’s move list is damaged, so the game can’t be opened.", "Invalid JSON move.": "This file’s move list is damaged, so the game can’t be opened.", "Missing game type.": "This file doesn’t say which pieces the game uses.", "This JSON file is not valid JSON.": "This file is damaged and can’t be read.", "Unsupported analytic history version.": "This file was made by a version the viewer doesn’t support.", "Unsupported Hive JSON format; expected hive-analysis version 1.": "This file was made by a version the viewer doesn’t support.", "This reviewed-game version is not supported.": "This file was made by a version the viewer doesn’t support.", "Invalid set-up position.": "The starting position saved in this file can’t be read.", "Invalid setup move history.": "The starting position saved in this file can’t be read.", "Invalid set-up position tag.": "The starting position saved in this file can’t be read.", "Saved setup information does not match the game.": "The starting position saved in this file can’t be read.", "JSON with a custom starting position is not supported yet.": "Games that start from a custom position can’t be opened from JSON yet.", "Unsupported PGN variation or malformed comment/tag.": "This PGN has side lines or notes the viewer can’t read.", "Conflicting PGN results.": "This PGN gives two different results.", "Unrecognized PGN result.": "This PGN’s result isn’t one the viewer knows.", "Expected numbered Hive PGN moves.": "This doesn’t look like a Hive game: the moves aren’t numbered.", "The game link has no clear completion status.": "Hivegame’s page for this game doesn’t say clearly how it ended. Try its PGN file.", "The game link has an inconsistent completion status.": "Hivegame’s page for this game doesn’t say clearly how it ended. Try its PGN file.", "This finished game has no recognized result.": "Hivegame’s page for this game doesn’t say clearly how it ended. Try its PGN file.", "The game link contains incomplete move history.": "Hivegame’s page for this game has a move list the viewer can’t follow. Try its PGN file.", "The game link contains an invalid move.": "Hivegame’s page for this game has a move list the viewer can’t follow. Try its PGN file.", "The game page is too large to import.": "That game page is too big to import. Try its PGN file.", "Could not read this game link. Check the link, or import its PGN/JSON download instead.": "The viewer can’t open this game from its link. Try its PGN or JSON file.", "Could not reach that hivegame.com game. Try again or import its PGN/JSON file.": "Can’t reach hivegame.com right now. Try again, or open the game’s PGN file.", "Invalid recorded analysis.": "The analysis saved with this game is damaged, so it was left out.", "Invalid recorded position.": "The analysis saved with this game is damaged, so it was left out.", "Recorded analysis does not match the game.": "The analysis saved with this game is damaged, so it was left out.", "Invalid recorded side.": "The analysis saved with this game is damaged, so it was left out.", "Invalid recorded time.": "The analysis saved with this game is damaged, so it was left out.", "Invalid recorded engine.": "The analysis saved with this game is damaged, so it was left out.", "Invalid recorded evaluation.": "The analysis saved with this game is damaged, so it was left out.", "Invalid evaluation source.": "The analysis saved with this game is damaged, so it was left out.", "Invalid evaluation number.": "The analysis saved with this game is damaged, so it was left out.", "Invalid forced result.": "The analysis saved with this game is damaged, so it was left out.", "Invalid score provenance.": "The analysis saved with this game is damaged, so it was left out.", "Invalid search completion flag.": "The analysis saved with this game is damaged, so it was left out.", "Invalid evaluated move.": "The analysis saved with this game is damaged, so it was left out.", "Invalid review data": "The saved review is damaged.", "Saved in-game analysis contains an unavailable move.": "The saved review doesn’t match this game’s moves.", "Saved review contains an unavailable move.": "The saved review doesn’t match this game’s moves.", "Saved review contains an unavailable reply.": "The saved review doesn’t match this game’s moves.", "The analytic translator could not read this history.": "The viewer couldn’t convert these moves to analytic notation.", "This move needs more notation detail.": "That move could mean more than one thing. Write it out in full.", "Invalid history move.": "That move isn’t in this game.", "Unknown history direction.": "That move isn’t in this game.", "Unknown mode.": "The viewer didn’t understand that. Reload the page and try again.", "Unknown endpoint.": "The viewer didn’t understand that. Reload the page and try again.", "Unknown action.": "The viewer didn’t understand that. Reload the page and try again.", "Unknown bot action.": "The viewer didn’t understand that. Reload the page and try again.", "Unknown history action.": "The viewer didn’t understand that. Reload the page and try again.", "Invalid analysis duration.": "Choose a thinking time from the list.", "Invalid placed bug.": "That arrangement of pieces isn’t possible in Hive.", "Invalid piece arrangement.": "That arrangement of pieces isn’t possible in Hive.", "Invalid piece.": "That arrangement of pieces isn’t possible in Hive.", "Invalid stack.": "That arrangement of pieces isn’t possible in Hive.", "Position text is too large.": "That’s too much text to load. Paste one game at a time.", "Analysis has no clock.": "There’s no clock on the Analysis board.", "Expected an unnumbered piece.": "That move isn’t written in a way the viewer can read.", "Missing closing parenthesis.": "That move isn’t written in a way the viewer can read.", "Invalid contact locator.": "That move isn’t written in a way the viewer can read.", "Invalid piece reference.": "That move isn’t written in a way the viewer can read.", "Unknown positional qualifier.": "That move isn’t written in a way the viewer can read.", "Unexpected trailing notation.": "That move isn’t written in a way the viewer can read.", "No unique contact/reference description yet.": "That move isn’t written in a way the viewer can read.", "No legal pass exists in this position.": "There’s no pass available in this position."};
function plainMessage(text){if(typeof text!=='string')return text;if(shortMessages[text])return shortMessages[text];if(plainMessages[text])return plainMessages[text];let m;
 if(m=text.match(/^Import stopped at move (\d+) \((.*?)\): (.*)$/))return `Couldn’t read move ${m[1]} (${m[2]}). ${plainMessage(m[3])}`;
 if(m=text.match(/^Unsupported game type: (.*)$/))return `This game uses a piece set the viewer doesn’t support (${m[1]}).`;
 if(m=text.match(/^Unsupported PGN move: (.*)$/))return `The viewer can’t read this move: ${m[1]}`;
 if(/^Expected /.test(text))return 'That move isn’t written in a way the viewer can read.';
 return text;}
window.plainMessage=plainMessage;
function toast(text){$('toast').dataset.message=text;$('toast').dataset.bot='';text=plainMessage(text);text=text.replace(/^Place the (White|Black) Queen, or choose an earlier turn number\.$/,'Place the $1 Queen or lower the turn number.').replace(/^(\w+) is duplicated or unavailable in this game type\.$/,'$1 is duplicated or unavailable.');$('toast').textContent=text;$('toast').hidden=false;clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('toast').hidden=true,6000)}
async function action(payload){if(busy)return;busy=true;actionEpoch++;try{const r=await fetch('/api/action',{method:'POST',headers:{'Content-Type':'application/json','X-Board-Token':window.BOARD_TOKEN},body:JSON.stringify(payload)});const data=await r.json();if(!r.ok)throw Error(data.error);if(data.review_confirmation){busy=false;confirmViewerAction(['load','load_link','review_load','open_analysis'].includes(payload.action)?'Replace game and history?':'Replace review results?',data.review_confirmation,'Continue',{...payload,confirm_review_clear:true});return;}if(payload.action==='setup_position')editorDraft=null;if(payload.action==='new'){seatPreviewPlayers=null;suggestionPreviewContext=null;suggestionPreviewDismissed=false;pendingMove=null;selected=null;pieceDrag=null;removeDragGhost();lastBoardKey='';centerBoardOrigin();}render(data);if(['reset_play','new'].includes(payload.action)&&data.mode==='play'&&!data.hints){let on=false;try{on=localStorage.getItem('foulbrood_show_suggestions')==='1'}catch(e){}if(on)setTimeout(()=>action({action:'hints',enabled:true,milliseconds:Number($('analysisTime').value)}),0)}/* Show suggestions stays as the user left it */return data}catch(e){toast(e.message)}finally{busy=false}}
let autoPassKey='';
function canMove(){return !editorDraft&&state&&!state.game_review&&!state.reviewing&&(state.mode==='analysis'||state.running&&state.players[state.side]==='Human')&&state.timeout_side===null&&state.resigned_side==null&&!['Draw','WhiteWins','BlackWins'].includes(state.state)}
function node(tag,attrs={},text){const n=document.createElementNS(NS,tag);for(const [k,v]of Object.entries(attrs))n.setAttribute(k,v);if(text!==undefined)n.textContent=text;return n}
let boardRotation=0,boardMirrored=false,analysisFollowsBoard=false;
function orientHex(q,r,turns=boardRotation,mirror=boardMirrored){for(let i=0;i<turns;i++)[q,r]=[-r,q+r];return mirror?[-q-r,r]:[q,r]}
function orientMove(text,turns=boardRotation,mirror=boardMirrored){
 const parts=text.trim().split(/\s+/);if(parts.length!==2)return text;
 const m=parts[1].match(/^([-\/\\]?)([wb][QABGSLMP][123]?)([-\/\\]?)$/);if(!m||(!m[1]&&!m[3]))return text;
 const forms=['@-','@\\','/@','-@','\\@','@/'],key=m[1]+'@'+m[3],i=forms.indexOf(key);if(i<0)return text;
 const dirs=[[1,0],[0,1],[-1,1],[-1,0],[0,-1],[1,-1]],v=orientHex(...dirs[i],turns,mirror),j=dirs.findIndex(d=>d[0]===v[0]&&d[1]===v[1]);
 return parts[0]+' '+forms[j].replace('@',m[2]);
}
function orientSetupRoot(root){if(!root.includes('~'))return root;const f=root.split('~');f[3]=f[3].split(',').filter(Boolean).map(entry=>{const p=entry.split(':'),h=orientHex(Number(p[1]),Number(p[2]));return [p[0],...h,p[3]].join(':')}).join(',');if(f[4]){const p=f[4].split(':'),h=orientHex(Number(p[1]),Number(p[2]));f[4]=[p[0],...h].join(':')}return f.join('~')}
function notationFollowsBoard(){return notationMode==='traditional'&&(state?.mode==='play'||analysisFollowsBoard)}
function shownMove(text){return notationFollowsBoard()?orientMove(text):text}
function shownGame(game){const p=game.split(';');if(notationFollowsBoard())p[0]=orientSetupRoot(p[0]);return p.slice(0,3).concat(p.slice(3).map(shownMove)).join(';')}
function xy(q,r){[q,r]=orientHex(q,r);return [Math.sqrt(3)*40*(q+r/2),60*r]}
function hex(x,y,r=38){return Array.from({length:6},(_,i)=>{const a=(30+60*i)*Math.PI/180;return `${x+r*Math.cos(a)},${y+r*Math.sin(a)}`}).join(' ')}
function artwork(id,x,y){ // thick rounded tile (side, face, bevel) with the bug on top; colours in style.css (--fb-*)
 const c=id[0]==='b'?'b':'w',g=node('g',{class:'piece-art'}),tp=window.fbTilePath;
 g.append(node('path',{class:'tile-side '+c,d:tp(x,y+4.5,38,6),'stroke-width':1}));
 g.append(node('path',{class:'tile-face '+c,d:tp(x,y,38,6),'stroke-width':1.2}));
 g.append(node('path',{class:'tile-bevel',d:tp(x,y,35.6,5),'stroke-width':2}));
 const insect=node('g',{class:'insect-art '+c,transform:`translate(${x} ${y})`,fill:colors[id[1]],stroke:colors[id[1]],'stroke-width':2.1,'stroke-linecap':'round','stroke-linejoin':'round','pointer-events':'none'});
 insect.innerHTML=window.hiveInsects[id[1]];g.append(insect);
 const count=Number(id.slice(2))||0;for(let i=0;i<count;i++)g.append(node('circle',{class:'piece-dot',cx:x+29,cy:y+(i-(count-1)/2)*5.5,r:2,fill:colors[id[1]],stroke:'none'}));return g;
}
function reserveActionPiece(id){
 if(editorDraft||!id||!state?.reserve?.includes(id))return id;
 return state.legal.find(m=>m.piece?.slice(0,2)===id.slice(0,2)&&state.reserve.includes(m.piece))?.piece||id;
}
function pick(id){id=reserveActionPiece(id);if(pendingMove||pieceDrag)return;const next=canMove()&&state.legal.some(m=>m.piece===id)?id:null;if(next===selected)return;selected=next;lastBoardKey='';renderBoard()}
function play(move){if(canMove())action({action:'move',move})}
let expandedStack=null,stackInspection=null;
function showStack(stack,anchor){
 hideStack();const board=$('board'),saved=board.getAttribute('viewBox');
 const values=saved?.split(/\s+/).map(Number);if(!values||values.length!==4||!values.every(Number.isFinite))return;
 const [vx,vy,vw,vh]=values,[x,y]=xy(stack[0].q,stack[0].r),top=y-(stack.length-1)*78-45;
 stackInspection={viewBox:saved,game:state.game};expandedStack=anchor;anchor.classList.add('expanded');
 const left=Math.min(vx,x-55),right=Math.max(vx+vw,x+55),bottom=Math.max(vy+vh,y+55),upper=Math.min(vy,top);
 const padding=(bottom-upper)*.12;
 board.setAttribute('viewBox',`${left} ${upper-padding} ${right-left} ${bottom-upper+padding*2}`);resizeBoardBackground();
}
function hideStack(){
 if(expandedStack)expandedStack.classList.remove('expanded');expandedStack=null;
 if(stackInspection){const saved=stackInspection;stackInspection=null;$('board').setAttribute('viewBox',saved.viewBox);resizeBoardBackground();}
}
window.addEventListener('pointerup',e=>{if(e.button===2&&stackInspection){hideStack();lastBoardKey='';renderBoard()}},true);
window.addEventListener('pointercancel',()=>hideStack());
window.addEventListener('blur',()=>hideStack());
// Reviews stay in memory; leaving/reloading the viewer would lose this work.
// After Quit (window.foulbroodClosed) there is nothing left to lose: closing the tab asks nothing.
window.addEventListener('beforeunload',e=>{if(!window.foulbroodClosed&&serverState?.review_work_available){e.preventDefault();e.returnValue=''}});
// A repeating SVG tile paints the lattice without allocating board cells.
const SETUP_LIMIT=100;
let setupOutlineCache=new Map();
function setupOutline(){
 const key=boardRotation+','+boardMirrored;if(setupOutlineCache.has(key))return setupOutlineCache.get(key);
 const edges=new Map(),vertices=[[1,1],[0,2],[-1,1],[-1,-1],[0,-2],[1,-1]],dirs=[[1,0],[0,1],[-1,1],[-1,0],[0,-1],[1,-1]];
 const cell=(q,r)=>{for(let d=0;d<6;d++){const [dq,dr]=dirs[d];if(Math.abs(q+dq)<=SETUP_LIMIT&&Math.abs(r+dr)<=SETUP_LIMIT)continue;const a=vertices[(d+5)%6],b=vertices[d];edges.set([2*q+r+a[0],3*r+a[1]].join(','),[2*q+r+b[0],3*r+b[1]]);}};
 for(let n=-SETUP_LIMIT;n<=SETUP_LIMIT;n++){cell(n,-SETUP_LIMIT);cell(n,SETUP_LIMIT);if(Math.abs(n)!==SETUP_LIMIT){cell(-SETUP_LIMIT,n);cell(SETUP_LIMIT,n);}}
 const start=edges.keys().next().value;let keyPoint=start,path='';
 do{const [x,y]=keyPoint.split(',').map(Number),p=xy((x-y/3)/2,y/3);path+=(path?'L':'M')+p.join(',');keyPoint=edges.get(keyPoint).join(',');}while(keyPoint!==start);
 path+='Z';setupOutlineCache.set(key,path);return path;
}
function boardBackground(board){
 const defs=node('defs'),width=Math.sqrt(3)*40;
 const pattern=node('pattern',{id:'board-lattice',patternUnits:'userSpaceOnUse',width,height:120});
 for(const [x,y]of [[0,0],[width,0],[width/2,60],[0,120],[width,120]])pattern.append(node('polygon',{points:hex(x,y),class:'board-grid-line'}));
 defs.append(pattern);
 const layer=node('g',{id:'board-background','pointer-events':'none','aria-hidden':'true'});
 if(editorDraft){const clip=node('clipPath',{id:'setup-grid-clip',clipPathUnits:'userSpaceOnUse'});clip.append(node('path',{d:setupOutline()}));defs.append(clip);layer.setAttribute('clip-path','url(#setup-grid-clip)');}
 layer.append(node('rect',{id:'board-grid-fill',fill:'url(#board-lattice)'}));
 board.append(defs,layer);
 if(editorDraft){board.append(node('path',{d:setupOutline(),class:'setup-boundary','pointer-events':'none'}));board.append(node('path',{d:'M -7 0 H 7 M 0 -7 V 7',class:'setup-center','pointer-events':'none'}));}
}
function resizeBoardBackground(){
 if(!boardFrame)return;const board=$('board'),box=board.getBoundingClientRect();
 if(!box.width||!box.height)return;
 const viewBox=board.getAttribute('viewBox');if(!viewBox)return;
 const values=viewBox.trim().split(/\s+/).map(Number);
 if(values.length!==4||!values.every(Number.isFinite)||values[2]<=0||values[3]<=0)return;
 const [vx,vy,w,h]=values,scale=Math.min(box.width/w,box.height/h),vw=box.width/scale,vh=box.height/scale;
 for(const id of ['board-grid-fill','board-patina-fill']){const rect=$(id);if(rect)for(const [k,v]of Object.entries({x:vx+w/2-vw/2-1,y:vy+h/2-vh/2-1,width:vw+2,height:vh+2}))rect.setAttribute(k,v);}
}
function renderBoard(){if(!state)return;if(stackInspection&&stackInspection.game===state.game)return;const thought=state.engine_thoughts?.[state.side];const thoughtKey=thought&&[thought.engine,thought.ply,thought.status,thought.evaluation?.move,thought.evaluation?.depth,thought.evaluation?.score,thought.evaluation?.engine_score,thought.evaluation?.engine_forced_winner];const key=JSON.stringify([state.revision,editorVersion,selected,pendingMove?.move,state.hints,globalThis.insightSuggestionsVisible?.(state),state.hint,state.job,state.parallel_insight_allowed,state.reviewing,state.players,thoughtKey,canMove()]);if(key===lastBoardKey)return;lastBoardKey=key;
 hideStack();
 const board=$('board');board.replaceChildren();
 const eligible=canMove()&&!pendingMove?state.legal.filter(m=>m.piece===selected):[];let displayed=state.pieces;if(pendingMove){displayed=state.pieces.filter(p=>p.id!==pendingMove.piece);const level=displayed.filter(p=>p.q===pendingMove.to[0]&&p.r===pendingMove.to[1]).length;displayed=displayed.concat({id:pendingMove.piece,q:pendingMove.to[0],r:pendingMove.to[1],level})}const byCell=new Map();for(const p of displayed){const k=`${p.q},${p.r}`;if(!byCell.has(k))byCell.set(k,[]);byCell.get(k).push(p)}
 const cells=new Map();const add=(q,r)=>cells.set(`${q},${r}`,[q,r]);if(!state.pieces.length)add(0,0);if(state.last_move?.from)add(...state.last_move.from);for(const p of state.pieces){add(p.q,p.r);for(const [a,b]of [[1,0],[1,-1],[0,-1],[-1,0],[-1,1],[0,1]])add(p.q+a,p.r+b)}for(const m of eligible)if(m.to)add(...m.to);
 const points=[...cells.values()].map(p=>xy(...p));let minX=Math.min(...points.map(p=>p[0]))-70,maxX=Math.max(...points.map(p=>p[0]))+70,minY=Math.min(...points.map(p=>p[1]))-85,maxY=Math.max(...points.map(p=>p[1]))+85;
 for(const stack of byCell.values())if(stack.length>1)minY=Math.min(minY,xy(stack[0].q,stack[0].r)[1]-(stack.length-1)*10-55);
 const w=Math.max(480,maxX-minX),h=Math.max(340,maxY-minY),frame={x:(minX+maxX)/2,y:(minY+maxY)/2,w,h};updateAutoFit(frame,JSON.stringify([state.game,boardRotation,boardMirrored,editorVersion,!!editorDraft,state.mode]));if(!boardFrame)boardFrame=frame;applyBoardView();
 boardBackground(board);resizeBoardBackground();
 if(!state.pieces.length&&!editorDraft&&!pendingMove){board.append(node('path',{d:window.fbTilePath(0,0,38,6),class:'first-move-ripple','pointer-events':'none'}),node('path',{d:window.fbTilePath(0,0,37,6),class:'first-move-hex','pointer-events':'none'}));}
 for(const stack of [...byCell.values()].sort((a,b)=>a.length-b.length)){stack.sort((a,b)=>a.level-b.level);const p=stack[stack.length-1];let [x,y]=xy(p.q,p.r);const black=p.id[0]==='b';const g=node('g',{class:`tile ${selected===p.id?'selected':''}`,'data-piece':p.id,tabindex:0,role:'button','aria-label':`${black?'Black':'White'} ${names[p.id[1]]} ${p.id.slice(2)}, stack ${stack.map(s=>s.id).join(', ')}`});
  for(let level=0;level<stack.length;level++){
   const layer=node('g',{class:'stack-piece'+(pendingMove?.piece===stack[level].id?' pending-move':'')+(state.last_move?.piece===stack[level].id?' last-moved-piece':''),'data-piece':stack[level].id,style:`--rest:${-level*10}px;--raised:${-level*78}px;--hint-color:${hintColor(state.side)}`});
   layer.append(artwork(stack[level].id,x,y));
   if(level===stack.length-1){
    layer.append(node('path',{d:window.fbTilePath(x,y+2.25,40.25,7),class:'selection-ring',fill:'none','pointer-events':'none'}));

    if(state.last_move?.piece===p.id){ // pink outline hugging the rounded tile (face and edge); a placement also gets a dashed ring on the rim, clear of the bug
     layer.append(node('path',{d:window.fbTilePath(x,y+2.25,40.25,7),fill:'none',stroke:lastMoveColor(),'stroke-width':3.5,'pointer-events':'none',class:'last-moved'+(state.last_move.line?' line-mark':'')}));
     if(!state.last_move.from)layer.append(node('path',{d:window.fbTilePath(x,y+2.25,33.6,5),fill:'none',stroke:lastMoveColor(),'stroke-width':2,'stroke-dasharray':'5 4','pointer-events':'none',class:'last-moved last-moved-inner'+(state.last_move.line?' line-mark':'')}));}
   }
   g.append(layer);
  }
  if(stack.length>1){
   g.append(node('rect',{x:x-36,y:y-(stack.length-1)*78-40,width:72,height:(stack.length-1)*78+80,fill:'transparent',class:'stack-hit-area'}));
   g.oncontextmenu=e=>e.preventDefault();g.onpointerdown=e=>{if(e.button===2){e.preventDefault();showStack(stack,g)}};
  }
  if(stack.length===1)g.append(node('title',{},stack.map(s=>s.id).join(' → ')+' (bottom to top)'+(state.last_move?.piece===p.id?' · Last moved':'')));g.onkeydown=e=>{if(e.key==='Escape')cancelPendingMove()};board.append(g)
 }
 if(state.last_move?.from){const [x,y]=xy(...state.last_move.from);board.append(node('path',{d:window.fbTilePath(x,y+2.25,39,7),fill:'none',stroke:lastMoveColor(),'stroke-width':2.5,'stroke-dasharray':'6 5','pointer-events':'none',class:'last-origin'+(state.last_move.line?' line-mark':'')}))}
 const destinations=new Map();for(const m of eligible)if(m.to)destinations.set(m.to.join(','),m);
 for(const m of destinations.values()){const [x,y]=xy(...m.to);const g=node('g',{class:'destination',role:'button',tabindex:0,'aria-label':`Play ${m.move}${m.actor?' using '+m.actor:''}`});g.append(node('path',{d:window.fbTilePath(x,y,35.5,6)}));g.append(node('title',{},m.move+(m.actor?' · lifted by '+m.actor:'')));g.style.pointerEvents='none';board.append(g)}
 for(const [side,id]of [['w','whiteReserve'],['b','blackReserve']]){const div=$(id);div.replaceChildren();
  // Every piece keeps its own place in the row: a piece that is on the board (or being placed) leaves a gap,
  // so the others never slide sideways under the pointer.
  const kit=(state.game||'').split(';')[0].split('~')[0].split('+')[1]||'',slots=['Q','S1','S2','B1','B2','G1','G2','G3','A1','A2','A3',...['M','L','P'].filter(x=>kit.includes(x))].map(x=>side+x);
  for(const x of state.reserve)if(x[0]===side&&!slots.includes(x))slots.push(x);
  for(const p of slots){if(!state.reserve.includes(p)||p===pendingMove?.piece){const gap=document.createElement('button');gap.className='reserve-gap'+(side==='b'?' black-tile':'');gap.disabled=true;gap.tabIndex=-1;gap.setAttribute('aria-hidden','true');div.append(gap);continue}const b=document.createElement('button');b.dataset.piece=p;b.title=`${side==='w'?'White':'Black'} ${names[p[1]]} ${p.slice(2)}`;b.setAttribute('aria-label',b.title);const svg=node('svg',{viewBox:'-40 -40 84 87','aria-hidden':'true'});svg.append(artwork(p,0,0));svg.append(node('polygon',{points:hex(0,0,39),class:'selection-ring',fill:'none'}));b.append(svg);b.className=(side==='b'?'black-tile ':'')+(selected===p?'selected':'');b.disabled=!editorDraft&&(!canMove()||!state.legal.some(m=>m.piece===reserveActionPiece(p)));b.ondragstart=e=>e.preventDefault();div.append(b)}}
 renderSuggestionTrail(board,state,pendingMove);
 renderOpponentInsight(board,state);
 renderRecordedInsight(board,state);
}
function renderRecordedInsight(board,s){
 if(!s.use_recorded_analysis)return;
 const record=s.recorded_analysis?.find(r=>r?.ply===s.ply);
 if(!record)return;
 const thoughts=[null,null];thoughts[record.side]={status:'thinking',ply:s.ply+1,evaluation:record.evaluation};
 renderOpponentInsight(board,{...s,mode:'play',job:'computer',reviewing:false,players:['recorded','recorded'],engine_thoughts:thoughts},s);
}
// Last-move marks: pink for a move really played; a step of the engine's line uses the mover's engine colour (gold White, blue Black).
function lastMoveColor(){const m=state?.last_move;return m?.line?hintColor(String(m.piece||'')[0]==='b'?1:0):'#d83c8c'}
function hintColor(side){return side===1?'#83bde6':'#d5b675'}
function drawMovePreview(layer,o){ // one look for every engine preview (analysis hint, opponent/engine thinking, HotFrass, review): gold for White, blue for Black
 const tp=window.fbTilePath,[x,y]=o.to;layer.classList.add('move-preview');layer.style.setProperty('--mp',o.color);
 if(o.from){const [sx,sy]=o.from;layer.append(node('path',{class:'mp-from',d:tp(sx,sy+2.25,39,7)}));
  const dx=x-sx,dy=y-sy,L=Math.hypot(dx,dy);
  if(L>50){const ux=dx/L,uy=dy/L,a=[sx+ux*30,sy+uy*30],t=[x-ux*39,y-uy*39],b=[t[0]-ux*13,t[1]-uy*13],w=7.5;
   const line=`M${a[0].toFixed(1)} ${a[1].toFixed(1)}L${b[0].toFixed(1)} ${b[1].toFixed(1)}`,head=`M${t[0].toFixed(1)} ${t[1].toFixed(1)}L${(b[0]-uy*w).toFixed(1)} ${(b[1]+ux*w).toFixed(1)}L${(b[0]+uy*w).toFixed(1)} ${(b[1]-ux*w).toFixed(1)}Z`;
   layer.append(node('path',{class:'mp-shadow',d:line+head}),node('path',{class:'mp-arrow',d:line}),node('path',{class:'mp-head',d:head}))}}
 if(o.piece){const ghost=node('g',{opacity:o.ghost??.62,class:'mp-ghost'});ghost.append(artwork(o.piece,x,y));layer.append(ghost)}
 layer.append(node('path',{class:'mp-glow',d:tp(x,y+2.25,40.25,7)}),node('path',{class:'mp-to',d:tp(x,y+2.25,40.25,7)}));
 return layer;
}
function renderSuggestionTrail(board,s,move){
 if(!move?.suggestion||!move.to)return;
 const color=hintColor(s.side);
 const layer=node('g',{class:'suggestion-trail','pointer-events':'none','aria-label':'Suggested move origin and destination'});
 const [x,baseY]=xy(...move.to),height=s.pieces.filter(p=>p.id!==move.piece&&p.q===move.to[0]&&p.r===move.to[1]).length,y=baseY-height*10;
 const source=s.pieces.find(p=>p.id===move.piece),from=source?[xy(source.q,source.r)[0],xy(source.q,source.r)[1]-source.level*10]:null;
 drawMovePreview(layer,{color,from,to:[x,y]});
 board.append(layer);
}
function selectedPlayerThought(s){
 if(s.mode!=='play'||s.job!=='computer'||s.reviewing||!s.hints)return null;
 const player=s.players?.[s.side],selected=s.analysis_engine;
 const a=s.engines?.find(e=>e.id===player),b=s.engines?.find(e=>e.id===selected);
 if(!player||!selected||(player!==selected&&(!a?.path||a.path!==b?.path)))return null;
 const thought=s.engine_thoughts?.[s.side];
 return thought?.status==='thinking'&&thought.ply===s.ply+1?thought:null;
}
function renderOpponentInsight(board,s,visibilityState=s){
 if(globalThis.insightSuggestionsVisible?.(visibilityState)===false)return;
 if(s.mode!=='play'||s.job!=='computer'||s.reviewing||editorDraft)return;
 const duel=s.players?.every(p=>p!=='Human');
 const thought=s.engine_thoughts?.[s.side];
 const ownThought=selectedPlayerThought(s);
 if(duel?(thought?.status!=='thinking'||thought.ply!==s.ply+1):(!ownThought&&(!s.parallel_insight_allowed||!s.hints)))return;
 const evaluation=duel?thought.evaluation:ownThought?ownThought.evaluation:s.hint;
 const move=s.legal.find(m=>m.move===evaluation?.move&&m.to);if(!move)return;
 const [x,baseY]=xy(...move.to),height=s.pieces.filter(p=>p.q===move.to[0]&&p.r===move.to[1]&&p.id!==move.piece).length,y=baseY-height*10;
 const layer=node('g',{class:'opponent-insight-preview','pointer-events':'none','aria-label':duel?`${s.side===0?'White':'Black'} engine thinking preview`:'Analysis suggestion for the opponent',style:`--preview-blue:${hintColor(s.side)}`});
 const source=s.pieces.find(p=>p.id===move.piece),from=source?[xy(source.q,source.r)[0],xy(source.q,source.r)[1]-source.level*10]:null;
 drawMovePreview(layer,{color:hintColor(s.side),from,to:[x,y],piece:move.piece,ghost:.66});board.append(layer);
}
function timeText(t){if(t==null)return '∞';const v=Math.max(0,Math.ceil(t));return `${Math.floor(v/60).toString().padStart(2,'0')}:${(v%60).toString().padStart(2,'0')}`}
function playerClockStatus(s,side){
 if(s.mode==='play'&&s.time_control==='untimed')return 'No clock';
 if(s.mode!=='play'||s.play_finished||s.timeout_side!=null||s.resigned_side!=null||['WhiteWins','BlackWins','Draw'].includes(s.completed_state||s.state))return 'Clock';
 if(side!==(s.live_side??s.side))return 'Clock';
 if(!s.running)return 'Paused';
 return s.reviewing?'Live turn':'To move';
}
let seatPreviewPlayers=null;
function arrangePlayerSeats(s){
 const arena=document.querySelector('.arena');
 const players=seatPreviewPlayers||s.players;
 const bottom=s.mode==='play'&&players[0]!=='Human'&&players[1]==='Human'?'black':'white';
 if(arena.dataset.bottomSide===bottom)return;
 const top=bottom==='black'?'white':'black',board=arena.querySelector('.board-wrap');
 arena.insertBefore(arena.querySelector('.player.'+top),board);
 arena.insertBefore($(top+'Reserve'),board);
 arena.insertBefore($(bottom+'Reserve'),board.nextSibling);
 arena.insertBefore(arena.querySelector('.player.'+bottom),$(bottom+'Reserve').nextSibling);
 arena.dataset.bottomSide=bottom;
}
function gameSettingsLocked(s){return s.mode==='play'&&!s.play_finished&&s.timeout_side==null&&s.resigned_side==null&&!['Draw','WhiteWins','BlackWins'].includes((s.live_game||s.game).split(';')[1])&&(s.running||(s.review_total??s.ply)>0)}
function restoreSuggestions(s){ // Show suggestions as it was left last time (once per launch)
 if(restoreSuggestions.done||!s||s.hints===undefined||$('hints').disabled)return;restoreSuggestions.done=true;
 let on=false;try{on=localStorage.getItem('foulbrood_show_suggestions')==='1'}catch(e){}
 if(on&&!s.hints)setTimeout(()=>action({action:'hints',enabled:true,milliseconds:Number($('analysisTime').value)}),300);
}
function syncGameSettings(s){
 try{restoreSuggestions(s)}catch(e){}
 const locked=gameSettingsLocked(s);
 for(const id of ['whitePlayer','blackPlayer','time','variant']){$(id).disabled=locked;$(id).title=locked?'Clear the game to change game settings.':'';}
 if(!locked&&!syncGameSettings.seeded&&Array.isArray(s.players)&&($('blackPlayer').options?.length||0)>1){syncGameSettings.seeded=true; // first view: the choices the board opened with
  const pick=(id,v)=>{if([...$(id).options].some(o=>o.value===v))$(id).value=v};pick('whitePlayer',s.players[0]);pick('blackPlayer',s.players[1]);pick('time',s.time_control);pick('variant',(s.live_game||s.game).split(';')[0]);$('time').onchange()}
 if(locked){seatPreviewPlayers=null;$('whitePlayer').value=s.players[0];$('blackPlayer').value=s.players[1];$('time').value=s.time_control;$('variant').value=(s.live_game||s.game).split(';')[0];$('time').onchange();}
}
// Release aliases also cover a server started before the registry migration.
function normalizeEngineNames(s){
 for(const e of s.engines||[]){
  if(e.path==='/Applications/FoulBrood.app/Contents/Resources/target/release/foulbrood')e.name='Foulbrood Legacy (bundled)';
  else if(/\/Engines\/FoulBrood-Pillbug-test\/foulbrood$/.test(e.path||''))e.name='Foulbrood 2.0';
 }
 // The built-in engines always come first, in every list of engines (stable: the rest keep their order).
 if(Array.isArray(s?.engines)){const built=e=>/^FoulBrood Engine( v\d+\.\d+)?( Book)?$/.test(e.name||'')?0:1;s.engines.sort((a,b)=>built(a)-built(b))}
}
// A game starts level: the starting position and the first move are shown at evaluation 0 in a review,
// whatever the engine reported for a nearly empty board.
function zeroOpening(s){const r=s?.game_review;if(!r)return;for(const p of r.points||[])if(p.ply<=1&&p.score!=null)p.score=0;for(const row of r.rows||[])if(row.ply===1){if(row.score!=null)row.score=0;if(row.best_score!=null)row.best_score=0;if(row.symbol){row.symbol='';row.label='No clear error'}}}
// Move grades: how much the played move gave up against the engine's choice, from the mover's side.
// In a close game the cut-offs are the engine's raw 60 / 150 / 300 (inaccuracy / mistake / blunder); the further the
// position is already decided, the less the same raw drop counts (losses are measured on 100*tanh(score/600)).
// Staying inside a forced win or a forced loss is not an error; a small gap between searches of unequal depth is unclear.
function gradeReviewMove(best,played,bestDepth,playedDepth){
 const mate=x=>Math.abs(x)>99000,v=x=>mate(x)?Math.sign(x)*100:Math.max(-99,Math.min(99,100*Math.tanh(x/600)));
 if(best==null||played==null)return ['Uncertain',''];
 if(mate(best)&&mate(played)&&Math.sign(best)===Math.sign(played))return ['No clear error',''];
 const vb=v(best),vp=v(played),loss=Math.max(0,vb-vp);
 if(best>99000&&vp<90)return ['Missed win','∅'];
 const uneven=bestDepth!=null&&playedDepth!=null&&bestDepth!==playedDepth&&!mate(best)&&!mate(played);
 if(loss>=46)return ['Blunder','??'];
 if(loss>=24)return ['Mistake','?'];
 if(loss>=9.9)return uneven?['Uncertain','']:['Inaccuracy','?!']; // raw 60 in a close game is 100*tanh(0.1) = 9.97
 return ['No clear error',''];
}
function regradeReview(s){const r=s?.game_review;if(!r)return;for(const row of r.rows||[]){
 if(row.label==='Book move'||row.label==='Best move'||(row.alternative&&row.alternative===row.move))continue;
 if(row.score==null||row.best_score==null)continue;
 if(row.label==='Uncertain'&&((row.depth||0)<3||(row.best_depth||0)<3))continue; // too shallow to grade
 const sign=row.side===0?1:-1,[label,symbol]=gradeReviewMove(row.best_score*sign,row.score*sign,row.best_depth,row.depth);row.label=label;row.symbol=symbol}}
// The board's highlighter button: fades every piece but the last move (always marked in pink) and the engine's choice for it (always shown).
// Each section (Local, Online, Position, Game review) keeps its own setting, for every board state, until switched off.
function highlightSection(s=state){return document.body.classList.contains('hb-live')?'online':s?.mode==='play'?'local':s?.game_review?'review':'position'}
// Highlighter starts off on every install and restart; it only lasts while this viewer window is open.
function highlightsOn(s=state){try{return sessionStorage.getItem('foulbrood_highlight_'+highlightSection(s))==='1'}catch(e){return false}}
function setHighlights(on,s=state){try{sessionStorage.setItem('foulbrood_highlight_'+highlightSection(s),on?'1':'0')}catch(e){}}
let lastHighlightKey='';
// A new app version ships a different FoulBrood engine: ask once per start whether it becomes the built-in engine.
let engineUpdateAsked=false;
function askEngineUpdate(s){if(!s?.engine_update||engineUpdateAsked||busy||$('resignDialog').open)return;engineUpdateAsked=true;
 confirmViewerAction('New FoulBrood engine','This version of FoulBrood will become the new built-in engine.','OK',{action:'engine_update_accept'},{plain:true,anyGame:true,onCancel:()=>action({action:'engine_update_decline'})})}
function render(s){setTimeout(()=>askEngineUpdate(s),0);{const k=highlightSection(s)+(highlightsOn(s)?'1':'0');if(k!==lastHighlightKey){lastHighlightKey=k;lastBoardKey=''}}normalizeEngineNames(s);zeroOpening(s);regradeReview(s);window.observeHumanTurn?.(s);serverState=s;const playerThought=selectedPlayerThought(s);if(playerThought)s={...s,hint:playerThought.evaluation,insight_job:'hint',search_elapsed:playerThought.elapsed,search_finished:false,showing_player_thought:true};if(editorDraft&&s.mode==='analysis'){s={...s,pieces:editorDraft.pieces,reserve:setupInventory().filter(p=>!editorDraft.pieces.some(x=>x.id===p)),side:editorDraft.side,legal:[],hint:null,job:null,last_move:editorDraft.last&&(editorDraft.last.from||editorDraft.last.kind==='placed')?{...editorDraft.last,to:(()=>{const p=editorDraft.pieces.find(p=>p.id===editorDraft.last.piece);return p?[p.q,p.r]:null})()}:null};}const changed=state&&(state.game!==s.game||state.mode!==s.mode);state=s;if(changed){lastBoardKey='';pendingMove=null;pieceDrag=null;removeDragGhost();selected=null;}if(pendingMove&&!canMove()){pendingMove=null;selected=null;lastBoardKey='';}if(s.revision!==lastRevision){lastRevision=s.revision;lastBoardKey=''}
 const finished=s.play_finished||s.timeout_side!==null||s.resigned_side!=null||['WhiteWins','BlackWins','Draw'].includes(s.state);
 window.syncEnginePlayers?.(s);
 syncGameSettings(s);
 const shownPlayers=seatPreviewPlayers||s.players;
 
 for(const [id,side]of [['resignWhite',0],['resignBlack',1]]){$(id).hidden=s.mode!=='play'||shownPlayers[side]!=='Human'||finished;$(id).disabled=shownPlayers[side]!==s.players[side]||(!s.running&&s.ply===0)}
 $('perspectiveOption').hidden=s.mode!=='analysis'||notationMode!=='traditional';
 const importNotice=s.import_info==='Set-up position. Earlier repetitions are unknown.'?'':(s.import_info||'').replace('; board status is determined from the moves.','.');$('importStatus').hidden=!importNotice;$('importStatus').textContent=importNotice;
 $('analyzePosition').textContent='Open in Analysis';$('analyzePosition').hidden=s.mode!=='play';$('undo').hidden=s.mode==='analysis'||finished;$('historyNav').hidden=false;$('historyFirst').disabled=$('historyPrevious').disabled=s.ply===0;$('historyNext').disabled=$('historyLast').disabled=s.ply===(s.review_total??s.ply);
 $('playTab').classList.toggle('active',s.mode==='play');$('analysisTab').classList.toggle('active',s.mode==='analysis');$('setup').hidden=s.mode!=='play';$('analysisSetup').hidden=s.mode!=='analysis';$('resetPlay').hidden=s.mode!=='play';$('playerActions').hidden=s.mode!=='play'||finished||s.reviewing||shownPlayers.every(p=>p!=='Human');{const hs=[0,1].filter(i=>(s.players||[])[i]==='Human');$('offerDraw').hidden=!hs.length||!s.running;$('offerDraw').dataset.side=hs.length===1?hs[0]:s.side}$('pause').hidden=s.mode!=='play';$('pause').textContent=s.running?'Pause':'Resume';$('undo').disabled=!(s.play_finished?s.review_total:s.ply)&&s.resigned_side==null;
 arrangePlayerSeats(s);
 for(const [i,c]of [[0,'white'],[1,'black']]){syncPlayerName(s,i,c);$(c+'Kind').textContent=s.mode==='analysis'?'Analysis':(s.engines?.find(e=>e.id===shownPlayers[i])?.name||shownPlayers[i]);{const eng=s.mode==='play'&&!document.body.classList.contains('hb-live')&&shownPlayers[i]!=='Human'?s.engines?.find(e=>e.id===shownPlayers[i]):null;if(eng){if($(c+'Name').textContent!==eng.name)$(c+'Name').textContent=eng.name;$(c+'Kind').textContent='Engine'}}$(c+'Clock').textContent=s.mode==='analysis'?'—':timeText(s.clocks[i]);$(c+'Clock').dataset.status=playerClockStatus(s,i);document.querySelector('.player.'+c).classList.toggle('opening-thinking',s.mode==='play'&&s.running&&s.job==='computer'&&(s.live_side??s.side)===i&&s.review_total<2&&!s.reviewing&&!finished);document.querySelector('.player.'+c).classList.toggle('active',s.running&&(s.live_side??s.side)===i)}
 let title=`${s.side===0?'White':'Black'} to move`;if(s.mode==='analysis')title+=' · Analysis';else if(!s.running)title+=' · Paused';if(s.job==='computer')title=`${s.side===0?'White':'Black'} is thinking…`;if(s.mode==='play'&&s.running&&s.review_total<2&&s.time_control!=='untimed')title+=' · Clock starts after Black’s first move';
 if(s.state==='Draw')title='Draw';if(s.state==='WhiteWins')title='White wins';if(s.state==='BlackWins')title='Black wins';if(s.timeout_side!==null)title=`${s.timeout_side===0?'Black':'White'} wins on time`;$('turn').textContent=title;$('ply').textContent=(s.mode==='analysis'||s.play_finished||s.reviewing)?`Move ${s.ply} of ${s.review_total??s.ply}`:`${s.ply} moves`;$('hints').checked=s.hints;
 if(s.resigned_side!=null)$('turn').textContent=`${s.resigned_side===0?'Black':'White'} wins · ${s.resigned_side===0?'White':'Black'} resigned`;
 if(s.play_finished)$('turn').textContent=resultText(s);
 $('turn').classList.toggle('opening-thinking',s.mode==='play'&&s.job==='computer'&&s.side===1&&s.review_total<2&&!s.reviewing&&!finished);
 document.querySelector('.arena').classList.toggle('reviewing',!!s.reviewing);
 document.querySelector('.arena').classList.toggle('highlighting',highlightsOn(s)&&!!s.last_move&&!editorDraft); // highlighter: only the last move and the engine's choice in full colour
 if(s.reviewing)$('turn').textContent=`Viewing move ${s.ply} of ${s.review_total} · ${s.running?(s.time_control==='untimed'?'Live game':'Live clocks are running'):'History'}`;
 const backToLive=(s.reviewing&&s.running)||!!(window.foulbroodLive&&window.foulbroodLive.stepped&&window.foulbroodLive.stepped(s)); // stepped back while a game is being played, Local or Online
 $('historyLast').textContent=backToLive?'Live ⏭':'⏭';
 $('historyLast').title=backToLive?'Return to live game':'End of game';
 $('historyLast').setAttribute('aria-label',$('historyLast').title);
 
 const resultBanner=$('boardResult');resultBanner.hidden=!finished||!!editorDraft;$('turn').hidden=finished&&!editorDraft;const summary=boardResultText(s);if(resultBanner.textContent!==summary)resultBanner.textContent=summary;
 {const k=s.game+'|'+s.ply;if(canMove()&&s.legal.length&&s.legal.every(m=>m.move==='pass')&&autoPassKey!==k){autoPassKey=k;toast(`${s.side===1?'Black':'White'} has no legal move: the turn passes to ${s.side===1?'White':'Black'}.`); // a pass is forced, never chosen: no button, it happens by itself
  const go=(n=0)=>{if(!state||state.game+'|'+state.ply!==k||!canMove())return;if(busy&&n<40){setTimeout(()=>go(n+1),150);return}play('pass')};setTimeout(go,600)}}
$('pause').disabled=finished;
 $('bookEnabled').checked=!!s.book_enabled;$('bookEnabled').disabled=!s.book_available;$('calculateInstead').hidden=s.hint?.source!=='book'||s.reviewing;
 const insight=$('insight');$('insightSuggestion').style.setProperty('--hint-color',hintColor(s.side));let hint=s.hint;const botThoughtView=s.mode==='play'&&!s.reviewing&&(seatPreviewPlayers||s.players)?.every(p=>p!=='Human');if(!botThoughtView){insight.replaceChildren();if(hint&&s.hints){const strong=document.createElement('strong');strong.className='insight-move';const hintKey=s.game+'|'+hint.move;strong.textContent=hint.move?(notationMode==='analytic'?(hintNotationCache.get(hintKey)||'Translating move…'):shownMove(hint.move)):'No move';if(notationMode==='analytic'&&hint.move&&!hintNotationCache.has(hintKey)&&!hintNotationPending.has(hintKey))loadHintNotation(s.game,hint.move);insight.append(strong);const d=document.createElement('small');d.className='insight-assessment';let evaluation=positionAssessment(hint);d.textContent=(hint.source==='book'?'Opening book · ':'')+evaluation;d.title=hint.score==null?'':`Position rating, White's view: −100 Black wins, +100 White wins.`;insight.append(d);appendEvaluationScale(insight,hint,{engine:s.engines?.find(e=>e.id===s.analysis_engine),side:s.side});const stats=[];if(hint.source!=='external')stats.push(['Positions',compactInsightNumber(hint.nodes)]);if(s.insight_job!=='hint')stats.push(['Time',`${hint.seconds.toFixed(1)}s`]);appendInsightStats(insight,stats)}else insight.textContent=s.insight_job==='hint'?'Analyzing this position…':s.hints?'Waiting for the next position…':'';
 if(s.last_move_source==='book'&&s.mode==='play'){const origin=document.createElement('small');origin.textContent='Last move: Opening book';insight.append(origin)}
 if(s.hints&&!s.reviewing){const activity=document.createElement('small');if(s.insight_job==='hint'){activity.className='search-activity insight-activity';activity.textContent=`Searching · ${Math.floor(s.search_elapsed||0)}s${hint?.depth?' · Depth '+hint.depth+' complete':''}`;insight.append(activity)}else if(s.search_finished&&s.analysis_ms===0){activity.textContent=hint?.score!=null&&Math.abs(hint.score)>99000?'Search finished: forced result found.':'Search finished: depth limit reached.';insight.append(activity)}}

 }
 {const eng=(s.engines||[]).find(e=>e.id===s.analysis_engine); // live: the engine is working on the board (suggestions on, or Analyze running)
  $('engineInsightPanel').classList.toggle('is-live',!!eng?.connected&&!s.reviewing&&(!!s.hints||s.insight_job==='hint'))}
 $('analyze').disabled=(s.job==='computer'&&!s.parallel_insight_allowed)||!!s.reviewing;$('stopAnalysis').hidden=true;
 renderSetupControls();$('hints').disabled=!!editorDraft||!!s.reviewing;if(s.reviewing)insight.textContent='Return to the live game for suggestions.';renderHistory();
 syncAutomaticPreview();renderBoard();window.renderGameReview?.(s);window.renderEngines?.(s);window.renderBotThoughts?.(s);const suggestedTitle=!s.game_review&&insight.querySelector(':scope > .insight-move');$('insightSuggestion').hidden=true;if(suggestedTitle){const text=suggestedTitle.textContent;if($('insightSuggestedMove').textContent!==text)$('insightSuggestedMove').textContent=text;suggestedTitle.remove();}$('insightSuggestedMove').disabled=!(s.hints&&canMove()&&s.legal.some(m=>m.move===s.hint?.move&&m.to));if(s.error&&$('toast').dataset.message!==s.error)toast(s.error)
}
const seatValue=v=>String(v||'').startsWith('name:')?'Human':v; // a saved name is a human player
for(const [i,id] of [[0,'whitePlayer'],[1,'blackPlayer']])$(id).addEventListener('change',()=>{
 const v=$(id).value;
 if(v==='__names'){$(id).value=serverState?.players?.[i]||'Human';openNameEditor();return}
 if(serverState?.mode==='play'&&(v==='Human'||v.startsWith('name:'))){const name=v.startsWith('name:')?v.slice(5):'';try{localStorage.setItem('foulbrood_name_'+i,name)}catch(e){}nameSent[i]=name;action({action:'set_player_name',side:i,name}).catch(()=>{})}
 seatPreviewPlayers=[seatValue($('whitePlayer').value),seatValue($('blackPlayer').value)];if(state)render(state)});
$('bookEnabled').onchange=()=>action({action:'book_enabled',enabled:$('bookEnabled').checked});$('calculateInstead').onclick=()=>action({action:'calculate_instead'});
$('new').onclick=()=>{window.foulbroodResetBoardTurn?.();const payload={action:'new',players:[seatValue($('whitePlayer').value),seatValue($('blackPlayer').value)],time:$('time').value,variant:$('variant').value};if(state&&gameSettingsLocked(state))confirmViewerAction('Start a new game?','This will replace the game in progress.','Start new game',payload);else action(payload)};
// Local: a human player's name can be typed on the player bar (click the name) before, during or after a game.
// It is remembered for that seat (also after closing the viewer) and saved with the game in the Archive.
function savedPlayerNames(){try{const v=JSON.parse(localStorage.getItem('foulbrood_names')||'[]');return Array.isArray(v)?v.filter(n=>typeof n==='string'&&n).slice(0,40):[]}catch(e){return []}}
window.savedPlayerNames=savedPlayerNames;
function rememberPlayerName(name){if(!name)return;const list=savedPlayerNames().filter(n=>n!==name);list.unshift(name);try{localStorage.setItem('foulbrood_names',JSON.stringify(list.slice(0,40)))}catch(e){}}
function forgetPlayerName(name){try{localStorage.setItem('foulbrood_names',JSON.stringify(savedPlayerNames().filter(n=>n!==name)))}catch(e){}
 for(const i of [0,1])if(storedName(i)===name){try{localStorage.setItem('foulbrood_name_'+i,'')}catch(e){}}}
// "Edit names…": the saved names, each with an x to forget it.
function openNameEditor(){
 let box=document.getElementById('nameEditor');if(box)box.remove();
 box=document.createElement('div');box.id='nameEditor';box.className='name-editor';box.setAttribute('role','dialog');box.setAttribute('aria-label','Saved names');
 const draw=()=>{box.replaceChildren();const h=document.createElement('strong');h.textContent='Saved names';box.append(h);
  const list=savedPlayerNames();if(!list.length){const p=document.createElement('p');p.className='muted';p.textContent='No saved names.';box.append(p)}
  for(const n of list){const row=document.createElement('div');row.className='name-row';const t=document.createElement('span');t.textContent=n;const x=document.createElement('button');x.type='button';x.className='small';x.textContent='×';x.title='Forget this name';x.setAttribute('aria-label','Forget '+n);
   x.onclick=()=>{forgetPlayerName(n);for(const id of ['whitePlayer','blackPlayer'])$(id).dataset.engines='';draw();if(serverState)render(serverState)};row.append(t,x);box.append(row)}
  const done=document.createElement('button');done.type='button';done.className='small primary';done.textContent='Done';done.onclick=()=>box.remove();box.append(done)};
 draw();document.body.append(box);
}
function storedName(i){try{return localStorage.getItem('foulbrood_name_'+i)||''}catch(e){return ''}}
const nameSent=[null,null];
function syncPlayerName(s,i,c){
 const el=$(c+'Name');if(!el)return;
 const editable=s.mode==='play'&&s.players?.[i]==='Human'&&!document.body.classList.contains('hb-live');
 el.classList.toggle('editable-name',editable);el.title=editable?'Click to type this player\'s name':'';
 if(document.activeElement===el)return; // being typed
 const name=s.player_names?.[i]||'';
 if(editable&&!name&&storedName(i)&&nameSent[i]!==storedName(i)){nameSent[i]=storedName(i);action({action:'set_player_name',side:i,name:storedName(i)}).catch(()=>{})}
 el.textContent=name||(i===0?'White':'Black');
}
for(const [i,c]of [[0,'white'],[1,'black']]){const el=$(c+'Name');if(!el)continue;
 el.addEventListener('click',()=>{if(!el.classList.contains('editable-name')||el.isContentEditable)return;try{el.contentEditable='plaintext-only'}catch(e){}if(!el.isContentEditable)el.contentEditable='true';
  if(!(serverState?.player_names?.[i]))el.textContent='';el.focus();const r=document.createRange();r.selectNodeContents(el);const sel=getSelection();sel.removeAllRanges();sel.addRange(r)});
 el.addEventListener('keydown',e=>{if(!el.isContentEditable)return;if(e.key==='Enter'){e.preventDefault();el.blur()}else if(e.key==='Escape'){el.textContent=serverState?.player_names?.[i]||'';el.blur()}e.stopPropagation()});
 el.addEventListener('blur',()=>{if(!el.isContentEditable)return;el.contentEditable='false';const name=el.textContent.replace(/\s+/g,' ').trim().slice(0,40);
  try{localStorage.setItem('foulbrood_name_'+i,name)}catch(e){}rememberPlayerName(name);for(const id of ['whitePlayer','blackPlayer'])$(id).dataset.engines='';nameSent[i]=name;action({action:'set_player_name',side:i,name}).catch(()=>{});if(serverState)render(serverState)});
}
let timeChanging=false;$('time').onchange=()=>{if(serverState&&!timeChanging){timeChanging=true;try{render(serverState)}finally{timeChanging=false}}if($('time').value==='untimed'){if($('analysisTime').value==='-1'&&serverState?.mode==='play')(async()=>{await action({action:'insight_time',milliseconds:15000});if(serverState?.mode==='play'&&serverState?.hints)await action({action:'hints',enabled:true})})();/* Match timing needs a clock: 15 s instead, and suggestions carry on */$('timeHelp').textContent='No game clocks. Computer turns use up to 10 seconds of thinking time.';return;} const [a,b]=$('time').value.split('+');$('timeHelp').textContent=`${a} minute${a==='1'?'':'s'} each, plus ${b} seconds per move.`};
let takebackConfirmation=true;
try{takebackConfirmation=!document.cookie.split('; ').includes('foulbrood_takeback_confirm=off')}catch(e){}
function syncTakebackLock(){const b=$('takebackLock');b.textContent=takebackConfirmation?'Confirm: on':'Confirm: off';b.setAttribute('aria-pressed',String(takebackConfirmation));b.setAttribute('aria-label',`Takeback confirmation ${takebackConfirmation?'on':'off'}`);b.title=takebackConfirmation?'Takeback confirmation on — click to skip warnings':'Takeback confirmation off — click to restore warnings';}
$('takebackLock').onclick=()=>{takebackConfirmation=!takebackConfirmation;try{document.cookie=`foulbrood_takeback_confirm=${takebackConfirmation?'on':'off'}; Max-Age=31536000; Path=/; SameSite=Strict`}catch(e){}syncTakebackLock()};
syncTakebackLock();
// A tab click must land even while another request is still out (action() drops requests while busy): wait for it.
async function switchMode(mode){for(let i=0;i<80&&busy;i++)await new Promise(r=>setTimeout(r,50));return action({action:'mode',mode})}
window.switchMode=switchMode;
$('playTab').onclick=()=>{editorDraft=null;switchMode('play')};$('analysisTab').onclick=()=>switchMode('analysis');$('undo').onclick=()=>{{const s=state||{},pl=s.players||[],hs=[0,1].filter(i=>pl[i]==='Human'),mover=1-s.side;if(s.mode==='play'&&s.ply>0&&!s.play_finished&&s.resigned_side==null&&!s.draw_agreed&&hs.length===1&&pl[mover]!=='Human'){const e=(s.engines||[]).find(x=>x.id===pl[mover]);toast(`${e?e.name:'The engine'} declined the takeback: it has already replied.`);return}}{const s=state||{},pl=s.players||[],mover=1-s.side;
 // Two people at the board: the player who moved asks, the other player answers (as with a draw offer).
 if(s.mode==='play'&&s.ply>0&&!s.play_finished&&s.resigned_side==null&&!s.draw_agreed&&pl[0]==='Human'&&pl[1]==='Human'){const me=mover?'Black':'White',them=mover?'White':'Black';
  confirmViewerAction('Takeback asked',`${me} asks to take back the last move. ${them}, do you agree?`,'Allow takeback',{action:'undo'},{cancel:'Decline',plain:true,onCancel:()=>toast(`${them} declined the takeback.`)});return}}
 if(takebackConfirmation)confirmViewerAction('Take back the last move?','The previous position and clock time will be restored.','Take back',{action:'undo'});else action({action:'undo'})};$('pause').onclick=()=>action({action:'toggle'});$('hints').onchange=()=>{try{localStorage.setItem('foulbrood_show_suggestions',$('hints').checked?'1':'0')}catch(e){}action({action:'hints',enabled:$('hints').checked,milliseconds:Number($('analysisTime').value)})};$('analyze').onclick=toggleAnalysis;$('load').onclick=()=>action({action:'load',text:$('position').value,variant:$('variant').value});
async function poll(){const epoch=actionEpoch;try{if(!busy){const r=await fetch('/api/state',{cache:'no-store'});if(!r.ok)throw Error('Board connection interrupted.');const data=await r.json();if(!busy&&epoch===actionEpoch)render(data)}}catch(e){if(!busy&&epoch===actionEpoch)toast('Reconnecting to your local engine…')}finally{setTimeout(poll,300)}}poll();

function evaluationNumbers(hint){
 if(!Number.isFinite(hint.score))return null;
 const raw=hint.score*(hint.side===0?1:-1);
 // The viewer's -100..+100: 100 x (2 x expected score - 1). FoulBrood's scores are logits x 333, so that is tanh(score/666).
 const index=Math.abs(raw)>99000?Math.sign(raw)*100:Math.max(-99,Math.min(99,Math.round(100*Math.tanh(raw/666))));
 return {raw,index};
}
function positionScoreValue(evaluation,engine){
 if(!evaluation)return null;
 if(evaluation.source!=='external')return evaluationNumbers(evaluation)?.index??null;
 if(evaluation.engine_forced_winner)return evaluation.engine_forced_winner==='White'?100:-100;
 // Match Game Review's display mapping; external native scores use White's perspective.
 const scale={mzinga:1000000,nokamute:100}[engine?.score_adapter],raw=evaluation.engine_score;
 return scale&&Number.isFinite(raw)?Math.max(-99,Math.min(99,Math.round(100*Math.tanh(raw/scale)))):null;
}
function createPositionScore(){
 const box=document.createElement('div'),caption=document.createElement('span'),value=document.createElement('strong');
 box.className='position-score';caption.className='bot-field-label';value.className='bot-field-value';box.append(caption,value);
 const meter=document.createElement('div'),marker=document.createElement('span'),legend=document.createElement('div');
 meter.className='evaluation-scale';meter.setAttribute('role','meter');meter.setAttribute('aria-label','Position score: negative favors Black, positive favors White');meter.setAttribute('aria-valuemin','-100');meter.setAttribute('aria-valuemax','100');meter.append(marker);
 legend.className='evaluation-legend';for(const text of ['Black −100','White +100']){const span=document.createElement('span');span.textContent=text;legend.append(span)}box.append(meter,legend);
 return {box,caption,value,meter,marker};
}
function updatePositionScore(fields,hint,engine,{side=hint?.side??0,label='Position'}={}){
 const value=positionScoreValue(hint,engine);
 const forcedIn=hint&&hint.source!=='external'&&hint.score!=null&&Math.abs(hint.score)>99000?100000-Math.abs(hint.score):null; // a forced win: how many moves until the queen is surrounded, counting both sides' moves
 fields.caption.textContent=label;fields.value.textContent=value==null?'—':(value>0?'+':'')+value;fields.value.dataset.forced=forcedIn!=null&&value!=null&&Math.abs(value)===100?'in '+forcedIn:''; // shown small after the number
 fields.box.style.setProperty('--score-color',hintColor(side));
 fields.box.classList.toggle('score-unavailable',value==null);fields.meter.hidden=value==null;
 if(value==null)fields.meter.removeAttribute('aria-valuenow');
 else {fields.meter.setAttribute('aria-valuenow',value);fields.marker.style.left=((value+100)/2)+'%';}
 fields.box.title=value==null?(hint?.score_status==='unverified'?'Older report: final score could not be verified.':hint?.score_status==='book'?'Opening-book choice: no position search was performed.':'This engine has not reported a verified position score.'):'Approximate advantage, not a winning percentage. Negative favors Black; positive favors White. This is the last completed POSITION assessment; a move selected in an unfinished deeper search has no verified move score. Only forced wins reach −100 or +100.';
 if(forcedIn!=null&&value!=null&&Math.abs(value)===100)fields.box.title=`Forced win for ${value>0?'White':'Black'} within ${forcedIn} ${forcedIn===1?'move':'moves'}, counting both sides' moves.`;
 if(hint?.score_status==='last_complete'){fields.caption.textContent='Position · depth '+hint.depth;fields.box.title+=' This is the last fully completed position assessment. The played move was selected in an unfinished deeper search; its exact score is unavailable.';}
 if(hint?.score_status==='unverified')fields.caption.textContent='Unverified score';
}
function compactInsightNumber(value){return Number(value||0).toLocaleString(undefined,{notation:'compact',maximumFractionDigits:1})}
function appendInsightStats(container,values){
 if(!values.length)return;
 let stats=container.querySelector(':scope > .insight-stats');
 if(!stats){stats=document.createElement('div');stats.className='insight-stats';container.append(stats)}
 for(const [label,value]of values){const cell=document.createElement('div'),name=document.createElement('span'),number=document.createElement('strong');cell.className='insight-stat';name.textContent=label;number.textContent=value;cell.append(name,number);stats.append(cell)}
}
function appendEvaluationScale(container,hint,{engine=null,side=hint.side??0,label='Position',showDepth=true}={}){
 const fields=createPositionScore();updatePositionScore(fields,hint,engine,{side,label});container.append(fields.box);
 if(showDepth)appendInsightStats(container,hint.depth==null?[]:[['Depth',hint.depth]]);
}
function positionAssessment(hint){
 if(hint.source==='external'){
  if(hint.engine_forced_winner)return hint.engine_forced_winner+' has a forced win';
  if(hint.engine_score!=null)return hint.engine_score>0?'Favors White':hint.engine_score<0?'Favors Black':'Balanced';
  return 'Suggested by '+hint.engine;
 }
 if(hint.score==null)return 'Position not evaluated yet';
 const magnitude=Math.abs(hint.score);
 if(magnitude>99000)return forcedResultText(hint);
 if(magnitude<40)return 'Balanced position';
 const favored=(hint.score>0?hint.side:1-hint.side)===0?'White':'Black';
 return `${favored}: ${magnitude<100?'slight edge':magnitude<250?'advantage':'strong advantage'}`;
}
function forcedResultText(hint){
 const moves=100000-Math.abs(hint.score),winner=hint.score>0?hint.side:1-hint.side;
 return `${winner===0?'White':'Black'} wins within ${moves} ${moves===1?'move':'moves'}`;
}
function boardResultText(s){
 if(s.draw_agreed)return '½–½ · Draw agreed';
 if(s.resigned_side!=null)return `${s.resigned_side===0?'0–1 · Black':'1–0 · White'} wins · Resignation`;
 if(s.timeout_side!=null)return `${s.timeout_side===0?'0–1 · Black':'1–0 · White'} wins on time`;
 return {WhiteWins:'1–0 · White wins',BlackWins:'0–1 · Black wins',Draw:'½–½ · Draw'}[s.play_finished?s.completed_state:s.state]||'';
}
function resultText(s){if(s.draw_agreed)return '½–½ · Draw agreed';if(s.resigned_side!=null)return `${s.resigned_side===0?'0–1':'1–0'} · Resignation`;if(s.timeout_side!==null)return `${s.timeout_side===0?'0–1':'1–0'} · Timeout`;return {WhiteWins:'1–0 · White wins',BlackWins:'0–1 · Black wins',Draw:'½–½ · Draw'}[s.play_finished?s.completed_state:s.state]||''}
function setupLastMoveLabel(){
 let last=editorDraft?.last,pieces=editorDraft?.pieces;
 if(!editorDraft){const fields=(state.review_game||state.game).split(';')[0].split('~');if(!fields[4])return state.setup_placed?`Last move · ${state.setup_placed} placed`:'';
  const [piece,q,r]=fields[4].split(':');last={piece,from:[Number(q),Number(r)]};
  pieces=fields[3].split(',').map(row=>{const [id,q,r]=row.split(':');return {id,q:Number(q),r:Number(r)}});
 }
 if(last?.kind==='placed')return `Last move · ${last.piece} placed`;if(!last?.from)return '';const piece=pieces.find(p=>p.id===last.piece);if(!piece)return '';
 const from=notationFollowsBoard()?orientHex(...last.from):last.from,to=notationFollowsBoard()?orientHex(piece.q,piece.r):[piece.q,piece.r];
 return `Last move · ${last.piece} (${from.join(', ')}) → (${to.join(', ')})`;
}
function renderHistory(){if(editorDraft){$('moves').dataset.key='setup';$('moves').replaceChildren();$('moves').textContent=setupLastMoveLabel();$('notationStatus').hidden=true;$('ply').textContent='';return;}const historyGame=state.review_game||state.game;const history=$('moves'),previousScroll=history.scrollTop,sameGame=history.dataset.game===historyGame;const texts=historyGame.split(';').slice(3).map(shownMove);const translated=notationCache.get(historyGame);const key=historyGame+state.ply+notationMode+boardRotation+boardMirrored+analysisFollowsBoard+JSON.stringify(translated);if($('moves').dataset.key===key)return;$('moves').dataset.key=key;$('moves').replaceChildren();const setupLast=setupLastMoveLabel();if(setupLast){const item=document.createElement('button');item.type='button';item.className='history-move';item.textContent=setupLast;item.onclick=()=>action({action:'navigate',ply:0});$('moves').append(item)}let unresolved=0;for(let i=0;i<texts.length;i++){const item=document.createElement('button');item.type='button';item.className='history-move'+(i+1===state.ply?' current':'');item.setAttribute('aria-label',`View position after move ${i+1}: ${texts[i]}`);if(i+1===state.ply)item.setAttribute('aria-current','step');item.onclick=()=>action({action:'navigate',ply:i+1});const number=document.createElement('span');number.className='move-number';number.textContent=`${i+1}.`;const text=document.createElement('span');text.textContent=notationMode==='analytic'&&translated?.[i]?.analytic?translated[i].analytic:texts[i];item.append(number,text);if(notationMode==='analytic'&&translated&&!translated[i]?.analytic){unresolved++;item.classList.add('unresolved');item.title='Analytic translation unavailable. Traditional notation shown.';const marker=document.createElement('small');marker.textContent='traditional';item.append(marker)}$('moves').append(item)}if(!texts.length&&!setupLast)$('moves').textContent='Your game starts here.';$('notationStatus').hidden=notationMode!=='analytic'||!texts.length;$('notationStatus').textContent=unresolved?`${unresolved} move(s) need more notation detail; marked moves remain traditional.`:translated?'':'Translating…';history.dataset.game=historyGame;history.scrollTop=sameGame?previousScroll:history.scrollHeight;
 // When the shown move changes (opening a game at a move, stepping through it), keep that move in view in the list.
 {const cur=$('moves').querySelector('[aria-current="step"]'),key=historyGame+'|'+state.ply;if(cur&&history.dataset.shownKey!==key){history.dataset.shownKey=key;let box=history;while(box&&box!==document.body&&!(box.scrollHeight>box.clientHeight+1&&/auto|scroll/.test(getComputedStyle(box).overflowY)))box=box.parentElement;if(box&&box!==document.body){const hr=box.getBoundingClientRect(),cr=cur.getBoundingClientRect();if(cr.top<hr.top||cr.bottom>hr.bottom)box.scrollTop+=cr.top-hr.top-(hr.height-cr.height)/2}}}if(notationMode==='analytic'&&texts.length&&!translated&&!notationPending.has(historyGame))loadNotation(historyGame);window.decorateHistory?.(state)}
async function loadNotation(game){notationPending.add(game);try{const r=await fetch('/api/action',{method:'POST',headers:{'Content-Type':'application/json','X-Board-Token':window.BOARD_TOKEN},body:JSON.stringify({action:'notation'})});const data=await r.json();if(!r.ok)throw Error(data.error);notationCache.set(data.game,data.rows);if((state.review_game||state.game)===data.game)renderHistory()}catch(e){notationCache.set(game,game.split(';').slice(3).map(t=>({traditional:t,analytic:null})));if((state.review_game||state.game)===game)renderHistory();toast(e.message)}finally{notationPending.delete(game)}}
$('followBoard').onchange=()=>{analysisFollowsBoard=$('followBoard').checked;render(serverState||state)};
async function loadHintNotation(game,move){const key=game+'|'+move;hintNotationPending.add(key);try{const r=await fetch('/api/action',{method:'POST',headers:{'Content-Type':'application/json','X-Board-Token':window.BOARD_TOKEN},body:JSON.stringify({action:'notation_move',game,move})});const data=await r.json();if(!r.ok)throw Error(data.error);hintNotationCache.set(key,data.analytic||move+' (traditional)')}catch(e){hintNotationCache.set(key,move+' (traditional)')}finally{hintNotationPending.delete(key);if(state?.game===game)render(serverState||state)}}
try{const n=localStorage.getItem('foulbrood_notation');if(n&&[...$('notation').options].some(o=>o.value===n)){$('notation').value=n;notationMode=n;document.documentElement.dataset.notation=n}}catch(e){} // as it was left last time
$('notation').onchange=()=>{notationMode=$('notation').value;try{localStorage.setItem('foulbrood_notation',notationMode)}catch(e){}document.documentElement.dataset.notation=notationMode;render(serverState||state)};
function visibleHistory(){
 const game=state.review_game||state.game,rows=notationCache.get(game);
 const moves=game.split(';').slice(3).map((m,i)=>notationMode==='analytic'?(rows?.[i]?.analytic||m):shownMove(m));
 return {game,moves,setupLabel:setupLastMoveLabel(),setupPlaced:state.setup_placed,notation:notationMode,shown:shownGame(game),result:resultText({...state,state:state.reported_result||game.split(';')[1]}),players:[...(state.player_names||[])]};
}
function historyClipboardText(h){return [h.setupLabel,...h.moves.map((m,i)=>`${i+1}. ${m}`),h.result].filter(Boolean).join('\n')}
$('copyHistory').onclick=async()=>{const h=visibleHistory();try{await navigator.clipboard.writeText(historyClipboardText(h));toast('Full history copied.')}catch(e){toast('Copying was unavailable in this browser.')}};

let confirmationRequest=null;
function confirmViewerAction(title,message,label,payload,{cancel='Cancel',onCancel=null,plain=false,anyGame=false}={}){
 if(busy||!state)return;
 confirmationRequest={payload,revision:state.revision,mode:state.mode,onCancel,anyGame}; // anyGame: not about the game on the board, so a change there does not cancel it
 $('resignTitle').textContent=title;$('resignMessage').textContent=message;$('confirmResign').textContent=label;$('cancelResign').textContent=cancel;
 $('confirmResign').classList.toggle('danger',!plain);$('confirmResign').classList.toggle('primary',plain);$('resignDialog').showModal();
}
for(const [id,side]of [['resignWhite',0],['resignBlack',1]])$(id).onclick=()=>confirmViewerAction(`Resign as ${side===0?'White':'Black'}?`,`${side===0?'Black':'White'} will win this game.`,'Resign',{action:'resign',side});
$('cancelResign').onclick=()=>{const cb=confirmationRequest?.onCancel;$('resignDialog').close();if(cb)cb()};
$('resignDialog').addEventListener('close',()=>{confirmationRequest=null;$('cancelResign').textContent='Cancel';$('confirmResign').classList.add('danger');$('confirmResign').classList.remove('primary')});
$('confirmResign').onclick=()=>{const request=confirmationRequest;$('resignDialog').close();if(request&&request.power){appPower(request.power,true);return}if(!request||busy)return;if(!request.anyGame&&(state.mode!==request.mode||state.revision!==request.revision)){toast('The game changed. Please choose the action again.');return}if(typeof request.payload==='function')request.payload();else action(request.payload)};

$('stopAnalysis').onclick=()=>action({action:'stop_analysis'});

let boardFrame=null,boardZoom=1,panX=0,panY=0,drag=null,suppressBoardClick=false,boardAutoFit=true,autoFitKey=null; // Auto fit is on for a fresh install
// Preserve the viewport unless Fit or automatic fitting is requested.
try{const v=JSON.parse(localStorage.getItem('foulbrood_viewport'));if(v&&v.frame&&['x','y','w','h'].every(k=>Number.isFinite(v.frame[k]))&&v.frame.w>0&&v.frame.h>0&&Number.isFinite(v.zoom)&&v.zoom>=.4&&v.zoom<=4&&Number.isFinite(v.panX)&&Number.isFinite(v.panY)){boardFrame=v.frame;boardZoom=v.zoom;panX=v.panX;panY=v.panY;boardAutoFit=v.autoFit===true}}catch(e){}
$('zoomAuto').setAttribute('aria-pressed',String(boardAutoFit));
function applyBoardView(){if(!boardFrame)return;hideStack();const {x,y,w,h}=boardFrame;$('board').setAttribute('viewBox',`${x+panX-w/boardZoom/2} ${y+panY-h/boardZoom/2} ${w/boardZoom} ${h/boardZoom}`);resizeBoardBackground();try{localStorage.setItem('foulbrood_viewport',JSON.stringify({frame:boardFrame,zoom:boardZoom,panX,panY,autoFit:boardAutoFit}))}catch(e){}}
function centerBoardOrigin(){panX=boardFrame?-boardFrame.x:0;panY=boardFrame?-boardFrame.y:0;lastBoardKey='';applyBoardView()}
function zoomBoard(factor){boardZoom=Math.max(.4,Math.min(4,boardZoom*factor));applyBoardView()}
function updateAutoFit(frame,key){
 if(!boardAutoFit||key===autoFitKey)return;
 autoFitKey=key;boardFrame=frame;boardZoom=1;panX=panY=0;
}
function fitBoard(){hideStack();boardZoom=1;panX=panY=0;boardFrame=null;autoFitKey=null;lastBoardKey='';renderBoard()}
function setBoardAutoFit(enabled){boardAutoFit=enabled;$('zoomAuto').setAttribute('aria-pressed',String(enabled));if(enabled)fitBoard();else applyBoardView()}
function rotateBoard(steps){boardRotation=(boardRotation+(boardMirrored?-steps:steps)+6)%6;lastBoardKey='';renderBoard();renderHistory();if(state)render(serverState||state)}
window.foulbroodResetBoardTurn=()=>{if(boardRotation===0&&!boardMirrored)return;boardRotation=0;boardMirrored=false;rotateBoard(0)};
$('rotateBoard').onclick=()=>rotateBoard(1);$('flipBoard').onclick=()=>{boardMirrored=!boardMirrored;rotateBoard(0)};
$('zoomIn').onclick=()=>zoomBoard(1.25);$('zoomOut').onclick=()=>zoomBoard(.8);
$('zoomReset').onclick=fitBoard;
$('zoomAuto').onclick=()=>setBoardAutoFit(!boardAutoFit);
$('board').addEventListener('pointerdown',e=>{if(e.button!==0||e.target.closest('.tile')||pendingMove)return;suppressBoardClick=false;const matrix=$('board').getScreenCTM();if(!matrix)return;drag={id:e.pointerId,x:e.clientX,y:e.clientY,panX,panY,scale:matrix.a,moved:false}});
$('board').addEventListener('pointermove',e=>{if(!drag||e.pointerId!==drag.id)return;const dx=e.clientX-drag.x,dy=e.clientY-drag.y;if(!drag.moved&&Math.hypot(dx,dy)<5)return;drag.moved=true;suppressBoardClick=true;$('board').setPointerCapture(e.pointerId);panX=drag.panX-dx/drag.scale;panY=drag.panY-dy/drag.scale;applyBoardView();$('board').classList.add('panning');e.preventDefault()});
function endBoardDrag(e){if(drag&&e.pointerId===drag.id){if($('board').hasPointerCapture(e.pointerId))$('board').releasePointerCapture(e.pointerId);drag=null;$('board').classList.remove('panning')}}
$('board').addEventListener('pointerup',endBoardDrag);$('board').addEventListener('pointercancel',endBoardDrag);
$('board').addEventListener('click',e=>{if(suppressBoardClick){e.preventDefault();e.stopImmediatePropagation();suppressBoardClick=false}},true);

$('analysisTime').onchange=()=>{rememberThinkingTime();action({action:'insight_time',milliseconds:Number($('analysisTime').value)})};
// Choices kept for next time (the server restores them when it starts): Local's game settings and the thinking times.
function rememberLocalSetup(){try{localStorage.setItem('foulbrood_local_setup',JSON.stringify({players:[$('whitePlayer').value,$('blackPlayer').value],time:$('time').value,variant:$('variant').value}))}catch(e){}}
function rememberThinkingTime(){try{const mode=state?.mode==='analysis'?(document.body.classList.contains('hb-live')?'live':'analysis'):'play',t=JSON.parse(localStorage.getItem('foulbrood_thinking_times')||'{}');t[mode]=Number($('analysisTime').value);localStorage.setItem('foulbrood_thinking_times',JSON.stringify(t))}catch(e){}}
for(const id of ['whitePlayer','blackPlayer','time','variant'])$(id).addEventListener('change',rememberLocalSetup);
$('resetPlay').onclick=()=>{const payload={action:'reset_play'};
 // A game still going is only saved when it ends, so clearing it now loses it (games of 0-1 moves are never saved).
 const unsaved=state?.mode==='play'&&!state.play_finished&&(state.review_total||state.ply||0)>=2;
 if(state?.pieces.length||state?.review_total)confirmViewerAction('Clear the game?',unsaved?'This game isn’t finished, so it won’t be saved to the Archive. The board and history will be cleared.':'This will clear the board and game history.','Clear game',payload);else action(payload)};

$('analyzePosition').onclick=()=>{if(!state||state.mode!=='play')return;action({action:'open_analysis',ply:state.ply})};

for(const [id,direction] of [['historyFirst','first'],['historyPrevious','previous'],['historyNext','next'],['historyLast','last']])$(id).onclick=()=>action({action:'navigate',direction});

$('importFile').onchange=async()=>{const file=$('importFile').files[0];if(!file)return;try{if(file.size>150000)throw Error('Please use a game file smaller than 150 KB.');const text=await file.text();window.foulbroodResetBoardTurn?.();await action({action:'load',text,filename:file.name})}catch(e){toast(e.message)}finally{$('importFile').value=''}};

$('clearAnalysis').onclick=()=>{if(state?.mode!=='analysis')return;$('position').value='';action({action:'load',text:state.game.split(';')[0].split('~')[0]})};

function historyFile(h,format){
 const parts=h.shown.split(';'),root=parts[0],variant=root.split('~')[0];
 const result=h.result.startsWith('1–0')?'WhiteWins':h.result.startsWith('0–1')?'BlackWins':h.result.startsWith('½')?'Draw':(['WhiteWins','BlackWins','Draw'].includes(parts[1])?parts[1]:'*');
 if(format==='pgn'){
  const tag=(k,v)=>`[${k} "${String(v).replace(/["\\\r\n]/g,' ')}"]`;
  const tags=[tag('GameType',variant),tag('Site','FoulBrood'),tag('Result',result),tag('Notation',h.notation==='analytic'?'Analytic':'Traditional')];
  h.players.forEach((p,i)=>{if(p)tags.push(tag(i?'Black':'White',p))});
  if(h.setupPlaced)tags.push(tag('FoulBroodPlaced',h.setupPlaced));
  if(root.includes('~'))tags.push(`[FoulBroodRoot "${root}"]`);
  if(h.notation==='analytic')tags.push(tag('FoulBroodReplay',btoa(h.game)));
  return tags.join('\n')+'\n\n'+h.moves.map((m,i)=>`${i+1}. ${m}`).join('\n')+'\n\n'+result+'\n';
 }
 let data;
 if(h.notation==='analytic')data={format:'foulbrood-analytic-history',version:1,notation:'Analytic',moves:h.moves,replay_game:h.game,result};
 else if(root.includes('~'))data={format:'foulbrood-position',version:1,root,moves:h.moves,result};
 else {const nodes=[{id:0,parent:null,children:h.moves.length?[1]:[],move_delta:null,position_hash:null}];h.moves.forEach((m,i)=>{const [piece,...position]=m.split(/\s+/),n=i+1;nodes.push({id:n,parent:n-1,children:n<h.moves.length?[n+1]:[],move_delta:{turn:n,piece,position:position.join(' ')},position_hash:null})});data={format:'hive-analysis',version:1,game_type:variant==='Base'?'Base':variant.replace('Base+',''),root_id:0,selected_node_id:h.moves.length,nodes,annotations:{},start_hop:null,result};}
 if(h.setupPlaced)data.setup_placed=h.setupPlaced;data.players={white:h.players[0]||null,black:h.players[1]||null};return JSON.stringify(data,null,2)+'\n';
}
async function exportHistory(format){try{const h=visibleHistory(),text=historyFile(h,format);const url=URL.createObjectURL(new Blob([text],{type:format==='pgn'?'application/x-chess-pgn':'application/json'}));const link=document.createElement('a');link.href=url;link.download=`FoulBrood-${h.notation}.${format}`;document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),60000)}catch(e){toast(e.message)}}

$('exportPgn').onclick=()=>exportHistory('pgn');$('exportJson').onclick=()=>exportHistory('json');

function syncTheme(){const dark=document.documentElement.dataset.theme==='dark';$('themeToggle').setAttribute('aria-pressed',String(dark));$('themeToggle').title=dark?'Switch to light mode':'Switch to dark mode'}
$('themeToggle').onclick=()=>{const theme=document.documentElement.dataset.theme==='dark'?'light':'dark';document.documentElement.dataset.theme=theme;try{document.cookie=`foulbrood_theme=${theme}; Max-Age=31536000; Path=/; SameSite=Strict`}catch(e){}syncTheme()};syncTheme();

new ResizeObserver(resizeBoardBackground).observe($('board'));

// Dragging stages a view-only move. Clicking a piece then a destination does too.
// Only a later click on the flashing destination piece commits it.
function removeDragGhost(){dragGhost?.remove();dragGhost=null}
function toggleAnalysis(){
 if(busy||!state)return;
 if(!state.game_review){
  suggestionPreviewDismissed=false;selected=null;pendingMove=null;pieceDrag=null;removeDragGhost();lastBoardKey='';
  syncAutomaticPreview();renderBoard();
 }
 return action({action:state.insight_job==='hint'?'stop_analysis':'analyze',milliseconds:Number($('analysisTime').value)});
}
function syncAutomaticPreview(){
 const context=state.mode+'|'+state.game+'|'+state.analysis_engine;
 if(context!==suggestionPreviewContext||!state.hints){if(pendingMove?.suggestion){pendingMove=null;lastBoardKey='';}suggestionPreviewContext=context;suggestionPreviewDismissed=false;}
 if(!state.hints){if(pendingMove?.suggestion){pendingMove=null;lastBoardKey='';}return;}
 // A suggestion left from an earlier position or for the other side, or one that can no longer be played here, comes off the board.
 if(pendingMove?.suggestion&&!pendingMove.confirming&&(!canMove()||(state.hint&&state.hint.side!==state.side)||!state.legal.some(m=>m.move===pendingMove.move))){pendingMove=null;lastBoardKey='';}
 if(suggestionPreviewDismissed||(pendingMove&&!pendingMove.suggestion)||pendingMove?.confirming||selected||pieceDrag||editorDraft||state.game_review||!canMove())return;
 const move=state.legal.find(m=>m.move===state.hint?.move&&m.to);
 if(move&&pendingMove?.move!==move.move){pendingMove={...move,suggestion:true};lastBoardKey='';}
 else if(!move&&pendingMove?.suggestion){pendingMove=null;lastBoardKey='';}
}
// The board's own view buttons (Flip, rotate, zoom, Fit, Auto, full screen) only change the view: the engine's suggestion stays.
function boardViewControl(t){try{return !!t?.closest?.('.zoom-controls,.board-expand,.fs-controls')}catch(e){return false}}
// Online, watching (a game, or HotFrass playing), the engine's suggestion is not waved away by clicks: only the Engine insight
// switches turn it off (it comes back at once). Playing by hand, a click off it clears it, as on Local.
function cancelPendingMove(){if(pendingMove?.suggestion&&!(document.body?.classList?.contains('hb-live')&&!document.body.classList.contains('hb-manual')))suggestionPreviewDismissed=true;pendingMove=null;pieceDrag=null;selected=null;removeDragGhost();lastBoardKey='';renderBoard()}
function stageMove(m,suggestion=false){if(!canMove()||!m.to)return;pendingMove={...m,suggestion};selected=null;lastBoardKey='';renderBoard()}
function restoreSuggestionPreview(){
 if(busy||!state?.hints||!canMove())return;
 const move=state.legal.find(m=>m.move===state.hint?.move&&m.to);
 if(move){suggestionPreviewDismissed=false;stageMove(move,true);}
}
$('insightSuggestedMove').onclick=restoreSuggestionPreview;
function pointOnBoard(e){const matrix=$('board').getScreenCTM();if(!matrix)return null;return new DOMPoint(e.clientX,e.clientY).matrixTransform(matrix.inverse())}
function dropMove(e,piece){const tile=document.elementFromPoint(e.clientX,e.clientY)?.closest('.tile'),target=state.pieces.find(p=>p.id===tile?.dataset.piece);if(target){const move=state.legal.find(m=>m.piece===piece&&m.to&&m.to[0]===target.q&&m.to[1]===target.r);if(move)return move}const p=pointOnBoard(e);if(!p)return null;const box=$('board').getBoundingClientRect();if(e.clientX<box.left||e.clientX>box.right||e.clientY<box.top||e.clientY>box.bottom)return null;return state.legal.find(m=>{if(m.piece!==piece||!m.to)return false;const[x,y]=xy(...m.to),dx=Math.abs(p.x-x),dy=Math.abs(p.y-y);return dx<=Math.sqrt(3)*18&&dy<=36-dx/Math.sqrt(3)})||null}
// The board's view buttons (Flip, rotate, zoom, Fit, Auto, highlighter) only change the view: a move or suggestion on the board stays.
function isViewerControl(target){return !target.closest('#board,.reserve,.zoom-controls')&&!!target.closest('button,input,select,label,a,summary,[role=button]')}
document.addEventListener('pointerdown',e=>{
 ignoreDropClick=false;
 if(e.target.closest('.zoom-controls'))return;
 if(e.target.closest('#insightSuggestedMove,.bot-move .bot-field-value'))return;
 if(!editorDraft&&isViewerControl(e.target)){if(pendingMove&&!(pendingMove.suggestion&&boardViewControl(e.target)))cancelPendingMove();return}
 if(editorDraft){setupPointerDown(e);return;}
 if(pendingMove){
  if(e.button===0&&e.target.closest('.pending-move')){pendingMove.confirming=true;return;}
  const other=reserveActionPiece(e.target.closest('.tile,.reserve button')?.dataset.piece);
  cancelPendingMove();
  if(e.target.closest('#hintsLabel,#insightEngine'))return;
  if(e.button!==0||!other||!state.legal.some(m=>m.piece===other)){e.preventDefault();e.stopImmediatePropagation();ignoreDropClick=true;return}
 }
 if(e.button!==0||!canMove()||busy)return;const tile=e.target.closest('.tile,.reserve button'),id=reserveActionPiece(tile?.dataset.piece);
 if(selected){const m=dropMove(e,selected);if(m){stageMove(m);ignoreDropClick=true;e.preventDefault();e.stopImmediatePropagation();return}}
 if(!id||!state.legal.some(m=>m.piece===id)){if(selected){selected=null;lastBoardKey='';renderBoard()}return;}
 pieceDrag={id,pointer:e.pointerId,x:e.clientX,y:e.clientY,moved:false,game:state.game,wasSelected:selected===id};selected=id;hideStack();e.preventDefault();e.stopPropagation();
},true);
document.addEventListener('pointermove',e=>{
 if(editorDraft&&!pieceDrag)return;
 if(pendingMove)return;
 if(!pieceDrag)return;
 if(e.pointerId!==pieceDrag.pointer)return;
 if(!pieceDrag.moved&&Math.hypot(e.clientX-pieceDrag.x,e.clientY-pieceDrag.y)<5)return;
 if(!pieceDrag.moved){pieceDrag.moved=true;lastBoardKey='';renderBoard();dragGhost=node('svg',{viewBox:'-40 -40 80 84',width:76,height:80,class:'drag-ghost'});dragGhost.append(artwork(pieceDrag.id,0,0));document.body.append(dragGhost)}
 dragGhost.style.left=(e.clientX-38)+'px';dragGhost.style.top=(e.clientY-40)+'px';e.preventDefault();
});
document.addEventListener('pointerup',e=>{
 if(!pieceDrag||e.pointerId!==pieceDrag.pointer)return;const d=pieceDrag;pieceDrag=null;removeDragGhost();ignoreDropClick=true;
 if(editorDraft){if(d.moved)setupDrop(e,d.id);else redrawSetup();e.preventDefault();return;}
 const m=d.moved&&d.game===state.game&&canMove()?dropMove(e,d.id):null;
 if(m)stageMove(m);else {selected=!d.moved&&!d.wasSelected&&d.game===state.game&&canMove()?d.id:null;lastBoardKey='';renderBoard()}e.preventDefault();
});
document.addEventListener('click',e=>{
 if(e.target.closest('.zoom-controls')){ignoreDropClick=false;return}
 if(e.target.closest('#insightSuggestedMove,.bot-move .bot-field-value')){ignoreDropClick=false;return}
 if(!editorDraft&&isViewerControl(e.target)){ignoreDropClick=false;if(pendingMove&&!(pendingMove.suggestion&&boardViewControl(e.target)))cancelPendingMove();return}
 if(ignoreDropClick){ignoreDropClick=false;e.preventDefault();e.stopImmediatePropagation();return}
 if(pendingMove){const m=pendingMove,confirm=!!e.target.closest('.pending-move');cancelPendingMove();e.preventDefault();e.stopImmediatePropagation();if(confirm&&canMove()&&state.legal.some(x=>x.move===m.move))play(m.move);return}
 if(expandedStack&&!expandedStack.contains(e.target))hideStack();
},true);
document.addEventListener('pointercancel',()=>{if(!pendingMove?.suggestion)cancelPendingMove()});
// A clicked selection stays visible while the pointer travels to a destination.
document.addEventListener('keydown',e=>{if(e.key==='Escape'){hideStack();cancelPendingMove();if(editorDraft){editorTool=null;redrawSetup()}}});
window.addEventListener('blur',()=>{if(!pendingMove?.suggestion)cancelPendingMove()}); // the engine's suggestion stays: board controls (full screen, Flip, zoom) or the window changing are not dismissing it


$('loadLink').onclick=async()=>{
 if(busy)return;
 const payload={action:'load_link',url:$('gameLink').value};
 if(state?.review_total||state?.pieces?.length||state?.analysis_review_available){
  confirmViewerAction('Replace game and history?','Importing this game will replace the current position and game history, including any review results. Continue?','Import game',{...payload,confirm_review_clear:true});return;
 }
 const b=$('loadLink');b.disabled=true;b.textContent='Importing…';try{await action(payload)}finally{b.disabled=false;b.textContent='Import game'}
};

$('clearLink').onclick=()=>{$('gameLink').value='';$('gameLink').focus()};
$('clearMoves').onclick=()=>{$('position').value='';$('position').focus()};

function setupInventory(){const base=editorDraft?.variant||serverState.game.split(';')[0].split('~')[0];const bugs='QABGS'+(base==='Base'?'':base.slice(5));const counts={A:3,B:2,G:3,S:2};return ['w','b'].flatMap(c=>[...bugs].flatMap(b=>Array.from({length:counts[b]||1},(_,i)=>c+b+(counts[b]?i+1:''))))}
function setupHex(e){const p=pointOnBoard(e);if(!p)return null;const r=p.y/60,q=p.x/(Math.sqrt(3)*40)-r/2;let x=Math.round(q),z=Math.round(r),y=Math.round(-q-r);const dx=Math.abs(x-q),dz=Math.abs(z-r),dy=Math.abs(y+q+r);if(dx>dy&&dx>dz)x=-y-z;else if(dz>dy)z=-x-y;let h=[x,z];if(boardMirrored)h=[-h[0]-h[1],h[1]];for(let i=0;i<(6-boardRotation)%6;i++)h=[-h[1],h[0]+h[1]];return Math.abs(h[0])<=SETUP_LIMIT&&Math.abs(h[1])<=SETUP_LIMIT?h:null}
// The arrangement being worked on is kept (in this browser) until it is changed: leaving Arrange, or the page, does not lose it.
function saveSetupDraft(){try{if(editorDraft)localStorage.setItem('foulbrood_arrange_draft',JSON.stringify(editorDraft))}catch(e){}}
function savedSetupDraft(){try{const d=JSON.parse(localStorage.getItem('foulbrood_arrange_draft')||'null');return d&&Array.isArray(d.pieces)&&d.pieces.length?d:null}catch(e){return null}}
function redrawSetup(){editorVersion++;lastBoardKey='';saveSetupDraft();render(serverState)}
function setupMinimumTurn(){const w=editorDraft.pieces.filter(p=>p.id[0]==='w').length,b=editorDraft.pieces.length-w;return Math.max(1,w+(editorDraft.side===0?1:0),b+1)}
function renderSetupControls(){const editing=!!editorDraft;if($('boardExpand')){$('boardExpand').hidden=editing;if(editing)window.foulbroodBoardMax?.(false)}$('analysisImportHeader').hidden=editing;$('engineInsightPanel').hidden=editing;$('historyPanel').hidden=editing;$('positionEditor').hidden=!editing;$('startSetup').hidden=editing;$('rearrangeSetup').hidden=editing;$('rearrangeSetup').disabled=!serverState?.pieces?.length;$('importFile').disabled=editing;for(const id of ['linkEntry','manualEntry','clearAnalysis'])$(id).hidden=editing;
 for(const id of ['copyHistory','exportPgn','exportJson'])$(id).disabled=editing;$('hints').disabled=editing;if(!editing)return;$('historyNav').hidden=true;$('turn').textContent='Set up position';$('hints').disabled=true;$('analyze').disabled=true;$('setupSideWhite').setAttribute('aria-pressed',String(editorDraft.side===0));$('setupSideBlack').setAttribute('aria-pressed',String(editorDraft.side===1));if(document.activeElement!==$('setupTurn'))$('setupTurn').value=editorDraft.turn;$('setupTurnToggle').textContent=`Turn ${editorDraft.turn} · ${$('setupTurnField').hidden?'Edit':'Done'}`;
 if(!editorDraft.pieces.length)editorTool=null;$('setupLast').disabled=!editorDraft.pieces.length;
 const value=editorDraft.last?.piece||'',placed=editorDraft.last?.kind==='placed';
 $('setupLastKind').hidden=!value;$('setupPlaced').setAttribute('aria-pressed',String(placed));$('setupMoved').setAttribute('aria-pressed',String(!placed));
 $('setupLast').textContent=editorTool==='last-piece'?'Cancel selection':value?'Change bug':'Choose bug';
 $('setupLastName').textContent=value?`${value[0]==='w'?'White':'Black'} ${names[value[1]]}${value.slice(2)?' '+value.slice(2):''}`:'None specified';
 $('setupLast').setAttribute('aria-pressed',String(editorTool==='last-piece'));
 $('setupLastClear').hidden=!value;
 $('setupOrigin').hidden=placed||!editorDraft.last?.from||editorTool==='last-piece';$('setupOriginStatus').hidden=placed||(!value&&editorTool!=='last-piece');$('setupOriginStatus').classList.toggle('setup-prompt-active',editorTool==='last-piece'||editorTool==='origin'||!!(value&&!placed&&!editorDraft.last?.from));
 $('setupOriginStatus').textContent=editorTool==='last-piece'?'Click the bug on the board.':editorTool==='origin'||(value&&!editorDraft.last?.from)?'Now click the hex it moved from.':editorDraft.last?.from?'Bug and previous hex marked.':'';

}
async function openPositionSetup(rearrange){
 if(busy)return;
 if(serverState?.game_review){const exited=await action({action:'review_exit'});if(!exited||exited.game_review)return;}
 const s=await action({action:'stop_analysis'});if(!s||s.mode!=='analysis')return;
 editorDraft=rearrange?{pieces:s.pieces.map(p=>({...p})),side:s.side,turn:Number(s.game.split(';')[2]?.match(/\d+/)?.[0]||1),last:null}:(savedSetupDraft()||{pieces:[],side:0,turn:1,last:null}); // coming back to Arrange: the arrangement as it was left
 pendingMove=null;selected=null;editorTool=null;$('setupTurnField').hidden=true;$('setupTurnToggle').setAttribute('aria-expanded','false');redrawSetup();
}
async function importSetupPosition(source,confirmed=false){
 if(busy||!editorDraft)return;
 if(!confirmed&&editorDraft.pieces.length){
  confirmViewerAction('Replace setup position?','Importing this position will replace the arrangement in Setup. Your game history and review remain unchanged until you choose Use position.','Import position',()=>importSetupPosition(source,true));return;
 }
 busy=true;
 try{
  const response=await fetch('/api/action',{method:'POST',headers:{'Content-Type':'application/json','X-Board-Token':window.BOARD_TOKEN},body:JSON.stringify({action:'setup_source',source})});
  const data=await response.json();if(!response.ok)throw Error(data.error);
  const s=data.position;
  editorDraft={pieces:s.pieces.map(p=>({...p})),variant:s.game.split(';')[0].split('~')[0],side:s.side,turn:Number(s.game.split(';')[2]?.match(/\d+/)?.[0]||1),last:s.last_move?{piece:s.last_move.piece,kind:s.last_move.from?'moved':'placed',from:s.last_move.from?[...s.last_move.from]:null}:data.setup_placed?{piece:data.setup_placed,kind:'placed',from:null}:null};
  pendingMove=null;selected=null;editorTool=null;redrawSetup();
 }catch(e){toast(e.message)}finally{busy=false}
}
$('setupFromAnalysis').onclick=()=>importSetupPosition('analysis');
$('startSetup').onclick=()=>openPositionSetup(false);
$('rearrangeSetup').onclick=()=>openPositionSetup(true);
$('cancelSetup').onclick=()=>{editorDraft=null;editorTool=null;pieceDrag=null;removeDragGhost();$('hints').disabled=false;lastBoardKey='';render(serverState)};
$('setupBlank').onclick=()=>{editorDraft.pieces=[];editorDraft.last=null;editorDraft.side=0;editorDraft.turn=1;editorTool=null;redrawSetup()};
for(const [id,side]of [['setupSideWhite',0],['setupSideBlack',1]])$(id).onclick=()=>{editorDraft.side=side;editorDraft.turn=Math.max(editorDraft.turn,setupMinimumTurn());redrawSetup()};
$('setupTurnToggle').onclick=()=>{const field=$('setupTurnField');field.hidden=!field.hidden;$('setupTurnToggle').setAttribute('aria-expanded',String(!field.hidden));redrawSetup();if(!field.hidden)$('setupTurn').focus()};
$('setupTurn').onchange=()=>{editorDraft.turn=Number($('setupTurn').value);redrawSetup()};
$('setupLast').onclick=()=>{if(!editorDraft?.pieces.length)return;editorTool=editorTool==='last-piece'?null:'last-piece';redrawSetup()};
$('setupLastClear').onclick=()=>{editorDraft.last=null;editorTool=null;redrawSetup()};
$('setupPlaced').onclick=()=>{editorDraft.last={piece:editorDraft.last.piece,kind:'placed',from:null};editorTool=null;redrawSetup()};
$('setupMoved').onclick=()=>{editorDraft.last={piece:editorDraft.last.piece,kind:'moved',from:editorDraft.last.from};editorTool='origin';redrawSetup()};
$('setupOrigin').onclick=()=>{editorTool='origin';redrawSetup()};
async function applySetupPosition(){
 if(editorDraft.last&&editorDraft.last.kind!=='placed'&&!editorDraft.last.from){toast('Choose its previous hex, or clear the last move.');return;}
 const payload={action:'setup_position',variant:serverState.game.split(';')[0].split('~')[0],...editorDraft};
 const warnings=[];
 if((serverState.review_total??0)>0)warnings.push('Rearranging the board will erase the current move history and create a new starting position.');
 // Match the setup-root support enforced by the server's search entry points.
 const canAnalyzeSetup=(serverState.engines||[]).some(engine=>engine.connected&&(engine.id==='Computer'||engine.setup_supported===true));
 if(!canAnalyzeSetup)warnings.push('No connected engine can analyze arbitrary board positions without move history. You can still use this position.');
 if(serverState.analysis_review_available){warnings.push('This will replace the position associated with your game review. Its results will no longer be shown.');payload.confirm_review_clear=true;}
 if(warnings.length){
  confirmViewerAction('Use this position?',warnings.join('\n\n'),'Use position',payload);
  return;
 }
 await action(payload);
 if(!editorDraft){editorTool=null;$('hints').disabled=false;render(serverState)}
}
$('applySetup').onclick=applySetupPosition;
function setupPointerDown(e){if(e.button!==0||busy)return;
 if(editorTool==='last-piece'&&!e.target.closest('#board')){
  if(!e.target.closest('.reserve'))return;
  editorTool=null;
 }
 if(editorTool==='last-piece'){
  const id=e.target.closest('.tile')?.dataset.piece,p=editorDraft.pieces.find(p=>p.id===id);
  if(p){editorDraft.last={piece:p.id,kind:editorDraft.last?.kind||'moved',from:null};editorTool=editorDraft.last.kind==='placed'?null:'origin';redrawSetup();}
  e.preventDefault();e.stopImmediatePropagation();ignoreDropClick=true;return;
 }
if(editorTool==='origin'&&e.target.closest('#board')){const h=setupHex(e),p=editorDraft.pieces.find(p=>p.id===editorDraft.last?.piece);if(h&&p&&(h[0]!==p.q||h[1]!==p.r)){editorDraft.last.from=h;editorTool=null;redrawSetup();}e.preventDefault();e.stopImmediatePropagation();ignoreDropClick=true;return;}
 const tile=e.target.closest('.stack-piece,.tile,.reserve button'),id=tile?.dataset.piece;if(!id)return;pieceDrag={id,pointer:e.pointerId,x:e.clientX,y:e.clientY,moved:false,game:state.game};hideStack();e.preventDefault();e.stopPropagation();}
function setupDrop(e,id){const target=document.elementFromPoint(e.clientX,e.clientY),reserve=target?.closest('.reserve');const box=$('board').getBoundingClientRect();if(!reserve&&(e.clientX<box.left||e.clientX>box.right||e.clientY<box.top||e.clientY>box.bottom)){redrawSetup();return;}
 const tile=target?.closest('.tile'),top=editorDraft.pieces.find(p=>p.id===tile?.dataset.piece);const h=reserve?null:top?[top.q,top.r]:setupHex(e);if(!reserve&&!h)return;const old=editorDraft.pieces.find(p=>p.id===id);editorDraft.pieces=editorDraft.pieces.filter(p=>p.id!==id);if(old)for(const p of editorDraft.pieces)if(p.q===old.q&&p.r===old.r&&p.level>old.level)p.level--;
 if(h)editorDraft.pieces.push({id,q:h[0],r:h[1],level:editorDraft.pieces.filter(p=>p.q===h[0]&&p.r===h[1]).length});
 if(editorDraft.last?.piece===id)editorDraft.last=null;editorDraft.turn=Math.max(editorDraft.turn,setupMinimumTurn());redrawSetup();}
async function pasteInto(id){try{const text=await navigator.clipboard.readText();$(id).value=text;$(id).focus();if(!text)toast('The clipboard is empty.')}catch(e){$(id).focus();toast('Clipboard access is unavailable. Press Command+V to paste here.')}}
$('pasteLink').onclick=()=>pasteInto('gameLink');$('pasteMoves').onclick=()=>pasteInto('position');

// Local, optional two-note chime. No network audio or deferred notification queue.
(()=>{
 const button=document.getElementById?.('soundToggle');
 if(!button)return;
 let enabled=false,context=null,master=null,gameGain=null,tickGain=null,previous=null,active=[],volume=1;
 const volumeSlider=document.getElementById?.('soundVolume');
 const channels={game:{id:'soundGameVolume',value:1},tick:{id:'soundTickVolume',value:1}};
 function savedVolume(key){try{const value=document.cookie.split('; ').find(x=>x.startsWith(key+'='))?.split('=')[1];if(value!==undefined&&Number.isFinite(Number(value)))return Math.max(0,Math.min(1,Number(value)))}catch(e){}return 1}
 volume=savedVolume('foulbrood_volume');
 for(const [name,c]of Object.entries(channels))c.value=savedVolume('foulbrood_volume_'+name);
 function updateSlider(id,value){const el=document.getElementById?.(id),out=document.getElementById?.(id+'Value');if(el){el.value=String(Math.round(value*100));el.setAttribute('aria-valuetext',el.value+'%');if(out)out.textContent=el.value+'%'}}
 function setVolume(){if(master)master.gain.setValueAtTime(volume,context.currentTime);updateSlider('soundVolume',volume);for(const [name,c]of Object.entries(channels)){const gain={game:gameGain,tick:tickGain}[name];if(gain)gain.gain.setValueAtTime(c.value,context.currentTime);updateSlider(c.id,c.value)}}
 function persist(key,value){try{document.cookie=`${key}=${value}; Max-Age=31536000; Path=/; SameSite=Strict`}catch(e){}}
 if(volumeSlider){volumeSlider.oninput=()=>{volume=Number(volumeSlider.value)/100;setVolume();persist('foulbrood_volume',volume)};volumeSlider.onchange=()=>{unlock();chime()}}
 for(const [name,c]of Object.entries(channels)){const slider=document.getElementById?.(c.id);if(!slider)continue;slider.oninput=()=>{c.value=Number(slider.value)/100;setVolume();persist('foulbrood_volume_'+name,c.value)};slider.onchange=()=>{unlock();if(name==='tick'){stop();clockTick()}else chime()}}
 setVolume();
 const settings=document.getElementById?.('soundSettings');
 document.addEventListener('pointerdown',e=>{if(settings?.open&&!settings.contains(e.target))settings.open=false});
 document.addEventListener('keydown',e=>{if(e.key==='Escape'&&settings)settings.open=false});
 try{enabled=document.cookie.split('; ').includes('foulbrood_sound=on')}catch(e){}
 function sync(){
  // The button just says Sound on / Sound off. (The browser still holds sound back until the first click or key after a launch; that starts it quietly.)
  button.textContent=enabled?'Sound on':'Sound off';button.setAttribute('aria-pressed',String(enabled));button.title=enabled?'Mute game sounds':'Enable game sounds'}
 // Hold the button at the wider label's width so Sound on / Sound off never shifts the header.
 function holdWidth(){if(!button.style||!button.getBoundingClientRect)return;const was=button.textContent;let w=0;button.style.minWidth='';for(const t of['Sound on','Sound off']){button.textContent=t;w=Math.max(w,button.getBoundingClientRect().width)}button.textContent=was;if(w)button.style.minWidth=Math.ceil(w)+'px'}
 holdWidth();document.fonts?.ready?.then(holdWidth);
 // When the browser lets sound start: relabel the button and pick the ticking clock back up for the turn in progress.
 let soundLive=false;
 function liveCheck(){const live=!!(enabled&&context&&context.state==='running');if(live===soundLive)return;soundLive=live;sync();
  if(live&&typeof state!=='undefined'&&state)try{window.observeHumanTurn?.(serverState||state)}catch(e){}}
 function unlock(){
  if(!enabled)return;
  try{const Audio=window.AudioContext||window.webkitAudioContext;if(!Audio)return;if(!context){context=new Audio();master=context.createGain();master.connect(context.destination);gameGain=context.createGain();tickGain=context.createGain();for(const gain of [gameGain,tickGain])gain.connect(master);setVolume();}if(!context.fbWatched){context.fbWatched=true;context.addEventListener('statechange',liveCheck)}if(context.state==='suspended')context.resume().then(liveCheck).catch(()=>{});setTimeout(liveCheck,0)}catch(e){}
 }
 function stop(){for(const voice of active){try{voice.stop()}catch(e){}}active=[]}
 function clockTick(at=null){
  if(!enabled||volume===0||!context||context.state!=='running')return;
  const now=at??context.currentTime,voice=context.createOscillator(),gain=context.createGain();
  voice.type='sine';voice.frequency.setValueAtTime(1100,now);voice.frequency.linearRampToValueAtTime(700,now+.025);
  gain.gain.setValueAtTime(.0002,now);gain.gain.linearRampToValueAtTime(.011,now+.002);gain.gain.exponentialRampToValueAtTime(.0002,now+.03);
  voice.connect(gain);gain.connect(tickGain);voice.start(now);voice.stop(now+.035);active.push(voice);
  voice.onended=()=>{voice.disconnect();gain.disconnect();active=active.filter(v=>v!==voice)};
 }
 // Schedule tick audio against the audio clock, never against fetch arrival times.
 // Online the time-out sound waits for hivegame.com to say the game ended on time: the clocks here are only an
 // estimate between the site's updates, and counting one down to zero played the sound when a move was just late to arrive.
 let tickTimer=null,tickKey=null,nextTickAt=0,tickRemaining=0,timeoutCueKey=null,tickOnline=false;
 function stopClockTicks(){if(tickTimer!==null)clearTimeout(tickTimer);tickTimer=null;tickKey=null;}
 function pumpClockTicks(){
  if(!tickKey||!enabled||volume===0||!context||context.state!=='running'){stopClockTicks();return;}
  const now=context.currentTime;
  // A suspended/background page must not replay missed ticks in a burst.
  while(nextTickAt<now-.05){nextTickAt+=1;tickRemaining--;}
  if(nextTickAt<=now+.1){if(tickRemaining>0)clockTick(nextTickAt);else if(tickRemaining===0&&timeoutCueKey!==tickKey&&!tickOnline){timeoutSound(nextTickAt);timeoutCueKey=tickKey;}nextTickAt+=1;tickRemaining--;}
  tickTimer=setTimeout(pumpClockTicks,40);
 }
 function syncClockTicks(s){
  if(!enabled||volume===0||!context||context.state!=='running'||s.mode!=='play'||!s.running||s.result||!(s.seconds>0)||s.untimed){stopClockTicks();return;}
  if(tickKey===s.key)return;
  stopClockTicks();timeoutCueKey=null;tickKey=s.key;tickOnline=!!s.online;tickRemaining=Math.ceil(s.seconds)-1;
  nextTickAt=context.currentTime+s.seconds-tickRemaining;
  pumpClockTicks();
 }
 // One light cricket chirrup: a high, brief flutter with no bass buzz.
 function bugBuzz(pitch=1){
  if(!enabled||!context||context.state!=='running')return;
  stop();const now=context.currentTime,voice=context.createOscillator(),gain=context.createGain();
  voice.type='sine';voice.frequency.setValueAtTime(2400*pitch,now);
  voice.frequency.linearRampToValueAtTime(3100*pitch,now+.065);
  voice.frequency.linearRampToValueAtTime(2600*pitch,now+.18);
  gain.gain.setValueAtTime(.0001,now);
  for(let i=0;i<3;i++){
   const t=i*.055;
   gain.gain.linearRampToValueAtTime(.038,now+t+.009);
   gain.gain.exponentialRampToValueAtTime(.0001,now+t+.048);
  }
  gain.gain.exponentialRampToValueAtTime(.0001,now+.19);
  voice.connect(gain);gain.connect(gameGain);voice.start(now);voice.stop(now+.2);active.push(voice);
  voice.onended=()=>{voice.disconnect();gain.disconnect();active=active.filter(v=>v!==voice)};
 }
 // A recognizable time-expired buzzer, with only a light wing-like flutter.
 function timeoutSound(at=null){
  if(!enabled||volume===0||!context||context.state!=='running')return;
  stop();const now=at??context.currentTime;
  for(const [frequency,level,type]of [[110,.0437,'square'],[116.5,.02875,'sawtooth']]){
   const voice=context.createOscillator(),gain=context.createGain();voice.type=type;voice.frequency.setValueAtTime(frequency,now);
   gain.gain.setValueAtTime(.0001,now);gain.gain.linearRampToValueAtTime(level,now+.003);
   for(let i=1;i<=18;i++)gain.gain.linearRampToValueAtTime(level*(i%2?.94:1),now+.003+i*.03);
   gain.gain.setValueAtTime(level,now+.595);gain.gain.linearRampToValueAtTime(.0001,now+.6);
   voice.connect(gain);gain.connect(gameGain);voice.start(now);voice.stop(now+.601);active.push(voice);
   voice.onended=()=>{voice.disconnect();gain.disconnect();active=active.filter(v=>v!==voice)};
  }
 }
 function chime(notes=null,pitch=1){
  if(!notes){bugBuzz(pitch);return;}
  if(!enabled||!context||context.state!=='running')return;
  stop();const now=context.currentTime;
  for(const [offset,frequency]of notes){
   const voice=context.createOscillator(),gain=context.createGain();voice.type='sawtooth';
   // Short fluttering chirps: pitch and repetition carry the event's urgency.
   voice.frequency.setValueAtTime(frequency*.55*pitch,now+offset);
   voice.frequency.linearRampToValueAtTime(frequency*.72*pitch,now+offset+.035);
   voice.frequency.linearRampToValueAtTime(frequency*.48*pitch,now+offset+.2);
   gain.gain.setValueAtTime(.0001,now+offset);
   for(let i=1;i<=8;i++)gain.gain.linearRampToValueAtTime(i%2?.044:.016,now+offset+i*.022);
   gain.gain.exponentialRampToValueAtTime(.0001,now+offset+.24);
   voice.connect(gain);gain.connect(gameGain);voice.start(now+offset);voice.stop(now+offset+.26);active.push(voice);
   voice.onended=()=>{voice.disconnect();gain.disconnect();active=active.filter(v=>v!==voice)};
  }
 }
 button.onclick=()=>{enabled=!enabled;soundLive=false;try{document.cookie=`foulbrood_sound=${enabled?'on':'off'}; Max-Age=31536000; Path=/; SameSite=Strict`}catch(e){}sync();if(enabled){unlock();if(context)context.resume().then(chime).catch(()=>{})}else stop()};
 document.addEventListener('pointerdown',unlock,{capture:true});document.addEventListener('keydown',unlock,{capture:true});
 // The extra sound effects (hivebot.js) play through the same output and volume as the game sounds.
 window.foulbroodAudio=()=>enabled&&context&&context.state==='running'&&channels.game.value>0?{context,out:gameGain}:null;
 let turnStartedAt=0;
 // "Long wait": a turn that took clearly longer than usual for the time control (about 1.5x an even share of the clock).
 function longWaitMs(control){const fixed={'1+2':10,'3+3':15,'5+4':20,'10+10':30,'20+20':45,untimed:60}[control];if(fixed)return fixed*1000;
  const m=/^(\d+)\+(\d+)$/.exec(control||'');if(!m)return 30000;return Math.max(10,Math.min(60,(+m[1]*60+40*+m[2])/40*1.5))*1000}
 // Each effect can be switched on or off in the sound settings (all on at first).
 window.foulbroodSoundOn=name=>{try{return localStorage.getItem('foulbrood_sfx_'+name)!=='0'}catch(e){return true}};
 function longChirp(pitch=1){chime(null,pitch);setTimeout(()=>chime(null,pitch*1.12),190)}
 window.foulbroodChirp=side=>{if(!(enabled&&context&&context.state==='running'&&volume>0))return false;chime(null,side===0?1.25:.8);return true}; // the turn chirps: White higher, Black lower
 window.foulbroodLongWait=(side=0)=>{if(!(enabled&&context&&context.state==='running'&&volume>0))return false;longChirp(side===0?1.25:.8);return true};
 window.observeHumanTurn=s=>{
  const result=s.mode==='play'?(s.timeout_side!=null?'timeout':s.resigned_side!=null?'resignation':({Draw:'draw',WhiteWins:'win',BlackWins:'win'}[s.completed_state||s.live_game?.split(';')[1]||s.state]||null)):null;
  const playing=!result&&s.mode==='play'&&s.running&&s.timeout_side==null&&s.resigned_side==null;
  const eligible=playing&&s.players?.[s.live_side??s.side]==='Human';
  const pitch=(s.live_side??s.side)===0?1.25:.8; // White's chirp is always the higher one, Black's the lower (Local and Online)
  const next={mode:s.mode,playing,eligible,result,untimed:s.time_control==='untimed'||s.review_total<2,running:s.running,key:(s.live_game||s.game)+'|'+(s.live_side??s.side),turn:String(s.live_game||s.game).replace(/#\d+/,'')+'|'+(s.live_side??s.side),seconds:s.clocks?.[s.live_side??s.side],control:s.time_control,online:'live_bot' in s};
  const scheduledTimeout=result==='timeout'&&timeoutCueKey===next.key;
  if(previous&&(previous.key!==next.key||previous.mode!==next.mode||!next.running)&&!scheduledTimeout){stop();timeoutCueKey=null;}
  if(previous?.mode==='play'&&previous.running&&!previous.result&&result){
   const endings={resignation:[[0,523.25],[.24,392],[.48,261.63]],draw:[[0,392],[.24,523.25],[.48,392]],win:[[0,523.25],[.18,659.25],[.36,783.99],[.6,1046.5]]};
   if(result==='timeout'){if(!scheduledTimeout){timeoutSound();timeoutCueKey=next.key;}setTimeout(()=>{window.foulbroodSfx&&window.foulbroodSfx.ending('timeout',s)},900)}else if(!(window.foulbroodSfx&&window.foulbroodSfx.ending(result,s)))chime(endings[result]);
  }
  // Opening/reloading the page and browsing Analysis must not announce old turns.
  // Online, a clock correction from the site re-keys the ticking (next.key) mid-turn; the turn itself (next.turn) is what
  // a chirp follows, so a correction never chirps and never restarts the long-wait timer.
  if(previous&&previous.mode==='play'&&playing&&(!previous.playing||previous.turn!==next.turn)){
   // A human's turn after the other side took over 30 seconds: a stronger double chirp, in case you wandered off.
   const waited=Date.now()-(turnStartedAt||Date.now());
   const turnSide=(s.live_side??s.side)===0?'White':'Black',on=n=>window.foulbroodSoundOn?window.foulbroodSoundOn(n):true;
   if(eligible&&previous.turn!==next.turn&&waited>longWaitMs(next.control)){if(on('longWait'+turnSide))longChirp(pitch)}else if(on(turnSide.toLowerCase()+'Chirp'))chime(null,pitch);
  }
  if(!previous||previous.turn!==next.turn)turnStartedAt=Date.now();
  // The game clock only runs once both sides have made their first move; no ticking before that.
  syncClockTicks(((s?.review_total??s?.ply??0)>=2)?next:{...next,running:false});
  previous=next;
 };
 sync();
})();

// History panel expander: the move list takes the whole side of the board, the other panels step aside; again to go back.
(()=>{const b=document.getElementById('historyMax');if(!b)return;
 // Expanded or not is remembered separately for Local, Online and Analysis, and kept between launches (unexpanded at first).
 const where=()=>document.body.classList.contains('hb-live')?'online':(typeof state!=='undefined'&&state&&state.mode==='play'?'local':'analysis');
 const read=()=>{try{return JSON.parse(localStorage.getItem('foulbrood_moves_max_by')||'{}')||{}}catch(e){return {}}};
 const show=on=>{document.body.classList.toggle('moves-max',on);b.setAttribute('aria-pressed',String(on));b.textContent=on?'⤡':'⤢';const t=on?'Back to all the panels':'Expand the history to the full side panel';b.title=t;b.setAttribute('aria-label',t)};
 const set=on=>{const all=read();all[where()]=!!on;try{localStorage.setItem('foulbrood_moves_max_by',JSON.stringify(all))}catch(e){}show(!!on)};
 const sync=()=>{const on=!!read()[where()];if(on!==document.body.classList.contains('moves-max'))show(on)};
 b.onclick=()=>set(!document.body.classList.contains('moves-max'));
 window.setMovesMax=set;sync();setInterval(sync,200);
})();

(()=>{const d=document.getElementById('histExport'),t=document.getElementById('histExportToggle');if(!d||!t)return;
 const set=on=>{d.hidden=!on;t.setAttribute('aria-expanded',String(on));t.textContent=(on?'▾':'▸')+' Copy or export';try{localStorage.setItem('foulbrood_hist_export',on?'1':'0')}catch(e){}};
 t.addEventListener('click',e=>{e.stopPropagation();e.preventDefault();set(d.hidden)});
 let on=false;try{on=localStorage.getItem('foulbrood_hist_export')==='1'}catch(e){}set(on);
})();
// Two people at the board: the other player answers before anything happens. Against an engine it decides itself.
$('offerDraw').onclick=()=>{
 const side=+$('offerDraw').dataset.side,players=state?.players||[],me=side?'Black':'White',them=side?'White':'Black';
 if(players[0]==='Human'&&players[1]==='Human')confirmViewerAction('Draw offered',`${me} offers a draw. ${them}, do you accept?`,'Accept draw',{action:'draw_offer',side},{cancel:'Decline',plain:true,onCancel:()=>toast(`${them} declined the draw.`)});
 else action({action:'draw_offer',side}).then(ok=>{if(ok&&state?.draw_agreed){const e=(state.engines||[]).find(x=>x.id===players[1-side]);toast(`${e?e.name:'The engine'} accepts the draw.`)}});
};
// About: click (or press Enter on) the bee.
{const bee=$('brandBee'),dlg=$('aboutDialog');if(bee&&dlg){const open=()=>{if(!dlg.open)dlg.showModal()};bee.addEventListener('click',open);bee.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();open()}});$('aboutClose').onclick=()=>dlg.close();dlg.addEventListener('click',e=>{if(e.target===dlg||e.target.classList.contains('about-splash'))dlg.close()})}}
// Quit (header) and Restart (About screen). Asks first while HotFrass is online or a Local game is running.
async function appPower(kind,confirmed){
 let data;
 try{const r=await fetch('/api/action',{method:'POST',headers:{'Content-Type':'application/json','X-Board-Token':window.BOARD_TOKEN},body:JSON.stringify({action:kind,confirm:!!confirmed})});data=await r.json()}catch(e){toast('FoulBrood did not answer.');return}
 if(data&&data.confirm){
  $('resignTitle').textContent=kind==='app_quit'?'Quit FoulBrood?':'Restart FoulBrood?';$('resignMessage').textContent=data.confirm;$('confirmResign').textContent=kind==='app_quit'?'Quit':'Restart';
  confirmationRequest={power:kind};$('resignDialog').showModal();return}
 if(!data||!data.ok){toast((data&&data.error)||'Could not do that.');return}
 try{$('aboutDialog').close()}catch(e){}
 const screen=$('powerScreen');screen.hidden=false;
 if(kind==='app_quit'){window.foulbroodClosed=true;$('powerStamp').textContent='HIVE CLOSED';$('powerLine').textContent='FoulBrood has quit · You can close this tab';return}
 $('powerStamp').textContent='RESTARTING';$('powerLine').textContent='Back in a moment';
 await new Promise(r=>setTimeout(r,1200));
 for(let i=0;i<120;i++){try{const r=await fetch('/health',{cache:'no-store'});if(r.ok){location.reload();return}}catch(e){}await new Promise(r=>setTimeout(r,500))}
 $('powerLine').textContent='It did not come back · Open FoulBrood from Applications';
}
$('quitApp').onclick=()=>appPower('app_quit');
$('aboutRestart').onclick=()=>appPower('app_restart');
// Check for updates: asks GitHub (only when clicked) for the latest release and offers its download page.
$('aboutUpdates').onclick=async()=>{const b=$('aboutUpdates'),box=$('aboutUpdate'),text=$('aboutUpdateText'),link=$('aboutUpdateLink');
 b.disabled=true;b.textContent='Checking…';box.hidden=false;box.dataset.state='checking';text.textContent='Asking GitHub for the latest release…';link.hidden=true;
 try{const r=await fetch('/api/action',{method:'POST',headers:{'Content-Type':'application/json','X-Board-Token':window.BOARD_TOKEN},body:JSON.stringify({action:'update_check'})});const d=await r.json();
  text.textContent=d.message||(d.error||'Could not check for updates.');box.dataset.state=!d.ok?'error':d.newer?'newer':'current';
  if(d.ok&&d.newer&&/^https:\/\/github\.com\/georgeyanceyjr-hash\/Foulbrood\//.test(d.url||'')){link.href=d.url;link.textContent='Get '+d.latest+' ↗';link.hidden=false}
 }catch(e){text.textContent="Couldn't reach GitHub. Check your connection and try again.";box.dataset.state='error'}
 finally{b.disabled=false;b.textContent='Check for updates'}};
$('aboutDetails').onclick=async()=>{try{const r=await fetch('/api/action',{method:'POST',headers:{'Content-Type':'application/json','X-Board-Token':window.BOARD_TOKEN},body:JSON.stringify({action:'diagnostics'})});const d=await r.json();if(!r.ok||!d.text)throw Error(d.error||'Details are not available.');
 const text=d.text.replace(/\n/,'\n'+navigator.userAgent+'\n');
 try{await navigator.clipboard.writeText(text)}catch(e){const t=document.createElement('textarea');t.value=text;document.body.append(t);t.select();document.execCommand('copy');t.remove()}
 toast('Copied. Paste it into your bug report.')}catch(e){toast(e.message)}};

// Board fills the screen: header and side panels step aside; player bars, reserves and move arrows stay. Esc or the button comes back.
(()=>{const b=$('boardExpand');if(!b)return;
 const refit=()=>{try{lastBoardKey='';requestAnimationFrame(()=>renderBoard())}catch(e){}};
 const set=on=>{if(document.body.classList.contains('board-max')===on)return;document.body.classList.toggle('board-max',on);b.setAttribute('aria-pressed',String(on));
  b.title=on?'Back to the normal view (Esc)':'Fill the screen with the board (Esc to come back)';b.setAttribute('aria-label',on?'Back to the normal view':'Fill the screen with the board');
  try{if(on&&document.documentElement.requestFullscreen&&!document.fullscreenElement)document.documentElement.requestFullscreen().catch(()=>{});if(!on&&document.fullscreenElement)document.exitFullscreen().catch(()=>{})}catch(e){}
  refit()};
 window.foulbroodBoardMax=set;
 b.onclick=()=>set(!document.body.classList.contains('board-max'));
 // Esc cancels the newest thing first (a picked-up piece, a move waiting to be confirmed, an open stack, the sound settings, a name being typed);
 // only when there is nothing left to cancel does it leave full screen.
 document.addEventListener('keydown',e=>{if(e.key!=='Escape'||!document.body.classList.contains('board-max'))return;
  const busy=document.querySelector('dialog[open]')||document.activeElement?.isContentEditable||(typeof pendingMove!=='undefined'&&pendingMove)||(typeof selected!=='undefined'&&selected)||(typeof pieceDrag!=='undefined'&&pieceDrag)||(typeof stackInspection!=='undefined'&&stackInspection)||document.getElementById('soundSettings')?.open||(typeof editorTool!=='undefined'&&editorTool);
  if(!busy)set(false)},true);
 document.addEventListener('fullscreenchange',()=>{if(!document.fullscreenElement&&document.body.classList.contains('board-max'))set(false)});
})();

// Full screen keeps two controls that normally live off the board: Pause/Resume (Local) and Sound. They mirror the real ones.
(()=>{const fp=$('fsPause'),pause=$('pause'),setup=$('setup');if(!fp)return;
 const sync=()=>{try{
  fp.textContent=pause.textContent;fp.disabled=pause.disabled;fp.title=pause.title||(pause.textContent==='Pause'?'Pause the game clock':'Resume the game');
  fp.hidden=!!(setup.hidden||pause.hidden||document.body.classList.contains('hb-live'));
 }catch(e){}};
 fp.onclick=()=>pause.click();
 const mo=new MutationObserver(sync);for(const el of [pause,setup,document.body].filter(Boolean))mo.observe(el,{attributes:true,childList:true,characterData:true,subtree:el!==document.body});
 sync();
})();

// Welcome guide: once each time FoulBrood starts (not on a reload), unless "Do not show again on start up" is ticked.
{const dlg=$('welcomeDialog');if(dlg&&typeof dlg.showModal==='function'){
 const hidden=()=>{try{return localStorage.getItem('foulbrood_welcome_hide')==='1'}catch(e){return false}};
 const show=()=>{$('welcomeHide').checked=hidden();if(!dlg.open)dlg.showModal()};
 $('welcomeHide').onchange=()=>{try{localStorage.setItem('foulbrood_welcome_hide',$('welcomeHide').checked?'1':'0')}catch(e){}};
 $('welcomeClose').onclick=()=>dlg.close();
 dlg.addEventListener('click',e=>{if(e.target===dlg)dlg.close()});
 for(const b of dlg.querySelectorAll('.welcome-section'))b.onclick=()=>{dlg.close();$(b.dataset.tab)?.click()};
 $('aboutGuide')?.addEventListener('click',()=>{try{$('aboutDialog').close()}catch(e){}show()});
 let seen=false;try{seen=sessionStorage.getItem('foulbrood_welcome_seen')==='1';sessionStorage.setItem('foulbrood_welcome_seen','1')}catch(e){}
 if(!seen&&!hidden())setTimeout(show,300);
 window.foulbroodShowWelcome=show;
}}
