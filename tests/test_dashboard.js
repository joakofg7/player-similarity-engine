// Test the exact script from the generated HTML, using a local DOM/canvas stub.
// This tests computations and UI actions, not browser layout.
const fs=require("node:fs"),vm=require("node:vm"),path=require("node:path"),assert=require("node:assert/strict");
const file=process.argv[2]||"docs/demo.html",html=fs.readFileSync(file,"utf8");
const payload=JSON.parse(html.match(/<script id="payload" type="application\/json">([\s\S]*?)<\/script>/)[1]);
const script=html.match(/<script>\s*([\s\S]+?)<\/script>/)[1];
class El {
 constructor(tag="div"){this.tag=tag;this.children=[];this.value="";this._text="";this.events={};this.style={};this.dataset={};this.classList={toggle(){}}}
 set textContent(v){this._text=String(v);this.children=[]}get textContent(){return this._text+this.children.map(c=>c.textContent).join(" ")}
 replaceChildren(...v){this._text="";this.children=v;if(this.tag==="select")this.value=v[0]?.value||"";}
 append(...v){this.children.push(...v)}
 setAttribute(name,val){this[name]=val}addEventListener(name,fn){this.events[name]=fn}
 getBoundingClientRect(){return {width:700,height:420,left:0,top:0}}
 getContext(){return new Proxy({}, {get:(o,k)=>o[k]||(()=>{}),set:(o,k,v)=>(o[k]=v,true)})}
 click(){if(this.onclick)this.onclick()} remove(){}
}
const els={},nodes=[];
for(const m of html.matchAll(/<([a-z]+)[^>]*\sid="([^"]+)"[^>]*>/g)){const e=new El(m[1]);els[m[2]]=e;const tab=m[0].match(/data-tab="([^"]+)"/);if(tab)e.dataset.tab=tab[1];nodes.push(e)}
const datanodes=[];for(const m of html.matchAll(/<([a-z]+)[^>]*data-i="([^"]+)"[^>]*>/g)){const e=new El(m[1]);e.dataset.i=m[2];datanodes.push(e)}
els.payload.textContent=JSON.stringify(payload);els.minutes.value="270";els.limit.value="5";els.tournament.value="all";
els.source.parentElement=new El("footer");
const app=new El("main"),doc={documentElement:{lang:"es"},body:new El("body"),getElementById:id=>els[id]||null,createElement:t=>new El(t),createTextNode:t=>{const e=new El();e.textContent=t;return e},querySelectorAll:s=>s==="[data-i]"?datanodes:nodes.filter(e=>e.dataset.tab),querySelector:s=>s==="main"?app:nodes.find(e=>e.dataset.tab===s.match(/"([^"]+)"/)?.[1])};
const win={devicePixelRatio:1,addEventListener(){}};win.parent=win;const moduleObj={exports:{}};
const sandbox={document:doc,window:win,location:{search:""},URLSearchParams,Intl,Math,Option:function(t,v){const e=new El("option");e.textContent=t;e.value=v;return e},requestAnimationFrame:fn=>fn(),module:moduleObj,console};
if(payload.mode==="league"){
 for(const m of html.matchAll(/<script src="([^"]+)"><\/script>/g))vm.runInNewContext(fs.readFileSync(path.join(path.dirname(file),m[1]),"utf8"),sandbox);
 assert.equal(win.PSE_LEAGUE_PROFILES.length,payload.expectedProfiles);
}
vm.runInNewContext(script,sandbox);
const {rankCandidates,closeness,cohorts,support}=moduleObj.exports;
assert.equal(els.role.value,payload.mode==="league"?"MID":"DM");assert.ok(Number(els.candidateCount.textContent)>0);assert.equal(els.rankRows.children.length,5); if(payload.mode==="league"){assert.equal(els.minutes.value,"900");assert.match(els.queryName.textContent,/Modri/);}
const startScore=els.nearestScore.textContent;
els.tournament.value=payload.mode==="league"?"england":payload.mode==="demo"?"demo-b":"world-cup";els.tournament.onchange();assert.ok(Number(els.candidateCount.textContent)>0);
els.clear.onclick();assert.equal(els.nearestScore.textContent,startScore);
els.rankRows.children[0].onclick();els.compareNow.onclick();assert.equal(els.compare.hidden,false);assert.ok(els.metrics.children.length>=3);
els.mapNow.onclick();assert.equal(els.map.hidden,false);
els.lang.onclick();assert.equal(doc.documentElement.lang,"en");assert.match(els.mode.textContent,/FICTIONAL DATA|HISTORICAL DATA|REAL DATA/);
els.candidateSearch.value="no-such-candidate-abc123";els.candidateSearch.oninput();assert.equal(els.candidateCount.textContent,"0");assert.equal(els.export.disabled,true);
els.reset.onclick();assert.equal(els.role.value,payload.mode==="league"?"MID":"DM");assert.ok(Number(els.candidateCount.textContent)>0);
let checked=0;let output=[];
for(const cs of Object.values(cohorts))for(const q of cs){
 const list=rankCandidates(q,cs);assert.ok(list.every(x=>x.p.id!==q.id&&x.p.role===q.role));assert.equal(new Set(list.map(x=>x.p.id)).size,list.length);
 for(let i=0;i<list.length;i++){const c=closeness(q,list[i].d2);assert.ok(c>=0&&c<=100);assert.ok(i===0||c<=closeness(q,list[i-1].d2));const s=support(q,list[i].p);assert.ok(s==null||s>=0&&s<=1);}
 output.push({key:[q.t,q.teamId,q.id,q.role],neighbors:list.slice(0,20).map(x=>({key:[x.p.t,x.p.teamId,x.p.id,x.p.role],distance:Math.sqrt(x.d2),score:closeness(q,x.d2)}))});
 checked++;
}
if(process.argv[3])fs.writeFileSync(process.argv[3],JSON.stringify(output));
console.log("PASS: "+checked+" exact-query populations, identity exclusion, score bounds/order, filters, reset, ranking selection, compare, PCA, English and empty state (DOM stub; not browser layout)");
