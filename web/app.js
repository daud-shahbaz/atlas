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
  const u=((e.clientX-rect.left)*1800/rect.width-780)/60;
  const v=((e.clientY-rect.top)*1040/rect.height-100)/32;
  const x=Math.round((v+u)/2),y=Math.round((v-u)/2);
  if(x<0||y<0||x>=state.map.width||y>=state.map.height)return;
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
  $("parcel").style.opacity=r.carrying.length?1:0;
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

// Axonometric floor. The click handler above inverts these two basis vectors.
const project=([i,j])=>[780+60*(i-j),100+32*(i+j)];
let previousRobot,animation;
function drawMap(){
  if(!state)return;
  const r=state.robot,old=previousRobot;
  const edit=$("editObstacles").checked;
  set("mapMode",edit?"Edit mode":({standard:"Standard warehouse",weighted:"Weighted floor",disruption:"Disrupted aisles",custom:"Saved warehouse"})[state.scenario]);
  $("map").style.cursor=edit?"crosshair":"default";
  if(old && old.ticks===r.ticks && old.position.join()===r.position.join() && animation){
    paint(animation.at,animation.lift);return;
  }
  previousRobot=r;
  if(animation)cancelAnimationFrame(animation.frame);
  animation=null;
  const target=project(r.position);
  const pickup=old && old.carrying.length<r.carrying.length;
  if(!old||r.ticks<=old.ticks||typeof requestAnimationFrame==="undefined"||
     matchMedia("(prefers-reduced-motion: reduce)").matches||
     (!pickup&&old.position.join()===r.position.join()))return paint(target,1);
  const start=project(old.position),begin=performance.now();
  const duration=Math.min(1000/state.speed, pickup?400:320);
  function frame(now){
    const t=Math.min(1,Math.max(0,(now-begin)/duration));
    const f=running?t:t*t*(3-2*t);
    const at=start.map((v,i)=>v+(target[i]-v)*f);
    const lift=pickup?t:1;
    paint(at,lift);
    animation=t<1?{at,lift,frame:requestAnimationFrame(frame)}:null;
  }
  frame(begin);
}
function paint(at,lift){
  const g=$("map").getContext("2d"),m=state.map,r=state.robot;
  g.clearRect(0,0,1800,1040);
  g.lineJoin="round";g.lineCap="round";
  function path(points,fill,stroke,width=2){
    g.beginPath();points.forEach(([x,y],i)=>i?g.lineTo(x,y):g.moveTo(x,y));
    if(fill){g.closePath();g.fillStyle=fill;g.fill()}
    if(stroke){g.strokeStyle=stroke;g.lineWidth=width;g.stroke()}
  }
  const diamond=(x,y,w)=>[[x-w,y],[x,y-w*8/15],[x+w,y],[x,y+w*8/15]];
  function block(x,y,w,h,top,left,right){
    const [a,b,c,d]=diamond(x,y-h,w),down=([u,v])=>[u,v+h];
    path([a,d,down(d),down(a)],left);
    path([d,c,down(c),down(d)],right);
    path([a,b,c,d],top);
  }
  function label(text,x,y,color,size=21){
    g.font="bold "+size+"px DM Sans, Segoe UI, sans-serif";
    g.textAlign="center";g.textBaseline="middle";g.fillStyle=color;g.fillText(text,x,y);
  }
  const rough=new Set(m.rough.map(String)),seen=new Set(state.visited.map(String));
  const show=$("showSearch").checked;
  path([[60,452],[1020,964],[1740,580],[1740,603],[1020,987],[60,475]],"#a7c5d8");
  path([[60,452],[1020,964],[1020,987],[60,475]],"#c9dfea");
  for(let j=0;j<m.height;j++)for(let i=0;i<m.width;i++){
    const p=[i,j],k=String(p),[x,y]=project(p);
    const cost=rough.has(k);
    path(diamond(x,y,60),show&&seen.has(k)?"#b0efe4":cost?"#fff1d4":(i+j)%2?"#f1f8fc":"#f7fbfe","#d3e4ec",1.6);
    if(cost)for(let n=-1;n<=1;n++)path([[x-17+n*15,y+9+n*8],[x+17+n*15,y-9+n*8]],null,"#f2ca83",4);
  }
  for(const [p,name,color] of [[m.dock,"DOCK","#167fc1"],[m.charger,"⚡","#7860c5"]]){
    const [x,y]=project(p);path(diamond(x,y,56),color);
    label(name,x,y,"white",name==="DOCK"?17:32);
  }
  if(state.trace.length)path([m.dock,...state.trace].map(project),null,"#9bcbd8",5);
  if(state.path.length){
    const route=[at,...state.path.slice(1).map(project)];
    path(route,null,"white",15);path(route,null,"#099ed1",8);
    for(const [x,y] of route.slice(1,-1))path(diamond(x,y,6),"white");
  }
  const objects=[];
  function add(p,draw){objects.push({depth:p[0]+p[1],draw})}
  for(const p of m.shelves)add(p,()=>{
    const [x,y]=project(p);
    path(diamond(x+5,y+4,58),"#bed4e0");
    block(x,y,54,54,"#e1eff6","#6998b4","#426a8a");
    for(const side of [-1,1]){
      for(let row=0;row<2;row++)for(let col=0;col<3;col++){
        const u=5+col*16,v=48-row*24;
        const pt=(a,b)=>[x+side*a,y+29-a*8/15-b];
        path([pt(u,v),pt(u+13,v),pt(u+13,v-16),pt(u,v-16)],side<0?"#c0dbe9":"#94b9d0");
        path([pt(u+4,v-4),pt(u+9,v-4)],null,"#ebf7ff",2);
      }
    }
    path(diamond(x,y-54,52),"#d5e8f3","#f6fcff",3);
    path([[x-24,y-67],[x+24,y-41]],null,"#bad6e6",3);
  });
  for(const p of m.obstacles)add(p,()=>{
    const [x,y]=project(p);block(x,y,49,26,"#ff817a","#cd4949","#a83243");label("×",x,y-26,"white",36);
  });
  function parcel(x,y,w){
    block(x,y,w,w*.79,"#ffdb94","#d68029","#f6aa43");
    path([[x-w*.48,y-w*1.04],[x+w*.48,y-w*.54],[x+w*.48,y-w*.23]],null,"#fff4d9",w*.21);
  }
  const labels=[];
  for(const [id,p] of Object.entries(state.pending)){
    const [x,y]=project(p);
    if(String(p)===String(state.target))path(diamond(x,y,55),"#ffe0a1","#efaa36",4);
    if(String(p)!==String(r.position))add(p,()=>parcel(x,y,38));
    labels.push([id,x,y-72]);
  }
  const [x,y]=at;
  const botDepth=(y-100)/32;
  objects.push({depth:botDepth+.1,draw:()=>{
    path(diamond(x,y+3,53),"#83bdc9");
    block(x,y,49,15,"#115485","#113859","#092c53");
    block(x,y-12,52,27,"#91efe5","#13b7ae","#0879a3");
    path(diamond(x,y-39,42),"#209eaa","white",4);
    path([[x-41,y-28],[x-10,y-12]],null,"#083251",10);
    for(const n of [17,34])path([[x-n,y-7-n*.53],[x-n+5,y-4-n*.53]],null,"#a6fff4",4);
    if(r.carrying.length||Object.values(state.pending).some(p=>String(p)===String(r.position))){
      const z=lift<1?39+32*Math.sin(Math.PI*lift):39;
      parcel(x,y-z,27);
      if(r.carrying.length)label(String(r.carrying.length),x-12,y-z-7,"#593400",15);
    }
  }});
  objects.sort((a,b)=>a.depth-b.depth).forEach(o=>o.draw());
  for(const [id,u,v] of labels){
    g.beginPath();g.roundRect(u-30,v-15,60,30,10);
    g.fillStyle=id===state.destination?"#134460":"#fff";g.fill();
    label(id,u,v,id===state.destination?"white":"#885112",20);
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
