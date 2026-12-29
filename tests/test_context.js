const fs=require('fs'),vm=require('vm'),assert=require('assert'),crypto=require('crypto');
const html=fs.readFileSync('docs/context.html','utf8'),manifest=JSON.parse(fs.readFileSync('docs/context-data/manifest.json','utf8'));
const data=html.match(/<script type="application\/json" id="metadata">(.*?)<\/script>/s)[1];
const code=html.match(/<script>([\s\S]+?)<\/script>/)[1];
const els=new Map();let blob;
function element(id){
 if(!els.has(id))els.set(id,{textContent:id==='metadata'?data:'',innerHTML:'',classList:{add(){},remove(){},toggle(){}},setAttribute(){},querySelectorAll(){return[]}});
 return els.get(id);
}
const sandbox={window:{},document:{getElementById:element,querySelectorAll(){return[]},documentElement:{},createElement(){return {click(){}}}},
location:{search:'?lang=es'},URLSearchParams,URL:{createObjectURL(b){blob=b;return 'blob:mock'},revokeObjectURL(){}},Blob,setTimeout(fn){fn()},console};
const ctx=vm.createContext(sandbox);
for(const a of manifest.assets){const s=fs.readFileSync(a.path,'utf8');assert.equal(crypto.createHash('sha256').update(s).digest('hex'),a.sha256);vm.runInContext(s,ctx)}
vm.runInContext(code,ctx);
function check(expr){assert(vm.runInContext(expr,ctx),expr)}
check('P.length===1412 && P.filter(p=>p.holdout).length===1119');
check('P.find(p=>key(p)===queryKey).id===15808');
check('rank(P.find(p=>key(p)===queryKey),candidates(P.find(p=>key(p)===queryKey)),"baseline")[0].p.id===70129');
check('rank(P.find(p=>key(p)===queryKey),candidates(P.find(p=>key(p)===queryKey)),"adjusted")[0].p.id===5400');
assert(element('lists').innerHTML.includes('Rodrigo'));assert(element('lists').innerHTML.includes('Gerard Moreno'));
element('period').onchange({target:{value:'holdout'}});check('current().length===225');
element('league').onchange({target:{value:'spain'}});check('candidates(P.find(p=>key(p)===queryKey)).every(p=>p.league==="spain")');
element('lang').onclick();check('lang==="en"');assert(element('back').href.includes('lang=en'));
element('role').onchange({target:{value:'MID'}});check('role==="MID" && current().length===440');
element('search').oninput({target:{value:'modric'}});check('P.find(p=>key(p)===queryKey).id===8287');
element('search').oninput({target:{value:'no matching footballer'}});assert(element('export').disabled);
element('search').oninput({target:{value:'modric'}});element('export').onclick();
blob.text().then(s=>{const out=JSON.parse(s);assert.strictEqual(out.video_validated,false);assert.equal(out.query.id,8287);assert.equal(out.period,'holdout');assert(out.baseline.every(p=>p.league==='spain'));console.log('PASS: assets, bilingual UI, ranking anchors, temporal and league filters, search, export')}).catch(e=>{console.error(e);process.exitCode=1});
