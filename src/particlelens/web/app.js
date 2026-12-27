"use strict";
const $ = id => document.getElementById(id);
const API_VERSION = 3;
const UPDATE_MESSAGE = "Dashboard and server versions do not match. Stop the server, install the complete matching release, restart, and press Ctrl+F5.";
const eventCache = new Map();
let exploreController, eventController;
const state = {busy:true,ready:false,meta:null, data:null, event:null, page:0, selection:null, request:0, eventRequest:0, filters:null, yaw:0, pitch:0, zoom:1, plot:null, layers:true, orbit:false, view:"xy"};
const fmt = (v, d=4) => v == null ? "—" : Number(v).toLocaleString("en-US",{maximumFractionDigits:d});
const scientific = v => v == null ? "—" : v === 0 ? "0" : Math.abs(v)<0.001 ? v.toExponential(3) : fmt(v,6);
const COLORS = {blue:"#34474e", orange:"#cb582b", cyan:"#ba4b24", gold:"#465b62", muted:"#657178", grid:"#c8d2d5"};
function text(id,v){$(id).textContent=v;}
function make(tag,cls,txt){const el=document.createElement(tag);if(cls)el.className=cls;if(txt!==undefined)el.textContent=txt;return el;}
function error(message){const e=$("error");e.hidden=!message;e.textContent=message||"";}
async function get(path,signal){
 const r=await fetch(path,{signal,cache:"no-store"});
 const data=await r.json();if(!r.ok)throw new Error(data.error||"Request failed");return data;
}
function validExplore(d){
 if(d.api_version!==API_VERSION)throw new Error(UPDATE_MESSAGE);
 if(!d.stats||!Array.isArray(d.histogram)||!Array.isArray(d.events)||!Array.isArray(d.residual_bands)||d.residual_bands.length!==5||d.residual_bands.some(n=>!Number.isSafeInteger(n)||n<0)||d.residual_bands.reduce((a,b)=>a+b,0)!==d.stats.events)throw new Error("Invalid analysis response. Restart the matching dashboard release.");
}
function cachedEvent(row,signal){
 if(eventCache.has(row)){const item=eventCache.get(row);eventCache.delete(row);eventCache.set(row,item);return Promise.resolve(item);}
 return get("/api/event?row_id="+row,signal).then(item=>{
  if(item.row_id!==row||![1,2].every(i=>["px","py","pz","e","pt","eta","phi","q"].every(k=>Number.isFinite(item[k+i]))))throw new Error("Invalid event response");
  eventCache.set(row,item);if(eventCache.size>48)eventCache.delete(eventCache.keys().next().value);return item;
 });
}
function params(page=0){const p=new URLSearchParams(state.filters);p.set("width",$("width").value);p.set("sort",$("sort").value);p.set("page",page);return p;}
function setBusy(b){
 state.busy=b;
 $("filters").setAttribute("aria-busy",String(b));
 const disabled=b||!state.ready;
 $("filters").querySelector("button[type=submit]").disabled=disabled;
 for(const id of ["reset","width","sort","review-jump"])$(id).disabled=disabled;
 $("prev").disabled=disabled||!state.data||state.page===0;
 $("next").disabled=disabled||!state.data||state.page===state.data.pages-1;
 updateEventSteppers();
}
function lineItem(target,label,value){const l=make("div","audit-line");l.append(make("span","",label),make("strong","",value));$(target).append(l);}
async function start(){
 setBusy(true);
 try{
  const m=await get("/api/meta");if(m.api_version!==API_VERSION)throw new Error(UPDATE_MESSAGE);state.meta=m;state.ready=true;
  for(const id of ["dataset-label","snapshot-panel","source-meter"])$(id).classList.remove("pending","failed");text("dataset-status","Verified local snapshot");text("snapshot",m.manifest.snapshot_identity.toUpperCase()+" · "+fmt(m.summary.events,0)+" events");
  text("audit-status",m.status);text("quick-status",m.status);$("quick-status").className="status-chip"+(m.status==="PASS"?" positive":"");text("hash",m.manifest.sha256);text("doi","DOI: "+m.manifest.doi);
  for(const r of m.runs){const o=make("option","",String(r.run_id));o.value=r.run_id;$("run").append(o);}
  const p=m.precision;text("quick-delta",scientific(p.float64_max_sql_difference_gev)+" GeV");text("quick-overlap",fmt(p.flagged_residual_overlap_count,0)+" / "+fmt(m.summary.residual_gt_001,0));
  lineItem("audit-precision","SQL vs NumPy float64 maximum",scientific(p.float64_max_sql_difference_gev)+" GeV");
  lineItem("audit-precision","Decimal reference maximum",scientific(p.decimal_max_difference_gev)+" GeV");
  lineItem("audit-precision","Float32 review changes",fmt(p.float32_threshold_classification_changes,0));
  lineItem("audit-precision","Flagged residuals / interval overlap",p.flagged_residual_overlap_count+" / "+m.summary.residual_gt_001);
  const gateCount=m.quality_rules.filter(x=>x.severity==="blocking"&&x.affected>0).length;
  text("quick-gates",String(gateCount));lineItem("audit-quality","Blocking rules with violations",String(gateCount));
  lineItem("audit-quality","Controlled fault scenarios",m.experiments.filter(x=>x.pass).length+" / "+m.experiments.length);
  const info=m.quality_rules.find(x=>x.rule==="same_sign_pair");if(info)lineItem("audit-quality","Same-sign pairs (informational)",fmt(info.affected,0));
  lineItem("audit-quality","Cross-validation",p.cross_validation_pass?"PASS":"BLOCKED");
  state.filters=new URLSearchParams(new FormData($("filters")));
  await refresh(0);
 }catch(e){error(e.message);for(const id of ["dataset-label","snapshot-panel","source-meter"]){$(id).classList.remove("pending");$(id).classList.add("failed");}text("dataset-status","Unable to load dataset");text("snapshot","Unavailable");state.ready=false;setBusy(false);}
}
async function refresh(page=0, preferLast=false){
 if(!state.ready)return;
 const id=++state.request;state.eventRequest++;exploreController?.abort();eventController?.abort();
 exploreController=new AbortController();setBusy(true);error("");
 try{
  const applied=new URLSearchParams(state.filters);const data=await get("/api/explore?"+params(page),exploreController.signal);if(id!==state.request)return;validExplore(data);
  state.appliedFilters=applied;state.appliedSort=$("sort").value;state.data=data;state.page=data.page;state.event=null;
  const s=data.stats;
  text("stat-events",fmt(s.events,0));text("stat-total","of "+fmt(state.meta.summary.events,0)+" source events");
  text("stat-runs",fmt(s.runs,0));text("run-total","of "+fmt(state.meta.summary.runs,0)+" source runs");
  const share=state.meta.summary.events?100*s.events/state.meta.summary.events:0;
  $("selection-meter").setAttribute("aria-valuenow",share.toFixed(3));$("selection-meter").firstElementChild.style.width=share+"%";text("stat-flagged",fmt(s.flagged,0));
  text("stat-percent",s.events?fmt(100*s.flagged/s.events,3)+"% of selection":"No matching events");
  text("stat-max",scientific(s.max_residual));text("stat-p95",s.p95_residual==null?"No matching events":"95th percentile "+scientific(s.p95_residual)+" GeV");
  renderResiduals(data.residual_bands);
  updateTable();drawSpectrum();
  const previous=data.events.find(e=>e.row_id===state.selection);
  if(previous){await choose(previous.row_id);}
  else if(data.events.length){await choose(data.events[preferLast?data.events.length-1:0].row_id);}
  else{state.eventRequest++;state.event=null;state.selection=null;updateEventSteppers();renderDetail();drawViewer();drawProjections();drawSpectrum();}
 }catch(e){if(id===state.request&&e.name!=="AbortError"){if(state.appliedFilters){state.filters=new URLSearchParams(state.appliedFilters);$("width").value=String(state.data.width);$("sort").value=state.appliedSort;}error(e.message+(state.data?" — showing the last loaded results. Apply a valid selection to retry.":""));}}
 finally{if(id===state.request)setBusy(false);}
}
function updateTable(){
 const body=$("events");body.replaceChildren();
 if(!state.data.events.length){const tr=make("tr"),td=make("td","","No matching events");td.colSpan=4;tr.append(td);body.append(tr);}
 for(const e of state.data.events){
  const tr=make("tr","event-row"+(e.row_id===state.selection?" selected":""));tr.tabIndex=0;tr.dataset.id=e.row_id;
  tr.setAttribute("aria-selected",e.row_id===state.selection?"true":"false");
  const id=make("td");id.append(make("span","event-run",String(e.run_id)),make("span","event-id",String(e.event_id)));
  tr.append(id,make("td","",fmt(e.published_mass)),make("td","",fmt(e.recomputed_mass)),make("td",e.absolute_residual>0.01?"warn":"",scientific(e.absolute_residual)));
  tr.onclick=()=>{if(!state.busy)choose(e.row_id);};tr.onkeydown=ev=>{if(ev.key==="Enter"||ev.key===" "){ev.preventDefault();if(!state.busy)choose(e.row_id);}};body.append(tr);
 }
 const d=state.data;text("page-info","Page "+(d.page+1)+" of "+d.pages+" · "+fmt(d.stats.events,0)+" events");
 $("prev").disabled=state.busy||d.page===0;$("next").disabled=state.busy||d.page===d.pages-1;updateEventSteppers();
}
async function choose(row){
 state.selection=row;const id=++state.eventRequest;eventController?.abort();eventController=new AbortController();
 for(const tr of $("events").children){const selected=Number(tr.dataset.id)===row;tr.classList.toggle("selected",selected);tr.setAttribute("aria-selected",String(selected));}
 updateEventSteppers();
 if(!eventCache.has(row)){
  state.event=null;renderDetail();text("viewer-event","Loading event…");text("detail-id","Loading event…");drawViewer();drawProjections();drawSpectrum();
 }
 try{const data=await cachedEvent(row,eventController.signal);if(id!==state.eventRequest)return;state.event=data;renderDetail();drawViewer();drawProjections();drawSpectrum();}
 catch(e){if(id===state.eventRequest&&e.name!=="AbortError"){state.event=null;state.selection=null;updateTable();renderDetail();drawViewer();drawProjections();drawSpectrum();error(e.message);}}
}
function renderDetail(){
 const e=state.event;
 text("hero-mass",e?fmt(e.published_mass,4):"—");
 for(let i=1;i<=2;i++){
  text("muon"+i+"-p",e?fmt(magnitude(vector(e,i)),3)+" GeV":"—");
  text("muon"+i+"-info",e?"|p| · charge "+(e["q"+i]>0?"+":"")+e["q"+i]+" · pT "+fmt(e["pt"+i],2):"|p| · GeV");
 }
 const fields=[["Type","type"],["Charge","q"],["Energy","e"],["pₓ","px"],["pᵧ","py"],["p_z","pz"],["pT","pt"],["η","eta"],["φ","phi"]];
 text("viewer-event",e?"Run "+e.run_id+" / Event "+e.event_id:"No event matches filters");
 text("detail-id",e?"Run "+e.run_id+" / Event "+e.event_id:"No event selected");
 text("event-review",e?(e.absolute_residual>0.01?"REVIEW":"WITHIN SCREEN"):"—");
 $("event-review").className="status-chip"+(e&&e.absolute_residual<=0.01?" positive":"");
 text("d-published",e?fmt(e.published_mass,5):"—");text("d-computed",e?fmt(e.recomputed_mass,5):"—");text("d-residual",e?scientific(e.absolute_residual):"—");
 const rows=$("muons");rows.replaceChildren();
 for(const [label,key] of fields){const tr=make("tr");tr.append(make("td","",label));for(let i=1;i<=2;i++){let val=e?e[key+i]:null;tr.append(make("td",i===1?"m1":"m2",typeof val==="string"?val:fmt(val,5)));}rows.append(tr);}
}
function surface(id){
 const c=$(id), b=c.getBoundingClientRect();if(b.width<1||b.height<1)return null;
 const scale=Math.min(window.devicePixelRatio||1,2,Math.sqrt(1800000/(b.width*b.height))),width=Math.round(b.width*scale),height=Math.round(b.height*scale);
 if(c.width!==width)c.width=width;if(c.height!==height)c.height=height;
 const ctx=c.getContext("2d");ctx.setTransform(scale,0,0,scale,0,0);ctx.clearRect(0,0,b.width,b.height);return{c,ctx,w:b.width,h:b.height};
}
function stroke(ctx,points,color,width=1,dash=[]){
 if(points.length===0)return;ctx.beginPath();ctx.moveTo(...points[0]);for(const p of points.slice(1))ctx.lineTo(...p);ctx.strokeStyle=color;ctx.lineWidth=width;ctx.setLineDash(dash);ctx.stroke();ctx.setLineDash([]);
}
function label(ctx,value,x,y,color=COLORS.muted,align="center",size=10){ctx.fillStyle=color;ctx.textAlign=align;ctx.font=size+"px system-ui";ctx.fillText(value,x,y);}
function drawSpectrum(){
 state.plot=null;$("chart-tip").hidden=true;const s=surface("spectrum");if(!s||!state.data)return;const{ctx,w,h}=s;
 const d=state.data, bins=d.histogram, left=45,right=12,top=15,bottom=34, pw=Math.max(1,w-left-right),ph=h-top-bottom;
 if(!bins.length){label(ctx,"No events in selection",w/2,h/2,COLORS.muted,"center",13);state.plot=null;return;}
 const indices=bins.map(b=>b.bin), minBin=Math.min(...indices), maxBin=Math.max(...indices);
 const byBin=new Map(bins.map(b=>[b.bin,b]));
 const ordered=Array.from({length:maxBin-minBin+1},(_,i)=>byBin.get(i+minBin)||{bin:i+minBin,published_count:0,computed_count:0});
 const logX=$("log-x").checked,logY=$("log-y").checked;
 const maxCount=Math.max(1,...bins.map(b=>Math.max(b.published_count,b.computed_count)));
 const lower=(minBin+0.5)*d.width,upper=(maxBin+0.5)*d.width;
 const xMin=logX?Math.log10(Math.max(d.width/2,minBin*d.width)):minBin*d.width;
 const xMax=logX?Math.log10(Math.max(upper+d.width/2,lower+d.width/2)):(maxBin+1)*d.width;
 const roundMax=logY?Math.log10(maxCount+1):Math.ceil(maxCount/5)*5;
 function x(m){return left+( (logX?Math.log10(Math.max(m,d.width/2)):m)-xMin)/(xMax-xMin||1)*pw;}
 function y(n){return top+ph-(logY?Math.log10(n+1):n)/roundMax*ph;}
 const ticks=logY?[0,1,10,100,1000,10000,100000].filter(n=>n<=maxCount):Array.from({length:6},(_,i)=>roundMax*i/5);
 for(const tick of ticks){const yy=y(tick);stroke(ctx,[[left,yy],[left+pw,yy]],COLORS.grid);label(ctx,fmt(tick,0),left-7,yy+3,COLORS.muted,"right");}
 const ticksX=logX?[0.1,0.5,1,2,5,10,20,50,100,150].filter(n=>Math.log10(n)>=xMin&&Math.log10(n)<=xMax):Array.from({length:5},(_,i)=>xMin+(xMax-xMin)*i/4);
 for(const m of ticksX){const xx=x(m);if(xx<left||xx>left+pw)continue;stroke(ctx,[[xx,top],[xx,top+ph]],"#c8d2d5");label(ctx,fmt(m,2),xx,h-17);}
 stroke(ctx,[[left,top],[left,top+ph],[left+pw,top+ph]],"#71858d");
 label(ctx,"Mass (GeV)"+(logX?" · log axis":""),left+pw/2,h-3);
 ctx.save();ctx.translate(12,top+ph/2);ctx.rotate(-Math.PI/2);label(ctx,logY?"Count · log₁₀(n+1)":"Event count",0,0);ctx.restore();
 ctx.save();ctx.beginPath();ctx.rect(left,top,pw,ph);ctx.clip();
 for(const [field,color,visible,dash] of [["published_count",COLORS.blue,$("show-published").checked,[]],["computed_count",COLORS.orange,$("show-computed").checked,[5,3]]]){
  if(!visible)continue;
  const points=[];for(const b of ordered){const a=x(b.bin*d.width),z=x((b.bin+1)*d.width),yy=y(b[field]);points.push([a,yy],[z,yy]);}
  if(field==="published_count"){
   const fill=ctx.createLinearGradient(0,top,0,top+ph);fill.addColorStop(0,"#62778032");fill.addColorStop(1,"#62778003");
   polygon(ctx,[[points[0][0],top+ph],...points,[points[points.length-1][0],top+ph]],fill,null);
  }
  stroke(ctx,points,color,1.5,dash);
 }
 if(state.event){
  const selectedX=x(state.event.published_mass);
  if(selectedX>=left&&selectedX<=left+pw)stroke(ctx,[[selectedX,top],[selectedX,top+ph]],"#b94b20bb",1,[4,3]);
 }
 ctx.restore();
 state.plot={ordered,x,w,h,left,right,top,bottom,width:d.width};
}
$("spectrum").addEventListener("mousemove",ev=>{
 const p=state.plot,tip=$("chart-tip");if(!p)return;
 const bb=ev.currentTarget.getBoundingClientRect(),mx=ev.clientX-bb.left,my=ev.clientY-bb.top;
 if(mx<p.left||mx>p.w-p.right||my<p.top||my>p.h-p.bottom){tip.hidden=true;return;}
 let lo=0,hi=p.ordered.length-1;
 while(lo<hi){const mid=(lo+hi)>>1;const center=i=>p.x((p.ordered[i].bin+.5)*p.width);if(mx>(center(mid)+center(mid+1))/2)lo=mid+1;else hi=mid;}
 const best=p.ordered[lo];
 if(!best)return;
 tip.textContent=fmt(best.bin*p.width,3)+"–"+fmt((best.bin+1)*p.width,3)+" GeV\nPublished: "+fmt(best.published_count,0)+"\nRecomputed: "+fmt(best.computed_count,0);
 tip.hidden=false;tip.style.left=Math.max(5,Math.min(p.w-tip.offsetWidth-8,mx+12))+"px";tip.style.top=Math.max(5,Math.min(p.h-tip.offsetHeight-6,my+8))+"px";
});
$("spectrum").addEventListener("mouseleave",()=>$("chart-tip").hidden=true);
function vector(e,i){return [e["px"+i],e["py"+i],e["pz"+i]];}
function magnitude(v){return Math.hypot(...v);}
function normalVectors(){
 if(!state.event)return[];
 const v=[vector(state.event,1),vector(state.event,2)], max=Math.max(...v.map(magnitude),1e-9), direction=$("vector-scale").value==="direction";
 return v.map(x=>x.map(a=>a/(direction?Math.max(magnitude(x),1e-9):max)));
}
const TAU=Math.PI*2;
function circle(ctx,x,y,r,fill,outline,width=1){
 ctx.beginPath();ctx.arc(x,y,r,0,TAU);if(fill){ctx.fillStyle=fill;ctx.fill();}if(outline){ctx.strokeStyle=outline;ctx.lineWidth=width;ctx.stroke();}
}
function polygon(ctx,points,fill,outline,width=.6){
 if(points.length<3)return;
 ctx.beginPath();ctx.moveTo(points[0][0],points[0][1]);for(const point of points.slice(1))ctx.lineTo(point[0],point[1]);ctx.closePath();
 if(fill){ctx.fillStyle=fill;ctx.fill();}if(outline){ctx.strokeStyle=outline;ctx.lineWidth=width;ctx.stroke();}
}
function arcPoints(r,z,start=0,end=TAU,segments=60){
 return Array.from({length:segments+1},(_,i)=>{const t=start+(end-start)*i/segments;return[r*Math.cos(t),r*Math.sin(t),z];});
}
function drawGuide(ctx,w,h){
 const cx=w*.5,cy=h*.51,r=Math.min(w*.46,h*.43);
 const halo=ctx.createRadialGradient(cx,cy,4,cx,cy,r*1.55);
 halo.addColorStop(0,"#d1b19a67");halo.addColorStop(.42,"#e3e7e873");halo.addColorStop(1,"#e2e8ea00");
 ctx.fillStyle=halo;ctx.fillRect(0,0,w,h);
 // Screen-space reticle is a navigation guide, not detector data.
 for(let i=0;i<w;i+=24)stroke(ctx,[[i,0],[i,h]],"#52666d14",.6);
 for(let j=0;j<h;j+=24)stroke(ctx,[[0,j],[w,j]],"#52666d14",.6);
 for(const ratio of [.7,.91,1.0,1.08]){
  circle(ctx,cx,cy,r*ratio,null,ratio===1.0?"#70848a70":"#7f929846",ratio===1.0?1.1:.6);
 }
 for(let i=0;i<120;i++){
  const a=i/120*TAU,l=i%10===0?10:i%5===0?5:2.8;
  const start=[cx+r*Math.cos(a),cy+r*Math.sin(a)], end=[cx+(r+l)*Math.cos(a),cy+(r+l)*Math.sin(a)];
  stroke(ctx,[start,end],i%10===0?"#556970aa":"#75898f70",i%10===0?1.2:.7);
 }
 for(const a of [0,Math.PI/2,Math.PI,3*Math.PI/2]){
  stroke(ctx,[[cx+(r*1.11)*Math.cos(a),cy+(r*1.11)*Math.sin(a)],[cx+(r*1.21)*Math.cos(a),cy+(r*1.21)*Math.sin(a)]],"#5f737a99",1);
 }
 // Corners clarify the bounds of the interactive viewport.
 for(const [x,y,dx,dy] of [[9,9,1,1],[w-9,9,-1,1],[9,h-9,1,-1],[w-9,h-9,-1,-1]]){
  stroke(ctx,[[x+14*dx,y],[x,y],[x,y+14*dy]],"#62747ba0",1);
 }
}
function makeProject(w,h){
 const cy=h*.51,cx=w*.5,scale=Math.min(w/4.35,h/3.22)*state.zoom;
 const cY=Math.cos(state.yaw),sY=Math.sin(state.yaw),cP=Math.cos(state.pitch),sP=Math.sin(state.pitch);
 return function project(v){const [x,y,z]=v,a=x*cY-z*sY,b=x*sY+z*cY;return[cx+a*scale,cy-(y*cP-b*sP)*scale,b*cP+y*sP];};
}
function drawApparatus(ctx,project){
 const faces=[];
 function face(points,fill,line){
  const projected=points.map(project),depth=projected.reduce((sum,p)=>sum+p[2],0)/projected.length;
  faces.push({points:projected,depth,fill,line});
 }
 // Original symbolic barrel: three nested open cylindrical layers.
 // All lengths are arbitrary, dimensionless visual guides.
 const layers=[
  {r:1.14,z:1.38,thickness:.13,color:[191,201,203],edge:"#788b9085",panels:20},
  {r:.88,z:1.23,thickness:.10,color:[214,104,55],edge:"#bd602fa8",panels:24},
  {r:.59,z:1.02,thickness:.075,color:[81,97,102],edge:"#72878cb0",panels:24}
 ];
 for(const [li,l] of layers.entries()){
  const step=TAU/l.panels;
  for(let i=0;i<l.panels;i++){
   const a=i*step+.018,b=(i+1)*step-.018,mid=(a+b)/2;
   // Remove a fixed wedge of external layers, so the vectors remain visible.
   // The slit rotates with the schematic, not with the measured momenta.
   const cut=mid>Math.PI*.10&&mid<Math.PI*.79;
   if(cut&&li<2)continue;
   const radial=(r,t,z)=>[r*Math.cos(t),r*Math.sin(t),z];
   const shade=.49+.38*Math.abs(Math.cos(mid-state.yaw))+.13*Math.sin(mid);
   const [r,g,bl]=l.color.map(c=>Math.max(0,Math.min(255,Math.round(c*shade))));
   const fill=(alpha)=>"rgba("+r+","+g+","+bl+","+alpha+")";
   const ri=l.r-l.thickness;
   for(const z of [-l.z, l.z]){
    face([radial(l.r,a,z),radial(l.r,b,z),radial(ri,b,z),radial(ri,a,z)],fill(.82),l.edge);
   }
   if(li===0){
    // Structural panels only at barrel ends, leaving the interior exposed.
    for(const [z0,z1] of [[-l.z,-l.z+.24],[l.z-.24,l.z]]){
     face([radial(l.r,a,z0),radial(l.r,b,z0),radial(l.r,b,z1),radial(l.r,a,z1)],fill(.70),l.edge);
    }
   }else{
    const divisions=li===1?3:5;
    for(let j=0;j<divisions;j++){
      const z0=-l.z+2*l.z*j/divisions+.015,z1=-l.z+2*l.z*(j+1)/divisions-.015;
      face([radial(l.r,a,z0),radial(l.r,b,z0),radial(l.r,b,z1),radial(l.r,a,z1)],fill(li===1?.22:.12),l.edge);
    }
   }
  }
 }
 faces.sort((a,b)=>a.depth-b.depth);
 for(const f of faces)polygon(ctx,f.points,f.fill,f.line,.7);
 // Draw inner circular wire guides and end rings; they convey orientation only.
 for(const z of [-1.44,-.75,0,.75,1.44]){
  for(const r of [.27,.43]){
   stroke(ctx,arcPoints(r,z).map(project),"#64797f68",.75);
  }
 }
 for(const z of [-1.45,1.45]){
  const ring=arcPoints(1.19,z).map(project);stroke(ctx,ring,"#586b71ad",1.65);
  stroke(ctx,arcPoints(1.25,z).map(project),"#61767aa0",.85);
  for(let i=0;i<28;i++){
   const t=i/28*TAU;
   stroke(ctx,[project([1.19*Math.cos(t),1.19*Math.sin(t),z]),project([1.25*Math.cos(t),1.25*Math.sin(t),z])],"#76888caa",.85);
  }
 }
 for(let i=0;i<12;i++){
  const t=i/12*TAU,r=1.15;
  if(t>Math.PI*.1&&t<Math.PI*.79)continue;
  stroke(ctx,[project([r*Math.cos(t),r*Math.sin(t),-1.38]),project([r*Math.cos(t),r*Math.sin(t),1.38])],"#7c8c9180",1.1);
 }
}
function arrow(ctx,a,b,color,name,glow=0){
 const length=Math.hypot(b[0]-a[0],b[1]-a[1]);
 if(length<1){circle(ctx,b[0],b[1],3,color,"#ecf9ff",.5);return;}
 const t=Math.atan2(b[1]-a[1],b[0]-a[0]),head=Math.min(12,length*.45);
 ctx.save();ctx.shadowBlur=glow;ctx.shadowColor=color;stroke(ctx,[a,b],color,3.2);
 polygon(ctx,[b,[b[0]-head*Math.cos(t-.48),b[1]-head*Math.sin(t-.48)],[b[0]-head*Math.cos(t+.48),b[1]-head*Math.sin(t+.48)]],color,null);ctx.restore();
 if(name)label(ctx,name,b[0]+13*Math.cos(t),b[1]+13*Math.sin(t),color,"center",11);
}
function drawAxisWidget(ctx,project,w,h){
 const base=[w-48,h*.54],center=project([0,0,0]),axes=[[[1,0,0],"X","#ae441e"],[[0,1,0],"Y","#526d74"],[[0,0,1],"Z","#94603f"]];
 circle(ctx,base[0],base[1],22,"#f8fafaed","#99a7aa",.8);
 for(const [v,name,color] of axes){
  const p=project(v),d=[p[0]-center[0],p[1]-center[1]],len=Math.hypot(...d);
  if(len<1){circle(ctx,base[0],base[1],2,color);continue;}
  const end=[base[0]+d[0]/len*18,base[1]+d[1]/len*18];
  stroke(ctx,[base,end],color,1.7);label(ctx,name,end[0]+d[0]/len*7,end[1]+d[1]/len*7+3,color,"center",9);
 }
}
// The circular housing is an original instrument illustration, NOT detector geometry.
// Its segmented metal surfaces, decorative scale and grooves encode no measurements.
function ringArc(ctx,cx,cy,r,start,end,color,width=1){
 if(r<=0)return;
 ctx.beginPath();ctx.arc(cx,cy,r,start,end);ctx.strokeStyle=color;ctx.lineWidth=width;ctx.stroke();
}
function ringSector(ctx,cx,cy,outer,inner,start,end,fill,edge){
 ctx.beginPath();ctx.arc(cx,cy,outer,start,end);ctx.arc(cx,cy,inner,end,start,true);ctx.closePath();
 ctx.fillStyle=fill;ctx.fill();if(edge){ctx.strokeStyle=edge;ctx.lineWidth=.8;ctx.stroke();}
}
function radialPoint(cx,cy,r,t){return[cx+r*Math.cos(t),cy+r*Math.sin(t)];}
function drawArcticLens(ctx,w,h){
 const cx=w*.5,cy=h*.52,r=Math.max(1,Math.min(w*.445,(h-45)*.445))*state.zoom;
 const point=(q,a)=>radialPoint(cx,cy,r*q,a);
 const ring=(q,fill,edge,sw=1)=>circle(ctx,cx,cy,r*q,fill,edge,sw);
 const arc=(q,a,b,color,sw)=>ringArc(ctx,cx,cy,r*q,a,b,color,sw);
 const sector=(outer,inner,a,b,fill,edge)=>ringSector(ctx,cx,cy,r*outer,r*inner,a,b,fill,edge);
 const bevel=ctx.createLinearGradient(cx-r,cy-r,cx+r,cy+r);
 bevel.addColorStop(0,"#ffffff");bevel.addColorStop(.35,"#f2f5f5");bevel.addColorStop(.7,"#b9c5c8");bevel.addColorStop(1,"#eef1f2");
 const metal=ctx.createRadialGradient(cx-r*.2,cy-r*.21,r*.15,cx,cy,r*.93);
 metal.addColorStop(0,"#fcfdfd");metal.addColorStop(.80,"#f6f8f8");metal.addColorStop(.94,"#d9e0e2");metal.addColorStop(1,"#aebbc0");
 const shadow=ctx.createRadialGradient(cx,cy+r*.025,r*.68,cx,cy+r*.025,r*1.14);
 shadow.addColorStop(0,"#61727918");shadow.addColorStop(.79,"#52666c28");shadow.addColorStop(1,"#52666c00");
 ctx.fillStyle=shadow;ctx.fillRect(cx-r*1.2,cy-r*1.2,r*2.4,r*2.4);
 // An external circular reference scale stays legible against the light surface.
 ring(1.025,null,"#a7b5b9",.9);ring(.981,null,"#aab8bc",.7);
 for(let i=0;i<144;i++){
  const t=i/144*TAU,major=i%12===0;
  stroke(ctx,[point(.993,t),point(major?1.035:1.009,t)],major?"#526168":"#a2afb4",major?1.4:.7);
 }
 for(const [t,txt] of [[0,"+X"],[-Math.PI/2,"+Y"],[Math.PI,"−X"],[Math.PI/2,"−Y"]]){
  const [x,y]=point(1.09,t);label(ctx,txt,x,y+3,"#53636a","center",10);
 }
 if(state.layers){
  // Thick ceramic outer ring, a dark machined annulus and orange tiled core.
  ctx.save();ctx.shadowColor="#22353b49";ctx.shadowBlur=Math.max(8,r*.075);ctx.shadowOffsetY=r*.025;ring(.95,bevel,"#a5b3b8",1.4);ctx.restore();
  ring(.93,metal,"#f8fafb",1.5);ring(.875,"#253035","#6f7c81",1.1);
  ring(.839,"#11191c","#151f23",1);ring(.796,"#c8d0d2","#30393e",1);
  ring(.771,"#3b2620","#542a1c",2);
  const core=ctx.createRadialGradient(cx-r*.17,cy-r*.15,r*.025,cx,cy,r*.76);
  core.addColorStop(0,"#361d16");core.addColorStop(.32,"#6b2c1a");core.addColorStop(.64,"#bf4d26");core.addColorStop(.87,"#ef8b4d");core.addColorStop(1,"#9b391c");
  ring(.752,core,"#f4b18a",1.1);
  // Broad shell segments provide a tactile machined surface. They are fixed
  // regardless of event ID and must never be read as detector hits.
  for(let i=0;i<16;i++){
   const a=i*TAU/16+.021,b=(i+1)*TAU/16-.021;
   const colors=["#eef1f1","#c5ced0","#f7f9f9","#293338"];
   sector(.942,.891,a,b,colors[i%4],"#f6f8f8");
   sector(.879,.844,a+.012,b-.008,i%4===0?"#bb5128":"#354147","#667378");
   if(i%3===0)sector(.916,.858,a+.05,b-.05,"#f4f6f6","#b1bfc2");
  }
  for(let i=0;i<36;i++){
   const a=i*TAU/36+.008,b=(i+1)*TAU/36-.008;
   const cs=["#db6335","#bc4b27","#ee854a","#8d361f"];
   sector(.738,.668,a,b,cs[i%4],"#70351f");
   sector(.656,.614,a+.008,b-.008,i%5===0?"#ffbc8b":"#9e3e20","#e77c49");
  }
  // Finely grooved ceramic insert: concentric etched segments, never tracks.
  for(let i=0;i<72;i++){
   const a=i*TAU/72+.008,b=(i+1)*TAU/72-.008;
   sector(.599,.565,a,b,i%3===0?"#f49a67":i%3===1?"#bd502a":"#d7713c","#844020");
  }
  for(let j=0;j<5;j++){
   const rr=.54-j*.062;
   arc(rr,0,TAU,j%2===0?"#f9b28b93":"#4c271cad",j%2===0?1:.8);
   for(let i=0;i<12;i++){
    const a=i*TAU/12+j*.12;
    arc(rr,a+.04,a+.16,i%3===0?"#fff1d6c9":"#f0905c9d",j===0?1.5:1.1);
   }
  }
  ring(.36,null,"#f4b29180",1);ring(.272,null,"#f7d0b2ae",1);
  for(const a of [-2.6,-.75,1.39,2.72]){
   arc(.33,a,a+.43,"#ffe5c9",Math.max(1.6,r*.012));
   arc(.46,a+.18,a+.58,"#e2a481aa",1.2);
   const p=point(.903,a+.06);circle(ctx,p[0],p[1],r*.018,"#cad3d5","#6a797e",.8);circle(ctx,p[0],p[1],r*.0075,"#3a464a",null);
  }
  for(const a of [-2.25,-.58,1.14,2.68]){
   arc(.965,a,a+.32,"#637279",r*.021);
   arc(.952,a+.32,a+.49,"#fafbfb",r*.013);
  }
  ring(.78,null,"#f3c7ad9e",1);ring(.847,null,"#f2f5f5",2.4);
 }
 // Actual normalized XY projections: no random points or simulated particle tracks.
 const dark=state.layers,ref=dark?"#ffead5aa":"#64777c80";
 for(const a of [0,Math.PI/2,Math.PI,3*Math.PI/2]){
  stroke(ctx,[point(.105,a),point(.54,a)],ref,.8,[3,6]);
 }
 ring(.129,null,dark?"#ffd9b1":"#52666d",1.5);ring(.083,null,dark?"#f8e6cf":"#52666d",2);
 ring(.022,dark?"#ffece2":"#394b51",dark?"#ca6c36":"#ffffff",1.5);
 const vecs=normalVectors();
 for(let i=0;i<vecs.length;i++){
  const v=vecs[i],p=[cx+v[0]*r*.64,cy-v[1]*r*.64];
  const color=dark?(i===0?"#ffab62":"#fdf3e4"):(i===0?"#b94b20":"#394d53");
  const a=[cx,cy],len=Math.hypot(p[0]-cx,p[1]-cy);
  if(len>2){
   stroke(ctx,[a,p],dark?"#48261b":"#f3f6f6",6.5);
   arrow(ctx,a,p,color,"",dark?2:0);
   circle(ctx,p[0],p[1],4.5,color,dark?"#4e261b":"#f7f9f9",1.2);
   const ux=(p[0]-cx)/len,uy=(p[1]-cy)/len;
   const q=[p[0]+ux*19+(i===0?-7:7),p[1]+uy*19];
   stroke(ctx,[p,q],color,1);label(ctx,"μ"+(i+1),q[0],q[1]+(uy>0?10:-3),color,"center",12);
  }else circle(ctx,p[0],p[1],3,color,null);
 }
 if(!vecs.length)label(ctx,"No event selected",cx,cy+r*.52,dark?"#fff2dd":COLORS.muted,"center",13);
 text("zoom-label",state.zoom.toFixed(1)+"×");
}

function drawViewer(){
 const s=surface("viewer");if(!s)return;const{ctx,w,h}=s;
 if(state.view==="xy"){drawArcticLens(ctx,w,h);return;}
 drawGuide(ctx,w,h);const project=makeProject(w,h),origin=project([0,0,0]);
 if(state.layers)drawApparatus(ctx,project);
 // Beam axis and coordinate directions are symbolic reference guides.
 stroke(ctx,[project([0,0,-1.75]),project([0,0,1.75])],"#78898f9a",1.1,[5,5]);
 for(const v of [[1.32,0,0],[0,1.32,0]]){
  stroke(ctx,[project(v.map(n=>-n)),project(v)],"#82949860",.9,[3,4]);
 }
 const halo=ctx.createRadialGradient(origin[0],origin[1],0,origin[0],origin[1],34);
 halo.addColorStop(0,"#e6b18770");halo.addColorStop(.22,"#c17e4c3b");halo.addColorStop(1,"#c17e4c00");
 ctx.fillStyle=halo;ctx.fillRect(origin[0]-34,origin[1]-34,68,68);
 circle(ctx,origin[0],origin[1],17,null,"#bc69436f",1);
 circle(ctx,origin[0],origin[1],4,"#fdfaf5","#ad5c33",1);
 // The only measured marks in the apparatus are these two momentum arrows.
 const vecs=normalVectors();
 for(let i=0;i<vecs.length;i++){
  const p=project(vecs[i].map(v=>v*1.48)),color=i===0?COLORS.cyan:COLORS.gold;
  arrow(ctx,origin,p,color,"");
  if(Math.hypot(p[0]-origin[0],p[1]-origin[1])>4){
   circle(ctx,p[0],p[1],5,null,color,1.2);circle(ctx,p[0],p[1],9,null,color+"60",.8);
   const dx=p[0]-origin[0],dy=p[1]-origin[1],side=dx>=0?1:-1;
   const lx=Math.max(22,Math.min(w-22,p[0]+side*(i===0?28:48))),ly=Math.max(77,Math.min(h-76,p[1]+(i===0?-18:18)));
   stroke(ctx,[[p[0],p[1]],[lx,ly]],color+"b0",.9);
   label(ctx,"μ"+(i+1),lx,ly+(i===0?-3:11),color,"center",12);
  }
 }
 drawAxisWidget(ctx,project,w,h);
 if(!vecs.length)label(ctx,"No event selected",w/2,h*.82,COLORS.muted,"center",13);
 text("zoom-label",state.zoom.toFixed(1)+"×");
}
function drawProjection(id,axes,axisLabels){
 const s=surface(id);if(!s)return;const{ctx,w,h}=s;const cx=w/2,cy=h/2,scale=Math.min(w,h)*.37;
 for(const r of [.5,1])circle(ctx,cx,cy,scale*r,null,"#a3b3b7",.75);
 for(let i=0;i<24;i++){const t=i/24*TAU;stroke(ctx,[[cx+scale*Math.cos(t),cy+scale*Math.sin(t)],[cx+(scale+3)*Math.cos(t),cy+(scale+3)*Math.sin(t)]],"#82969d",.75);}
 stroke(ctx,[[cx-scale-3,cy],[cx+scale+3,cy]],"#89999f");stroke(ctx,[[cx,cy-scale-3],[cx,cy+scale+3]],"#89999f");
 label(ctx,axisLabels[0],cx+scale+8,cy-3);label(ctx,axisLabels[1],cx+6,cy-scale-5);
 const vectors=normalVectors();for(let i=0;i<vectors.length;i++){const v=vectors[i];arrow(ctx,[cx,cy],[cx+v[axes[0]]*scale,cy-v[axes[1]]*scale],i===0?COLORS.cyan:COLORS.gold);}
}
function drawProjections(){drawProjection("xy",[0,1],["x","y"]);drawProjection("xz",[0,2],["x","z"]);}

function renderResiduals(counts){
 const container=$("residual-bands");container.replaceChildren();
 const labels=["≤ 0.0001","0.0001–0.001","0.001–0.01","0.01–0.1","> 0.1"];
 const max=Math.max(1,...counts);
 counts.forEach((count,i)=>{
  const row=make("div","residual-row"+(i>=3?" warn":""));
  const bar=make("div","residual-track"),fill=make("span","residual-fill");
  fill.style.width=100*Math.log10(count+1)/Math.log10(max+1)+"%";bar.append(fill);
  row.append(make("span","",labels[i]),bar,make("span","residual-count",fmt(count,0)));
  row.title=labels[i]+" GeV ("+fmt(count,0)+" events); upper bound included except > 0.1";
  container.append(row);
 });
}
function updateEventSteppers(){
 const d=state.data;
 const index=d?d.events.findIndex(e=>e.row_id===state.selection):-1;
 $("event-back").disabled=state.busy||!d||!d.events.length||index<=0&&d.page===0;
 $("event-forward").disabled=state.busy||!d||!d.events.length||index===d.events.length-1&&d.page===d.pages-1;
}
function stepEvent(delta){
 if(state.busy||!state.data||!state.data.events.length)return;
 const d=state.data, index=d.events.findIndex(e=>e.row_id===state.selection), next=index+delta;
 if(next>=0&&next<d.events.length)choose(d.events[next].row_id);
 else if(next<0&&d.page>0)refresh(d.page-1,true);
 else if(next>=d.events.length&&d.page+1<d.pages)refresh(d.page+1);
}
function setView(view, yaw,pitch){
 state.view=view;state.yaw=yaw;state.pitch=pitch;
 for(const [id,value] of [["view-3d","3d"],["view-end","xy"],["view-side","xz"]]){
  const on=view===value;$(id).setAttribute("aria-pressed",String(on));$(id).classList.toggle("active",on);
 }
 drawViewer();
}
function updateZoom(factor){state.zoom=Math.max(.6,Math.min(2.1,state.zoom*factor));drawViewer();}
function updateOrbit(active){
 state.orbit=active;$("orbit-toggle").classList.toggle("active",active);$("orbit-toggle").setAttribute("aria-pressed",String(active));
 if(active){state.view="3d";setView("3d",state.yaw,state.pitch);lastTime=0;lastDraw=0;if(!framePending){framePending=true;requestAnimationFrame(orbitFrame);}}
}
let framePending=false,lastTime=0,lastDraw=0;
function orbitFrame(time){
 framePending=false;
 if(!state.orbit){lastTime=0;return;}
 if(document.hidden){lastTime=0;if(!framePending){framePending=true;requestAnimationFrame(orbitFrame);}return;}
 const dt=lastTime?Math.min(time-lastTime,40):0;lastTime=time;
 state.yaw=(state.yaw+dt*.00043)%TAU;if(!lastDraw||time-lastDraw>=30){lastDraw=time;drawViewer();}
 if(!framePending){framePending=true;requestAnimationFrame(orbitFrame);}
}
let redrawPending=false;
function queueViewer(){if(!redrawPending){redrawPending=true;requestAnimationFrame(()=>{redrawPending=false;drawViewer();});}}
function rotateBy(dx,dy){updateOrbit(false);state.yaw=(state.yaw+dx)%TAU;state.pitch=Math.max(-Math.PI/2,Math.min(Math.PI/2,state.pitch+dy));if(state.view!=="3d")setView("3d",state.yaw,state.pitch);else queueViewer();}
let drag=null;
$("viewer").addEventListener("pointerdown",e=>{updateOrbit(false);drag=[e.clientX,e.clientY];e.currentTarget.setPointerCapture(e.pointerId);});
$("viewer").addEventListener("pointermove",e=>{if(!drag)return;rotateBy((e.clientX-drag[0])*.009,(e.clientY-drag[1])*.009);drag=[e.clientX,e.clientY];});
for(const type of ["pointerup","pointercancel","lostpointercapture"]){$("viewer").addEventListener(type,()=>drag=null);}
$("viewer").addEventListener("wheel",e=>{e.preventDefault();state.zoom=Math.max(.6,Math.min(2.1,state.zoom*Math.exp(-e.deltaY*.001)));queueViewer();},{passive:false});
$("viewer").addEventListener("keydown",e=>{
 const directions={ArrowLeft:[-.1,0],ArrowRight:[.1,0],ArrowUp:[0,-.1],ArrowDown:[0,.1]};
 if(directions[e.key]){e.preventDefault();rotateBy(...directions[e.key]);}
 if(e.key==="+"||e.key==="="){e.preventDefault();updateZoom(1.12);}
 if(e.key==="-"){e.preventDefault();updateZoom(1/1.12);}
});
$("zoom-in").onclick=()=>updateZoom(1.15);$("zoom-out").onclick=()=>updateZoom(1/1.15);
$("view-3d").onclick=()=>{updateOrbit(false);setView("3d",-.95,.32);};
$("view-end").onclick=()=>{updateOrbit(false);setView("xy",0,0);};
$("view-side").onclick=()=>{updateOrbit(false);setView("xz",0,-Math.PI/2);};
$("layer-toggle").onclick=()=>{state.layers=!state.layers;$("layer-toggle").classList.toggle("active",state.layers);$("layer-toggle").setAttribute("aria-pressed",String(state.layers));drawViewer();};
$("orbit-toggle").onclick=()=>updateOrbit(!state.orbit);
$("vector-scale").onchange=()=>{text("vector-note",$("vector-scale").value==="direction"?"Equal-length 3D arrows":"Shared within-event scale");drawViewer();drawProjections();};
$("reset-view").onclick=()=>{updateOrbit(false);state.zoom=1;state.layers=true;$("layer-toggle").classList.add("active");$("layer-toggle").setAttribute("aria-pressed","true");setView("xy",0,0);};
$("event-back").onclick=()=>stepEvent(-1);$("event-forward").onclick=()=>stepEvent(1);
$("review-jump").onclick=()=>{$("review").value="flagged";$("sort").value="residual";state.filters=new URLSearchParams(new FormData($("filters")));refresh(0);};
$("filters").addEventListener("submit",e=>{e.preventDefault();state.filters=new URLSearchParams(new FormData(e.currentTarget));refresh(0);});
$("reset").onclick=()=>{$("filters").reset();state.filters=new URLSearchParams(new FormData($("filters")));refresh(0);};
$("prev").onclick=()=>refresh(state.page-1);$("next").onclick=()=>refresh(state.page+1);$("width").onchange=()=>refresh(0);$("sort").onchange=()=>refresh(0);
for(const id of ["log-y","log-x","show-published","show-computed"]){$(id).onchange=drawSpectrum;}
const links=[...document.querySelectorAll(".nav-link")];
function updateNavigation(){const hash=location.hash||"#workbench";for(const link of links){const active=link.getAttribute("href")===hash;link.classList.toggle("active",active);if(active)link.setAttribute("aria-current","location");else link.removeAttribute("aria-current");}}
window.addEventListener("hashchange",updateNavigation);updateNavigation();
if(typeof IntersectionObserver!=="undefined"){
 const observer=new IntersectionObserver(entries=>{
  if(entries.some(entry=>!entry.isIntersecting))updateOrbit(false);
 });observer.observe($("viewer"));
}
let timer;window.addEventListener("resize",()=>{clearTimeout(timer);timer=setTimeout(()=>{drawSpectrum();drawViewer();drawProjections();},80);});
start();
