// Lightweight DOM/canvas stub for logic smoke tests. Not a real-browser layout test.
// Run: node tests/test_pca_preview.js output/phase4/pca_explorer.html
const fs=require("node:fs"), vm=require("node:vm"), assert=require("node:assert/strict");
const html=fs.readFileSync(process.argv[2]||"output/phase4/pca_explorer.html","utf8");
const match=html.match(/<script id="data" type="application\/json">([\s\S]*?)<\/script>/);
const script=html.match(/<script>\s*([\s\S]+?)<\/script>/)[1];
const payload=JSON.parse(match[1]);
class El {
  constructor(tag="div"){this.tag=tag;this.children=[];this.value="";this._text="";this.events={};}
  set textContent(v){this._text=String(v);this.children=[]}
  get textContent(){return this._text+this.children.map(c=>c.textContent).join(" ")}
  replaceChildren(...v){this._text="";this.children=v;if(this.tag==="select")this.value=v[0]?.value||"";}
  append(v){this.children.push(v)}
  get options(){return this.children}
  setAttribute(){}
  addEventListener(name,fn){this.events[name]=fn}
  getBoundingClientRect(){return {width:700,height:420,left:0,top:0}}
  getContext(){return new Proxy({}, {get:(o,k)=>o[k]||(()=>{}),set:(o,k,v)=>(o[k]=v,true)})}
}
const ids={};
for(const m of html.matchAll(/\bid="([^"]+)"/g))ids[m[1]]=new El();
ids.role=new El("select");ids.tournament=new El("select");ids.tournament.children=[new El()];ids.tournament.value="all";
ids.data.textContent=match[1];
const win={devicePixelRatio:1,addEventListener(){}};
const doc={documentElement:{},getElementById:id=>ids[id]||null,createElement:t=>new El(t)};
const sandbox={document:doc,window:win,Intl,Math,Option:function(t,v){const e=new El();e.textContent=t;e.value=v;return e}};
vm.runInNewContext(script,sandbox);
assert.equal(Number(ids.population.textContent),payload.profiles.filter(p=>p.role==="CB").length);
const initialVariance=ids.variance.textContent;
ids.tournament.value="euro-2024";ids.tournament.onchange();
assert.equal(ids.variance.textContent,initialVariance);
assert.equal(Number(ids.population.textContent),payload.profiles.filter(p=>p.role==="CB"&&p.tournament==="euro-2024").length);
ids.tournament.value="all";ids.role.value="DM";ids.role.onchange();
ids.search.value="Rodri";ids.search.oninput();
assert.equal(ids.population.textContent,"1");
ids.players.children[0].onclick();
assert.match(ids.detail.textContent,/Rodrigo Hernández Cascante/);
assert.match(ids.detail.textContent,/Sin grupo aceptado/);
ids.lang.onclick();
assert.match(ids.detail.textContent,/No accepted group/);
ids.search.value="nonexistent-987";ids.search.oninput();
assert.equal(ids.population.textContent,"0");
assert.match(ids.detail.textContent,/No profiles match/);
console.log("PASS: fixed role PCA, tournament/name filtering, selection, English and zero results (DOM stub; not browser layout)");
