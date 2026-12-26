/* Optional frontend contract test. Requires Node 18+, no npm install.
   Runs the actual application JavaScript against the real Python HTTP server
   using a minimal DOM mock. If ATLAS_CANVAS_MODULE identifies a native canvas
   package, it uses that renderer; otherwise drawing calls are stubbed. */
const fs=require("fs");
const vm=require("vm");
const path=require("path");
const assert=require("assert/strict");
const {spawn}=require("child_process");
const root=path.resolve(__dirname,"..");
const port=Number(process.env.ATLAS_TEST_PORT||"18765");
const base="http://127.0.0.1:"+port;
const server=spawn(process.env.PYTHON||"python",["main.py","--no-browser","--port",String(port)],{cwd:root,stdio:["ignore","pipe","pipe"]});
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
async function until(condition,timeout=15000){
  const start=Date.now();
  while(Date.now()-start<timeout){if(await condition())return;await sleep(20)}
  throw new Error("Condition timed out")
}
async function getState(){return (await fetch(base+"/api/state")).json()}
class Element{
  constructor(){this.children=[];this.style={};this.classes=new Set();this.classList={toggle:(name,on)=>on?this.classes.add(name):this.classes.delete(name),remove:name=>this.classes.delete(name)};this.dataset={};this.value="";this.textContent="";this.checked=false;this.disabled=false;}
  append(...items){this.children.push(...items)}
  replaceChildren(...items){this.children=items}
}
const html=fs.readFileSync(path.join(root,"web/index.html"),"utf8");
const elements={};for(const match of html.matchAll(/id="([^"]+)"/g))elements[match[1]]=new Element();
const navs=["simulation","benchmark","guide"].map(tab=>Object.assign(new Element(),{dataset:{tab}}));
let drawCount=0;
let nativeCanvas;
if(process.env.ATLAS_CANVAS_MODULE)nativeCanvas=require(process.env.ATLAS_CANVAS_MODULE);
function canvas(id,w,h){
  const el=elements[id];el.width=w;el.height=h;
  if(nativeCanvas){const native=nativeCanvas.createCanvas(w,h);el.getContext=()=>native.getContext("2d");el.toBuffer=()=>native.toBuffer("image/png")}
  else{const ctx=new Proxy({},{get:(t,k)=>k in t?t[k]:(()=>{drawCount++}),set:(t,k,v)=>(t[k]=v,true)});el.getContext=()=>ctx}
  el.getBoundingClientRect=()=>({left:0,top:0,width:w,height:h})
}
canvas("map",1800,1040);canvas("convergence",720,220);
elements.speed.value="20";elements.showSearch.checked=true;
const doc={
 getElementById(id){assert(elements[id],"Unknown element id "+id);return elements[id]},
 querySelectorAll(sel){if(sel===".nav")return navs;if(sel===".tab")return ["simulation","benchmark","guide"].map(id=>Object.assign(elements[id],{id}));throw Error("Unknown selector "+sel)},
 createElement(){return new Element()},createTextNode(s){return s}
};
let active=0,peak=0;let timer;let shouldConfirm=false;let now=0;
const ctx=vm.createContext({document:doc,console,confirm:()=>shouldConfirm,performance:{now:()=>now},setInterval:fn=>{timer=fn;return 1},
 fetch:async(url,opts)=>{
  active++; peak=Math.max(peak,active);
  try{return await fetch(base+url,opts)}finally{active--}
 }});

async function tick(){
  now+=200;
  timer();
  await until(()=>vm.runInContext("pending===0",ctx));
}
async function select(id,value){
  elements[id].value=value;elements[id].onchange();
  await until(()=>vm.runInContext("pending===0",ctx));
}
function unchanged(a,b){
  for(const key of Object.keys(a.robot))if(key!=="replans")assert.deepEqual(a.robot[key],b.robot[key],key);
  assert.deepEqual(a.pending,b.pending);assert.deepEqual(a.trace,b.trace);
}
(async()=>{
  try{
    await until(async()=>{try{return Boolean(await getState())}catch{return false}});
    vm.runInContext(fs.readFileSync(path.join(root,"web/app.js"),"utf8"),ctx);
    await until(()=>elements.estimate.textContent.includes("ticks"));
    assert.equal(elements.activeSearch.textContent,"A*");
    if(nativeCanvas&&process.env.ATLAS_PREVIEW_PATH)fs.writeFileSync(process.env.ATLAS_PREVIEW_PATH,elements.map.toBuffer());
    elements.run.onclick();
    for(let i=0;i<5;i++)await tick();
    const before=await getState();
    assert.equal(before.robot.distance,5);
    await select("algorithm","BFS");
    const switched=await getState();
    unchanged(before,switched);
    assert.equal(switched.algorithm,"BFS");
    assert.equal(elements.statusLabel.textContent,"Running");
    await tick();assert.equal((await getState()).robot.distance,6);
    elements.run.onclick();
    const paused=await getState();
    // Queue two changes before either response returns.
    elements.optimizer.value="Genetic algorithm";elements.optimizer.onchange();
    elements.speed.value="19";elements.speed.onchange();
    elements.scenario.value="weighted";elements.scenario.onchange();
    await until(()=>vm.runInContext("pending===0",ctx));
    const after=await getState();
    unchanged(paused,after);assert.equal(after.speed,19);assert.equal(peak,1);
    assert.equal(after.optimizer,"Genetic algorithm");assert.equal(after.scenario,"weighted");
    assert.equal(elements.settingsCount.textContent,"4 changes");
    elements.editObstacles.checked=true;elements.editObstacles.onchange();
    const point=after.path.slice(1).find(p=>![...Object.values(after.pending),after.map.dock,after.map.charger].some(q=>q.join()===p.join()));
    assert(point);elements.map.onclick({clientX:780+60*(point[0]-point[1]),clientY:100+32*(point[0]+point[1])});
    await until(()=>vm.runInContext("pending===0",ctx));
    const blocked=await getState();
    assert(blocked.map.obstacles.some(p=>p.join()===point.join()));
    elements.editObstacles.checked=false;elements.editObstacles.onchange();
    navs[1].onclick();await elements.compare.onclick();
    assert.equal(elements.searchResults.children.length,5);assert.equal(elements.optResults.children.length,4);
    assert.deepEqual(await getState(),blocked);
    await elements.forecast.onclick();assert.equal(elements.branches.children.length,5);assert.deepEqual(await getState(),blocked);
    navs[0].onclick();elements.reset.onclick();assert.deepEqual(await getState(),blocked); // cancelled reset
    elements.run.onclick();
    for(let i=0;i<500&&elements.statusLabel.textContent!=="Complete";i++)await tick();
    const done=await getState();
    assert.equal(done.status,"complete",done.rule);assert.equal(done.robot.delivered.length,5);
    assert(done.robot.recharges>0);
    shouldConfirm=true;elements.reset.onclick();
    await until(()=>vm.runInContext("pending===0",ctx));
    assert.equal((await getState()).robot.distance,0);
    if(nativeCanvas&&process.env.ATLAS_PREVIEW_PATH)fs.writeFileSync(process.env.ATLAS_PREVIEW_PATH,elements.map.toBuffer());
    console.log("PASS: frontend controls, live switch while running, queued updates including speed (peak 1 request), what-if copies, paused progress, obstacle, benchmark, cancelled reset, complete delivery, charge, explicit reset.");
    console.log(nativeCanvas?"Native canvas rendering exercised.":"Drawing commands exercised using a mocked canvas; not a real browser.");
    assert(nativeCanvas||drawCount>0);
  }catch(err){console.error(err);process.exitCode=1}
  finally{server.kill()}
})()
