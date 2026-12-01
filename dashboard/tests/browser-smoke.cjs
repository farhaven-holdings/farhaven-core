const {chromium}=require('playwright');const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
(async()=>{
 const ctx=vm.createContext({});vm.runInContext(fs.readFileSync(path.join(__dirname,'../Code.gs'),'utf8'),ctx);const productionHtml=vm.runInContext('APP_HTML',ctx);
 // Test-only instrumentation inside the existing client closure. Production
 // retains its private helper; no globals or additional RPC are deployed.
 const html=productionHtml.replace('function renderPlan(deals){','window.__testSummarizeSavedPlan=summarizeSavedPlan;\nfunction renderPlan(deals){');
 assert.notEqual(html,productionHtml,'test-only helper instrumentation must match');
 const browser=await chromium.launch({headless:true});try{
 const page=await browser.newPage({viewport:{width:1440,height:900},deviceScaleFactor:1});
 const errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.context().route('https://example.com/property',route=>route.fulfill({contentType:'text/html',body:'<html><title>Synthetic listing</title><body>Direct listing fixture</body></html>'}));
 // Deterministic synthetic image: no real listing requests or external dependencies.
 await page.route('https://images.example.test/**',route=>route.request().url().endsWith('/ok.jpg')?route.fulfill({contentType:'image/svg+xml',body:'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 180"><rect width="320" height="180" fill="#dfe9e3"/><path d="M80 85L160 30l80 55v80H80Z" fill="#859a90"/><path d="M148 165v-49h24v49" fill="#dfe9e3"/><text x="160" y="18" text-anchor="middle" font-size="12" fill="#173b32">Synthetic photo fixture</text></svg>'}):route.abort());
 await page.addInitScript(()=>{
  const deals=[
    {id:'P1',address:'123 Maple Street',ownerInputsEnabled:true,modelPaying:4,calculatedPaying:4,residents:4,calculatedRent:3200,city:'Taylor',area:'Downriver',zip:'48180',beds:4,baths:2,availability:'Unverified',stage:'REVIEW',decision:'REVIEW - qualifies at ask',ownerStatus:'New',ask:124900,target:124900,rehab:0,cash:32000,cf:1656,coc:.488,rent:3200,confidence:'Synthetic preview only',next:'Verify condition and operator terms. Confirm independent bedroom access, permitted capacity, caretaker arrangements, insurance for the intended use, tax assessment, all city-required repairs and a firm contractor estimate before offering. Review the exact financing terms and preserve sufficient cash for reserves.',rank:1,archived:false,url:'https://example.com/property',photo:'https://images.example.test/ok.jpg',gate:'NEEDS PROOF'},
    {id:'P2',address:'456 Oak Avenue',research:{v:1,date:'2026-11-28',basis:'Synthetic research',signals:['price reduction']},city:'Wyandotte',area:'Downriver',zip:'48192',beds:5,baths:2,availability:'Unverified',stage:'REVIEW',decision:'REVIEW',ownerStatus:'Interested',ask:169900,target:169900,rehab:10000,cash:51077,cf:1941,coc:.456,rent:4000,confidence:'Synthetic preview only',next:'Confirm legal rooms.',rank:2,archived:false,gate:'NEEDS PROOF'},
    {id:'P3',url:'javascript:alert(1)',address:'789 Pine Road',city:'Southfield',area:'Oakland',beds:4,baths:1,availability:'Unverified',stage:'REVIEW',decision:'REVIEW',ownerStatus:'New',ask:162000,target:150000,rehab:8000,cash:47000,cf:1329,coc:.337,rent:3200,rank:3,archived:false,photo:'https://images.example.test/broken.jpg'},
    {id:'P4',address:'555 Forest Lane',city:'Detroit',area:'Detroit',beds:4,baths:2,availability:'Unverified',stage:'PASS',decision:'PASS - full gut rehab',ownerStatus:'New',ask:45000,rehab:60000,cash:105000,cf:800,coc:.09,rank:null,archived:true}];
  const datedCase={strategy:'all_cash',price:124900,expected:{rent:1400,rehab:25000,peak_cash:155000,retained:155000,net_cf:500,coc:.0387,months:3},stress:{rent:1260,rehab:31250,peak_cash:165000,retained:165000,net_cf:300,coc:.0218,months:5}};
  deals[0].section8={as_of:'2026-11-30',status:'fails_stress',current:false,researchVisible:true,qualifies:false,modeled:false,negotiation:false,alternatives:[datedCase],inputs:{arv:130000},blockers:['scope_verified']};
  const notes={},favorites={};const isSaved=d=>Object.hasOwn(favorites,d.id)?favorites[d.id]:['Interested','Investigating','Offer Sent','Under Contract','Hold'].includes(d.ownerStatus);const data=()=>({deals:JSON.parse(JSON.stringify(deals.map(d=>({...d,saved:isSaved(d)})))),bestIds:['P1','P2','P3'],ownerStates:['New','Interested','Investigating','Offer Sent','Under Contract','Hold','Pass','Closed'],guidance:'Historical replay preview; status, rent, rehab and funding require verification.',refreshedAt:'Nov 26, 10:00 AM ET',section8Log:{date:'2026-11-30',result:'PARTIAL — 1,244 preliminary records; zero persisted',gaps:'Long diagnostic details requiring expansion. '.repeat(90)},lastLog:{date:'2026-11-26',type:'Synthetic fixture',result:'Preview data only',gaps:'No live requests.'}});
  window.mapRequests=[];window.failMap=false;
  function mockMap(request){
   if(!request)return data();
   window.mapRequests.push(JSON.parse(JSON.stringify(request)));
   if(request.op==='locations'){
    const coords={P1:{lat:42.23,lng:-83.27,precision:'ROOFTOP'},P2:{lat:42.20,lng:-83.15,precision:'ROOFTOP'},P4:{lat:42.37,lng:-83.12,precision:'ROOFTOP'}};
    return {locations:request.ids.map(id=>{const d=deals.find(x=>x.id===id);return {id,key:JSON.stringify([d.address||'',d.city||'',d.zip||'']),point:coords[id]||null};})};
   }
   if(request.op==='map'){
    if(window.failMap)throw Error('Google basemap temporarily unavailable. Retry Map or use Cards/Table.');
    const canvas=document.createElement('canvas');canvas.width=640;canvas.height=520;const ctx=canvas.getContext('2d');
    ctx.fillStyle='#e8eadf';ctx.fillRect(0,0,640,520);ctx.strokeStyle='#fffdfa';ctx.lineWidth=5;
    for(let i=40;i<640;i+=55){ctx.beginPath();ctx.moveTo(i,0);ctx.lineTo(i-35,520);ctx.stroke();}
    for(let i=35;i<520;i+=55){ctx.beginPath();ctx.moveTo(0,i);ctx.lineTo(640,i+35);ctx.stroke();}
    ctx.fillStyle='#135540';ctx.font='16px Arial';ctx.fillText('Synthetic map fixture — not geographic data',18,500);
    return {base64:canvas.toDataURL('image/png').split(',')[1],width:640,height:520};
   }
   throw Error('Unexpected mock request');
  }
  const handlers={getDashboard:mockMap,getDealDetails:id=>({deal:{...deals.find(d=>d.id===id),saved:isSaved(deals.find(d=>d.id===id))},facts:{gross:2000,share:.4},ownerInputsRaw:deals.find(d=>d.id===id).ownerInputsRaw||'',evidence:{notes:'Synthetic note <script>text</script>'},scenarios:[{name:'Synthetic DSCR case',price:124900,rehab:0,cash:32000,cf:1656,coc:.488,selection:'RECOMMENDED'}],ownerNote:notes[id]||''}),setDealStatus:(id,expected,next,operation)=>{const d=deals.find(x=>x.id===id);if(operation==='underwriting'){if((d.ownerInputsRaw||'')!==expected)throw Error('stale owner inputs');const previous=d.ownerInputs;d.ownerInputs={v:1,...next,updated_at:'2026-11-28T15:00:00Z',history:previous?[previous]:[]};d.ownerInputsRaw=JSON.stringify(d.ownerInputs);d.ownerWorking=true;d.rent=next.mode==='auto'?(next.paying??4)*2000*.4:next.amount;d.residents=next.paying??4;d.rentInputBasis=next.mode==='auto'?'Calculated rent':'Operator quote (owner reported)';d.cf=1656+(d.rent-3200)*.9;d.coc=d.cf*12/d.cash;return{id,ownerInputs:d.ownerInputs};}if(operation==='favorite'){if(typeof expected!=='boolean'||typeof next!=='boolean'||isSaved(d)!==expected)throw Error('stale or invalid favorite');favorites[id]=next;return{id,saved:next};}if(operation!==undefined&&operation!=='status')throw Error('Invalid operation');if(d.ownerStatus!==expected)throw Error('stale');d.ownerStatus=next;d.archived=next==='Pass'||next==='Closed';return {id,status:next}},saveDealNote:(id,expected,note)=>{if((notes[id]||'')!==expected)throw Error('stale');notes[id]=note;return{id,note}}};
  let success=()=>{},failure=()=>{};const run={withSuccessHandler:f=>{success=f;return run},withFailureHandler:f=>{failure=f;return run}};for(const key in handlers)run[key]=(...args)=>{try{success(handlers[key](...args))}catch(e){failure({message:e.message})}};// Simulate the deployed iframe exposing only the pre-favorites RPC names.
  window.google={script:{run}};
 });
 const dataUrl='data:text/html;charset=utf-8,'+encodeURIComponent(html);await page.goto(dataUrl);await page.getByText('3 of 3 properties').waitFor();
 await page.locator('#dealCards .listing').first().waitFor();assert.equal(await page.locator('#dealCards .listing').count(),3);
 assert.equal(await page.locator('#section8Controls').isVisible(),false,'Section 8 controls hidden on Best');
 await page.locator('[data-tab=section8]').click();
 await page.locator('#section8Controls').waitFor();
 assert.equal(await page.locator('#section8Class').inputValue(),'top');
 assert.equal(await page.locator('#dealCards .listing').count(),0);
 await page.locator('#section8Class').selectOption('research');
 assert.equal(await page.locator('#dealCards .listing').count(),1);
 assert.match(await page.locator('#dealCards .section8-comparison').textContent(),/Cash vs BRRRR/);
 assert.match(await page.locator('#dealCards .section8-comparison').textContent(),/Not underwritten at this price/);
 assert.match(await page.locator('#dealCards .listing').textContent(),/Dated research 2026-11-30/);
 await page.locator('#section8Class').selectOption('passes');
 assert.equal(await page.locator('#dealCards .listing').count(),0);
 await page.locator('#section8Class').selectOption('research');
 assert.match(await page.locator('#section8LastScan').textContent(),/1,244 preliminary/);
 assert.equal(await page.locator('#section8Details').evaluate(e=>e.open),false);
 assert.ok((await page.locator('#section8Controls').boundingBox()).height<150,'Long diagnostics must not push results down');
 assert.ok((await page.locator('#section8Coverage').boundingBox()).width>450,'Coverage uses remaining width rather than one filter column');
 await page.locator('#section8Details summary').click();
 assert.ok(await page.locator('#section8Details').evaluate(e=>e.open));
 assert.ok((await page.locator('#section8ScanDetails').boundingBox()).height<=181);
 await page.locator('#section8Details summary').click();
 await page.setViewportSize({width:390,height:844});
 assert.ok((await page.locator('#section8Controls').boundingBox()).height<220,'Collapsed mobile controls compact');
 assert.ok(await page.locator('#section8Controls').evaluate(e=>e.scrollWidth<=e.clientWidth+1),'No horizontal overflow on mobile');
 await page.setViewportSize({width:1440,height:900});
 await page.locator('[data-tab=best]').click();
 await page.getByText('3 of 3 properties',{exact:true}).waitFor();
 assert.equal(await page.locator('#section8Controls').isVisible(),false);

 const direct=async link=>{assert.equal(await link.getAttribute('href'),'https://example.com/property');assert.equal(await link.getAttribute('target'),'_blank');assert.equal(await link.getAttribute('rel'),'noopener noreferrer');const [popup]=await Promise.all([page.context().waitForEvent('page'),link.click()]);await popup.waitForURL('https://example.com/property');await popup.close();assert.equal(await page.locator('#details').evaluate(d=>d.open),false);};
 await direct(page.locator('#dealCards .listing').first().locator('a.address'));await direct(page.locator('#dealCards .listing').first().locator('a.photo-open'));
 assert.equal(await page.locator('#dealCards .listing').nth(1).locator('button.address').count(),1,'missing listing URL must not invent a destination');
 assert.equal(await page.locator('#dealCards .listing').nth(2).locator('button.address').count(),1,'unsafe URL must not be linked');
 await page.locator('#dealCards .listing').nth(1).locator('button.address').click();await page.getByRole('button',{name:'Close deal details'}).click();

 await page.locator('[data-tab=motivated]').click();await page.getByText('1 of 1 properties',{exact:true}).waitFor();assert.equal(await page.locator('#dealCards .listing').count(),1);assert.match(await page.locator('#dealCards .listing').textContent(),/456 Oak Avenue/);await page.locator('[data-tab=best]').click();await page.getByText('3 of 3 properties',{exact:true}).waitFor();
 assert.equal(await page.evaluate(()=>window.mapRequests.length),0,'default Cards must not call map services');
 assert.equal(await page.getByRole('heading',{level:1,name:'Deal Watchlist',exact:true}).count(),1);
 const assertPlan=async(cf,cash,count,coc)=>{for(const [id,value] of [['planCf',cf],['planCash',cash],['planCount',count],['planCoc',coc]])assert.equal(await page.locator('#'+id).textContent(),value,id);};
 await assertPlan('$1,941','$51,077','1','45.6%');
 assert.deepEqual(await page.locator('#dealCards .area-label').allTextContents(),['Downriver','Downriver','Oakland']);
 await page.getByRole('button',{name:'Filter by area: Downriver',exact:true}).first().click();
 await page.getByText('2 of 3 properties',{exact:true}).waitFor();
 assert.equal(await page.locator('#area').inputValue(),'Downriver');
 assert.deepEqual(await page.locator('#city option').allTextContents(),['All cities','Taylor','Wyandotte']);
 await page.locator('#city').selectOption('Taylor');await page.getByText('1 of 3 properties',{exact:true}).waitFor();
 await page.locator('#area').selectOption('Oakland');await page.getByText('1 of 3 properties',{exact:true}).waitFor();
 assert.equal(await page.locator('#city').inputValue(),'');
 assert.deepEqual(await page.locator('#dealCards .area-label').allTextContents(),['Oakland']);
 await page.locator('[data-view=table]').click();assert.equal(await page.locator('#dealRows tr').count(),1);
 assert.equal(await page.locator('#dealRows .area-label').textContent(),'Oakland');
 await page.locator('[data-view=cards]').click();
 await page.locator('#clearFilters').click();await page.getByText('3 of 3 properties',{exact:true}).waitFor();
 await page.locator('#search').fill('downriver');await page.getByText('2 of 3 properties',{exact:true}).waitFor();
 await page.locator('#clearFilters').click();await page.getByText('3 of 3 properties',{exact:true}).waitFor();
 await assertPlan('$1,941','$51,077','1','45.6%');
 // Cover incomplete data, negative net, zero cash and archive exclusion independently
 // from the fixture's normal favorites and interaction sequence.
 const cases=await page.evaluate(()=>{
  const d=(cf,cash,extra={})=>({cf,cash,saved:true,archived:false,...extra});
  return [
   window.__testSummarizeSavedPlan([]),
   window.__testSummarizeSavedPlan([d(1000,20000),d(2000,80000),d(8000,10000,{archived:true}),d(9000,5000,{saved:false})]),
   window.__testSummarizeSavedPlan([d(1000,20000),d(null,15000)]),
   window.__testSummarizeSavedPlan([d(1000,20000),d(-200,null)]),
   window.__testSummarizeSavedPlan([d(-500,25000)]),
   window.__testSummarizeSavedPlan([d(1000,0)]),
   window.__testSummarizeSavedPlan([d(1000,-2000)])
  ];
 });
 assert.deepEqual(cases,[
  {count:0,archived:0,missing:0,cf:0,cash:0,coc:null},
  {count:2,archived:1,missing:0,cf:3000,cash:100000,coc:.36},
  {count:2,archived:0,missing:1,cf:null,cash:35000,coc:null},
  {count:2,archived:0,missing:1,cf:800,cash:null,coc:null},
  {count:1,archived:0,missing:0,cf:-500,cash:25000,coc:-.24},
  {count:1,archived:0,missing:0,cf:1000,cash:0,coc:null},
  {count:1,archived:0,missing:1,cf:1000,cash:null,coc:null}
 ]);
 const refiPlan=await page.evaluate(()=>window.__testSummarizeSavedPlan([{saved:true,archived:false,cf:1016,cash:120000,cashRemaining:23000,refi:true},{saved:true,archived:false,cf:1240,cash:46550,cashRemaining:46550}]));
 assert.equal(refiPlan.cash,166550);assert.equal(refiPlan.remaining,69550);
 assert.ok(Math.abs(refiPlan.coc-2256*12/166550)<1e-9);
 assert.ok(Math.abs(refiPlan.retainedCoc-2256*12/69550)<1e-9);
 assert.equal(await page.locator('#research,#researchLabel,#guidance,.research-popover').count(),0,'technical guidance must not render on the dashboard');
 assert.equal(await page.getByText('Historical replay preview; status, rent, rehab and funding require verification.',{exact:true}).count(),0);
 assert.equal(await page.locator('.intro').textContent(),'Detroit-area investment opportunities · Estimated returns require verification.');
 assert.ok(await page.locator('#dealCards .listing-status').first().isVisible(),'property-level availability remains visible');
 assert.equal(await page.evaluate(()=>typeof window.google.script.run.setFavorite),'undefined','fixture must reproduce missing new RPC');
 await page.waitForFunction(()=>{const image=document.querySelector('#dealCards .listing:first-child .photo-stage img');return image&&image.complete&&image.naturalWidth>0;});
 await page.locator('#dealCards .listing').nth(2).locator('.photo-fallback').waitFor({state:'visible'});
 assert.equal(await page.locator('#dealCards .photo-fallback:visible').count(),2);
 const assertCardsAligned=async()=>{
  const items=await page.locator('#dealCards .listing').evaluateAll(cards=>cards.map(card=>{
   const r=card.getBoundingClientRect(),photo=card.querySelector('.photo-stage').getBoundingClientRect();
   const positions=['.price-line','.listing-address','.returns','.cost-row','.card-verdict','.card-actions'].map(selector=>card.querySelector(selector).getBoundingClientRect().top-r.top);
   return {height:r.height,photoHeight:photo.height,positions,actionsBottom:card.querySelector('.card-actions').getBoundingClientRect().bottom-r.top};
  }));
  assert.ok(items.length>=2);
  const equal=(a,b,label)=>assert.ok(Math.abs(a-b)<=1,label+': '+a+' vs '+b);
  for(const x of items.slice(1)){
   equal(x.height,items[0].height,'card height');equal(x.photoHeight,items[0].photoHeight,'image/fallback height');
   for(let i=0;i<x.positions.length;i++)equal(x.positions[i],items[0].positions[i],'card section '+i);
   equal(x.actionsBottom,items[0].actionsBottom,'actions bottom');
  }
 };
 const assertDecisionExpansion=async()=>{
  const card=page.locator('#dealCards .listing').first(),copy=card.locator('.decision-text'),toggle=card.locator('.decision-toggle');
  const measure=()=>card.evaluate(n=>{const cue=n.querySelector('.decision-cue'),txt=n.querySelector('.decision-text'),btn=n.querySelector('.decision-toggle'),actions=n.querySelector('.card-actions');return {cardBottom:n.getBoundingClientRect().bottom,cueBottom:cue.getBoundingClientRect().bottom,textBottom:txt.getBoundingClientRect().bottom,buttonTop:btn.getBoundingClientRect().top,buttonBottom:btn.getBoundingClientRect().bottom,actionsTop:actions.getBoundingClientRect().top,actionsBottom:actions.getBoundingClientRect().bottom,scroll:txt.scrollHeight,visible:txt.clientHeight,height:n.getBoundingClientRect().height};});
  const before=await measure();assert.equal(await toggle.getAttribute('aria-expanded'),'false');assert.ok(before.scroll>before.visible,'long decision text must collapse to two lines');assert.ok(before.textBottom<=before.buttonTop+1&&before.buttonBottom<=before.actionsTop&&before.actionsBottom<=before.cardBottom,'collapsed decision must not overlap footer');
  await toggle.focus();await toggle.press('Enter');assert.equal(await toggle.getAttribute('aria-expanded'),'true');assert.equal(await toggle.textContent(),'Show less');const after=await measure();assert.ok(after.height>before.height&&after.scroll<=after.visible+1,'expanded decision must expose all text');assert.ok(after.textBottom<=after.buttonTop+1&&after.buttonBottom<=after.actionsTop&&after.actionsBottom<=after.cardBottom,'expanded decision must not overlap footer');
  assert.ok(await card.locator('.card-actions .status-select').isVisible());assert.ok(await card.getByRole('button',{name:'Details for 123 Maple Street',exact:true}).isVisible());
  await toggle.click();assert.equal(await toggle.getAttribute('aria-expanded'),'false');assert.ok(Math.abs((await measure()).height-before.height)<=1,'collapse restores original card height');
 };
 await assertCardsAligned();await assertDecisionExpansion();await assertCardsAligned();
 fs.mkdirSync('dashboard/previews',{recursive:true});await page.screenshot({path:'dashboard/previews/desktop.png',fullPage:true});
 await page.setViewportSize({width:1024,height:900});await assertCardsAligned();await page.screenshot({path:'dashboard/previews/two-column.png',fullPage:true});
 await page.setViewportSize({width:390,height:844});await assertCardsAligned();await assertDecisionExpansion();await assertCardsAligned();
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth),true);
 await page.setViewportSize({width:1440,height:900});
 await page.locator('[data-view=table]').click();await page.locator('#dealRows tr').first().waitFor();assert.equal(await page.locator('#dealRows tr').count(),3);
 await page.waitForFunction(()=>{const img=document.querySelector('#dealRows tr:first-child .table-photo');return img&&img.complete&&img.naturalWidth>0;});
 await page.locator('#dealRows tr').nth(2).locator('.thumb-fallback').waitFor({state:'visible'});
 assert.equal(await page.locator('#dealRows .table-photo-frame').count(),3);
 await direct(page.locator('#dealRows tr').first().locator('a.address'));await direct(page.locator('#dealRows tr').first().locator('a.photo-open'));await page.locator('#dealRows').getByRole('button',{name:'Details for 123 Maple Street',exact:true}).click();await page.getByRole('button',{name:'Close deal details'}).click();
 assert.equal(await page.locator('#dealRows .thumb-fallback:visible').count(),2);
 const tableSlots=await page.locator('#dealRows tr').evaluateAll(rows=>rows.map(row=>{
  const pic=row.querySelector('.table-photo-frame').getBoundingClientRect(),title=row.querySelector('.table-title').getBoundingClientRect(),heart=row.querySelector('.heart').getBoundingClientRect();
  return [pic.x,pic.width,pic.height,title.x,heart.x];
 }));
 for(const slots of tableSlots.slice(1))for(let i=0;i<slots.length;i++)assert.ok(Math.abs(slots[i]-tableSlots[0][i])<=1,'table thumbnail/address/heart alignment');
 await page.screenshot({path:'dashboard/previews/table.png',fullPage:true});
 assert.equal(await page.evaluate(()=>window.mapRequests.length),0,'Table must not call map services');
 await page.locator('[data-view=map]').click();
 await page.getByText('2 of 3 locations matched · 1 unmapped',{exact:true}).waitFor();
 await page.locator('#mapImage').waitFor({state:'visible'});
 assert.equal(await page.locator('#mapList .map-item').count(),3);
 await direct(page.locator('#mapList [data-map-id=P1] a.address'));await direct(page.locator('#mapList [data-map-id=P1] a.photo-open'));
 assert.equal(await page.locator('#mapPins .map-pin').count(),2,'missing geocode must not invent a pin');
 assert.match(await page.locator('#mapList .map-item').nth(2).textContent(),/Unmapped/);
 const p1=page.getByRole('button',{name:'Select 123 Maple Street on map',exact:true});
 await p1.click();assert.equal(await page.locator('#mapList .map-item.selected').getAttribute('data-map-id'),'P1');
 await page.getByRole('button',{name:'Show 456 Oak Avenue on map',exact:true}).click();
 assert.equal(await page.getByRole('button',{name:'Select 456 Oak Avenue on map',exact:true}).getAttribute('aria-pressed'),'true');
 const priorZoom=await page.evaluate(()=>window.mapRequests.filter(x=>x.op==='map').at(-1).view.zoom);
 await page.getByRole('button',{name:'Zoom in',exact:true}).click();
 await page.waitForFunction(z=>window.mapRequests.filter(x=>x.op==='map').at(-1).view.zoom===z+1,priorZoom);
 await page.locator('#mapOverlay').waitFor({state:'hidden'});
 await page.locator('#mapFit').click();await page.locator('#mapOverlay').waitFor({state:'hidden'});
 await page.screenshot({path:'dashboard/previews/map.png',fullPage:true});
 await page.locator('#area').selectOption('Downriver');await page.getByText('2 of 2 locations matched',{exact:true}).waitFor();
 assert.deepEqual(await page.locator('#mapList .area-label').allTextContents(),['Downriver','Downriver']);
 await page.locator('#city').selectOption('Taylor');await page.getByText('1 of 1 locations matched',{exact:true}).waitFor();await page.locator('#mapImage').waitFor({state:'visible'});
 assert.equal(await page.locator('#mapList .map-item').count(),1);
 await page.locator('#clearFilters').click();await page.getByText('2 of 3 locations matched · 1 unmapped',{exact:true}).waitFor();await page.locator('#mapImage').waitFor({state:'visible'});
 await page.setViewportSize({width:390,height:844});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth),true,'map mobile must not overflow');await page.screenshot({path:'dashboard/previews/map-mobile.png',fullPage:true});
 await page.setViewportSize({width:1440,height:900});
 await page.locator('[data-view=cards]').click();
 await page.evaluate(()=>window.failMap=true);
 await page.locator('[data-view=map]').click();await page.locator('#mapRetry').waitFor({state:'visible'});
 assert.match(await page.locator('#mapStatus').textContent(),/temporarily unavailable/);
 assert.equal(await page.locator('#mapList .map-item').count(),3);
 await page.evaluate(()=>window.failMap=false);await page.locator('#mapRetry').click();await page.locator('#mapImage').waitFor({state:'visible'});await page.locator('#mapRetry').waitFor({state:'hidden'});
 await page.locator('[data-view=cards]').click();await page.locator('#rehab').selectOption('5000');await page.getByText('1 of 3 properties').waitFor();await assertPlan('$1,941','$51,077','1','45.6%');await page.locator('#clearFilters').click();await page.getByText('3 of 3 properties').waitFor();
 const heart=(name)=>page.getByRole('button',{name,exact:true});
 await heart('Save 123 Maple Street').click();await heart('Unsave 123 Maple Street').waitFor();
 await assertPlan('$3,597','$83,077','2','52.0%');
 assert.equal(await heart('Unsave 123 Maple Street').getAttribute('aria-pressed'),'true');
 assert.equal(await heart('Unsave 123 Maple Street').locator('svg path').evaluate(p=>getComputedStyle(p).fill),'rgb(215, 43, 69)');
 assert.equal(await page.locator('#dealCards').getByLabel('My status for 123 Maple Street').inputValue(),'New');
 await page.locator('#planSaved').click();await page.getByText('2 of 2 properties').waitFor();
 await assertPlan('$3,597','$83,077','2','52.0%');
 await page.locator('[data-view=table]').click();await heart('Unsave 123 Maple Street').click();await page.getByText('1 of 1 properties').waitFor();await assertPlan('$1,941','$51,077','1','45.6%');
 await page.locator('[data-tab=best]').click();await page.locator('[data-view=cards]').click();await heart('Save 123 Maple Street').waitFor();
 assert.equal(await heart('Save 123 Maple Street').locator('svg path').evaluate(p=>getComputedStyle(p).fill),'none');
 await page.locator('#refresh').click();await page.getByText('Watchlist refreshed.',{exact:true}).waitFor();
 await heart('Save 123 Maple Street').waitFor();
 await page.locator('#dealCards').getByLabel('My status for 456 Oak Avenue').selectOption('Investigating');
 await page.getByText('Saved: Investigating',{exact:true}).waitFor();await page.locator('[data-tab=saved]').click();
 await heart('Unsave 456 Oak Avenue').click();await page.getByText('0 of 0 properties').waitFor();await assertPlan('$0','$0','0','—');
 await page.locator('[data-tab=best]').click();await heart('Save 456 Oak Avenue').waitFor();
 assert.equal(await page.locator('#dealCards').getByLabel('My status for 456 Oak Avenue').inputValue(),'Investigating');
 await heart('Save 456 Oak Avenue').click();await heart('Unsave 456 Oak Avenue').waitFor();
 await page.screenshot({path:'dashboard/previews/favorites.png',fullPage:true});
 await page.locator('#dealCards').getByRole('button',{name:'Details for 123 Maple Street',exact:true}).click();await page.locator('#detailBody').getByRole('button',{name:'Save 123 Maple Street',exact:true}).waitFor();
 await page.locator('#details').evaluate(async drawer=>{await Promise.allSettled(drawer.getAnimations().map(a=>a.finished));});
 const drawer=await page.locator('#details').evaluate(n=>({right:n.getBoundingClientRect().right,viewport:document.documentElement.clientWidth,top:n.getBoundingClientRect().top,bottom:n.getBoundingClientRect().bottom,height:document.documentElement.clientHeight}));
 assert.ok(Math.abs(drawer.right-drawer.viewport)<=1,'details must dock to right edge: '+JSON.stringify(drawer));
 assert.ok(Math.abs(drawer.top)<=1&&Math.abs(drawer.bottom-drawer.height)<=1,'drawer must fill viewport height');
 await page.screenshot({path:'dashboard/previews/detail.png',fullPage:true});
 await page.getByText('Interactive underwriting calculator',{exact:true}).click();await page.getByLabel('Purchase price',{exact:true}).fill('100000');await page.getByLabel('Owner rent / mo',{exact:true}).fill('2400');assert.ok(await page.locator('.decision-calculator').isVisible());
 await page.locator('#detailBody').getByRole('button',{name:'Save 123 Maple Street',exact:true}).click();await page.locator('#detailBody').getByRole('button',{name:'Unsave 123 Maple Street',exact:true}).waitFor();await page.locator('#detailBody').getByRole('button',{name:'Unsave 123 Maple Street',exact:true}).click();await page.locator('#detailBody').getByRole('button',{name:'Save 123 Maple Street',exact:true}).waitFor();await page.locator('#ownerNote').fill('Ask for operator terms');await page.getByRole('button',{name:'Save note'}).click();await page.getByText('Note saved.',{exact:true}).waitFor();await page.getByRole('button',{name:'Close deal details'}).click();
 await page.locator('#dealCards').getByRole('button',{name:'Details for 123 Maple Street',exact:true}).click();assert.equal(await page.locator('#ownerNote').inputValue(),'Ask for operator terms');
 await page.getByLabel('Rent basis',{exact:true}).selectOption('operator_quote');await page.getByLabel('Owner rent override / mo',{exact:true}).fill('3000');await page.getByLabel('Paying residents override',{exact:true}).fill('3');await page.getByLabel('Source / operator / date',{exact:true}).fill('Synthetic operator message');await page.getByRole('button',{name:'Save inputs',exact:true}).click();await page.getByText('Inputs saved. Working returns refreshed; shortlist re-screen pending.',{exact:true}).waitFor();assert.equal(await page.getByLabel('Owner rent override / mo',{exact:true}).inputValue(),'3000');await page.getByRole('button',{name:'Close deal details'}).click();assert.match(await page.locator('#dealCards .listing').first().textContent(),/\$3,000\/mo owner rent/);await page.locator('#dealCards').getByRole('button',{name:'Details for 123 Maple Street',exact:true}).click();await page.getByLabel('Rent basis',{exact:true}).waitFor();assert.equal(await page.getByLabel('Owner rent override / mo',{exact:true}).inputValue(),'3000');await page.getByRole('button',{name:'Use calculated rent',exact:true}).click();await page.getByText('Inputs saved. Working returns refreshed; shortlist re-screen pending.',{exact:true}).waitFor();assert.equal(await page.getByLabel('Rent basis',{exact:true}).inputValue(),'auto');assert.equal(await page.getByLabel('Owner rent override / mo',{exact:true}).inputValue(),'');
 await page.locator('#detailStatus').selectOption('Interested');await page.getByText('Saved: Interested',{exact:true}).waitFor();await page.locator('#detailStatus').selectOption('Investigating');await page.getByText('Saved: Investigating',{exact:true}).waitFor();await page.getByRole('button',{name:'Close deal details'}).click();
 await page.locator('#dealCards').getByLabel('My status for 123 Maple Street').selectOption('Pass');await page.getByText('2 of 2 properties').waitFor();assert.equal(await page.locator('#dealCards .listing .address').filter({hasText:'123 Maple Street'}).count(),0);
 await page.locator('[data-tab=archive]').click();await page.locator('#dealCards .listing .address').filter({hasText:'123 Maple Street'}).waitFor();
 await heart('Save 123 Maple Street').click();await heart('Unsave 123 Maple Street').waitFor();await assertPlan('$1,941','$51,077','1','45.6%');assert.match(await page.locator('#planNote').textContent(),/1 archived favorite excluded/);
 await heart('Unsave 123 Maple Street').click();await heart('Save 123 Maple Street').waitFor();
 await page.locator('[data-tab=best]').click();await page.setViewportSize({width:390,height:844});await page.screenshot({path:'dashboard/previews/mobile.png',fullPage:true});
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth),true,'mobile page must not overflow horizontally outside the table');
 assert.deepEqual(errors,[]);console.log('Browser smoke passed: desktop/mobile, fixed geometry, map filters/pins/zoom/retry, drawer, favorites, notes, Pass and archive; synthetic data only.');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
