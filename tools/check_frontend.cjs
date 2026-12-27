/* Dependency-free smoke test of dashboard state, interaction wiring and
 * drawing calls. This is a DOM/Canvas test double, not a real browser. */
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const liveBase = process.env.PARTICLELENS_TEST_URL;
const scenario = process.env.PARTICLELENS_TEST_SCENARIO;
const web = path.join(__dirname, "../src/particlelens/web");
const html = fs.readFileSync(path.join(web, "index.html"), "utf8");
const source = fs.readFileSync(path.join(web, "app.js"), "utf8");
const fixture = {
  row_id: 1, run_id: 100, event_id: 10, published_mass: 10,
  recomputed_mass: 10.02, absolute_residual: 0.02, type1: "G", type2: "G",
  q1: -1, q2: 1, px1: 3, py1: 4, pz1: 1, px2: -2, py2: 1, pz2: 5,
  pt1: 5, pt2: Math.sqrt(5), e1: 6, e2: 6, eta1: 0.2, eta2: 1.2, phi1: 0.9, phi2: 2.6
};
const fixture2 = {...fixture, row_id: 2, event_id: 20, published_mass: 20, recomputed_mass: 20, absolute_residual: 0};
const meta = {
  api_version: 3,
  manifest: {snapshot_identity: "sample", sha256: "fixture", doi: "fixture"},
  summary: {events: 2, runs: 1, residual_gt_001: 1},
  precision: {float64_max_sql_difference_gev: 0, decimal_max_difference_gev: 0, float32_threshold_classification_changes: 0, flagged_residual_overlap_count: 1, cross_validation_pass: true},
  quality_rules: [], experiments: [], status: "PASS", runs: [{run_id: 100}]
};
let drawCalls = 0;
const gradient = {addColorStop() {}};
const draw = new Proxy({}, {
  get(target, key) {
    if (key in target) return target[key];
    return (...args) => {
      for (const a of args) if (typeof a === "number") assert(Number.isFinite(a), "nonfinite canvas coordinate");
      drawCalls++;
      if (String(key).includes("Gradient")) return gradient;
      return undefined;
    };
  }
});
class Element {
  constructor(id="") {
    this.id = id; this.children = []; this.listeners = {}; this.attrs = {};
    this.style = {}; this.dataset = {}; this.textContent = ""; this.value = "";
    this.hidden = false; this.checked = false; this.disabled = false;
    this.classList = {toggle(){},add(){},remove(){}};
  }
  append(...children) { this.children.push(...children); }
  replaceChildren(...children) { this.children = children; }
  get firstElementChild() { return this.children[0]; }
  setAttribute(k,v) { this.attrs[k] = v; }
  getAttribute(k) { return this.attrs[k]; }
  removeAttribute(k) { delete this.attrs[k]; }
  querySelector() { return new Element(); }
  addEventListener(event,fn) { this.listeners[event] = fn; }
  getBoundingClientRect() {return {width: this.id==="viewer"?700:400, height: this.id==="viewer"?430:250, left:0, top:0};}
  getContext() { return draw; }
  setPointerCapture() {}
  reset() {}
}
const ids = [...html.matchAll(/\bid="([^"]+)"/g)].map(x=>x[1]);
assert.equal(new Set(ids).size, ids.length);
const elements = new Map(ids.map(id=>[id, new Element(id)]));
function get(id) { assert(elements.has(id),"Missing DOM id "+id);return elements.get(id); }
get("selection-meter").append(new Element());
get("width").value = "0.5"; get("sort").value = "event";
get("vector-scale").value = "direction";
get("review").value = "all"; get("charge").value = "all";
get("log-y").checked = true; get("show-published").checked = true; get("show-computed").checked = true;
const links = ["#workbench","#catalog","#audit"].map(h=>{const item=new Element();item.attrs.href=h;return item;});
class FormData {
  constructor() {this.entries = [["review", get("review").value],["charge",get("charge").value],["event_id",get("event-id").value],["min_mass","2"],["max_mass","110"]];}
  [Symbol.iterator]() {return this.entries[Symbol.iterator]();}
}
const frameQueue = [];
const requests = [];
const sandbox = {
  console, URLSearchParams, FormData, AbortController,
  document: {getElementById:get,createElement:()=>new Element(),querySelectorAll:()=>links},
  window:{devicePixelRatio:1,addEventListener(){}}, location:{hash:""},
  requestAnimationFrame:fn=>{frameQueue.push(fn);},setTimeout,clearTimeout,
  fetch:async (url,options)=>{
    requests.push(url);
    if(liveBase)return fetch(new URL(url,liveBase),options);
    const u = new URL(url,"http://localhost");
    let result;
    if(u.pathname==="/api/meta") result=scenario==="old-server"?{...meta,api_version:undefined}:meta;
    else if(u.pathname==="/api/event") result=u.searchParams.get("row_id")==="2"?fixture2:fixture;
    else if(u.pathname==="/api/explore"){
      const filtered=u.searchParams.get("review")==="flagged";
      const empty=u.searchParams.get("event_id")==="999";
      const events=empty?[]:filtered?[fixture]:[fixture,fixture2];
      result={api_version:3,stats:{events:events.length,runs:events.length?1:0,flagged:empty?0:1,max_residual:empty?null:.02,p95_residual:empty?null:.019},
        histogram:events.map(e=>({bin:e.published_mass/.5,published_count:1,computed_count:1})),
        residual_bands:scenario==="missing-bands"?undefined:[empty||filtered?0:1,0,0,empty?0:1,0],width:.5,events,page:0,pages:1};
    }else throw new Error("Unexpected API call "+url);
    return {ok:true,json:async()=>result};
  }
};
vm.createContext(sandbox);
vm.runInContext(source,sandbox);
const run = expr=>vm.runInContext(expr,sandbox);
const tick = ()=>new Promise(resolve=>setImmediate(resolve));
async function settle(){for(let i=0;i<6;i++)await tick();}
async function waitForLoaded(){
 for(let i=0;i<300;i++){
  if(!run("state.busy") && (run("state.event") || get("error").textContent || run("state.data?.stats.events===0")))return;
  await new Promise(resolve=>setTimeout(resolve,20));
 }
 throw new Error("Timed out waiting for real dashboard data");
}
(async()=>{
 if(liveBase){
  await waitForLoaded();
  assert.equal(get("error").textContent,"");
  assert.equal(run("state.meta.api_version"),3);
  assert.equal(run("state.data.stats.events"),run("state.meta.summary.events"));
  assert.equal(get("residual-bands").children.length,5);
  assert.equal(get("events").children.length,12);
  assert.equal(get("muons").children.length,9);
  assert(run("state.event.row_id")>0);assert(drawCalls>100);
  const first=run("state.event.row_id");
  await run("choose(state.data.events[1].row_id)");
  assert.notEqual(run("state.event.row_id"),first);
  get("width").value="0.25";await run("refresh(1)");
  assert.equal(run("state.data.width"),0.25);assert.equal(run("state.page"),1);
  await run("choose(state.data.events[state.data.events.length-1].row_id)");
  get("event-forward").onclick();await waitForLoaded();
  assert.equal(run("state.page"),2);
  assert.equal(run("state.event.row_id"),run("state.data.events[0].row_id"));
  get("review-jump").onclick();await waitForLoaded();
  assert.equal(run("state.data.stats.events"),run("state.meta.summary.residual_gt_001"));
  assert(run("state.event.absolute_residual")>0.01);
  await run("state.filters.set('event_id','9223372036854775807');refresh(0)");
  assert.equal(run("state.data.stats.events"),0);assert.equal(run("state.event"),null);
  assert.equal(get("error").textContent,"");
  console.log("Real HTTP + frontend state integration PASS");
  return;
 }
 await settle();
 if(scenario==="old-server"||scenario==="missing-bands"){
  assert.match(get("error").textContent,/versions do not match|Invalid analysis response/);
  assert.equal(run("state.data"),null);
  assert.equal(get("event-forward").disabled,true);
  console.log("Incompatible API regression PASS: "+scenario);return;
 }
  assert.equal(get("error").textContent,"");
  assert.equal(get("stat-events").textContent,"2");
  assert.equal(run("state.event.event_id"),10);
  assert.equal(run("state.view"),"xy");
  assert.equal(get("quick-status").textContent,"PASS");
  assert.equal(get("quick-delta").textContent,"0 GeV");
  assert.equal(get("residual-bands").children.length,5);
  assert(drawCalls>100);
  get("event-forward").onclick();await settle();
  assert.equal(run("state.event.event_id"),20);
  assert.equal(get("event-forward").disabled,true);
  get("event-back").onclick();await settle();
  assert.equal(run("state.event.event_id"),10);
  assert.equal(requests.filter(url=>url==="/api/event?row_id=1").length,1);
  get("view-end").onclick();assert.equal(run("state.view"),"xy");
  get("view-side").onclick();assert.equal(run("state.pitch"),-Math.PI/2);
  get("layer-toggle").onclick();assert.equal(run("state.layers"),false);
  get("zoom-in").onclick();assert(run("state.zoom")>1);
  get("reset-view").onclick();assert.equal(run("state.zoom"),1);
  assert.equal(run("state.layers"),true);
  assert.equal(run("state.view"),"xy");
  get("orbit-toggle").onclick();
  assert.equal(frameQueue.length,1);
  get("orbit-toggle").onclick();get("orbit-toggle").onclick();
  assert.equal(frameQueue.length,1);
  frameQueue.shift()(100);
  frameQueue.shift()(116);
  assert(run("state.yaw")>0);
  get("orbit-toggle").onclick();frameQueue.shift()(132);
  assert.equal(frameQueue.length,0);
  get("vector-scale").value="relative";get("vector-scale").onchange();
  assert.equal(get("vector-note").textContent,"Shared within-event scale");
  get("review-jump").onclick();await settle();
  assert.equal(get("stat-events").textContent,"1");
  assert.equal(get("stat-flagged").textContent,"1");
  assert.equal(get("event-forward").disabled,true);
  get("event-id").value="999";
  get("filters").listeners.submit({preventDefault(){},currentTarget:get("filters")});
  await settle();
  assert.equal(get("stat-events").textContent,"0");
  assert.equal(run("state.event"),null);
  assert.equal(get("hero-mass").textContent,"—");
  assert.equal(get("event-back").disabled,true);
  assert.equal(get("event-forward").disabled,true);
  assert.equal(get("error").textContent,"");
  assert(requests.some(url=>url.includes("review=flagged")));
  console.log("Frontend smoke: data loading, navigation, views, layers, zoom, orbit, reset, scaling, review and empty selection PASS");
})().catch(error=>{console.error(error);process.exitCode=1;});
