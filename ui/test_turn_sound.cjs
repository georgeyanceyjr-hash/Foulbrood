const assert=require('assert'),fs=require('fs'),vm=require('vm');
const chime=fs.readFileSync(__dirname+'/app.js','utf8').split('// Local, optional two-note chime.')[1],source=chime.slice(0,chime.indexOf('\n})();')+6).split('\n').slice(1).join('\n'); // the sound section only
(async()=>{
let timerCallback,audio;let chirps=0,stops=0,levels=[];
const extra=Object.fromEntries(['soundGameVolume','soundTickVolume'].map(id=>[id,{value:100,setAttribute(){}}]));
const slider={value:100,setAttribute(){}},button={setAttribute(){}};
let ticks=0;
class Audio{
 constructor(){audio=this;this.state='running';this.currentTime=0;this.destination={}}
 resume(){return Promise.resolve()}
 addEventListener(){}
 createOscillator(){const o={type:'',frequency:{setValueAtTime(v){o.f=v},linearRampToValueAtTime(){}},connect(){},disconnect(){},start(){if(o.f===1100)ticks++;else chirps++},stop(){stops++}};return o}
 createGain(){return {gain:{setValueAtTime(v){levels.push(v)},linearRampToValueAtTime(){},exponentialRampToValueAtTime(){}},connect(){},disconnect(){}}}
}
const document={cookie:'',getElementById:id=>id==='soundToggle'?button:id==='soundVolume'?slider:extra[id]||null,addEventListener(){}};
const window={AudioContext:Audio};vm.runInNewContext(source,{window,document,setTimeout:fn=>{timerCallback=fn;return 1},clearTimeout(){timerCallback=null}});
const base={mode:'play',running:true,players:['Human','Human'],side:0,state:'InProgress',game:'a',clocks:[60,60],time_control:'5+4',timeout_side:null,resigned_side:null,review_total:4};
const observe=(seconds,control='5+4',more={})=>window.observeHumanTurn({...base,time_control:control,clocks:[seconds,seconds],...more});
// Sound starts off: nothing plays until it is switched on, then a chirp confirms it.
observe(31);observe(30);assert.equal(chirps+ticks,0);
button.onclick();await Promise.resolve();await Promise.resolve();assert.equal(chirps,1,'switching sound on chirps once');
// The last seconds tick (no voice): pumping the audio clock gives one tick per second.
audio.currentTime=10;observe(5,'5+4',{game:'tick'});ticks=0;
for(let t=10.9;t<14.95;t+=1){audio.currentTime=t;timerCallback()}
assert(ticks>=3&&ticks<=5,'about one tick per second, got '+ticks);
// The result update must neither repeat nor cut off an already scheduled buzzer.
audio.currentTime=100;observe(3.8,'5+4',{game:'zero'});
for(const time of [100.75,101.75,102.75]){audio.currentTime=time;timerCallback()}
let count=chirps;audio.currentTime=103.75;timerCallback();assert.equal(chirps,count+2,'the buzzer at zero');
count=chirps;let stopCount=stops;observe(0,'5+4',{game:'zero',running:false,timeout_side:0});assert.equal(chirps,count);assert.equal(stops,stopCount);
// Moving before a queued zero cue must cancel it.
audio.currentTime=200;observe(.05,'5+4',{game:'before-zero'});stopCount=stops;
observe(20,'5+4',{game:'after-move',side:1});assert(stops>stopCount,'a move cancels the queued buzzer');
// Volume: the main, game and tick sliders set their own levels and are remembered.
slider.value=25;slider.oninput();assert.deepEqual(levels.slice(-3),[.25,1,1]);assert(document.cookie.includes('foulbrood_volume=0.25'));
extra.soundGameVolume.value=40;extra.soundGameVolume.oninput();assert.deepEqual(levels.slice(-3),[.25,.4,1]);
extra.soundTickVolume.value=0;extra.soundTickVolume.oninput();assert.deepEqual(levels.slice(-3),[.25,.4,0]);assert(document.cookie.includes('foulbrood_volume_tick=0'));
// Bot games: each turn change chirps.
let botChirps=chirps;
observe(20,'5+4',{game:'bot-move-a',players:['Computer','Computer']});
observe(19,'5+4',{game:'bot-move-b',side:1,players:['Computer','Computer']});
assert.equal(chirps,botChirps+2);
// Volume at zero: silence.
slider.value=0;slider.oninput();assert.equal(levels.at(-3),0,'main volume at zero');ticks=0;audio.currentTime=300;observe(5,'5+4',{game:'mute'});for(let t=300.9;t<303;t+=1){audio.currentTime=t;timerCallback?.()}assert.equal(ticks,0,'no ticking at zero volume');
console.log('PASS: off until switched on (then one chirp), last seconds tick, one buzzer at zero (not repeated, cancelled by a move), main/game/tick volumes remembered, bot turn chirps, silent at zero volume');
})().catch(e=>{console.error(e);process.exit(1)});
