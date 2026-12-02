const fs=require('fs'),vm=require('vm'),assert=require('assert');
const src=fs.readFileSync(__dirname+'/app.js','utf8');
const node=(tag,attrs={})=>({tag,attrs,children:[],append(...items){this.children.push(...items)},classList:{add(){}},style:{setProperty(k,v){this[k]=v}},querySelectorAll(){return []},setAttribute(k,v){this.attrs[k]=v},addEventListener(){},removeAttribute(){}});
const win={},ctx=vm.createContext({window:win,document:{body:null,addEventListener(){}},highlightsOn:()=>false,state:null,editorDraft:null,node,xy:(q,r)=>[q*70,r*70],hex:(x,y,r)=>`${x},${y},${r}`,artwork:(id,x,y)=>node('art',{id,x,y})});
vm.runInContext(fs.readFileSync(__dirname+'/pieces.js','utf8'),ctx); // the shared tile shape (window.fbTilePath)
vm.runInContext(src.slice(src.indexOf('function hintColor('),src.indexOf('function renderSuggestionTrail(')),ctx);
vm.runInContext(src.slice(src.indexOf('function selectedPlayerThought('),src.indexOf('function timeText(')),ctx);
const s={side:1,mode:'play',job:'computer',parallel_insight_allowed:true,hints:true,pieces:[{id:'bA1',q:0,r:0,level:0}],legal:[{move:'bA1 wQ-',piece:'bA1',to:[2,0]}],hint:{move:'bA1 wQ-'}};
let b=node('svg');ctx.renderOpponentInsight(b,s);assert.equal(b.children.length,1);const overlay=b.children[0];assert.equal(overlay.attrs['pointer-events'],'none');assert(!JSON.stringify(overlay).includes('pending-move'));assert(overlay.children.some(n=>n.attrs.class==='mp-arrow'));
for(const override of [{hints:false},{job:null},{parallel_insight_allowed:false},{reviewing:true},{mode:'analysis'},{hint:null}]){b=node('svg');ctx.renderOpponentInsight(b,{...s,...override});assert.equal(b.children.length,0)}
b=node('svg');ctx.renderOpponentInsight(b,{...s,pieces:[]});assert.equal(b.children.length,1);assert(!b.children[0].children.some(n=>n.attrs.class==='mp-arrow'));
assert.equal(s.pieces[0].q,0,'preview must not move the actual piece');
console.log('PASS: opponent preview is view-only, handles placements, and clears outside active separate-engine analysis.');

for(const side of [0,1]){
 const duel={...s,players:['a','b'],side,ply:4,hints:false,parallel_insight_allowed:false,engine_thoughts:[]};
 duel.engine_thoughts[side]={status:'thinking',ply:5,evaluation:s.hint};
 b=node('svg');ctx.renderOpponentInsight(b,duel);assert.equal(b.children.length,1);
 assert(b.children[0].attrs.style.includes(side===0?'#d5b675':'#83bde6'));
 duel.engine_thoughts[side].ply=3;b=node('svg');ctx.renderOpponentInsight(b,duel);assert.equal(b.children.length,0,'old turn is not previewed');
}
console.log('PASS: bot duel shows current White thought in gold and Black in blue, without needing hints.');

const self={...s,players:['Human','Computer'],analysis_engine:'Computer',side:1,ply:3,parallel_insight_allowed:false,engine_thoughts:[null,{status:'thinking',ply:4,evaluation:s.hint}]};
assert(ctx.selectedPlayerThought(self));b=node('svg');ctx.renderOpponentInsight(b,self);assert.equal(b.children.length,1);assert(b.children[0].attrs.style.includes('#83bde6'));
assert.equal(ctx.selectedPlayerThought({...self,analysis_engine:'other'}),null);
assert.equal(ctx.selectedPlayerThought({...self,hints:false}),null);
console.log('PASS: selected player engine shares live thoughts and blue preview against a human.');

vm.runInContext(src.slice(src.indexOf('function renderSuggestionTrail('),src.indexOf('function selectedPlayerThought(')),ctx);
for(const [mode,players,side,color]of [['play',['Human','Human'],0,'#d5b675'],['play',['Human','Human'],1,'#83bde6'],['analysis',['Human','Human'],1,'#83bde6'],['play',['Computer','Human'],1,'#83bde6']]){
 b=node('svg');ctx.renderSuggestionTrail(b,{...s,mode,players,side},{...s.legal[0],suggestion:true});
 assert.equal(b.children[0].style['--mp'],color,'one colour for the whole preview (outline, arrow, glow)');
 assert(b.children[0].children.some(n=>n.attrs.class==='mp-from')&&b.children[0].children.some(n=>n.attrs.class==='mp-to'));
}
console.log('PASS: all own-turn suggestions use White gold/Black blue in Play and Analysis.');

for(const side of [0,1])for(const ownEngine of [false,true]){
 const player=side===0?['Computer','Human']:['Human','Computer'];
 const game={...s,players:player,side,ply:3,analysis_engine:ownEngine?'Computer':'other',engine_thoughts:[]};
 game.engine_thoughts[side]={status:'thinking',ply:4,evaluation:s.hint};
 b=node('svg');ctx.renderOpponentInsight(b,game);assert.equal(b.children.length,1);
 assert(b.children[0].attrs.style.includes(side===0?'#d5b675':'#83bde6'));
}
console.log('PASS: same-engine and separate-engine analysis use the moving player’s color, including a White bot against a human.');
const review=fs.readFileSync(__dirname+'/review.js','utf8');
(async()=>{
let board=node('svg');board.querySelectorAll=()=>[];
ctx.$=id=>id==='board'?board:null;ctx.document={body:{classList:{contains:()=>false},dataset:{}}};ctx.window.BOARD_TOKEN='t';
vm.runInContext(review.slice(review.indexOf('const reviewMarksCache='),review.indexOf('function historyEnding(')),ctx);
for(const side of [0,1]){
 // Pillbug moves can relocate the opponent's piece: colour follows the mover, not the bug.
 const mark={piece:side===0?'bA1':'wA1',side,origin:[0,0],to:[2,0]};
 const game={game:'review-'+side,ply:2,side:1-side,mode:'analysis',pieces:[],legal:[],game_review:{rows:[{ply:2,side,symbol:'?',move:'actual',alternative:'better'}]}};
 ctx.state=game;ctx.fetch=async()=>({ok:true,json:async()=>({mark})});
 board=node('svg');board.querySelectorAll=()=>[];ctx.renderReviewMarks(game);await new Promise(r=>setTimeout(r,10));
 const layer=board.children[0];assert(layer,'review mark drawn');
 assert.equal(layer.style['--mp'],side===0?'#d5b675':'#83bde6');
 assert(layer.children.some(n=>n.attrs.class==='mp-arrow')&&layer.children.some(n=>n.attrs.class==='mp-to'));
}
console.log('PASS: game-review preferred moves use the reviewed player’s color, including opponent-piece relocation.');

// The suggestions switch also hides bot and review board marks.
ctx.insightSuggestionsVisible=()=>false;
b=node('svg');ctx.renderOpponentInsight(b,self);assert.equal(b.children.length,0);
let cleared=false;board=node('svg');board.querySelectorAll=()=>[{remove(){cleared=true}}];ctx.state=null;
ctx.renderReviewMarks({game:'review-x',ply:2,side:1,mode:'analysis',pieces:[],legal:[],game_review:{rows:[]}});
assert(cleared,'old review marks are removed before redrawing');
console.log('PASS: suggestions off hides the engine preview; review marks are cleared before every redraw.');
})().catch(e=>{console.error(e);process.exit(1)});
