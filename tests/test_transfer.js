const fs=require("fs"),vm=require("vm"),assert=require("assert"),crypto=require("crypto");
const html=fs.readFileSync("docs/transfer.html","utf8"),m=JSON.parse(fs.readFileSync("docs/transfer-data/manifest.json","utf8"));
const meta=html.match(/<script type="application\/json" id="metadata">(.*?)<\/script>/s)[1],code=html.match(/<script>([\s\S]+?)<\/script>/)[1],elements=new Map();let blob;
function el(id){if(!elements.has(id))elements.set(id,{textContent:id==="metadata"?meta:"",innerHTML:"",classList:{toggle(){}},setAttribute(){}});return elements.get(id)}
const sandbox={window:{},document:{getElementById:el,querySelectorAll(){return[]},documentElement:{},createElement(){return {click(){}}}},
location:{search:"?lang=es"},URLSearchParams,URL:{createObjectURL(b){blob=b;return"blob:mock"},revokeObjectURL(){}},Blob,setTimeout(fn){fn()},console};
const ctx=vm.createContext(sandbox);
for(const a of m.assets){const s=fs.readFileSync(a.path,"utf8");assert.equal(crypto.createHash("sha256").update(s).digest("hex"),a.sha256);vm.runInContext(s,ctx)}
vm.runInContext(code,ctx);
function check(s){assert(vm.runInContext(s,ctx),s)}
check('verify()&&current().length===109&&pool().length===43&&queryId===8287');
check('ranks(pool().find(p=>p.id===8287),"international","club","baseline",false).findIndex(x=>x.p.id===8287)+1===20');
check('ranks(pool().find(p=>p.id===8287),"international","club","context",false).findIndex(x=>x.p.id===8287)+1===26');
assert(el("selfRanks").textContent.includes("20"));assert(el("verdict").innerHTML.includes("27,71%"));
const audit=JSON.parse(fs.readFileSync("snapshot/phase11/transfer_audit.json","utf8"));
let checked=0;
for(const [t,x] of Object.entries(audit.tournaments))for(const [r,rec] of Object.entries(x.results.primary))for(const m of ["baseline","context"]){
 vm.runInContext('tournament='+JSON.stringify(t)+';role='+JSON.stringify(r)+';gate="primary";mode='+JSON.stringify(m),ctx);
 for(const d of rec[m+"_details"]){
   const got=JSON.parse(vm.runInContext('(()=>{const q=pool().find(p=>p.id==='+d.id+');const a=ranks(q,"club","club",mode,true).slice(0,5).map(x=>x.p.id);const b=ranks(q,"international","international",mode,true).slice(0,5).map(x=>x.p.id);const i=ranks(q,"international","club",mode,false).findIndex(x=>x.p.id===q.id)+1;return JSON.stringify([a,b,i])})()',ctx));
   assert.deepStrictEqual(got,[d.club_top5,d.international_top5,d.identity_rank]);checked++;
 }
}
assert.equal(checked,378);
vm.runInContext('tournament="world2018";role="MID";gate="primary";mode="baseline";queryId=8287;render()',ctx);

el("mode").onchange({target:{value:"context"}});check('mode==="context"');
el("lang").onclick();assert(el("back").href.includes("lang=en"));assert(el("verdict").innerHTML.includes("27.71%"));
el("tournament").onchange({target:{value:"euro2016"}});check('current().length===80');
el("gate").onchange({target:{value:"strict"}});check('current().length===19');
el("role").onchange({target:{value:"FWD"}});check('pool().length===4');assert(el("export").disabled);
el("gate").onchange({target:{value:"relaxed"}});check('current().length===94&&pool().length===14');
el("role").onchange({target:{value:"MID"}});el("search").oninput({target:{value:"modric"}});check('queryId===8287');
el("search").oninput({target:{value:"not a footballer"}});assert(el("export").disabled);
el("search").oninput({target:{value:"modric"}});el("export").onclick();
blob.text().then(text=>{const out=JSON.parse(text);assert.equal(out.query.id,8287);assert.equal(out.tournament,"euro2016");assert.equal(out.mode,"context");assert.equal(out.no_refit,true);assert.equal(out.video_validated,false);assert.equal(out.club_top5.length,5);console.log("PASS: verified assets; both languages; 378 Python/JS query-mode parity checks; tournament, gate, role, mode and search; small-cohort guard; export")}).catch(e=>{console.error(e);process.exitCode=1});
