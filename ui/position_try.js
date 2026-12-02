// Try a move and Engine line on the Analysis Position page: the same controls, grades and board previews as in
// Game review, from the position on the board. Tried moves are graded, not played; the game is not changed.
(()=>{
 const box=document.createElement('div');box.id='positionExtra';box.hidden=true;
 $('positionTryHost').append(box); // its own panel, under Engine insight (which sets its engine and thinking time)
 let ptTry=null,ptOn=null,ptPreview=null,ptShow=null;const ptLineHidden=new Set(),ptDismissed=new Set();
 const active=s=>!!s&&s.mode==='analysis'&&!s.game_review&&!editorDraft&&!$('analysisSetup').hidden&&!document.body.classList.contains('hb-live'); // not on the Online page
 const extras=s=>(s&&s.position_try&&s.position_try.extras)||[];
 const busyNow=s=>!!(s&&s.position_try&&s.position_try.busy);
 const post=b=>action(b);
 const setPreview=p=>{ptPreview=p;lastBoardKey='';if(state)render(serverState||state)};
 const grade=e=>{
  const sign=e.side===0?1:-1,best=e.best_score;
  const g=e.score==null||best==null?['Uncertain','']:(e.move===e.best_move?['Best move','']:gradeReviewMove(best*sign,e.score*sign,e.best_depth,e.depth));
  const rating=e.score==null?null:reviewPoint(e.score),name=({'No clear error':'Fine','Uncertain':'Unclear','Best move':'Best'}[g[0]]||g[0]);
  return {name,rating,verdict:historyVerdicts[g[0]]||'',text:rating==null?name:(rating>0?'+':'')+rating}};
 // The board shows a tried move or a step of the engine line in place of the real position, without touching the game.
 {const realRender=render;
  render=function(s){
   if(s&&s.ptReal){const real=s.ptReal;s={...s,...real};delete s.ptReal}
   if(ptPreview&&active(s)&&s.game===ptPreview.game)s={...s,ptReal:{pieces:s.pieces,last_move:s.last_move,hint:s.hint,reserve:s.reserve},pieces:ptPreview.pieces,last_move:ptPreview.last_move||null,hint:null,...(ptPreview.reserve?{reserve:ptPreview.reserve}:{})};
   else if(ptPreview&&!(s&&s.mode==='analysis'&&!s.game_review)){ptPreview=null;lastBoardKey=''}
   return realRender(s)};
  // While Try a move is on, a move dropped on the board is graded straight away instead of played.
  const trying=()=>!!ptTry&&active(state)&&state.game===ptTry&&!ptPreview;
  const realCanMove=canMove,realPlay=play,realStage=stageMove;
  stageMove=function(m,suggestion=false){
   if(trying()&&!suggestion&&m&&m.to&&state.legal.some(x=>x.move===m.move)){selected=null;pieceDrag=null;try{removeDragGhost()}catch(e){}lastBoardKey='';renderBoard();window.foulbroodTryTap?.(m);play(m.move);return}
   return realStage(m,suggestion)};
  canMove=function(){return trying()||realCanMove()};
  play=function(move){
   if(!trying())return realPlay(move);
   const game=ptTry,known=extras(state).find(e=>e.kind==='try'&&e.move===move&&e.status==='ready'&&e.pieces);
   // The tried move goes on the board at once (worked out here), so the bug never snaps back while the server
   // plays it; the spare pieces follow it, since a tried move can place a bug.
   const reserve=(state.reserve||[]).filter(id=>id!==window.fbTriedBug(move)),m=(state.legal||[]).find(x=>x.move===move),guess=m&&m.to?window.fbTriedPieces(state.pieces,m):null;
   ptDismissed.delete(move);ptTry=null;
   if(known){setPreview({game,pieces:known.pieces,last_move:known.last_move,key:'try|'+move,reserve});return}
   if(guess)setPreview({game,pieces:guess.pieces,last_move:guess.last_move,key:'try|'+move,reserve});
   ptShow=move;
   (async()=>{for(let i=0;i<40&&busy;i++)await new Promise(r=>setTimeout(r,50));
    const ok=await post({action:'position_side',kind:'try',move});
    if(!ok){ptTry=game;ptShow=null;if(ptPreview&&ptPreview.key==='try|'+move)ptPreview=null;lastBoardKey='';render(serverState||state)}})()};
 }
 // A tried move on the board: a click on the board or reaching for a bug takes it off (and, while trying, readies the next try).
 document.addEventListener('pointerdown',e=>{
  if(!ptPreview||!/^try/.test(ptPreview.key)||!e.target.closest||!e.target.closest('#board,.reserve'))return;
  const shown=extras(state).find(x=>'try|'+x.move===ptPreview.key);if(shown&&shown.status==='running')return;
  e.stopPropagation();e.preventDefault();
  // Pressing a bug of the side to move picks it up for the next try (as in Game review): the tried bug itself
  // (or its grade), or any other one; a click selects it, a press-and-drag carries it.
  const triedPiece=ptPreview.last_move&&ptPreview.last_move.piece;
  const hit=e.target.closest('.pt-badge')?triedPiece:e.target.closest('[data-piece]')?.dataset.piece;
  const game=ptPreview.game;setPreview(null);if(ptOn===game)ptTry=game;
  if(e.button===0&&hit&&ptTry&&canMove()&&state.legal.some(m=>m.piece===hit)){
   pieceDrag={id:hit,pointer:e.pointerId,x:e.clientX,y:e.clientY,moved:false,game:state.game,wasSelected:false};selected=hit;lastBoardKey='';renderBoard()}},true);
 const button=(label,title,click,pressed)=>{const b=document.createElement('button');b.type='button';b.className='small';b.textContent=label;if(title)b.title=title;b.onclick=click;if(pressed)b.setAttribute('aria-pressed','true');return b};
 const text=m=>{try{return shownMove(m)}catch(e){return m}};
 function renderPositionExtra(s){
  const engine=(s.engines||[]).find(e=>e.id===s.analysis_engine),arranged=String(s.game||'').split(';')[0].includes('~');
  const over=s.state==='WhiteWins'||s.state==='BlackWins'||s.state==='Draw';
  const shown=active(s)&&!!engine&&!(arranged&&engine.id!=='Computer'&&engine.setup_supported!==true)&&!(s.engines||[]).every(e=>!e.connected);
  const usable=shown&&!over;
  if(ptTry&&(!usable||s.game!==ptTry))ptTry=null;
  if(ptOn&&(!usable||s.game!==ptOn))ptOn=null;
  if(ptPreview&&(!usable||s.game!==ptPreview.game)){ptPreview=null;lastBoardKey=''}
  box.hidden=!shown;$('positionTryPanel').hidden=!shown;if(!usable)document.body.classList.remove('review-grading');
  if(!shown){box.dataset.key='';return}
  // The game is over on this move: the panel stays, its buttons greyed out (step back to try moves).
  if(over){if(box.dataset.key==='over')return;box.dataset.key='over';box.replaceChildren();
   const row=document.createElement('div');row.className='review-extra-row';const why='The game is over here. Step back to a move to use What if.';
   const b1=button('Engine line',why,()=>{}),sel=document.createElement('select'),b2=button('Try a move',why,()=>{});
   sel.className='review-line-length';sel.title=why;for(const n of [4,6,8,12]){const o=document.createElement('option');o.value=n;o.textContent=n+' moves';sel.append(o)}sel.value=String(reviewLineLength());
   for(const x of [b1,sel,b2])x.disabled=true;row.append(b1,sel,b2);box.append(row);return}
  if(ptOn&&!ptTry&&!ptPreview&&!ptShow&&!busyNow(s))ptTry=ptOn; // ready for the next try
  const game=s.game,all=extras(s),line=all.find(e=>e.kind==='line'&&!ptLineHidden.has(game)),tried=all.filter(e=>e.kind==='try').sort((a,b)=>(b.seq||0)-(a.seq||0))[0];
  const kept=all.filter(e=>e.kind==='try'&&e.status==='ready'&&!ptDismissed.has(e.move));
  if(ptShow&&tried&&tried.move===ptShow&&tried.pieces){const m=ptShow,was=ptPreview&&ptPreview.key==='try|'+m?ptPreview:null;ptShow=null;setTimeout(()=>setPreview({game,pieces:tried.pieces,last_move:tried.last_move,key:'try|'+m,reserve:was?.reserve}),0)}
  document.body.classList.toggle('review-grading',!!tried&&tried.status==='running'&&!!ptPreview&&ptPreview.key==='try|'+tried.move);
  const running=all.find(e=>e.status==='running');
  const key=JSON.stringify([running?reviewCountdown(running):0,game,all.map(e=>[e.kind,e.move,e.status,e.score,e.moves]),ptPreview&&ptPreview.key,!!ptTry,!!ptOn,ptLineHidden.has(game),[...ptDismissed],s.side,notationMode]);
  if(box.dataset.key===key)return;box.dataset.key=key;box.replaceChildren();
  const controls=document.createElement('div');controls.className='review-extra-row';
  const stop=async()=>{if(busyNow(state)){await post({action:'position_stop'});for(let i=0;i<40&&busy;i++)await new Promise(r=>setTimeout(r,50))}};
  {const found=all.find(e=>e.kind==='line'),shown=!!line&&line.status!=='error';
   controls.append(button('Engine line',shown?'Hide the engine line':'Show the moves the engine expects from here',async()=>{
    if(shown){ptLineHidden.add(game);if(ptPreview&&/^line/.test(ptPreview.key))setPreview(null)}
    else if(found&&found.status==='ready')ptLineHidden.delete(game);
    else{ptLineHidden.delete(game);await stop();post({action:'position_side',kind:'line',length:reviewLineLength()});return}
    box.dataset.key='';renderPositionExtra(state)},shown))}
  {const pick=document.createElement('select');pick.className='review-line-length';pick.title='How many moves the engine line shows';pick.setAttribute('aria-label','Engine line length');
   for(const n of [4,6,8,12]){const o=document.createElement('option');o.value=n;o.textContent=n+' moves';pick.append(o)}pick.value=String(reviewLineLength());
   pick.onchange=async()=>{try{localStorage.setItem('foulbrood_line_length',pick.value)}catch(e){}
    const found=all.find(e=>e.kind==='line');if(found&&found.status!=='running'&&!ptLineHidden.has(game)){await stop();post({action:'position_side',kind:'line',length:+pick.value})}};
   controls.append(pick)}
  controls.append(ptTry||ptOn?button('Stop trying','Leave Try a move',async()=>{const grading=tried&&tried.status==='running';ptTry=null;ptOn=null;ptShow=null;
    if(grading)ptDismissed.add(tried.move);if(ptPreview)setPreview(null);if(grading)await stop();box.dataset.key='';renderPositionExtra(state)},true)
   :button('Try a move','Play different moves on the board and have each one graded',async()=>{await stop();if(ptPreview)setPreview(null);ptTry=game;ptOn=game;box.dataset.key='';renderPositionExtra(state);lastBoardKey='';render(serverState||state)}));
  box.append(controls);
  const note=t=>{const p=document.createElement('p');p.className='review-fact muted';p.textContent=t;box.append(p)};
  if(ptTry)note(`Move a ${s.side===0?'White':'Black'} bug on the board to grade it.`);
  if(line&&line.status==='running')note('Finding engine line · '+reviewCountdown(line));
  if(line&&line.status==='error')note(line.error||'The engine line is not available.');
  if(tried&&tried.status==='running'&&!ptTry)note(`Grading ${text(tried.move)} · `+reviewCountdown(tried));
  if(tried&&tried.status==='error'&&!ptTry)note(tried.error||'That move could not be graded.');
  if(line&&line.status==='ready'&&line.moves&&line.moves.length){
   // Numbered and drawn like the move list: the moves the engine expects from here, each with its rating.
   const title=document.createElement('span');title.className='review-line-label review-line-title';title.textContent='Engine line';box.append(title);
   const list=document.createElement('div');list.className='moves pt-line';
   // White's moves sit in the left column, Black's in the right, as in History.
   if((s.ply+1)%2===0){const gap=document.createElement('span');gap.className='pt-line-gap';gap.setAttribute('aria-hidden','true');list.append(gap)}
   line.moves.forEach((m,i)=>{const k='line|'+i,on=ptPreview&&ptPreview.key===k,step=line.steps&&line.steps[i];
    const item=document.createElement('button');item.type='button';item.className='history-move '+(String(m)[0]==='b'?'line-b':String(m)[0]==='w'?'line-w':((s.ply+i+1)%2?'line-w':'line-b'))+(on?' current':'');
    item.title='Show the board after this move of the engine line';item.setAttribute('aria-label',`Engine line, move ${s.ply+i+1}: ${text(m)}`);
    item.onclick=()=>{if(!step)return;setPreview(on?null:{game,pieces:step.pieces,last_move:step.last_move?{...step.last_move,line:true}:step.last_move,key:k})};
    const number=document.createElement('span');number.className='move-number';number.textContent=`${s.ply+i+1}.`;
    const move=document.createElement('span');move.textContent=text(m);item.append(number,move);
    const r=line.scores&&line.scores[i]!=null?reviewPoint(line.scores[i]):null;
    if(r!=null){const tag=document.createElement('span');tag.className='move-rating';tag.textContent=(r>0?'+':'')+r;item.append(tag)}
    list.append(item)});
   box.append(list);
   // A line that has just appeared is brought into view (once; stepping through it keeps its place).
   const seen=JSON.stringify([game,line.moves]);if(box.dataset.lineShown!==seen){box.dataset.lineShown=seen;setTimeout(()=>keepInView(list),0)}}
  if(kept.length){
   const title=document.createElement('span');title.className='review-line-label review-line-title';title.textContent='Tried';box.append(title);
   for(const e of kept){
    const g=grade(e),k='try|'+e.move,on=ptPreview&&ptPreview.key===k;
    const row=document.createElement('div');row.className='review-line review-tried';
    row.append(button(text(e.move),'Show the board after this move you tried',()=>{if(!e.pieces)return;setPreview(on?null:{game,pieces:e.pieces,last_move:e.last_move,key:k})},on));
    const verdict=document.createElement('span');verdict.className='review-try-verdict';verdict.dataset.verdict=g.verdict;verdict.textContent=g.name+(g.rating==null?'':' · '+(g.rating>0?'+':'')+g.rating);row.append(verdict);
    const x=document.createElement('button');x.type='button';x.className='review-line-clear';x.textContent='×';x.title='Clear this tried move';x.setAttribute('aria-label','Clear this tried move');
    x.onclick=()=>{ptDismissed.add(e.move);post({action:'position_try_forget',move:e.move});if(ptPreview&&ptPreview.key===k)setPreview(null);box.dataset.key='';renderPositionExtra(state)};row.append(x);
    box.append(row)}}
 }
 // A tried move on the board carries its grade (or a waiting mark) on the piece, as in Game review.
 function renderBadge(s){
  const board=$('board');board.querySelectorAll('.pt-badge').forEach(e=>e.remove());
  if(!ptPreview||!/^try/.test(ptPreview.key)||!active(s)||s.game!==ptPreview.game)return;
  const tried=extras(s).find(e=>e.kind==='try'&&'try|'+e.move===ptPreview.key),to=ptPreview.last_move&&ptPreview.last_move.to;if(!tried||!to)return;
  const [x,baseY]=xy(...to),height=Math.max(0,ptPreview.pieces.filter(p=>p.q===to[0]&&p.r===to[1]).length-1),y=baseY-height*10;
  const verdict=tried.status==='ready'?grade(tried):null,label=verdict?verdict.text:'…',width=Math.max(34,label.length*8.5+14);
  const badge=node('g',{class:'review-marks pt-badge review-try-badge'+(verdict?'':' waiting'),'data-verdict':verdict?verdict.verdict:'',style:'cursor:pointer'});
  badge.addEventListener('pointerdown',e=>{e.stopPropagation();e.preventDefault();if(!verdict)return;const game=ptPreview.game;setPreview(null);if(ptOn===game)ptTry=game});
  {const tip=node('title',{});tip.textContent='Click to take this tried move off the board';badge.append(tip)}
  badge.append(node('polygon',{points:hex(x,y,40),fill:'transparent',stroke:'none'}));
  badge.append(node('rect',{x:x-width/2,y:y-12,width,height:24,rx:3}));
  const text=node('text',{x,y:y+5,'text-anchor':'middle'});text.textContent=label;badge.append(text);board.append(badge);
 }
 const earlier=window.renderGameReview;
 window.renderGameReview=s=>{if(earlier)earlier(s);try{renderPositionExtra(s)}catch(e){}try{renderBadge(s)}catch(e){}};
 setInterval(()=>{try{if(state&&!box.hidden&&extras(state).some(e=>e.status==='running'))renderPositionExtra(state)}catch(e){}},1000); // the countdown
})();
