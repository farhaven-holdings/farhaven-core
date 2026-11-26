const {chromium}=require('playwright');const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
(async()=>{
 const ctx=vm.createContext({});vm.runInContext(fs.readFileSync(path.join(__dirname,'../Code.gs'),'utf8'),ctx);const html=vm.runInContext('APP_HTML',ctx);
 const browser=await chromium.launch({headless:true});try{
 const page=await browser.newPage({viewport:{width:1440,height:900},deviceScaleFactor:1});
 const errors=[];page.on('pageerror',e=>errors.push(e.message));await page.addInitScript(()=>{
  const deals=[
    {id:'P1',address:'123 Maple Street',city:'Taylor',zip:'48180',beds:4,baths:2,availability:'Unverified',stage:'REVIEW',decision:'REVIEW - qualifies at ask',ownerStatus:'New',ask:124900,target:124900,rehab:0,cash:32000,cf:1656,coc:.488,rent:3200,confidence:'Synthetic preview only',next:'Verify condition and operator terms.',rank:1,archived:false,url:'https://example.com/property',gate:'NEEDS PROOF'},
    {id:'P2',address:'456 Oak Avenue',city:'Wyandotte',zip:'48192',beds:5,baths:2,availability:'Unverified',stage:'REVIEW',decision:'REVIEW',ownerStatus:'Interested',ask:169900,target:169900,rehab:10000,cash:51077,cf:1941,coc:.456,rent:4000,confidence:'Synthetic preview only',next:'Confirm legal rooms.',rank:2,archived:false,gate:'NEEDS PROOF'},
    {id:'P3',address:'789 Pine Road',city:'Southfield',beds:4,baths:1,availability:'Unverified',stage:'REVIEW',decision:'REVIEW',ownerStatus:'New',ask:162000,target:150000,rehab:8000,cash:47000,cf:1329,coc:.337,rent:3200,rank:3,archived:false},
    {id:'P4',address:'555 Forest Lane',city:'Detroit',beds:4,baths:2,availability:'Unverified',stage:'PASS',decision:'PASS - full gut rehab',ownerStatus:'New',ask:45000,rehab:60000,cash:105000,cf:800,coc:.09,rank:null,archived:true}];
  const notes={},favorites={};const isSaved=d=>Object.hasOwn(favorites,d.id)?favorites[d.id]:['Interested','Investigating','Offer Sent','Under Contract','Hold'].includes(d.ownerStatus);const data=()=>({deals:JSON.parse(JSON.stringify(deals.map(d=>({...d,saved:isSaved(d)})))),bestIds:['P1','P2','P3'],ownerStates:['New','Interested','Investigating','Offer Sent','Under Contract','Hold','Pass','Closed'],guidance:'Historical replay preview; status, rent, rehab and funding require verification.',refreshedAt:'Nov 26, 10:00 AM ET',lastLog:{date:'2026-11-26',type:'Synthetic fixture',result:'Preview data only',gaps:'No live requests.'}});
  const handlers={getDashboard:()=>data(),getDealDetails:id=>({deal:{...deals.find(d=>d.id===id),saved:isSaved(deals.find(d=>d.id===id))},facts:{share:.4},evidence:{notes:'Synthetic note <script>text</script>'},scenarios:[{name:'Synthetic DSCR case',price:124900,rehab:0,cash:32000,cf:1656,coc:.488,selection:'RECOMMENDED'}],ownerNote:notes[id]||''}),setDealStatus:(id,expected,next,operation)=>{const d=deals.find(x=>x.id===id);if(operation==='favorite'){if(typeof expected!=='boolean'||typeof next!=='boolean'||isSaved(d)!==expected)throw Error('stale or invalid favorite');favorites[id]=next;return{id,saved:next};}if(operation!==undefined&&operation!=='status')throw Error('Invalid operation');if(d.ownerStatus!==expected)throw Error('stale');d.ownerStatus=next;d.archived=next==='Pass'||next==='Closed';return {id,status:next}},saveDealNote:(id,expected,note)=>{if((notes[id]||'')!==expected)throw Error('stale');notes[id]=note;return{id,note}}};
  let success=()=>{},failure=()=>{};const run={withSuccessHandler:f=>{success=f;return run},withFailureHandler:f=>{failure=f;return run}};for(const key in handlers)run[key]=(...args)=>{try{success(handlers[key](...args))}catch(e){failure({message:e.message})}};// Simulate the deployed iframe exposing only the pre-favorites RPC names.
  window.google={script:{run}};
 });
 const dataUrl='data:text/html;charset=utf-8,'+encodeURIComponent(html);await page.goto(dataUrl);await page.getByText('3 of 3 properties').waitFor();
 await page.locator('#dealCards .listing').first().waitFor();assert.equal(await page.locator('#dealCards .listing').count(),3);
 assert.equal(await page.evaluate(()=>typeof window.google.script.run.setFavorite),'undefined','fixture must reproduce missing new RPC');
 assert.equal(await page.getByText('Photo unavailable',{exact:true}).count(),3);
 fs.mkdirSync('dashboard/previews',{recursive:true});await page.screenshot({path:'dashboard/previews/desktop.png',fullPage:true});
 await page.locator('[data-view=table]').click();await page.locator('#dealRows tr').first().waitFor();assert.equal(await page.locator('#dealRows tr').count(),3);await page.locator('[data-view=cards]').click();await page.locator('#rehab').selectOption('5000');await page.getByText('1 of 3 properties').waitFor();await page.locator('#clearFilters').click();await page.getByText('3 of 3 properties').waitFor();
 const heart=(name)=>page.getByRole('button',{name,exact:true});
 await heart('Save 123 Maple Street').click();await heart('Unsave 123 Maple Street').waitFor();
 assert.equal(await heart('Unsave 123 Maple Street').getAttribute('aria-pressed'),'true');
 assert.equal(await heart('Unsave 123 Maple Street').locator('svg path').evaluate(p=>getComputedStyle(p).fill),'rgb(215, 43, 69)');
 assert.equal(await page.locator('#dealCards').getByLabel('My status for 123 Maple Street').inputValue(),'New');
 await page.locator('[data-tab=saved]').click();await page.getByText('2 of 2 properties').waitFor();
 await page.locator('[data-view=table]').click();await heart('Unsave 123 Maple Street').click();await page.getByText('1 of 1 properties').waitFor();
 await page.locator('[data-tab=best]').click();await page.locator('[data-view=cards]').click();await heart('Save 123 Maple Street').waitFor();
 assert.equal(await heart('Save 123 Maple Street').locator('svg path').evaluate(p=>getComputedStyle(p).fill),'none');
 await page.locator('#refresh').click();await page.getByText('Watchlist refreshed.',{exact:true}).waitFor();
 await heart('Save 123 Maple Street').waitFor();
 await page.locator('#dealCards').getByLabel('My status for 456 Oak Avenue').selectOption('Investigating');
 await page.getByText('Saved: Investigating',{exact:true}).waitFor();await page.locator('[data-tab=saved]').click();
 await heart('Unsave 456 Oak Avenue').click();await page.getByText('0 of 0 properties').waitFor();
 await page.locator('[data-tab=best]').click();await heart('Save 456 Oak Avenue').waitFor();
 assert.equal(await page.locator('#dealCards').getByLabel('My status for 456 Oak Avenue').inputValue(),'Investigating');
 await heart('Save 456 Oak Avenue').click();await heart('Unsave 456 Oak Avenue').waitFor();
 await page.screenshot({path:'dashboard/previews/favorites.png',fullPage:true});
 await page.getByRole('button',{name:'123 Maple Street',exact:true}).click();await page.locator('#detailBody').getByRole('button',{name:'Save 123 Maple Street',exact:true}).click();await page.locator('#detailBody').getByRole('button',{name:'Unsave 123 Maple Street',exact:true}).waitFor();await page.locator('#detailBody').getByRole('button',{name:'Unsave 123 Maple Street',exact:true}).click();await page.locator('#detailBody').getByRole('button',{name:'Save 123 Maple Street',exact:true}).waitFor();await page.locator('#ownerNote').fill('Ask for operator terms');await page.getByRole('button',{name:'Save note'}).click();await page.getByText('Note saved.',{exact:true}).waitFor();await page.getByRole('button',{name:'Close deal details'}).click();
 await page.getByRole('button',{name:'123 Maple Street',exact:true}).click();assert.equal(await page.locator('#ownerNote').inputValue(),'Ask for operator terms');await page.locator('#detailStatus').selectOption('Interested');await page.getByText('Saved: Interested',{exact:true}).waitFor();await page.locator('#detailStatus').selectOption('Investigating');await page.getByText('Saved: Investigating',{exact:true}).waitFor();await page.getByRole('button',{name:'Close deal details'}).click();
 await page.locator('#dealCards').getByLabel('My status for 123 Maple Street').selectOption('Pass');await page.getByText('2 of 2 properties').waitFor();assert.equal(await page.getByRole('button',{name:'123 Maple Street',exact:true}).count(),0);
 await page.locator('[data-tab=archive]').click();await page.getByRole('button',{name:'123 Maple Street',exact:true}).waitFor();
 await page.locator('[data-tab=best]').click();await page.setViewportSize({width:390,height:844});await page.screenshot({path:'dashboard/previews/mobile.png',fullPage:true});
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth),true,'mobile page must not overflow horizontally outside the table');
 assert.deepEqual(errors,[]);console.log('Browser smoke passed: desktop/mobile, filters, detail, note, Pass and archive; synthetic data only.');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
