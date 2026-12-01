const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../Code.gs'),'utf8');
function fake(){
 const cells={Deals:Array.from({length:10},()=>Array(71).fill('')),'BEST OPPORTUNITIES':Array.from({length:150},()=>Array(16).fill('')),'Financing Options':[Array(23).fill(''),Array(23).fill('')],'Scan Log':[Array(12).fill(''),Array(12).fill('')]};
 const notes=new Map(),writes=[];let email='nikhil@farhavenholdings.com',effective=email;
 const range=(tab,row,col,height=1,width=1)=>({getValues(){return Array.from({length:height},(_,i)=>Array.from({length:width},(_,j)=>cells[tab][row-1+i]?.[col-1+j]??''));},getValue(){return this.getValues()[0][0];},getFormula(){const v=this.getValue();return typeof v==='string'&&v.startsWith('=')?v:'';},setValue(v){cells[tab][row-1][col-1]=v;writes.push([tab,row,col,v]);},setValues(v){v.forEach((a,i)=>a.forEach((x,j)=>{cells[tab][row-1+i][col-1+j]=x;writes.push([tab,row+i,col+j,x]);}));},getNote(){return notes.get(tab+':'+row+':'+col)||'';},setNote(v){notes.set(tab+':'+row+':'+col,v);writes.push([tab,row,col,'note']);}});
 const c=vm.createContext({Session:{getActiveUser:()=>({getEmail:()=>email}),getEffectiveUser:()=>({getEmail:()=>effective})},SpreadsheetApp:{openById:id=>({getSheetByName:tab=>cells[tab]?{getLastRow:()=>cells[tab].length,getLastColumn:()=>Math.max(...cells[tab].map(r=>r.length)),getRange:(...args)=>args[0]==='A2'?range(tab,2,1):range(tab,...args)}:null}),flush:()=>{}},LockService:{getScriptLock:()=>({tryLock:()=>true,releaseLock:()=>{}})},Utilities:{formatDate:()=> 'Nov 26, 10:00 AM'},HtmlService:{createHtmlOutput:html=>({html,setTitle(){return this},addMetaTag(){return this}})}});
 vm.runInContext(source,c);const schema=vm.runInContext('SCHEMA',c);
 for(const [name,header,row] of [['Deals',schema.deals,0],['BEST OPPORTUNITIES',schema.best,3],['Financing Options',schema.finance,0],['Scan Log',schema.log,0]])for(const [i,value] of Object.entries(header))cells[name][row][i]=value;
 const put=(row,id,address,status='New',decision='REVIEW')=>{const a=cells.Deals[row-1];a[0]=id;a[1]=address;a[2]='Taylor';a[6]=4;a[7]=2;a[11]='Unverified';a[13]=120000;a[15]=0;a[38]='Historical estimate';a[49]=decision;a[51]=30000;a[52]=1500;a[53]=.6;a[57]=120000;a[58]=2400;a[69]=status;};
 put(2,'P1','123 Demo St');put(3,'P2','124 Demo St','Interested');put(4,'P3','125 Demo St','New','PASS - full gut rehab');put(5,'P4','126 Demo St','New');cells.Deals[4][11]='Sold';
 cells['BEST OPPORTUNITIES'][1][0]='Historical replay; not verified';
 cells['BEST OPPORTUNITIES'][4][15]='P1';cells['BEST OPPORTUNITIES'][4][1]='Investigating';cells['BEST OPPORTUNITIES'][5][15]='P3';cells['BEST OPPORTUNITIES'][5][1]='New';
 const f=cells['Financing Options'][1];f[0]='P1';f[2]='Demo';f[3]=120000;f[4]=0;f[14]=30000;f[16]=1500;f[17]=.6;f[20]='RECOMMENDED';
 cells['Scan Log'][1][0]='2026-11-26';cells['Scan Log'][1][2]='Synthetic';
 return {c,cells,writes,notes,setEmail:x=>email=x,setEffective:x=>effective=x};
}
test('owner-only, fail closed on missing or wrong identity',()=>{const f=fake();assert.equal(f.c.getDashboard().deals.length,4);f.setEmail('');assert.throws(()=>f.c.getDashboard(),/Access denied/);f.setEmail('other@example.com');assert.throws(()=>f.c.setDealStatus('P1','Investigating','Pass'),/Access denied/);assert.equal(f.writes.length,0);f.setEmail('nikhil@farhavenholdings.com');f.setEffective('other@example.com');assert.throws(()=>f.c.getDealDetails('P1'),/Access denied/);});
test('read-only models, zero rehab remains zero, shortlist order and status preserved',()=>{const f=fake(),d=f.c.getDashboard();assert.deepEqual(Array.from(d.bestIds),['P1','P3']);assert.equal(d.deals[0].ownerStatus,'Investigating');assert.equal(d.deals[0].rehab,0);assert.equal(d.deals[2].archived,true);assert.equal(d.deals[3].archived,true);assert.equal(d.guidance,'Historical replay; not verified');assert.equal(f.writes.length,0);});
test('status update uses stable ID, writes only BR and matching Best B, supports Pass',()=>{const f=fake();const original=f.cells.Deals[1].slice();const r=f.c.setDealStatus('P1','Investigating','Pass');assert.equal(r.status,'Pass');assert.equal(f.cells.Deals[1][69],'Pass');assert.equal(f.cells['BEST OPPORTUNITIES'][4][1],'Pass');assert.deepEqual(f.cells.Deals[1].slice(0,69),original.slice(0,69));assert.equal(f.c.getDashboard().deals[0].archived,true);assert.deepEqual(f.writes,[['Deals',2,70,'Pass'],['BEST OPPORTUNITIES',5,2,'Pass']]);});
test('non-shortlist writes BR only; stale and invalid requests make no writes',()=>{const f=fake();assert.throws(()=>f.c.setDealStatus('P2','New','Pass'),/changed/);assert.throws(()=>f.c.setDealStatus('P2','Interested','Bogus'),/Invalid/);assert.throws(()=>f.c.setDealStatus('missing','New','Pass'),/not found/);assert.equal(f.writes.length,0);f.c.setDealStatus('P2','Interested','Hold');assert.deepEqual(f.writes,[['Deals',3,70,'Hold']]);});
test('notes write metadata only, preserve status and reject stale/oversized notes',()=>{const f=fake();const r=f.c.saveDealNote('P1','','=1+1 <script>');assert.equal(r.note,'=1+1 <script>');assert.equal(f.cells.Deals[1][69],'New');assert.deepEqual(f.writes,[['Deals',2,70,'note']]);assert.equal(f.c.getDealDetails('P1').ownerNote,'=1+1 <script>');assert.throws(()=>f.c.saveDealNote('P1','','overwrite'),/changed/);assert.throws(()=>f.c.saveDealNote('P1',r.note,'x'.repeat(4001)),/4,000/);assert.equal(f.writes.length,1);});
test('details use stored scenario, not frontend recalculation',()=>{const f=fake();const d=f.c.getDealDetails('P1');assert.equal(d.scenarios.length,1);assert.equal(d.scenarios[0].cf,1500);assert.equal(d.scenarios[0].rehab,0);assert.equal(d.scenarios[0].selection,'RECOMMENDED');assert.equal(f.writes.length,0);});
test('duplicate IDs and header drift fail closed',()=>{const f=fake();f.cells.Deals[2][0]='P1';assert.throws(()=>f.c.setDealStatus('P1','Investigating','Pass'),/Duplicate property ID/);assert.equal(f.writes.length,0);const g=fake();g.cells.Deals[0][69]='Unexpected';assert.throws(()=>g.c.getDashboard(),/schema changed/);assert.equal(g.writes.length,0);});
test('embedded browser JavaScript parses and no external asset dependency',()=>{const f=fake(),html=f.c.doGet().html;const js=html.match(/<script>([\s\S]*?)<\/script>/)[1];assert.doesNotThrow(()=>new vm.Script(js));assert.match(html,/id="dealRows"/);assert.match(html,/prefers-reduced-motion/);assert.doesNotMatch(html,/<script[^>]+src=|<link[^>]+href=/i);assert.doesNotMatch(js,/\.innerHTML\s*=/);});

test('photos come only from explicit direct HTTPS image links',()=>{
 const f=fake();f.cells.Deals[1][43]='https://photos.example.com/house.jpg?size=640';
 assert.equal(f.c.getDashboard().deals[0].photo,'https://photos.example.com/house.jpg?size=640');
 for(const v of ['https://example.com/listing','https://drive.google.com/file/d/floorplan/view','javascript:alert(1)','http://example.com/house.jpg','https://user:secret@example.com/house.jpg','https://example.com/a.jpg <script>']){
  f.cells.Deals[1][43]=v;assert.equal(f.c.getDashboard().deals[0].photo,'');
 }
});


test('legacy saved states, independent favorite write/readback, and no status or note changes',()=>{
 const f=fake(),before=f.cells.Deals[1].slice(0,70);
 assert.equal(f.c.getDashboard().deals[0].saved,true);
 assert.equal(f.c.getDashboard().deals[1].saved,true);
 assert.equal(f.c.setFavorite('P1',true,false).saved,false);
 assert.equal(f.c.getDashboard().deals[0].saved,false);
 assert.equal(f.c.getDealDetails('P1').deal.saved,false);
 assert.equal(f.cells['BEST OPPORTUNITIES'][4][1],'Investigating');
 assert.deepEqual(f.cells.Deals[1].slice(0,70),before);
 assert.deepEqual(f.writes,[['Deals',2,71,false]]);
 f.c.setDealStatus('P1','Investigating','Offer Sent');
 assert.equal(f.c.getDashboard().deals[0].saved,false);
 assert.equal(f.c.setFavorite('P1',false,true).saved,true);
 assert.equal(f.c.getDashboard().deals[0].ownerStatus,'Offer Sent');
 assert.equal(f.c.getDashboard().deals[0].saved,true);
});
test('favorite validates identity, stale state, type, schema, authorization',()=>{
 const f=fake();
 assert.throws(()=>f.c.setFavorite('P1',false,true),/changed/);
 assert.throws(()=>f.c.setFavorite('P1',true,'false'),/true or false/);
 assert.throws(()=>f.c.setFavorite('missing',true,false),/not found/);
 f.setEmail('other@example.com');
 assert.throws(()=>f.c.setFavorite('P1',true,false),/Access denied/);
 f.setEmail('nikhil@farhavenholdings.com');
 f.cells.Deals[0][70]='unexpected';
 assert.throws(()=>f.c.setFavorite('P1',true,false),/schema changed/);
 assert.equal(f.writes.length,0);
});

test('legacy RPC registry supports both favorite operations without changing owner status',()=>{
 const f=fake(),before=f.cells.Deals[1].slice(0,70);
 assert.equal(f.c.setDealStatus('P1',true,false,'favorite').saved,false);
 assert.equal(f.c.getDashboard().deals[0].saved,false);
 assert.equal(f.c.setDealStatus('P1',false,true,'favorite').saved,true);
 assert.equal(f.c.getDashboard().deals[0].saved,true);
 assert.deepEqual(f.cells.Deals[1].slice(0,70),before);
 assert.equal(f.cells['BEST OPPORTUNITIES'][4][1],'Investigating');
 assert.deepEqual(f.writes,[['Deals',2,71,false],['Deals',2,71,true]]);
 assert.throws(()=>f.c.setDealStatus('P1',true,false,'unexpected'),/Invalid dashboard operation/);
 assert.throws(()=>f.c.setDealStatus('P1','Investigating','New','favorite'),/true or false/);
 assert.throws(()=>f.c.setDealStatus('P1',false,true,'favorite'),/changed/);
 assert.throws(()=>f.c.setDealStatus('P1',true,false),/Invalid owner status/);
 f.setEmail('other@example.com');assert.throws(()=>f.c.setDealStatus('P1',true,false,'favorite'),/Access denied/);
 assert.equal(f.writes.length,2);
});


function mapResponse(streetNumber='123',street='Demo Street',zip='48180',type='ROOFTOP',extra={}){
 const component=(type,short_name,long_name=short_name)=>({types:[type],short_name,long_name});
 return {status:'OK',results:[{types:['street_address'],geometry:{location_type:type,location:{lat:42.23,lng:-83.26}},address_components:[component('street_number',streetNumber),component('route','Demo St',street),component('postal_code',zip),component('administrative_area_level_1','MI'),component('country','US')],...extra}]};
}
test('map matching refuses mismatched numbers, ZIPs, centroids, partials, and ambiguous matches',()=>{
 const f=fake(),g=(r)=>f.c.geocodeMatch_(r,'123 Demo St','48180');
 assert.equal(g(mapResponse()).lat,42.23);
 assert.equal(g(mapResponse('124')),null);
 const wrongStreet=mapResponse();wrongStreet.results[0].address_components[1].short_name='Other Rd';wrongStreet.results[0].address_components[1].long_name='Other Road';
 assert.equal(g(wrongStreet),null);
 assert.equal(g(mapResponse('123','Demo Street','48181')),null);
 assert.equal(g(mapResponse('123','Demo Street','48180','APPROXIMATE')),null);
 assert.equal(g(mapResponse('123','Demo Street','48180','ROOFTOP',{partial_match:true})),null);
 const double=mapResponse();double.results.push(double.results[0]);assert.equal(g(double),null);
});
test('map RPC sends only canonical address, caches exact match, fails closed for arbitrary IDs and unauthorized owner',()=>{
 const f=fake();f.cells.Deals[1][4]='48180';f.cells.Deals[2][4]='48180';const calls=[],cache=new Map();
 f.c.CacheService={getUserCache:()=>({get:k=>cache.get(k)||null,put:(k,v,ttl)=>{assert.equal(ttl,21600);cache.set(k,v);}})};
 Object.assign(f.c.Utilities,{DigestAlgorithm:{SHA_256:'sha'},computeDigest:(_,s)=>s,base64EncodeWebSafe:s=>s});
 f.c.Maps={newGeocoder:()=>({setRegion(){return this;},setBounds(){return this;},geocode(address){calls.push(address);return mapResponse();}})};
 assert.throws(()=>f.c.getDashboard({op:'locations',ids:['P1','missing']}),/Property not found/);assert.equal(calls.length,0);
 assert.throws(()=>f.c.getDashboard({op:'locations',ids:['P1','P1']}),/distinct property IDs/);
 assert.throws(()=>f.c.getDashboard({op:'locations',ids:Array.from({length:13},(_,i)=>'P'+i)}),/distinct property IDs/);
 assert.throws(()=>f.c.getDashboard({op:'arbitrary'}),/Invalid dashboard request/);
 const a=f.c.getDashboard({op:'locations',ids:['P1','P2']}).locations;
 assert.equal(a[0].id,'P1');assert.equal(a[0].key,JSON.stringify(['123 Demo St','Taylor','48180']));assert.equal(a[0].point.lat,42.23);assert.equal(a[1].point,null);
 assert.deepEqual(calls,['123 Demo St, Taylor, MI 48180, USA','124 Demo St, Taylor, MI 48180, USA']);
 f.c.getDashboard({op:'locations',ids:['P1','P2']});assert.equal(calls.length,2);
 f.setEmail('other@example.com');assert.throws(()=>f.c.getDashboard({op:'locations',ids:['P1']}),/Access denied/);
 assert.equal(f.writes.length,0);
});
test('basemap bounds and size are validated; map errors do not affect dashboard',()=>{
 const f=fake(),calls=[];
 const fakeMap={setCenter(lat,lng){calls.push([lat,lng]);return this;},setZoom(z){calls.push(z);return this;},setSize(w,h){calls.push([w,h]);return this;},setFormat(v){calls.push(v);return this;},getMapImage(){return [1,2,3];}};
 f.c.Maps={newStaticMap:()=>fakeMap,StaticMap:{Format:{PNG:'png'}}};
 f.c.Utilities.base64Encode=()=> 'iVBORw0KGgoAAAA';
 assert.throws(()=>f.c.getDashboard({op:'map',view:{lat:90,lng:-83.2,zoom:10}}),/Invalid Detroit-area/);assert.equal(calls.length,0);
 assert.throws(()=>f.c.getDashboard({op:'map',view:{lat:42.3,lng:-83.2,zoom:18}}),/Invalid Detroit-area/);
 const result=f.c.getDashboard({op:'map',view:{lat:42.3,lng:-83.2,zoom:11}});
 assert.equal(result.width,640);assert.equal(result.height,520);assert.ok(result.base64.startsWith('iVBORw0KGgo'));assert.deepEqual(calls,[[42.3,-83.2],11,[640,520],'png']);
 f.c.Maps.newStaticMap=()=>{throw Error('quota');};
 assert.throws(()=>f.c.getDashboard({op:'map',view:{lat:42.3,lng:-83.2,zoom:11}}),/temporarily unavailable/);
 assert.equal(f.c.getDashboard().deals.length,4);assert.equal(f.writes.length,0);
});

function extendStrategy(f,opts={}){
 const header=vm.runInContext('STRATEGY_HEADERS',f.c),rows=f.cells['Financing Options'];
 rows[0].push(...header);
 while(rows.length<201)rows.push(Array(40).fill(''));
 // 120k cash-funded acquisition, 100k refinance, 3k fees, 23k remaining.
 const cf=2400-3033.96/12-2300.04/12-240-(100000*.075/12/(1-Math.pow(1+.075/12,-360)));
 const row=['P1','123 Demo St','Partial cash to refinance',120000,0,0,2400,3033.96,2300.04,0,.1,0,.075,0,120000,1715.5-cf,cf,cf*12/120000,'Exit sensitivity','CORE STRATEGY - PRELIMINARY','ALTERNATIVE','Verify lender','Synthetic source','a'.repeat(64),'cash_to_refi','PURSUE',120000,23000,cf*12/23000,180000,100000,97000,'Peak cash ceiling',3000,0,30,.07,'research',120000,'2026-11-26'];
 for(const [i,v] of Object.entries(opts))row[Number(i)]=v;
 rows[200]=row;return row;
}
test('one explicit current pursuit drives all selected metrics and detail comparison',()=>{
 const f=fake();const x=extendStrategy(f);
 const d=f.c.getDashboard().deals[0];
 assert.equal(d.strategyName,'Partial cash to refinance');assert.equal(d.cash,120000);assert.equal(d.cashRemaining,23000);
 assert.equal(d.coc,x[28]);assert.equal(d.upfrontCoc,x[17]);assert.equal(d.refi,true);assert.equal(d.gate,'RESEARCH / NEEDS PROOF');
 const details=f.c.getDealDetails('P1');assert.equal(details.deal.strategyId,d.strategyId);assert.equal(details.comparison.current.length,1);
 assert.equal(details.scenarios.length,1);assert.equal(f.writes.length,0);
});
test('bad or stale strategy math and duplicate selection cannot override legacy',()=>{
 for(const opts of [{16:9999},{38:130000},{27:1},{25:'COMPARE'},{20:'RECOMMENDED'}]){
  const f=fake();extendStrategy(f,opts);const d=f.c.getDashboard().deals[0];
  assert.equal(d.cash,30000);assert.equal(d.cf,1500);assert.equal(d.strategyId,undefined);
 }
 const f=fake();const x=extendStrategy(f);f.cells['Financing Options'].push([...x.slice(0,23),'b'.repeat(64),...x.slice(24)]);
 const d=f.c.getDashboard().deals[0];assert.equal(d.cash,30000);assert.match(d.strategyWarning,/Conflicting/);
});

test('geographic labels are explicit and independent of rent market',()=>{
 const f=fake(),cases={'Warren':'Macomb','Center Line':'Macomb',' centerline ':'Macomb','Eastpointe':'Macomb','Clinton Township':'Macomb','Taylor':'Downriver','Wyandotte':'Downriver','Trenton':'Downriver','Brownstown Township':'Downriver','Detroit':'Detroit','Southfield':'Oakland','Hazel Park':'Oakland','Pontiac':'Oakland','Romulus':'Western Wayne','Inkster':'Western Wayne','Garden City':'Western Wayne','Westland':'Western Wayne','Harper Woods':'Eastside suburbs','Grosse Pointe Woods':'Eastside suburbs','Unknown Place':'Unclassified','':'Unclassified'};
 for(const [city,area] of Object.entries(cases))assert.equal(f.c.areaForCity_(city),area,city);
 f.cells.Deals[1][2]='Center Line';f.cells.Deals[1][3]='Warren / Macomb';
 assert.equal(f.c.getDashboard().deals[0].area,'Macomb');assert.equal(f.c.getDealDetails('P1').deal.area,'Macomb');assert.equal(f.writes.length,0);
 f.cells.Deals[1][2]='Southfield';f.cells.Deals[1][3]='southfield_downriver';assert.equal(f.c.getDashboard().deals[0].area,'Oakland');
});

test('decision calculator handles cash, financed, caretaker and threshold sensitivities',()=>{
 const f=fake(),i={price:159900,rehab:10000,closing:7097,rent:3200,taxes:6105.12,insurance:2400,other:0,reserve:.1,ltv:.8,rate:.075,term:30};
 const a=f.c.decisionMath(i);assert.ok(Math.abs(a.cash-49077)<.01);assert.ok(Math.abs(a.net-1276.80)<.03);assert.ok(Math.abs(a.coc-.3122)<.0002);
 const b=f.c.decisionMath({...i,rent:4000});assert.ok(Math.abs(b.net-a.net-720)<.001);
 assert.equal(f.c.decisionMath({...i,taxes:null}),null);assert.equal(f.c.decisionMath({...i,ltv:1.1}),null);
 const cash=f.c.decisionMath({...i,ltv:0,rate:0});assert.equal(cash.debt,0);assert.equal(cash.cash,176997);
 const at=a.thresholds[0].price;assert.ok(f.c.decisionMath({...i,price:at}).coc>=.30);assert.ok(f.c.decisionMath({...i,price:at}).net>=1000);
 assert.ok(f.c.decisionMath({...i,rent:a.thresholds[1].rent}).coc>=.35);
});
test('research headline uses paired current assumptions, preserves source row, owner status and shortlist',()=>{
 const f=fake(),r=f.cells.Deals[1];
 f.cells.Deals[0][71]='Decision research (JSON)';
 Object.assign(r,{8:4,15:10000,16:5000,17:2000,18:.4,20:3200,21:4000,22:2000,23:0,24:.1,25:.8,26:.075});
 r[71]=JSON.stringify({v:1,date:'2026-11-28',basis:'Conditional',askBasis:120000,useForHeadline:true,price:110000,rent:2400,paying:3,caretaker:1,signals:['price cut']});
 const before=r.slice(),d=f.c.getDashboard().deals[0];assert.equal(d.researchHeadline,true);assert.equal(d.target,110000);assert.equal(d.residents,3);assert.equal(d.rent,2400);assert.equal(d.cash,37000);assert.equal(d.storedEstimate.cash,30000);assert.equal(d.ownerStatus,'Investigating');assert.equal(d.gate,'RESEARCH / NEEDS PROOF');assert.deepEqual(r,before);assert.equal(f.writes.length,0);
 r[13]=125000;assert.equal(f.c.getDashboard().deals[0].researchHeadline,undefined);
 r[13]=120000;r[71]='bad JSON';assert.equal(f.c.getDashboard().deals[0].research,null);
});
test('refinance uses fees and payoff without counting recovered cash twice',()=>{
 const f=fake(),i={price:40000,rehab:5000,closing:3800,rent:1800,taxes:2208.24,insurance:1749.96,other:0,reserve:.1,ltv:0,rate:0,term:30,arv:110000,exitLtv:.75,refiFees:4000,exitRate:.075,exitTerm:30,payoff:0};
 const a=f.c.refinanceMath(i);assert.equal(a.exitLoan,82500);assert.equal(a.proceeds,78500);assert.equal(a.remaining,-29700);assert.equal(a.coc,null);assert.equal(f.c.refinanceMath({...i,refiFees:null}),null);
});

function installOwnerInputs(f){
 f.cells.Deals[0][71]='Decision research (JSON)';f.cells.Deals[0][72]='Owner underwriting inputs (JSON)';
 const r=f.cells.Deals[1];Object.assign(r,{8:4,15:10000,16:5000,17:2000,18:.4,20:3200,21:4000,22:2000,23:0,24:.1,25:.8,26:.075,72:''});
 r[71]=JSON.stringify({v:1,date:'2026-11-28',basis:'Conditional',askBasis:120000,useForHeadline:true,price:110000,rent:2400,paying:3,caretaker:1});
 return r;
}
test('owner quote, auto reset, count fallback, history and stable published ranking',()=>{
 const f=fake(),r=installOwnerInputs(f),original=r.slice(0,72),before=f.c.getDashboard().deals[0],next={mode:'operator_quote',amount:3000,paying:3,source:'Operator text, Nov 27'};
 f.c.setDealStatus('P1','',next,'underwriting');const raw=r[72],after=f.c.getDashboard().deals[0];
 assert.equal(after.rent,3000);assert.ok(Math.abs(after.cf-before.cf-540)<.001);assert.equal(after.cash,before.cash);assert.equal(after.ownerWorking,true);assert.equal(after.gate,'OWNER INPUTS / RE-SCREEN REQUIRED');assert.equal(after.publishedEstimate.rent,2400);assert.equal(after.rank,before.rank);assert.deepEqual(r.slice(0,72),original);
 assert.throws(()=>f.c.setDealStatus('P1','',next,'underwriting'),/changed/);
 f.c.setDealStatus('P1',raw,{mode:'auto',amount:null,paying:4,source:''},'underwriting');let d=f.c.getDashboard().deals[0];assert.equal(d.rent,3200);assert.equal(d.residents,4);assert.equal(d.ownerInputs.history[0].amount,3000);
 f.c.setDealStatus('P1',r[72],{mode:'auto',amount:null,paying:null,source:''},'underwriting');d=f.c.getDashboard().deals[0];assert.equal(d.rent,2400);assert.equal(d.residents,3);assert.equal(d.modelPaying,3);
 assert.deepEqual(r.slice(0,72),original);assert.ok(f.writes.every(x=>x[0]==='Deals'&&x[1]===2&&x[2]===73));
});
test('owner input requires a source, rejects invalid numbers, unauthorized or missing schema',()=>{
 const f=fake(),good={mode:'operator_quote',amount:3000,paying:3,source:'Operator text'};
 assert.throws(()=>f.c.setDealStatus('P1','',good,'underwriting'),/not installed/);
 const r=installOwnerInputs(f);
 for(const next of [{...good,source:''},{...good,amount:-1},{...good,paying:3.5},{...good,mode:'auto'}])assert.throws(()=>f.c.setDealStatus('P1','',next,'underwriting'),/valid monthly/);
 f.setEmail('other@example.com');assert.throws(()=>f.c.setDealStatus('P1','',good,'underwriting'),/Access denied/);assert.equal(f.writes.length,0);
 f.setEmail('nikhil@farhavenholdings.com');r[72]='invalid';const d=f.c.getDashboard().deals[0];assert.equal(d.cf,null);assert.match(d.ownerInputError,/invalid/);
});
test('owner quote on selected refinance preserves peak and retained capital and recalculates cash flow',()=>{
 const f=fake(),r=installOwnerInputs(f),x=extendStrategy(f);r[72]=JSON.stringify({v:1,mode:'owner_estimate',amount:3000,paying:3,source:'Sensitivity',updated_at:'2026-11-28T15:00:00Z'});
 const d=f.c.getDashboard().deals[0];assert.equal(d.cash,120000);assert.equal(d.cashRemaining,23000);assert.ok(Math.abs(d.cf-x[16]-540)<.001);assert.ok(Math.abs(d.coc-d.cf*12/23000)<.00001);
});

test('caretaker defaults on, persistent checkbox toggles calculated rent and preserves fixed quote',()=>{
 const f=fake(),r=installOwnerInputs(f);f.cells.Deals[0][73]='Resident slots (before caretaker)';f.cells.Deals[0][74]='Live-in caretaker';r[73]='';r[74]=true;
 let d=f.c.getDashboard().deals[0];assert.equal(d.caretaker,true);assert.equal(d.residents,3);assert.equal(d.rent,2400);const base=d.cf;
 f.c.setDealStatus('P1','',{mode:'auto',amount:null,paying:4,source:'',capacity:null,caretaker:false,occupancyExpected:{capacity:null,caretaker:true}},'underwriting');
 d=f.c.getDashboard().deals[0];assert.equal(d.caretaker,false);assert.equal(d.residents,4);assert.equal(d.rent,3200);assert.ok(Math.abs(d.cf-base-720)<.01);assert.equal(r[74],false);
 f.c.setDealStatus('P1',r[72],{mode:'operator_quote',amount:2400,paying:3,source:'Operator text',capacity:null,caretaker:true,occupancyExpected:{capacity:null,caretaker:false}},'underwriting');
 d=f.c.getDashboard().deals[0];assert.equal(d.rent,2400);assert.equal(d.residents,3);assert.ok(Math.abs(d.cf-base)<.01);assert.equal(r[74],true);
 assert.throws(()=>f.c.setDealStatus('P1',r[72],{mode:'auto',amount:null,paying:4,source:'',capacity:null,caretaker:false,occupancyExpected:{capacity:null,caretaker:false}},'underwriting'),/Occupancy changed/);
 assert.ok(f.writes.every(x=>x[0]==='Deals'&&x[1]===2&&[73,74,75].includes(x[2])));
});

test('Section 8 display is independent of operator math and rejects stale or tampered winners',()=>{
 const f=fake(),d={id:'P1',address:'123 Test St',zip:'48235',ask:20000,availability:'Active',ownerStatus:'New'};
 const expected={rent:1800,rehab:5000,all_in:35000,peak_cash:32000,loan:35000,retained:0,net_cf:500,noi:745,debt:245,coc:null,pass:true};
 const stress={rent:1620,rehab:10000,all_in:44000,peak_cash:40400,loan:35000,retained:9000,net_cf:250,noi:519,debt:269,coc:250*12/9000,pass:true};
 const winner={strategy:'cash_brrrr',price:20000,expected,stress,pass:true,funding_verified:true};
 const r={version:'section8-v1.0',property_id:'P1',address:d.address,zip:d.zip,ask_basis:d.ask,as_of:'2026-11-30',status:'verified_model_pass',blockers:[],winner,alternatives:[winner]};
 const read=(record,deal=d,day='2026-11-30')=>f.c.section8Record_(JSON.stringify(record),deal,day);
 assert.equal(read(r).qualifies,true);
 assert.equal(read({...r,status:'modeled_pass_needs_proof',blockers:['scope_verified']}).modeled,true);
 assert.equal(read({...r,status:'modeled_pass_needs_proof',blockers:['fresh_direct_availability_required']}).modeled,false);
 assert.equal(read({...r,status:'conditional_offer',winner:null,max_safe_offer:19000,negotiation_case:{...winner,price:19000}}).negotiation,true);
 assert.equal(read(r,d,'2026-12-01').qualifies,false);
 assert.equal(read(r,d,'2026-12-01').researchVisible,true);
 assert.equal(read(r,d,'2026-12-01').modeled,false);
 assert.equal(read(r,d,'2026-12-01').negotiation,false);
 assert.equal(read(r,{...d,ownerStatus:'Pass'},'2026-12-01').researchVisible,false);
 assert.equal(read(r,{...d,availability:'Sold'},'2026-12-01').researchVisible,false);
 assert.equal(read(r,d,'2026-11-29').researchVisible,false);
 assert.equal(read(r,{...d,ask:21000}),null);
 assert.equal(read(r,{...d,ownerStatus:'Pass'}).qualifies,false);
 assert.equal(read({...r,blockers:['title']}).qualifies,false);
 assert.equal(read({...r,winner:{...winner,stress:{...stress,retained:15000}}}).qualifies,false);
 assert.equal(read({...r,winner:{...winner,stress:{...stress,coc:.99}}}).qualifies,false);
});
