// Self-contained DOM/canvas stub exercises the actual published JS logic.
// It is not a visual browser test; live UI is checked separately.
const fs=require("fs"),vm=require("vm"),assert=require("assert");
const html=fs.readFileSync(process.argv[2]||"docs/event-review.html","utf8");
const data=html.match(/<script type="application\/json" id="data">(.*?)<\/script>/s)[1];
const code=html.match(/<script>([\s\S]+?)<\/script>/)[1];
const els=new Map();let blob=null;
function element(id){
  if(!els.has(id)){
    const ctx=new Proxy({}, {get:(o,k)=>o[k]??(()=>{}),set:(o,k,v)=>(o[k]=v,true)});
    els.set(id,{textContent:id==="data"?data:"",innerHTML:"",style:{},setAttribute(){},querySelectorAll(){return[]},getContext(){return ctx}})
  }
  return els.get(id)
}
const sandbox={document:{getElementById:element,querySelectorAll(){return []},documentElement:{},createElement(){return {click(){}}}},
  location:{search:"?lang=es"},URLSearchParams,URL:{createObjectURL(b){blob=b;return "blob:mock"},revokeObjectURL(){}},
  Blob,setTimeout(fn){fn()},console};
const ctx=vm.createContext(sandbox);vm.runInContext(code,ctx);
function check(expr){assert(vm.runInContext(expr,ctx),expr)}
check("cid===70129 && totals(player(15808)).passes===69 && totals(player(70129)).passes===55");
assert(element("metricTable").innerHTML.includes("34,50"));
element("kind").onchange({target:{value:"shot"}});
check("rows(player(15808)).length===4 && rows(player(70129)).length===6 && totals(player(15808)).passes===69");
element("side").onchange({target:{value:"away"}});
check("rows(player(15808)).length===2 && rows(player(70129)).length===2 && totals(player(70129)).minutes===81");
element("lang").onclick();
assert(element("metricTable").innerHTML.includes("Open-play passes/90"));assert(element("back").href.includes("lang=en"));
element("candidate").onchange({target:{value:"24269"}});
check("cid===24269 && totals(player(cid)).passes===12");
element("export").onclick();
blob.text().then(x=>{
  const p=JSON.parse(x);
  assert.strictEqual(p.video_review_completed,false);
  assert.strictEqual(p.filters.kind,"shot");
  assert.strictEqual(p.filters.side,"away");
  assert.strictEqual(p.profiles[1].all_eligible_metrics.passes,12);
  assert.strictEqual(p.profiles[1].matches[0].visible_events.length,1);
  console.log("PASS: bilingual rendering, action and fixture filters, candidate selection, export contract")
}).catch(e=>{console.error(e);process.exitCode=1});
