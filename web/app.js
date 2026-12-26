"use strict";
const $=id=>document.getElementById(id);
const set=(id,value)=>{$(id).textContent=value};
const fmt=n=>n===null||n===undefined?"—":n;
let state=null, model=null, running=false, pending=0, lastMove=-Infinity;
let queueTail=Promise.resolve();
const fields=["scenario","algorithm","optimizer","speed"];

async function request(url,body){
  const response=await fetch(url,body?{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)}:{});
  const data=await response.json();
  if(!response.ok)throw new Error(data.error||"Request failed");
  return data;
}
function toast(text,error=false){
  set("toast",text);
  $("toast").classList.toggle("error",error);
}
function sync(){
  for(const key of fields)$(key).value=state[key];
  set("speedText",state.speed+" steps/s");
}
function controls(){
  const ended=!state||state.status!=="ready";
  $("run").disabled=ended;
  $("run").classList.toggle("playing",running);
  set("run",running?"Pause mission":state?.robot.ticks?"Resume mission":"Start mission");
  $("step").disabled=Boolean(pending||running||ended);
  for(const key of ["reset","compare","forecast"])$(key).disabled=Boolean(pending||!state);
  for(const key of fields)$(key).disabled=!state;
  if(!state)return;
  $("forecast").disabled=Boolean(pending||state.status==="complete");
  if(state.status==="complete"){
    set("forecastNote","Mission complete. Reset to run new alternatives.");
    $("branches").replaceChildren();
  }
  $("editObstacles").disabled=state.status==="complete";
  const mode=ended?state.status:running?"running":state.robot.ticks?"paused":"ready";
  $("missionStatus").className="status "+mode;
  set("statusLabel",({complete:"Complete",blocked:"Blocked",running:"Running",paused:"Paused",ready:"Ready"})[mode]);
}
function pause(){running=false;controls()}

// One FIFO queue owns all network I/O, including startup and read-only experiments.
// Each config event captures its own scalar patch immediately.
function issue(action,body={}){
  pending++;
  controls();
  const operation=queueTail.then(async()=>{
    try{
      if(action==="init"){
        state=await request("/api/state");
        if(state.has_custom)$("scenario").add(new Option("Saved warehouse","custom"));
        sync();render();
        model=await request("/api/model");
        renderModel();render();
      }else{
        const data=await request("/api/"+action,body);
        if(action==="compare")renderComparison(data);
        else if(action==="forecast"){
          table("branches",data.rows,["algorithm","status","ticks","moves","energy","charges"]);
          set("forecastNote",data.scenario+" · T+"+data.tick+" · "+data.optimizer+" · Additional ticks, moves, energy and charges on separate copies. Blocked rows show partial work.");
        }else{
          state=data;
          if(state.status!=="ready")running=false;
          if(state.status==="complete")$("editObstacles").checked=false;
          render();
          if(action==="config")toast("Settings applied. Progress preserved.");
          if(action==="reset"){
            $("editObstacles").checked=false;
            toast("New mission ready.");
            set("forecastNote","Run independent copies from the new mission.");
            set("benchContext","Run a comparison to view the new mission.");
            for(const id of ["searchResults","optResults","searchBars","optBars","branches","chartLegend","exactCost"])$(id).replaceChildren();
            $("convergence").getContext("2d").clearRect(0,0,720,220);
            drawMap();
          }
          if(action==="obstacle")toast("Map updated. The agent replanned its route.");
        }
      }
    }catch(error){
      if(action==="compare")set("benchContext",error.message);
      else if(action==="forecast")set("forecastNote",error.message);
      else toast(error.message,true);
      if(action==="step")running=false;
      if(!state)set("statusLabel","Connection failed");
    }finally{
      pending--;
      if(!pending&&state&&action!=="step")sync();
      controls();
    }
  });
  queueTail=operation.catch(()=>{});
  return operation;
}
for(const id of fields)$(id).onchange=()=>{
  const value=id==="speed"?Number($(id).value):$(id).value;
  issue("config",{[id]:value});
};
$("speed").oninput=()=>set("speedText",$("speed").value+" steps/s");
$("run").onclick=()=>{
  running=!running;
  lastMove=-Infinity;
  controls();
};
$("step").onclick=()=>issue("step");
$("reset").onclick=()=>{
  if(!confirm("Reset this mission? All progress and manual obstacles will be cleared."))return;
  pause();
  issue("reset");
};
$("showSearch").onchange=drawMap;
$("editObstacles").onchange=()=>{
  drawMap();
  toast($("editObstacles").checked?"Click a free tile or red obstacle to toggle a blockage.":"Obstacle editing off.");
};
$("map").onclick=e=>{
  if(!$("editObstacles").checked||!state)return;
  const rect=$("map").getBoundingClientRect();
  const x=Math.floor((e.clientX-rect.left)/rect.width*state.map.width);
  const y=Math.floor((e.clientY-rect.top)/rect.height*state.map.height);
  issue("obstacle",{x,y});
};
setInterval(()=>{
  if(!running||pending||!state)return;
  const now=performance.now();
  if(now-lastMove>=1000/state.speed){
    lastMove=now;
    issue("step");
  }
},10);
const pages={simulation:"Warehouse floor",benchmark:"Benchmarks",guide:"Methodology"};
document.querySelectorAll(".nav").forEach(btn=>btn.onclick=()=>{
  if(btn.dataset.tab!=="simulation")pause();
  document.querySelectorAll(".nav").forEach(x=>x.classList.toggle("active",x===btn));
  document.querySelectorAll(".tab").forEach(x=>x.classList.toggle("hidden",x.id!==btn.dataset.tab));
  $("buttons").classList.toggle("hidden",btn.dataset.tab!=="simulation");
  set("pageTitle",pages[btn.dataset.tab]);
});
$("compare").onclick=async()=>{
  pause();
  set("benchContext","Measuring current mission snapshot…");
  await issue("compare");
};
$("forecast").onclick=()=>issue("forecast");

function render(){
  const r=state.robot,total=Object.keys(state.map.packages).length,pct=Math.round(100*r.battery/r.capacity);
  set("delivered",r.delivered.length);set("total"," / "+total);
  set("battery",pct+"%");set("batteryUnits",r.battery+" of "+r.capacity+" units");
  $("batteryBar").style.width=pct+"%";$("batteryBar").style.background=pct<25?"#ce7e11":"#11a987";
  set("moves",r.distance);set("ticks",r.ticks);set("energy",r.energy+" energy used");
  set("replans",r.replans+(r.replans===1?" replan · ":" replans · ")+r.recharges+(r.recharges===1?" charge":" charges"));
  set("position",r.position.join(", "));
  set("logCount",state.events.length+" events");
  set("target",state.status==="complete"?"Done":state.destination==="DOCK"?"Dock":state.destination==="CHARGE"?"Charger":fmt(state.destination));
  set("activeSearch",state.status==="complete"?"Idle":state.last_algorithm);
  set("expanded",state.visited.length);set("rule",state.rule);
  set("planCost",state.plan_cost===null?"Unreachable":state.plan_cost+" units");
  set("cargo",r.carrying.length+" on board · "+Object.keys(state.pending).length+" pending");
  set("settingsCount",state.settings_changes+(state.settings_changes===1?" change":" changes"));
  const inRange=model&&state.initial_cost>=model.min_cost&&state.initial_cost<=model.max_cost;
  set("estimate",inRange?Math.round(model.slope*state.initial_cost+model.intercept)+" ticks":model?"Outside model range":"—");
  const queue=state.order.length?state.order:[state.status==="complete"?"Complete":"DOCK"];
  $("queue").replaceChildren(...queue.map(s=>{const el=document.createElement("span");el.textContent=s;return el}));
  $("events").replaceChildren(...state.events.slice().reverse().map(e=>{
    const div=document.createElement("div");div.className="event";
    const time=document.createElement("time");time.textContent="T+"+String(e.tick).padStart(3,"0");
    div.append(time,document.createTextNode(e.message));return div;
  }));
  controls();drawMap();
}

// Artwork uses a fixed 72-unit cell. Only CSS scales the backing canvas.
function drawMap(){
  if(!state)return;
  const c=$("map"),g=c.getContext("2d"),m=state.map;
  const edit=$("editObstacles").checked;
  set("mapMode",edit?"Edit mode":({standard:"Standard",weighted:"Weighted",disruption:"Disrupted",custom:"Saved"})[state.scenario]);
  c.style.cursor=edit?"crosshair":"default";
  const center=([x,y])=>[72*x+36,72*y+36];
  const key=p=>p.join(",");
  const rough=new Set(m.rough.map(key)),vis=new Set(state.visited.map(key));
  function box(x,y,w,h,r,color,outline){
    g.beginPath();g.roundRect(x,y,w,h,r);g.fillStyle=color;g.fill();
    if(outline){g.strokeStyle=outline;g.lineWidth=2;g.stroke()}
  }
  function line(points,color,width=2,dash=[]){
    g.beginPath();g.setLineDash(dash);g.lineWidth=width;g.strokeStyle=color;g.lineCap="round";g.lineJoin="round";
    points.forEach(([x,y],i)=>i?g.lineTo(x,y):g.moveTo(x,y));g.stroke();g.setLineDash([]);
  }
  function dot(x,y,r,color){g.fillStyle=color;g.beginPath();g.arc(x,y,r,0,Math.PI*2);g.fill()}
  function label(text,x,y,color,size=17){
    g.font="bold "+size+"px Arial";g.fillStyle=color;g.textAlign="center";g.textBaseline="middle";g.fillText(text,x,y);
  }
  g.fillStyle="#374c60";g.fillRect(0,0,c.width,c.height);
  for(let y=0;y<m.height;y++)for(let x=0;x<m.width;x++){
    const a=x*72,b=y*72,k=key([x,y]);
    const explored=$("showSearch").checked&&vis.has(k);
    box(a+1,b+1,70,70,2,explored?"#25566a":rough.has(k)?"#443c35":"#203449");
    if(rough.has(k)){
      g.save();g.beginPath();g.rect(a+3,b+3,66,66);g.clip();
      for(let k=-60;k<72;k+=16)line([[a+k,b+72],[a+k+72,b]],"#816440",3);
      g.restore();
    }
  }
  line([m.dock,...state.trace].map(center),"#77a4b9",4,[3,11]);
  for(const p of m.shelves){
    const [x,y]=center(p);
    box(x-32,y-32,64,66,5,"#122234");
    box(x-31,y-32,62,60,5,"#506881","#91a8bc");
    for(let i=0;i<2;i++){
      box(x-26,y-26+27*i,52,21,2,"#314b64");
      for(let j=0;j<3;j++){
        const a=x-24+17*j,b=y-24+27*i;
        box(a,b,14,16,2,(i+j+p[0]+p[1])%3?"#7890a6":"#92a9bb");
        line([[a+3,b+3],[a+11,b+3]],"#b4c6d1",1.5);
      }
    }
    line([[x-29,y-2],[x+29,y-2]],"#b2c3d1",2);
  }
  for(const p of m.obstacles){
    const [x,y]=center(p);
    box(x-29,y-29,58,58,8,"#693742","#fd8176");
    for(const v of [-1,1])line([[x-13,y+13*v],[x+13,y-13*v]],"#ff9584",6);
  }
  for(const [p,color,name] of [[m.dock,"#74afff","DOCK"],[m.charger,"#caadff","CHARGE"]]){
    const [x,y]=center(p);
    box(x-33,y-33,66,66,8,name==="DOCK"?"#1b467a":"#423664",color);
    if(name==="DOCK"){
      line([[x,y-24],[x,y+3],[x-12,y-9],[x,y+3],[x+12,y-9]],color,5);
    }else{
      g.beginPath();g.moveTo(x+6,y-28);g.lineTo(x-13,y-6);g.lineTo(x-2,y-6);
      g.lineTo(x-6,y+8);g.lineTo(x+14,y-15);g.lineTo(x+3,y-15);g.fillStyle=color;g.fill();
    }
    label(name,x,y+20,color,14);
  }
  line(state.path.map(center),"#112d3f",12);
  line(state.path.map(center),"#60ddff",6);
  for(const p of state.path.slice(1,-1)){
    const [x,y]=center(p);dot(x,y,5,"#baf3ff");
  }
  for(const [id,p] of Object.entries(state.pending)){
    const [x,y]=center(p);
    if(key(p)===key(state.target||[]))box(x-33,y-33,66,66,8,"#654d24","#ffce64");
    box(x-21,y-25,42,34,4,"#e6982a","#ffd170");
    box(x-20,y-24,40,10,2,"#ffce6e");
    box(x-5,y-25,10,21,1,"#fff0bc");
    line([[x+9,y+2],[x+15,y+2]],"#754b1d",3);
    label(id,x,y+22,"#ffdb87",18);
  }
  const [x,y]=center(state.robot.position);
  const atDock=key(state.robot.position)===key(m.dock);
  g.save();g.translate(x,y-(atDock?8:0));if(atDock)g.scale(.8,.8);
  g.shadowColor="#47ffd9";g.shadowBlur=15;
  box(-24,-24,48,48,13,"#66f6c8","#c5ffe8");g.shadowBlur=0;
  for(const v of [-1,1])box(26*v-4,-13,8,26,3,"#0b1d30","#9de5d2");
  box(-18,-15,36,21,7,"#11283a");
  for(const v of [-1,1])dot(v*8,-5,4,"#8affd8");
  box(-8,12,16,4,2,"#187b6b");g.restore();
  
  if(state.robot.carrying.length){
    dot(x+23,y-22,13,"#ffc341");label(String(state.robot.carrying.length),x+23,y-21,"#442e08",16);
  }
}
function bars(id,rows){
  const valid=rows.filter(r=>r.cost!==null),max=Math.max(1,...valid.map(r=>r.cost)),min=Math.min(...valid.map(r=>r.cost));
  $(id).replaceChildren(...rows.map(r=>{
    const row=document.createElement("div");row.className="bar-row";
    const label=document.createElement("span");label.textContent=r.algorithm;
    const track=document.createElement("div");track.className="bar-track";
    const bar=document.createElement("i");bar.style.width=r.cost===null?"0":100*r.cost/max+"%";if(r.cost===min)bar.className="best";
    track.append(bar);const val=document.createElement("b");val.textContent=fmt(r.cost);
    row.append(label,track,val);return row;
  }));
}
function table(id,rows,columns){
  const min=Math.min(...rows.filter(r=>r.cost!=null).map(r=>r.cost));
  $(id).replaceChildren(...rows.map(r=>{
    const tr=document.createElement("tr");if(r.cost!=null&&r.cost===min)tr.className="best";
    columns.forEach(k=>{const td=document.createElement("td");td.textContent=fmt(r[k]);tr.append(td)});
    return tr;
  }));
}
function convergence(rows){
  const c=$("convergence"),ctx=c.getContext("2d"),W=c.width,H=c.height;
  ctx.clearRect(0,0,W,H);
  const all=rows.filter(r=>r.history.length);
  const colors=["#8d99a9","#2478c6","#c68e31","#2c9070"];
  $("chartLegend").replaceChildren(...rows.map((r,j)=>{const span=document.createElement("span"),i=document.createElement("i");i.className="dot";i.style.background=colors[j];span.append(i,document.createTextNode(r.algorithm));return span}));
  if(!all.length){set("chartLegend","No feasible tour for all remaining packages.");return}
  const values=all.flatMap(r=>r.history),lo=Math.max(0,Math.min(...values)-2),hi=Math.max(lo+1,Math.max(...values)+2),n=Math.max(1,...all.map(r=>r.history.length-1));
  const X=i=>45+i/n*(W-62),Y=y=>H-30-(y-lo)/(hi-lo)*(H-45);
  ctx.font="14px system-ui";ctx.fillStyle="#647488";ctx.strokeStyle="#e3e8ee";ctx.lineWidth=1;
  for(let i=0;i<=4;i++){const v=lo+(hi-lo)*i/4,py=Y(v);ctx.beginPath();ctx.moveTo(45,py);ctx.lineTo(W-15,py);ctx.stroke();ctx.fillText(v.toFixed(0),6,py+4)}
  ctx.fillText("0",42,H-7);ctx.fillText("Iteration "+n,W-115,H-7);
  rows.forEach((r,j)=>{
    if(!r.history.length)return;
    ctx.beginPath();ctx.strokeStyle=colors[j];ctx.lineWidth=3;ctx.setLineDash(j===0?[6,4]:j===1?[12,5]:j===2?[3,3]:[]);
    for(let i=0;i<=n;i++){const py=Y(r.history[Math.min(i,r.history.length-1)]);i?ctx.lineTo(X(i),py):ctx.moveTo(X(i),py)}
    ctx.stroke();ctx.setLineDash([]);
  });
}
function renderModel(){
  if(!model)return;
  set("trainN",model.training);set("testN",model.testing);set("mae",model.mae);set("r2",fmt(model.r2));
  set("residual","Test RMSE "+model.rmse+" ticks · Training-mean baseline MAE "+model.baseline_mae+" ticks");
  set("equation","Estimated ticks = "+model.slope.toFixed(3)+" × route cost "+(model.intercept<0?"− ":"+ ")+Math.abs(model.intercept).toFixed(3));
}
function renderComparison(data){
  set("benchContext",(data.replay?"Post-mission sample · first package · ":"Snapshot · ")+"T+"+data.tick+" · "+data.scenario+" · ("+data.start.join(", ")+") → ("+data.goal.join(", ")+") · "+data.packages+(data.replay?" sample packages":" pending packages"));
  table("searchResults",data.search,["algorithm","cost","steps","expanded","time_ms","peak_kb"]);bars("searchBars",data.search);
  table("optResults",data.optimization,["algorithm","cost","evaluations","time_ms"]);bars("optBars",data.optimization);
  set("exactCost",data.exact_cost===null?"No feasible tour.":"Exhaustive reference · "+data.exact_cost+" weighted cost units");
  convergence(data.optimization);model=data.model;renderModel();render();
}
issue("init");
