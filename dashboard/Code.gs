/**
 * Farhaven Deal Watchlist | single-file Google Apps Script web app.
 * Deploy as the accessing user, access Only myself. Native Google Maps on demand.
 * The master sheet and existing scout remain the only source of underwriting.
 */
const MASTER_ID = '1TWkwM9AneI_1ueeb6y4EbbbkWyQb9m6itDNV60c5Sjw';
const OWNER_EMAIL = 'nikhil@farhavenholdings.com';
const OWNER_STATES = Object.freeze(['New','Interested','Investigating','Offer Sent','Under Contract','Hold','Pass','Closed']);
const CLOSED_PUBLIC = Object.freeze(['sold','off market','withdrawn','expired','owned','pending','under contract']);
const SCHEMA = Object.freeze({
  deals:{0:'Property ID',1:'Address',2:'City',6:'Bedrooms',11:'Public Listing/Lead Availability',12:'Review Stage',13:'Ask Price',15:'Rehab Budget',38:'Confidence',42:'Listing Link',43:'Photos / Video',49:'Decision / Priority',51:'Recommended Cash Upfront',52:'Recommended Net CF/Mo',53:'Recommended CoC',57:'Recommended Price',58:'Recommended Owner Rent/Mo',65:'Buy-Ready Gate',68:'My Live Status (Best tab)',69:'My Persisted Status',70:'Saved (dashboard)'},
  best:{0:'Property (open listing)',1:'My Status',15:'Property ID'},
  finance:{0:'Property ID',2:'Scenario',3:'Price',4:'Rehab+Furnish',6:'Farhaven Rent/Mo',14:'Cash Upfront',16:'Net CF/Mo',17:'CoC',20:'Selection'},
  log:{0:'Date (ET)',1:'Type',2:'Result',11:'Gaps / next retry'}
});

function requireOwner_() {
  const active = String(Session.getActiveUser().getEmail() || '').trim().toLowerCase();
  const effective = String(Session.getEffectiveUser().getEmail() || '').trim().toLowerCase();
  if (active !== OWNER_EMAIL || effective !== OWNER_EMAIL) {
    throw new Error('Access denied. Sign in as the authorized Farhaven owner; deploy with access Only myself and execute as the accessing user.');
  }
}
function doGet() {
  requireOwner_();
  return HtmlService.createHtmlOutput(APP_HTML).setTitle('Farhaven | Deal Watchlist')
    .addMetaTag('viewport','width=device-width, initial-scale=1');
}
function str_(v) {
  if (v === null || v === undefined || v === '') return '';
  if (v instanceof Date) return Utilities.formatDate(v,'America/Detroit','yyyy-MM-dd HH:mm');
  return String(v);
}
function num_(v) { return typeof v === 'number' && Number.isFinite(v) ? v : null; }
function owner_(v) { return str_(v).trim() || 'New'; }
function header_(row, expected, tab) {
  Object.keys(expected).forEach(function(k) {
    if (row[Number(k)] !== expected[k]) throw new Error(tab+' schema changed: expected '+expected[k]+'. No changes made.');
  });
}
function sheet_(book,name) {
  const s=book.getSheetByName(name);
  if(!s) throw new Error('Missing tracker tab: '+name);
  return s;
}
function values_(s,width) {
  const rows=Math.max(1,s.getLastRow());
  if(rows>5000) throw new Error('Tracker exceeds dashboard read limit; review sheet size.');
  return s.getRange(1,1,rows,width).getValues();
}
// Shared read-only calculation used by server summaries and the browser calculator.
function decisionMath(i){
 const finite=v=>typeof v==='number'&&Number.isFinite(v);
 const keys=['price','rehab','closing','rent','taxes','insurance','other','reserve','ltv','rate','term'];
 if(!i||!keys.every(k=>finite(i[k])&&i[k]>=0)||i.price<=0||i.reserve>=1||i.ltv>1||i.rate>=1||!Number.isInteger(i.term)||i.term<=0)return null;
 const m=i.rate/12,n=i.term*12,factor=m?m/(-Math.expm1(-n*Math.log1p(m))):1/n;
 const loan=i.price*i.ltv,debt=loan*factor,cash=i.price-loan+i.rehab+i.closing;
 if(cash<=0)return null;
 const expenses=i.taxes/12+i.insurance/12+i.other,net=i.rent*(1-i.reserve)-expenses-debt,coc=net*12/cash;
 const out={loan,debt,cash,net,coc,noi:i.rent*(1-i.reserve)-expenses,preDebtYield:(i.rent*(1-i.reserve)-expenses)*12/(i.price+i.rehab+i.closing)};
 out.thresholds=[{label:'Minimum',cf:1000,coc:.30},{label:'Strong',cf:1300,coc:.35},{label:'Home run',cf:1500,coc:.40}].map(t=>{
  const fixed=i.rehab+i.closing,noi=out.noi,a=i.ltv*factor,b=1-i.ltv;
  const cashFlowCap=a>0?(noi-t.cf)/a:noi>=t.cf?Infinity:-1;
  const yieldDenom=a+t.coc*b/12;
  const yieldCap=yieldDenom>0?(noi-t.coc*fixed/12)/yieldDenom:noi>=t.coc*fixed/12?Infinity:-1;
  const max=Math.min(cashFlowCap,yieldCap);
  return {...t,price:Number.isFinite(max)&&max>0?Math.floor(max):null,rent:Math.ceil((expenses+debt+Math.max(t.cf,t.coc*cash/12))/(1-i.reserve))};
 });
 return out;
}
function refinanceMath(i){
 const v=decisionMath(i);if(!v||![i.arv,i.exitLtv,i.refiFees,i.exitRate,i.exitTerm,i.payoff].every(x=>typeof x==='number'&&Number.isFinite(x)&&x>=0)||i.arv<=0||i.exitLtv>1||i.exitRate>=1||i.exitTerm<1||!Number.isInteger(i.exitTerm))return null;
 const exitLoan=i.arv*i.exitLtv,m=i.exitRate/12,n=i.exitTerm*12,debt=exitLoan*(m?m/(-Math.expm1(-n*Math.log1p(m))):1/n);
 const proceeds=exitLoan-i.refiFees-i.payoff,remaining=v.cash-proceeds,net=v.noi-debt;
 return {exitLoan,debt,proceeds,remaining,net,coc:remaining>0?net*12/remaining:null};
}

function research_(raw){
 if(!raw)return null;
 try{const o=JSON.parse(String(raw));if(!o||o.v!==1||!o.basis||!o.date||typeof o!=='object'||Array.isArray(o))return null;return o;}catch(e){return null;}
}
function decisionInputs_(r){
 return {price:num_(r[13]),rehab:num_(r[15]),closing:num_(r[16]),rent:num_(r[20]),taxes:num_(r[21]),insurance:num_(r[22]),other:num_(r[23]),reserve:num_(r[24]),ltv:num_(r[25]),rate:num_(r[26]),term:30,arv:num_(r[33])};
}
function researchInputs_(base,o){
 const result={...base};
 if(o)for(const k of ['price','rehab','closing','rent','taxes','insurance','other','reserve','ltv','rate','term','arv'])if(typeof o[k]==='number'&&Number.isFinite(o[k]))result[k]=o[k];
 return result;
}

// Separate owner working inputs from scout research and published recommendations.
const OWNER_INPUT_HEADER='Owner underwriting inputs (JSON)';
const RENT_MODES=['auto','operator_quote','owner_estimate','signed_lease'];
const RENT_LABEL={auto:'Calculated rent',operator_quote:'Operator quote (owner reported)',owner_estimate:'Owner estimate',signed_lease:'Signed lease (owner reported)'};
function validOwnerInput_(o){
 if(!o||typeof o!=='object'||Array.isArray(o)||!RENT_MODES.includes(o.mode))return false;
 if(o.paying!==null&&(!Number.isInteger(o.paying)||o.paying<1||o.paying>100))return false;
 if(typeof o.source!=='string'||o.source.length>1000)return false;
 if(o.mode==='auto')return o.amount===null;
 return typeof o.amount==='number'&&Number.isFinite(o.amount)&&o.amount>=0&&o.amount<=1000000&&(!['operator_quote','signed_lease'].includes(o.mode)||Boolean(o.source.trim()));
}
function parseOwnerInput_(raw){
 if(raw===''||raw===undefined||raw===null)return null;
 try{const o=JSON.parse(String(raw));if(o.v===1&&validOwnerInput_(o)&&typeof o.updated_at==='string'&&Number.isFinite(Date.parse(o.updated_at)))return o;}catch(e){}
 return {invalid:true};
}
function purchaseScenario_(s){
 if(!s)return null;
 return {price:s.price,rehab:s.rehab,closing:s.closing,rent:s.rent,taxes:s.taxes,insurance:s.insurance,other:s.other,reserve:s.reserve,ltv:s.ltv,rate:s.rate,term:s.term||30,arv:s.arv??null};
}
function legacyInputs_(c,d){
 if(!c.legacyFinance){
  c.legacyFinance=Object.create(null);
  const sh=sheet_(c.book,'Financing Options'),rows=sh.getRange(1,1,Math.min(200,sh.getLastRow()),23).getValues();
  header_(rows[0],SCHEMA.finance,'Financing Options');
  for(const row of rows.slice(1))if(row[0]&&row[20]==='RECOMMENDED'){
   const k=String(row[0]);if(!c.legacyFinance[k])c.legacyFinance[k]=[];c.legacyFinance[k].push(scenario_(row));
  }
 }
 const rows=c.legacyFinance[d.id]||[];
 const close=(a,b)=>typeof a==='number'&&typeof b==='number'&&Math.abs(a-b)<.08;
 if(rows.length===1){
  const i=purchaseScenario_(rows[0]),a=decisionMath(i);
  if(a&&close(i.price,d.target)&&close(i.rent,d.rent)&&close(a.cash,d.cash)&&close(a.net,d.cf))return i;
 }
 const i=d.decisionInputs,a=decisionMath(i);
 return a&&close(i.price,d.target)&&close(i.rent,d.rent)&&close(a.cash,d.cash)&&close(a.net,d.cf)?i:null;
}
function ownerWorkingCase_(c,d,r,chosen,researchInputs){
 const o=d.ownerInputs,finite=x=>typeof x==='number'&&Number.isFinite(x);
 d.modelPaying=d.residents??num_(r[8]);const count=o?.paying??d.modelPaying,gross=num_(r[17]),share=num_(r[18]);
 const normal=Number.isInteger(count)&&count>0&&finite(gross)&&finite(share)&&share>=0&&share<=1?count*gross*share:null;
 d.calculatedRent=normal;d.calculatedPaying=count;d.rentInputBasis=d.researchHeadline?'Scout research case':num_(r[19])!==null?'Legacy fixed-rent input':'Published model';
 if(!o||d.archived)return;
 d.ownerWorking=true;d.publishedEstimate={price:d.target,rent:d.rent,cash:d.cash,cf:d.cf,coc:d.coc,residents:d.residents,refi:Boolean(d.refi)};
 d.gate='OWNER INPUTS / RE-SCREEN REQUIRED';
 if(o.invalid){d.rentInputBasis='Invalid saved input';d.ownerInputError='Saved owner input is invalid; correct or reset before relying on returns.';d.cf=null;d.coc=null;return;}
 const rent=o.mode==='auto'?normal:o.amount;
 const i=chosen?purchaseScenario_(chosen):d.researchHeadline?researchInputs:legacyInputs_(c,d);
 d.rentInputBasis=RENT_LABEL[o.mode];d.rent=rent;d.residents=count;
 if(Number.isInteger(count)&&Number.isInteger(d.beds)&&count>d.beds)d.ownerInputWarning='Reported paying count exceeds listed bedrooms; legal conversion/capacity not established.';
 if(!finite(rent)){d.cf=null;d.coc=null;d.ownerInputError='Calculated rent needs a paying count, rate and share.';return;}
 if(chosen&&refi_(chosen)){
  const cf=chosen.cf+(rent-chosen.rent)*(1-chosen.reserve);
  d.cf=cf;d.coc=chosen.remaining>0?cf*12/chosen.remaining:null;d.upfrontCoc=cf*12/chosen.cash;
  d.ownerCase={rent:rent,cf:cf,coc:d.coc,cash:d.cash,refi:true};
 }else{
  const next=i?{...i,rent:rent}:null,a=decisionMath(next);
  if(!a){d.cf=null;d.coc=null;d.ownerInputError='Current financing inputs do not reconcile; a new underwriting case is required.';return;}
  d.cf=a.net;d.coc=a.coc;d.cash=a.cash;d.ownerCase={inputs:next,...a};
 }
 d.confidence='OWNER WORKING CASE — '+d.rentInputBasis+'; published shortlist has not been revalidated.';
}
function occupancyWorkingCase_(c,d,r,chosen,researchInputs){
 const o=d.ownerInputs,finite=x=>typeof x==='number'&&Number.isFinite(x);
 const applies=!/conventional rental/i.test(str_(r[10]));
 d.occupancyPolicy=true;d.caretakerApplies=applies;d.legacyFixedRent=num_(r[19]);d.modelCapacity=num_(r[6]);d.capacityInput=num_(r[73]);d.caretakerInput=typeof r[74]==='boolean'?r[74]:null;
 d.capacity=applies?(d.capacityInput??d.modelCapacity):null;d.caretaker=applies&&d.caretakerInput!==false;
 const count=Number.isInteger(d.capacity)?Math.max(0,d.capacity-Number(d.caretaker)):null;
 const gross=num_(r[17]),share=num_(r[18]),normal=Number.isInteger(count)&&finite(gross)&&finite(share)&&share>=0&&share<=1?count*gross*share:null;
 d.calculatedPaying=count;d.modelPaying=count;d.calculatedRent=normal;
 const prior={price:d.target,rent:d.rent,cash:d.cash,cf:d.cf,coc:d.coc,residents:d.residents,refi:Boolean(d.refi)};
 const inputs=chosen?purchaseScenario_(chosen):d.researchHeadline?researchInputs:legacyInputs_(c,d);
 const fixed=num_(r[19]);
 const rent=o&&!o.invalid?(o.mode==='auto'?normal:o.amount):fixed!==null?fixed:normal;
 d.rentInputBasis=o&&!o.invalid?RENT_LABEL[o.mode]:fixed!==null?'Legacy fixed rent':'Calculated owner rent';
 d.residents=count;d.rent=rent;
 if(o&&!o.invalid)d.ownerWorking=true;
 if(o?.invalid){d.rentInputBasis='Invalid saved input';d.ownerInputError='Saved rent input is invalid; review before relying on returns.';d.rent=null;d.cf=null;d.coc=null;return;}
 if(applies&&Number.isInteger(d.capacity)&&Number.isInteger(d.beds)&&d.capacity>d.beds)d.ownerInputWarning='Selected capacity exceeds listed bedrooms; legal conversion and usable rooms must be verified.';
 if(o&&!o.invalid&&o.mode!=='auto'&&Number.isInteger(o.paying)&&count!==null&&o.paying!==count)d.ownerInputWarning='Fixed rent preserved; confirm the operator quote still applies to this occupancy.';
 if(!finite(rent)){d.cf=null;d.coc=null;if(applies)d.ownerInputError='Rent is not established; no reliable projected returns.';return;}
 if(finite(prior.rent)&&Math.abs(prior.rent-rent)>.01)d.publishedEstimate=prior;
 if(chosen&&refi_(chosen)){
  const cf=chosen.cf+(rent-chosen.rent)*(1-chosen.reserve);
  d.cf=cf;d.coc=chosen.remaining>0?cf*12/chosen.remaining:null;d.upfrontCoc=cf*12/chosen.cash;
  d.ownerCase={rent:rent,cf:cf,coc:d.coc,cash:d.cash,refi:true};
 }else{
  const next=inputs?{...inputs,rent:rent}:null,a=decisionMath(next);
  if(a){d.cf=a.net;d.coc=a.coc;d.cash=a.cash;d.ownerCase={inputs:next,...a};}
  else if(!(finite(prior.rent)&&Math.abs(prior.rent-rent)<.01)){d.cf=null;d.coc=null;d.ownerInputError='Current financing inputs need reconciliation.';}
 }
 if(o&&!o.invalid&&d.ownerWorking)d.confidence='OWNER INPUTS — '+d.rentInputBasis+'; verify funding and usable capacity.';
 d.caretakerTargetsMet=finite(d.cf)&&finite(d.coc)&&d.cf>=1000&&d.coc>=.30;
}
function saveUnderwritingInputs_(id,expected,next){
 requireOwner_();
 if(typeof expected!=='string'||!validOwnerInput_(next))throw new Error('Enter a valid monthly owner rent, paying count and source for a quote or signed lease.');
 return withLock_(function(){
  const c=context_(),entry=entry_(c,id);
  if(!c.ownerInputsEnabled)throw new Error('Owner input column not installed; no changes made.');
  const target=c.deals.getRange(entry.row,73),raw=str_(target.getValue());
  if(str_(c.deals.getRange(entry.row,1).getValue())!==id||target.getFormula()||raw!==expected||raw!==str_(entry.values[72]))throw new Error('Owner input or property changed. Reopen details before saving.');
  const prior=parseOwnerInput_(raw),history=prior&&!prior.invalid?[...(Array.isArray(prior.history)?prior.history.slice(-4):[]),{mode:prior.mode,amount:prior.amount,paying:prior.paying,source:prior.source,updated_at:prior.updated_at}]:[];
  const record={v:1,mode:next.mode,amount:next.amount,paying:next.paying,source:next.source.trim(),updated_at:new Date().toISOString(),history};
  const value=JSON.stringify(record);
  if(c.caretakerPolicy){
   const oldCapacity=num_(entry.values[73]),oldCaretaker=typeof entry.values[74]==='boolean'?entry.values[74]:null;
   if(!next.occupancyExpected||next.occupancyExpected.capacity!==oldCapacity||next.occupancyExpected.caretaker!==oldCaretaker)throw new Error('Occupancy changed. Reopen details before saving.');
   if(next.capacity!==null&&(!Number.isInteger(next.capacity)||next.capacity<1||next.capacity>100))throw new Error('Enter a total resident capacity between 1 and 100.');
   if(typeof next.caretaker!=='boolean')throw new Error('Select whether a live-in caretaker is needed.');
   const slotCell=c.deals.getRange(entry.row,74),careCell=c.deals.getRange(entry.row,75);
   if(slotCell.getFormula()||careCell.getFormula()||num_(slotCell.getValue())!==oldCapacity||(typeof careCell.getValue()==='boolean'?careCell.getValue():null)!==oldCaretaker)throw new Error('Occupancy cells changed. Reopen details.');
   c.deals.getRange(entry.row,73,1,3).setValues([[value,next.capacity===null?'':next.capacity,next.caretaker]]);
  }else target.setValue(value);
  SpreadsheetApp.flush();
  const fresh=context_();
  if(entry_(fresh,id).row!==entry.row||str_(entry_(fresh,id).values[72])!==value||(c.caretakerPolicy&&(num_(entry_(fresh,id).values[73])!==next.capacity||entry_(fresh,id).values[74]!==next.caretaker)))throw new Error('Owner input readback mismatch. Reopen details before retrying.');
  return {id:id,ownerInputs:record};
 });
}

function context_() {
  const book=SpreadsheetApp.openById(MASTER_ID);
  const deals=sheet_(book,'Deals'), best=sheet_(book,'BEST OPPORTUNITIES');
  const width=Math.min(76,Math.max(71,deals.getLastColumn()));
  const dv=values_(deals,width), bv=best.getRange(4,1,147,16).getValues();
  header_(dv[0],SCHEMA.deals,'Deals');if(width>=72)header_(dv[0],{71:'Decision research (JSON)'},'Deals');if(width>=73)header_(dv[0],{72:OWNER_INPUT_HEADER},'Deals');if(width===74)throw new Error('Incomplete occupancy schema');if(width>=75)header_(dv[0],{73:'Resident slots (before caretaker)',74:'Live-in caretaker'},'Deals');header_(bv[0],SCHEMA.best,'BEST OPPORTUNITIES');
  const dealMap=Object.create(null), bestMap=Object.create(null), bestIds=[];
  dv.slice(1).forEach(function(r,i){
    const id=str_(r[0]).trim();
    if(!id)return;
    if(dealMap[id])throw new Error('Duplicate property ID: '+id+'; no changes made.');
    dealMap[id]={row:i+2,values:r};
  });
  bv.slice(1).forEach(function(r,i){
    const id=str_(r[15]).trim();
    if(!id)return;
    if(bestMap[id])throw new Error('Duplicate shortlist ID: '+id+'; no changes made.');
    if(!dealMap[id])throw new Error('Shortlist references missing property ID: '+id);
    bestMap[id]={row:i+5,status:str_(r[1]).trim()};
    bestIds.push(id);
  });
  return {book:book,deals:deals,best:best,dealMap:dealMap,bestMap:bestMap,bestIds:bestIds,ownerInputsEnabled:width>=73,caretakerPolicy:width>=75,section8Enabled:width>=76&&dv[0][75]==='Section 8 downside research (JSON)'};
}
function currentStatus_(c,id) {
  return owner_((c.bestMap[id] && c.bestMap[id].status) || c.dealMap[id].values[69]);
}
// Blank legacy rows retain their existing Saved membership until explicitly toggled.
function favorite_(c,id) {
  const value=c.dealMap[id].values[70];
  if(value===true||value===false)return value;
  if(value!==''&&value!==null&&value!==undefined)throw new Error('Invalid Saved value for '+id+'; use TRUE, FALSE or blank.');
  return ['Interested','Investigating','Offer Sent','Under Contract','Hold'].includes(currentStatus_(c,id));
}
// Only explicit, direct HTTPS image sources. Never infer a photo from a listing ID.
function photoUrl_(value) {
  const v=str_(value).trim();
  if(!/^https:\/\/[a-z0-9.-]+(?::443)?\/[^\s<>"']+$/i.test(v))return '';
  if(!/\.(?:jpe?g|png|webp|avif)(?:[?#].*)?$/i.test(v))return '';
  return v;
}

// Optional extension: same Financing Options tab, legacy A:W200 unchanged.
// The dashboard never selects a strategy by raw cash flow or edits underwriting.
const STRATEGY_HEADERS=['Strategy ID','Strategy Type','Pursuit Selection','Cash Before Refi','Capital Remaining','Retained CoC','ARV','Exit Loan','Net Refi Proceeds','Upfront Cash Basis','Refi Fees','Bridge Payoff','Term Years','First-Year Return','Strategy Feasibility','Ask Basis','Analysis Date'];
const STRATEGY_WIDTH=23+STRATEGY_HEADERS.length;
function scenario_(x){
  return {name:str_(x[2]),price:num_(x[3]),rehab:num_(x[4]),closing:num_(x[5]),rent:num_(x[6]),taxes:num_(x[7]),insurance:num_(x[8]),other:num_(x[9]),reserve:num_(x[10]),ltv:num_(x[11]),rate:num_(x[12]),loan:num_(x[13]),cash:num_(x[14]),debt:num_(x[15]),cf:num_(x[16]),coc:num_(x[17]),feasibility:str_(x[18]),confidence:str_(x[19]),selection:str_(x[20]),reason:str_(x[21]),evidence:str_(x[22])};
}
function strategy_(x){
  const a=scenario_(x);
  return {...a,strategyId:str_(x[23]),type:str_(x[24]),pursuit:str_(x[25]),beforeRefi:num_(x[26]),remaining:num_(x[27]),retainedCoc:num_(x[28]),arv:num_(x[29]),exitLoan:num_(x[30]),proceeds:num_(x[31]),basis:str_(x[32]),refiFees:num_(x[33]),payoff:num_(x[34]),term:num_(x[35]),firstYear:num_(x[36]),strategyFeasibility:str_(x[37]),askBasis:num_(x[38]),analysisDate:str_(x[39])};
}
function refi_(s){return s.type==='cash_to_refi'||s.type==='brrrr';}
function validStrategy_(s){
  const nn=v=>typeof v==='number'&&Number.isFinite(v)&&v>=0, close=(a,b,t=.06)=>typeof a==='number'&&Number.isFinite(a)&&Math.abs(a-b)<=t;
  if(!/^[a-f0-9]{64}$/.test(s.strategyId)||!['all_cash','purchase_financing','cash_to_refi','brrrr'].includes(s.type)||!['PURSUE','COMPARE','HISTORICAL'].includes(s.pursuit)||!['ALTERNATIVE','HISTORICAL'].includes(s.selection)||!['modeled','research'].includes(s.strategyFeasibility)||!s.name||!s.evidence||!s.basis||!/^\d{4}-\d{2}-\d{2}(?:$| )/.test(s.analysisDate))return false;
  if((s.pursuit==='HISTORICAL')!==(s.selection==='HISTORICAL'))return false;
  if(![s.price,s.askBasis,s.rehab,s.closing,s.rent,s.taxes,s.insurance,s.other,s.reserve,s.ltv,s.rate,s.loan,s.cash,s.debt,s.term].every(nn)||s.price<=0||s.askBasis<=0||s.price>s.askBasis||s.cash<=0||s.reserve>1||s.ltv>1||s.rate>=1||!Number.isInteger(s.term))return false;
  const debtLoan=refi_(s)?s.exitLoan:s.loan;
  if(!nn(debtLoan)||debtLoan>0&&s.term<=0)return false;
  const monthlyRate=s.rate/12, debt=debtLoan?(monthlyRate?debtLoan*monthlyRate/(-Math.expm1(-s.term*12*Math.log1p(monthlyRate))):debtLoan/(s.term*12)):0;
  if(!close(s.debt,debt)||!close(s.cf,s.rent-s.taxes/12-s.insurance/12-s.other-s.rent*s.reserve-s.debt)||!close(s.coc,s.cf*12/s.cash,.00003))return false;
  if(refi_(s)){
    if(![s.beforeRefi,s.arv,s.exitLoan,s.refiFees,s.payoff].every(nn)||s.arv<=0||s.exitLoan<=0||s.exitLoan>s.arv||s.payoff<s.loan||!close(s.beforeRefi,s.price+s.rehab+s.closing-s.loan)||!close(s.proceeds,s.exitLoan-s.payoff-s.refiFees)||!close(s.remaining,s.beforeRefi-s.proceeds)||!close(s.cash,s.price+s.rehab+s.closing-s.price*s.ltv+Math.max(0,-s.proceeds))||s.loan+.06<s.price*s.ltv||s.loan-s.price*s.ltv>s.rehab+.06||(s.type==='cash_to_refi'&&s.loan!==0)||(s.type==='brrrr'&&s.loan===0))return false;
    return s.remaining>0?close(s.retainedCoc,s.cf*12/s.remaining,.00003):s.retainedCoc===null;
  }
  return (s.type==='all_cash'?s.loan===0:s.loan>0)&&close(s.loan,s.price*s.ltv)&&close(s.cash,s.price+s.rehab+s.closing-s.loan)&&close(s.remaining,s.cash)&&close(s.retainedCoc,s.coc,.00003);
}
function strategies_(c,id){
  if(!c.strategyCache){
    const sheet=sheet_(c.book,'Financing Options'),width=sheet.getLastColumn(),rows=Object.create(null);
    c.strategyCache={rows:rows,error:''};
    if(width>=STRATEGY_WIDTH){
      const f=values_(sheet,STRATEGY_WIDTH);
      if(STRATEGY_HEADERS.some((name,i)=>f[0][23+i]!==name)){
        c.strategyCache.error='Strategy schema needs review'; 
      }else{
        for(let i=200;i<f.length;i++){
          const x=f[i],pid=str_(x[0]);
          if(!pid||!str_(x[23]))continue;
          if(!rows[pid])rows[pid]=[];
          rows[pid].push(strategy_(x));
        }
      }
    }
  }
  const raw=c.strategyCache.rows[id]||[],ask=num_(c.dealMap[id].values[13]);
  const invalid=raw.filter(s=>!validStrategy_(s));
  const current=raw.filter(s=>validStrategy_(s)&&s.pursuit!=='HISTORICAL'&&s.askBasis===ask);
  const history=raw.filter(s=>validStrategy_(s)&&(s.pursuit==='HISTORICAL'||s.askBasis!==ask));
  const picks=current.filter(s=>s.pursuit==='PURSUE');
  const duplicate=new Set(current.map(s=>s.strategyId)).size!==current.length;
  const error=c.strategyCache.error||(invalid.length?'Invalid strategy values; review financing rows':duplicate||picks.length>1?'Conflicting pursuit selection':!current.length&&history.length?'Strategy inputs are historical; rerun comparison':'');
  return {current:current,history:history,pursuit:!error&&picks.length===1?picks[0]:null,error:error};
}

// Presentation geography, independent of underwriting assumptions.
const AREA_CITIES={
 'Detroit':['Detroit'],
 'Macomb':['Warren','Center Line','Centerline','Eastpointe','East Detroit','Roseville','St Clair Shores','Saint Clair Shores','Sterling Heights','Clinton Township','Clinton Twp','Mount Clemens','Mt Clemens','Fraser','Utica','Harrison Township','Harrison Twp','Shelby Township','Shelby Twp','Macomb Township','Macomb Twp','New Baltimore'],
 'Downriver':['Wyandotte','Taylor','Trenton','Brownstown','Brownstown Township','Brownstown Twp','Allen Park','Lincoln Park','Southgate','Riverview','Flat Rock','Gibraltar','Ecorse','River Rouge','Rockwood','Woodhaven','Melvindale','Grosse Ile','Grosse Ile Township','Huron Township','Huron Twp'],
 'Oakland':['Southfield','Lathrup Village','Ferndale','Oak Park','Hazel Park','Pontiac','Royal Oak','Madison Heights','Berkley','Huntington Woods','Troy','Farmington','Farmington Hills','Birmingham','Bloomfield Hills','Bloomfield Township','Oakland Township'],
 'Eastside suburbs':['Harper Woods','Grosse Pointe','Grosse Pointe Park','Grosse Pointe Farms','Grosse Pointe Woods','Grosse Pointe Shores'],
 'Western Wayne':['Romulus','Inkster','Garden City','Westland','Wayne','Dearborn','Dearborn Heights','Livonia','Redford','Redford Township','Redford Twp','Canton','Canton Township','Canton Twp','Belleville','Van Buren Township']
};
function areaForCity_(city){
 const norm=v=>str_(v).toLowerCase().replace(/\./g,'').replace(/\s+/g,' ').trim();
 const key=norm(city);
 for(const area of Object.keys(AREA_CITIES))if(AREA_CITIES[area].some(c=>norm(c)===key))return area;
 return 'Unclassified';
}
// Read-only Section 8 projection. Never substitute operator figures for voucher rent.
function section8Record_(raw,d,day) {
 if(!raw)return null;
 let r;try{r=JSON.parse(String(raw));}catch(e){return null;}
 if(!r||r.version!=='section8-v1.0'||r.property_id!==d.id||r.ask_basis!==d.ask||r.address!==d.address||String(r.zip)!==d.zip||!Array.isArray(r.alternatives)||!Array.isArray(r.blockers))return null;
 const finite=v=>typeof v==='number'&&Number.isFinite(v);
 const validCase=(x,stress,refi)=>{
  if(!x||x.pass!==true||!['rent','rehab','all_in','peak_cash','loan','retained','net_cf','noi','debt'].every(k=>finite(x[k]))||x.peak_cash<0||x.peak_cash>125000||x.loan<0||x.all_in<=0||x.rent<=0||x.debt<0||Math.abs(x.all_in-x.loan-x.retained)>.03||Math.abs(x.noi-x.debt-x.net_cf)>.03)return false;
  if(x.net_cf<(stress?150:350)-.000001||refi&&x.retained>(stress?10000:5000)+.000001||!refi&&x.loan!==0)return false;
  return x.retained<=0?x.coc===null:finite(x.coc)&&Math.abs(x.coc-x.net_cf*12/x.retained)<.00001&&x.coc>=(stress?.20:.30)-.000001;
 };
 const w=r.winner,refi=w&&w.strategy!=='all_cash';
 const eligible=!['Pass','Closed','Owned','Under Contract'].includes(d.ownerStatus)&&!CLOSED_PUBLIC.includes(String(d.availability).toLowerCase());
 const current=r.as_of===day&&eligible;
 const researchVisible=eligible&&typeof r.as_of==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(r.as_of)&&r.as_of<=day;
 const direct=['Active','Private Available'].includes(d.availability);
 const o1=r.listing_observation,searchFresh=!!(o1&&o1.source==='Zillow connector search'&&o1.status==='active'&&o1.observed_on===day&&o1.ask===d.ask&&typeof o1.url==='string'&&o1.url.startsWith('https://www.zillow.com/homedetails/')&&Number.isFinite(Date.parse(o1.observed_at)));
 const rankable=current&&(direct||searchFresh);
 const evidenceCurrent=!r.blockers.some(x=>['fresh_direct_availability_required','dated_current_inputs_required','conflicting_duplicate_ask'].includes(x));
 const financialPass=x=>x&&x.pass===true&&['all_cash','cash_brrrr','bridge_brrrr'].includes(x.strategy)&&validCase(x.expected,false,x.strategy!=='all_cash')&&validCase(x.stress,true,x.strategy!=='all_cash');
 const qualifies=current&&direct&&evidenceCurrent&&r.status==='verified_model_pass'&&r.blockers.length===0&&w&&w.funding_verified===true&&w.price===d.ask&&financialPass(w);
 const modeled=rankable&&evidenceCurrent&&r.status==='modeled_pass_needs_proof'&&w&&w.price===d.ask&&financialPass(w);
 const o=r.negotiation_case,negotiation=rankable&&evidenceCurrent&&r.status==='conditional_offer'&&o&&finite(o.price)&&o.price>0&&o.price<d.ask&&o.price===r.max_safe_offer&&financialPass(o);
 return {...r,current:current,researchVisible:researchVisible,rankable:rankable,qualifies:!!qualifies,modeled:!!modeled,negotiation:!!negotiation};
}
function rowModel_(c,id) {
  const r=c.dealMap[id].values, pos=c.bestIds.indexOf(id);
  const decision=str_(r[49]), availability=str_(r[11]), owner=currentStatus_(c,id);
  const archived=CLOSED_PUBLIC.includes(availability.toLowerCase()) || ['Pass','Closed','Owned'].includes(owner) || /^pass\b/i.test(decision) || /^pass\b/i.test(str_(r[12]));
  const comparison=strategies_(c,id),chosen=archived?null:comparison.pursuit;
  const d={
    id:id,address:str_(r[1]),city:str_(r[2]),area:areaForCity_(r[2]),zip:str_(r[4]),beds:num_(r[6]),baths:num_(r[7]),residents:num_(r[8]),
    operator:str_(r[10]||r[9]),availability:availability,stage:str_(r[12]),decision:decision,ownerStatus:owner,saved:favorite_(c,id),
    ask:num_(r[13]),target:num_(r[57]),rehab:num_(r[15]),cash:num_(r[51]),cf:num_(r[52]),coc:num_(r[53]),rent:num_(r[58]),
    funding:str_(r[48]),confidence:str_(r[38]),lastSeen:str_(r[39]),checked:str_(r[40]),next:str_(r[41]),url:str_(r[42]),
    rank:pos<0?null:pos+1,archived:archived,gate:str_(r[65]),photo:photoUrl_(r[43]),
    strategyWarning:comparison.error,decisionInputs:decisionInputs_(r),research:research_(r[71]),ownerInputsEnabled:c.ownerInputsEnabled,ownerInputs:parseOwnerInput_(r[72])
  };
  if(chosen){
    d.target=chosen.price;d.rehab=chosen.rehab;d.cash=chosen.cash;d.cf=chosen.cf;
    d.coc=refi_(chosen)?chosen.retainedCoc:chosen.coc;d.rent=chosen.rent;
    d.funding=chosen.feasibility;d.strategyName=chosen.name;d.strategyId=chosen.strategyId;
    d.strategyStatus=chosen.strategyFeasibility;d.refi=refi_(chosen);d.cashRemaining=chosen.remaining;
    d.upfrontCoc=chosen.coc;d.analysisDate=chosen.analysisDate;
    // Keep the existing publication gate honest: a pursuit is not BUY READY.
    d.gate='RESEARCH / NEEDS PROOF';
  }
  const o=d.research, inputs=researchInputs_(d.decisionInputs,o), estimate=decisionMath(inputs);
  // Recorded assumptions are a separate research scenario, not an accepted deal.
  d.researchCase=o&&estimate?{inputs:inputs,...estimate}:null;
  if(o&&o.useForHeadline===true&&!archived&&!chosen&&o.askBasis===d.ask&&estimate){
    d.storedEstimate={target:d.target,rent:d.rent,rehab:d.rehab,cash:d.cash,cf:d.cf,coc:d.coc,funding:d.funding};
    d.target=inputs.price;d.rent=inputs.rent;d.rehab=inputs.rehab;d.cash=estimate.cash;d.cf=estimate.net;d.coc=estimate.coc;
    d.funding=o.funding||(inputs.ltv===0?'All cash research':'Illustrative financing');
    d.researchHeadline=true;d.confidence='CONDITIONAL RESEARCH — '+o.basis;d.gate='RESEARCH / NEEDS PROOF';
    if(typeof o.paying==='number')d.residents=o.paying;
  }
  if(c.caretakerPolicy)occupancyWorkingCase_(c,d,r,chosen,inputs);else ownerWorkingCase_(c,d,r,chosen,inputs);
  d.section8=c.section8Enabled?section8Record_(r[75],d,Utilities.formatDate(new Date(),'America/Detroit','yyyy-MM-dd')):null;
  return d;
}
function dashboard_(c) {
  const deals=Object.keys(c.dealMap).map(function(id){return rowModel_(c,id);});
  const log=values_(sheet_(c.book,'Scan Log'),12);
  header_(log[0],SCHEMA.log,'Scan Log');
  const logs=log.slice(1).filter(function(r){return r[0];});
  const last=logs.length?logs[logs.length-1]:null;const s8logs=logs.filter(r=>/section 8/i.test(str_(r[1]))),s8last=s8logs.length?s8logs[s8logs.length-1]:null;
  return {deals:deals,bestIds:c.bestIds,ownerStates:OWNER_STATES.slice(),
    guidance:str_(c.best.getRange('A2').getValue()),rankedAt:str_(c.best.getRange(3,8).getValue()),
    section8Log:s8last?{date:str_(s8last[0]),result:str_(s8last[2]),gaps:str_(s8last[11])}:null,
    lastLog:last?{date:str_(last[0]),type:str_(last[1]),result:str_(last[2]),gaps:str_(last[11])}:null,
    refreshedAt:Utilities.formatDate(new Date(),'America/Detroit','MMM d, h:mm a')+' ET',
    sheetUrl:'https://docs.google.com/spreadsheets/d/'+MASTER_ID+'/edit'
  };
}
const MAP_W=640,MAP_H=520,MAP_BATCH=12;
function detroitPoint_(p){
  return p&&typeof p.lat==='number'&&typeof p.lng==='number'&&Number.isFinite(p.lat)&&Number.isFinite(p.lng)&&p.lat>=41.7&&p.lat<=43.3&&p.lng>=-84.5&&p.lng<=-82.2;
}
function streetKey_(v){
  const words=str_(v).toLowerCase().replace(/[.,']/g,'').trim().split(/\s+/);
  const aliases={street:'st',avenue:'ave',road:'rd',drive:'dr',boulevard:'blvd',court:'ct',lane:'ln',place:'pl',terrace:'ter',circle:'cir',trail:'trl',parkway:'pkwy',north:'n',south:'s',east:'e',west:'w',highway:'hwy'};
  return words.map(w=>aliases[w]||w).join(' ');
}
function geocodeMatch_(response,address,zip){
  // Do not accept ZIP/city centroids, a partial match, or a different street number.
  const wanted=streetKey_(address),m=wanted.match(/^(\d+[a-z]?) (.+)$/);
  if(!m||!/^\d{5}$/.test(zip)||!response||response.status!=='OK'||!Array.isArray(response.results))return null;
  const exact=response.results.filter(function(r){
    if(r.partial_match||!r.geometry||!['ROOFTOP','RANGE_INTERPOLATED'].includes(r.geometry.location_type)||!detroitPoint_(r.geometry.location))return false;
    const types=r.types||[];
    if(!types.some(t=>['street_address','premise','subpremise'].includes(t)))return false;
    const comp=t=>(r.address_components||[]).find(c=>(c.types||[]).includes(t));
    const number=comp('street_number'),route=comp('route'),postal=comp('postal_code'),state=comp('administrative_area_level_1'),country=comp('country');
    return !!(number&&route&&postal&&state&&country&&streetKey_(number.short_name)===m[1]&&[route.short_name,route.long_name].some(v=>streetKey_(v)===m[2])&&str_(postal.short_name)===zip&&state.short_name==='MI'&&country.short_name==='US');
  });
  if(exact.length!==1)return null;
  const r=exact[0];
  return {lat:r.geometry.location.lat,lng:r.geometry.location.lng,precision:r.geometry.location_type};
}
function mapLocations_(c,ids){
  if(!Array.isArray(ids)||ids.length<1||ids.length>MAP_BATCH||new Set(ids).size!==ids.length)throw new Error('Map requests must contain 1–12 distinct property IDs.');
  // Validate the whole batch before making any map calls. No arbitrary address input.
  const rows=ids.map(id=>({id:id,r:entry_(c,id).values}));
  let cache=null;try{cache=CacheService.getUserCache();}catch(ignore){}
  return {locations:rows.map(function(item){
    const r=item.r,address=str_(r[1]),city=str_(r[2]),zip=str_(r[4]),key=JSON.stringify([address,city,zip]);
    const result={id:item.id,key:key,point:null};
    if(!/^\d/.test(address)||address.length>160||!city||city.length>80||!/^\d{5}$/.test(zip))return result;
    let cacheKey;
    try{cacheKey='map4:'+Utilities.base64EncodeWebSafe(Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256,item.id+'|'+key));}catch(ignore){}
    if(cache&&cacheKey){try{const hit=cache.get(cacheKey);if(hit){const parsed=JSON.parse(hit);if(parsed===null||detroitPoint_(parsed)){result.point=parsed;return result;}}}catch(ignore){}}
    let response;
    // Send only the public street address, city, state, ZIP to Google's geocoder.
    try{response=Maps.newGeocoder().setRegion('us').setBounds(41.7,-84.5,43.3,-82.2).geocode(address+', '+city+', MI '+zip+', USA');}
    catch(e){throw new Error('Google map locations are temporarily unavailable. Retry Map or use Cards/Table.');}
    if(!response||!['OK','ZERO_RESULTS'].includes(response.status))throw new Error('Google map locations are temporarily unavailable. Retry Map or use Cards/Table.');
    result.point=geocodeMatch_(response,address,zip);
    if(cache&&cacheKey){try{cache.put(cacheKey,JSON.stringify(result.point),21600);}catch(ignore){}}
    return result;
  })};
}
function mapBase_(view){
  if(!detroitPoint_(view)||!Number.isInteger(view.zoom)||view.zoom<8||view.zoom>17)throw new Error('Invalid Detroit-area map viewport.');
  try{
    const bytes=Maps.newStaticMap().setCenter(view.lat,view.lng).setZoom(view.zoom).setSize(MAP_W,MAP_H).setFormat(Maps.StaticMap.Format.PNG).getMapImage();
    const base64=Utilities.base64Encode(bytes);
    if(!base64||!base64.startsWith('iVBORw0KGgo'))throw new Error('Invalid map image');
    return {base64:base64,width:MAP_W,height:MAP_H};
  }catch(e){throw new Error('Google basemap temporarily unavailable. Retry Map or use Cards/Table.');}
}
function getDashboard(request) {
  requireOwner_();
  if(request===undefined||request===null)return dashboard_(context_());
  if(request&&request.op==='locations')return mapLocations_(context_(),request.ids);
  if(request&&request.op==='map')return mapBase_(request.view);
  throw new Error('Invalid dashboard request.');
}
function getDealDetails(id) {
  requireOwner_();
  const c=context_(), entry=entry_(c,id),r=entry.values;
  const f=values_(sheet_(c.book,'Financing Options'),23);header_(f[0],SCHEMA.finance,'Financing Options');
  const scenarios=f.slice(1,200).filter(function(x){return str_(x[0])===id;}).map(scenario_);
  const comparison=strategies_(c,id);
  const order=function(s){return s.selection==='RECOMMENDED'?0:s.selection==='HISTORICAL'?2:1;};
  scenarios.sort(function(a,b){return order(a)-order(b);});
  return {deal:rowModel_(c,id),ownerInputsRaw:str_(r[72]),ownerNote:str_(c.deals.getRange(entry.row,70).getNote()),
    facts:{total:num_(r[32]),taxes:num_(r[21]),insurance:num_(r[22]),other:num_(r[23]),reserve:num_(r[24]),ltv:num_(r[25]),rate:num_(r[26]),loan:num_(r[27]),debt:num_(r[29]),gross:num_(r[17]),share:num_(r[18]),closing:num_(r[16])},
    evidence:{notes:str_(r[47]),why:str_(r[50]),alternative:str_(r[55]),killer:str_(r[56]),ask:str_(r[44]),rehab:str_(r[45]),rent:str_(r[46]),photoReview:str_(r[60]),rentEvidence:str_(r[61]),seller:str_(r[62]),rehabEvidence:str_(r[63]),funding:str_(r[64]),legal:str_(r[66])},
    scenarios:scenarios,comparison:comparison};
}
function entry_(c,id) {
  if(typeof id!=='string'||id.length===0||id.length>200||!Object.prototype.hasOwnProperty.call(c.dealMap,id))throw new Error('Property not found. Refresh the dashboard.');
  return c.dealMap[id];
}
function withLock_(fn) {
  const lock=LockService.getScriptLock();
  if(!lock.tryLock(15000))throw new Error('Another dashboard change is running. Try again.');
  try{return fn();}finally{lock.releaseLock();}
}
function setDealStatus(id,expected,next,operation) {
  requireOwner_();
  // Reuse the original public RPC name: an existing /exec iframe can retain an older
  // google.script.run function registry after a versioned deployment is updated.
  // Favorite mutations explicitly select the separate boolean-only, BS-only path.
  if(operation==='favorite')return setFavorite(id,expected,next);
  if(operation==='underwriting')return saveUnderwritingInputs_(id,expected,next);
  if(operation!==undefined&&operation!=='status')throw new Error('Invalid dashboard operation.');
  if(!OWNER_STATES.includes(next))throw new Error('Invalid owner status.');
  return withLock_(function(){
    const c=context_(),entry=entry_(c,id),current=currentStatus_(c,id);
    if(current!==expected)throw new Error('Status changed since you opened this view. Refresh before retrying.');
    const persisted=c.deals.getRange(entry.row,70);
    if(str_(c.deals.getRange(entry.row,1).getValue())!==id)throw new Error('Deal moved. Refresh before retrying.');
    if(owner_(persisted.getValue())!==owner_(entry.values[69]))throw new Error('Persisted status changed. Refresh before retrying.');
    const best=c.bestMap[id];
    if(best){
      if(str_(c.best.getRange(best.row,16).getValue())!==id||str_(c.best.getRange(best.row,2).getValue()).trim()!==best.status)
        throw new Error('Shortlist changed. Refresh before retrying.');
      // Both cells are owner-controlled. Write the persisted choice first.
    }
    persisted.setValue(next);SpreadsheetApp.flush();
    if(best){
      if(str_(c.best.getRange(best.row,16).getValue())!==id||str_(c.best.getRange(best.row,2).getValue()).trim()!==best.status)
        throw new Error('Persisted status saved, but the shortlist changed concurrently. Refresh and reconcile the Best dropdown.');
      c.best.getRange(best.row,2).setValue(next);
    }
    SpreadsheetApp.flush();
    const verified=context_();
    if(owner_(verified.dealMap[id].values[69])!==next||currentStatus_(verified,id)!==next)
      throw new Error('Status readback did not match. Refresh and inspect the owner status.');
    return {id:id,status:next};
  });
}
function setFavorite(id,expected,next) {
  requireOwner_();
  if(typeof expected!=='boolean'||typeof next!=='boolean')throw new Error('Saved value must be true or false.');
  return withLock_(function(){
    const c=context_(),entry=entry_(c,id);
    if(favorite_(c,id)!==expected)throw new Error('Saved state changed. Refresh before retrying.');
    const target=c.deals.getRange(entry.row,71);
    if(str_(c.deals.getRange(entry.row,1).getValue())!==id||target.getValue()!==entry.values[70]||target.getFormula())
      throw new Error('Property or Saved cell changed. Refresh before retrying.');
    // Recheck implicit legacy state before changing it to an explicit preference.
    const fresh=context_();
    if(entry_(fresh,id).row!==entry.row||favorite_(fresh,id)!==expected||fresh.dealMap[id].values[70]!==entry.values[70])
      throw new Error('Saved state changed. Refresh before retrying.');
    if(expected!==next||target.getValue()!==next){target.setValue(next);SpreadsheetApp.flush();}
    const verified=context_();
    if(favorite_(verified,id)!==next||entry_(verified,id).values[70]!==next)
      throw new Error('Saved state readback did not match. Refresh before retrying.');
    return {id:id,saved:next};
  });
}
function saveDealNote(id,expected,note) {
  requireOwner_();
  if(typeof note!=='string'||note.length>4000||typeof expected!=='string')throw new Error('Note must be plain text, at most 4,000 characters.');
  return withLock_(function(){
    const c=context_(),entry=entry_(c,id),cell=c.deals.getRange(entry.row,70);
    if(str_(c.deals.getRange(entry.row,1).getValue())!==id)throw new Error('Deal moved. Refresh before retrying.');
    if(str_(cell.getNote())!==expected)throw new Error('Note changed since you opened it. Reopen details before retrying.');
    // A cell note is owner-owned metadata, not a formula or an underwriting field.
    cell.setNote(note);SpreadsheetApp.flush();
    if(str_(c.deals.getRange(entry.row,1).getValue())!==id||str_(cell.getNote())!==note)throw new Error('Note readback did not match. Reopen details.');
    return {id:id,note:note};
  });
}

const APP_HTML = String.raw`<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><base target="_top"><meta name="viewport" content="width=device-width,initial-scale=1">
<style>

:root{color-scheme:light;--canvas:#f4f1eb;--paper:#fffdfa;--ink:#132c24;--muted:#596a61;--pine:#135540;--pine-dark:#0f392b;--line:#d8dad2;--soft:#e7ede3;--warn:#8b471f;--warn-bg:#fae9d8;--sans:"Aptos","Segoe UI",Arial,sans-serif;--serif:Georgia,"Times New Roman",serif;--radius:12px;--shadow:0 2px 7px #25392a0c;--space:8px}
*{box-sizing:border-box}
body{margin:0;background:var(--canvas);color:var(--ink);font:14px/1.45 var(--sans);-webkit-font-smoothing:antialiased}
h1,h2,h3,p{margin:0}button,input,select,textarea{font:inherit;color:inherit}button,select,a{touch-action:manipulation}button{cursor:pointer}button:disabled,select:disabled{cursor:wait;opacity:.65}a{color:var(--pine);text-decoration:none;text-underline-offset:3px}a:hover{text-decoration:underline}
button:focus-visible,a:focus-visible,input:focus-visible,select:focus-visible,textarea:focus-visible,summary:focus-visible,[tabindex]:focus-visible{outline:2px solid #327b5d;outline-offset:3px}
[hidden],.hidden{display:none!important}.sr-only{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}
svg{display:block}.icon{display:inline-flex;align-items:center;justify-content:center;flex-shrink:0}.icon svg{width:18px;height:18px}
header{position:sticky;top:0;z-index:6;background:var(--canvas);padding:0 32px}
.mast{max-width:1536px;margin:auto;min-height:68px;display:flex;align-items:center;justify-content:space-between;gap:18px;border-bottom:1px solid #cdd0c5}
.brand{display:flex;align-items:center;gap:16px;font:700 25px/1 var(--serif);letter-spacing:.19em;color:var(--pine-dark);white-space:nowrap}
.brand small{font:500 10px/1.35 var(--sans);text-transform:uppercase;letter-spacing:.19em;color:var(--muted);border-left:1px solid #cdd0c5;padding-left:16px}
.mast-tools{display:flex;align-items:center;gap:8px;flex-shrink:0}
main{max-width:1600px;margin:0 auto;padding:28px 32px 36px}
.hero{display:grid;grid-template-columns:minmax(0,.85fr) minmax(540px,1.15fr);gap:24px;align-items:center;margin-bottom:24px}

h1{font:600 clamp(38px,4.1vw,58px)/1.04 var(--serif);letter-spacing:-.055em}
.intro{color:var(--muted);font-size:13px;margin-top:10px}
.eyebrow{font-size:10px;text-transform:uppercase;font-weight:700;letter-spacing:.14em;color:var(--muted);margin-bottom:5px}
.plan-panel{border:1px solid var(--line);background:var(--paper);border-radius:var(--radius);box-shadow:var(--shadow);min-width:0;padding:13px 15px 11px}
.plan-head{display:flex;justify-content:space-between;align-items:center;gap:10px;margin-bottom:12px}
.plan-head h2{font:650 13px/1.25 var(--sans);letter-spacing:.01em;color:var(--ink)}
.plan-head .plan-link{display:inline-flex;align-items:center;gap:5px;border:0;padding:4px 0;background:transparent;color:var(--pine);font:650 11px/1.3 var(--sans);white-space:nowrap}
.plan-head .plan-link:hover{text-decoration:underline}.plan-link svg{height:14px;width:14px}
.metrics{display:grid;grid-template-columns:minmax(0,1.25fr) minmax(0,1.25fr) minmax(0,.8fr) minmax(0,1fr);min-width:0}
.metric{min-width:0;padding:0 12px;border-left:1px solid var(--line)}.metric:first-child{border-left:0;padding-left:0}.metric:last-child{padding-right:0}
.metric .v{font:600 clamp(20px,1.9vw,30px)/1.12 var(--serif);font-variant-numeric:tabular-nums;letter-spacing:-.055em;overflow-wrap:anywhere}.metric .v.long{font-size:clamp(17px,1.55vw,23px)}.metric-return .v{color:var(--pine-dark)}.metric-return .v.negative{color:#9d3c32}
.metric .k{color:var(--muted);font-size:10px;margin-top:6px;line-height:1.3}.plan-note{border-top:1px solid #e4e7df;margin-top:12px;padding-top:9px;color:var(--muted);font-size:11px;line-height:1.4}
.tabs{display:flex;gap:24px;align-items:center;border-bottom:1px solid #cdd0c5;overflow-x:auto;scrollbar-width:thin}
.tab{background:none;border:0;border-bottom:2px solid transparent;padding:12px 2px;display:inline-flex;align-items:center;gap:8px;color:var(--muted);white-space:nowrap;font-size:14px;font-weight:600}
.tab[aria-pressed=true]{border-bottom-color:var(--pine);color:var(--pine-dark);font-weight:700}.tab:hover{color:var(--pine)}.tab .count{font:600 11px/1.5 var(--sans);color:var(--muted);font-variant-numeric:tabular-nums}.tab[aria-pressed=true] .count{color:var(--pine)}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:7px;min-height:38px;border:1px solid #bfc7bd;background:var(--paper);border-radius:8px;padding:8px 12px;white-space:nowrap;font-size:12px;font-weight:650;text-decoration:none}
.btn:hover{background:var(--soft);text-decoration:none}.btn.primary{border-color:var(--pine);background:var(--pine);color:white}.btn.primary:hover{background:var(--pine-dark)}.btn.small{min-height:34px;padding:6px 10px}.btn.link{background:transparent;border-color:transparent;color:var(--pine);padding:6px 0}.btn.link:hover{text-decoration:underline}
.mast-tools .btn{height:38px}.mast-tools .icon svg{width:17px;height:17px}
.filters{display:grid;grid-template-columns:minmax(180px,1.65fr) repeat(7,minmax(100px,1fr)) auto;gap:8px;align-items:end;margin:17px 0 0}
.field{min-width:0;display:flex;flex-direction:column;gap:5px}.field label{font-size:10px;font-weight:650;letter-spacing:.02em;color:var(--muted)}
.field input,.field select,.status-select,textarea{font:inherit;border:1px solid #c5cac0;border-radius:8px;background:var(--paper);padding:8px 10px;min-height:39px;max-width:100%;width:100%;font-size:12px}
.field input::placeholder{color:var(--muted)}.field select{padding-right:24px}.search-wrap{position:relative}.search-wrap .icon{position:absolute;left:11px;top:11px;color:var(--muted);pointer-events:none}.search-wrap input{padding-left:34px}
.filters .btn{min-height:39px}
#section8Controls[hidden]{display:none}
#section8Controls{display:grid;grid-template-columns:minmax(230px,285px) minmax(0,1fr);align-items:start;gap:12px;margin:14px 0 0;padding:12px 14px;border:1px solid var(--line,#d9dfe6);border-radius:8px;background:var(--paper,#fff)}
#section8Controls .field{min-width:0}
.section8-scan{min-width:0;align-self:center}
#section8Coverage{font-weight:600;overflow-wrap:anywhere;line-height:1.45}
#section8LastScan{margin-top:3px;line-height:1.45;overflow-wrap:anywhere}
#section8Details{margin-top:5px;line-height:1.5}
#section8Details summary{cursor:pointer;font-size:12px;font-weight:600;color:inherit}
#section8ScanDetails{margin:6px 0 0;white-space:pre-wrap;overflow-wrap:anywhere;max-height:180px;overflow:auto}
@media(max-width:730px){#section8Controls{grid-template-columns:minmax(0,1fr);gap:9px;padding:10px 12px}}
.results-line{display:flex;justify-content:space-between;align-items:center;gap:12px;margin:18px 0 13px}
.results-title{display:flex;align-items:baseline;gap:10px;flex-wrap:wrap;min-width:0}.results-title h2{font:600 23px/1.2 var(--serif);letter-spacing:-.035em}.results-title span,.sync{font-size:11px;color:var(--muted);white-space:nowrap}.results-tools{display:flex;align-items:center;gap:12px}
.view-toggle{display:inline-flex;background:var(--paper);padding:3px;border:1px solid #c5cac0;border-radius:9px;gap:2px;flex-shrink:0}
.view-toggle button{display:inline-flex;align-items:center;justify-content:center;gap:6px;background:transparent;border:0;border-radius:6px;padding:6px 12px;min-height:30px;color:var(--muted);font-size:12px;font-weight:650}.view-toggle .icon svg{width:15px;height:15px}.view-toggle button[aria-pressed=true]{background:var(--pine);color:white}.view-toggle button:hover:not([aria-pressed=true]){background:var(--soft)}
.listing-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px;align-items:start}
.listing{min-width:0;border:1px solid var(--line);border-radius:var(--radius);overflow:hidden;background:var(--paper);display:flex;flex-direction:column;box-shadow:var(--shadow);transition:border-color .15s ease,box-shadow .15s ease}
.listing:hover{border-color:#a9b8a8;box-shadow:0 6px 18px #25392a12}
.photo-stage{position:relative;background:#e4e8df;height:clamp(165px,16vw,224px);flex:none;overflow:hidden}
.photo-stage img{position:absolute;inset:0;display:block;width:100%;height:100%;object-fit:cover}
.photo-fallback{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:9px;color:#66786b;background:#e3e8e0;font-size:12px}
.photo-fallback svg{width:43px;height:43px;opacity:.8}
.photo-open{border:0;position:absolute;inset:0;background:transparent;width:100%;height:100%;z-index:1;cursor:pointer}
.rank-tag{position:absolute;z-index:2;top:12px;left:12px;padding:5px 9px;background:var(--paper);color:var(--pine-dark);font-size:11px;font-weight:750;border-radius:6px;box-shadow:0 2px 8px #182c2220;pointer-events:none}
.heart{position:absolute;z-index:3;top:10px;right:10px;display:grid;place-items:center;width:40px;height:40px;min-width:40px;border-radius:50%;background:var(--paper);border:1px solid #cad3c8;color:var(--pine);box-shadow:0 2px 8px #173b3222;transition:background .15s ease,color .15s ease,border-color .15s ease}
.heart svg{height:21px;width:21px;stroke:currentColor;stroke-width:1.8;stroke-linejoin:round}.heart svg path{fill:none}.heart[aria-pressed=true]{color:#d72b45;border-color:#e4b2bb}.heart[aria-pressed=true] svg path{fill:currentColor;stroke:currentColor}.heart:hover{background:#eef1ea}.heart[aria-pressed=true]:hover{background:#fff0f2}.heart:disabled{opacity:.75}.heart.inline-heart{position:static;flex-shrink:0;box-shadow:none;min-width:36px;width:36px;height:36px}
.photo-credit{position:absolute;bottom:8px;right:10px;color:#fff;background:#172a24b8;font-size:9px;padding:3px 6px;border-radius:4px;z-index:2;pointer-events:none}
.listing-content{display:grid;flex:1;grid-template-rows:46px 60px 60px 44px 18px 38px;padding:14px 15px 13px;gap:8px;min-width:0}
.price-block{display:grid;grid-template-rows:29px 15px;gap:2px;min-width:0}.price-line{display:flex;justify-content:space-between;align-items:center;gap:8px;min-width:0}
.ask-price{font:700 27px/1.1 var(--serif);font-variant-numeric:tabular-nums;letter-spacing:-.045em;white-space:nowrap}
.area-label{display:block;width:fit-content;max-width:100%;padding:0;border:0;background:none;text-align:left;color:var(--pine-dark);font-size:11px;line-height:15px;font-weight:750;letter-spacing:.045em;text-transform:uppercase;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.area-label:hover{text-decoration:underline}.area-label:focus-visible{outline:2px solid var(--pine);outline-offset:2px}.listing-address{min-width:0;display:flex;flex-direction:column;gap:3px}.address{border:0;padding:0;text-align:left;background:none;font-weight:700;font-size:15px;color:var(--ink);line-height:1.3}.address:hover{color:var(--pine);text-decoration:underline}
.listing-address .address,.listing-meta,.listing-status,.target-line,.card-verdict{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0}
.listing-address .address{max-width:100%;width:fit-content}.listing-meta{font-size:12px;color:var(--muted);line-height:1.4}.target-line{font-size:11px;color:var(--muted);line-height:15px}
.listing-status{max-width:47%;font-size:10px;font-weight:650;color:var(--muted);background:#eceee9;border-radius:12px;padding:4px 8px;text-align:center}.listing-status.active{color:var(--pine-dark);background:var(--soft)}.listing-status.uncertain{color:var(--warn);background:var(--warn-bg)}
.returns{display:grid;grid-template-columns:1fr 1fr;background:var(--soft);border-radius:9px;padding:9px 11px;gap:10px;min-width:0}.returns>div{min-width:0}.returns>div+div{border-left:1px solid #cbd6c9;padding-left:12px}
.return-label{color:#43594e;font-size:11px;font-weight:550;white-space:nowrap}.return-value{font-size:24px;font-weight:750;line-height:1.13;letter-spacing:-.045em;font-variant-numeric:tabular-nums;color:var(--pine-dark);white-space:nowrap}.return-value.negative,.negative{color:#9d3c32}
.cost-row{display:grid;grid-template-columns:1fr 1fr;gap:10px;padding:1px 0 5px}.cost-row .return-value{font-size:17px;color:var(--ink);letter-spacing:-.025em}.cost-row .return-label{font-size:11px;color:var(--muted)}
.card-verdict{font-size:10px;font-weight:600;color:var(--muted);line-height:18px}.card-verdict.blocked{color:#9d3c32}
.card-actions{display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:center;gap:8px}.card-actions .status-select{min-height:38px;padding:7px 9px;font-size:12px}.card-actions .btn{min-height:38px;font-size:12px;padding:7px 12px}
.table-frame{overflow:auto;background:var(--paper);border:1px solid var(--line);border-radius:var(--radius);box-shadow:var(--shadow)}
table{border-collapse:collapse;width:100%;min-width:1050px;font-variant-numeric:tabular-nums;text-align:left}thead th{padding:13px 12px;background:#e9ece4;color:#485a4d;font-size:10px;font-weight:700;line-height:1.3;letter-spacing:.045em;white-space:nowrap;text-transform:uppercase}
tbody td{padding:12px;border-top:1px solid #e3e5dc;vertical-align:middle;font-size:13px}tbody tr:hover{background:#f2f4ed}.num{text-align:right;white-space:nowrap}.rank{color:var(--muted);width:36px;text-align:center;font-size:11px}.address-cell{width:330px;min-width:310px;max-width:350px}
.table-photo-frame{width:76px;height:54px;border-radius:7px;background:#e3e8e0;position:relative;overflow:hidden;display:grid;place-items:center;flex-shrink:0}.table-photo{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;display:block}
.thumb-fallback{display:grid;place-items:center;width:100%;height:100%;color:#748578;background:#e3e8e0}.thumb-fallback svg{width:25px;height:25px;opacity:.8}
.table-address{display:grid;grid-template-columns:76px minmax(0,1fr) 36px;align-items:center;gap:10px}.table-title{min-width:0}.table-title .address,.table-title .secondary{display:block;max-width:100%;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.table-title .secondary{margin-top:2px}.table-address .inline-heart{justify-self:end;width:34px;height:34px;min-width:34px}.table-address .address{width:fit-content}
.secondary{color:var(--muted);font-size:12px;margin-top:4px;line-height:1.4}.verdict{font-size:11px;color:var(--muted);line-height:1.45;max-width:165px}.cashflow{color:var(--pine-dark);font-size:17px;font-weight:750;letter-spacing:-.025em}.cashflow.negative{color:#9d3c32}.status-select{width:128px;font-size:12px}
.empty{padding:36px 24px;text-align:center;color:var(--muted);background:var(--paper);border:1px dashed var(--line);border-radius:var(--radius)}.empty strong{display:block;color:var(--ink);font-size:16px;margin-bottom:6px}
.foot{border-top:1px solid var(--line);margin-top:24px;padding-top:12px}.foot summary{color:var(--muted);cursor:pointer;font-size:12px;font-weight:650}.foot p{color:var(--muted);font-size:12px;margin-top:6px}.foot .log-result{margin-top:8px;font-weight:650}
.toast{position:fixed;bottom:22px;right:22px;max-width:min(440px,calc(100% - 44px));background:var(--pine-dark);color:white;padding:13px 16px;border-radius:9px;box-shadow:0 6px 22px #16342b30;z-index:12}.toast.error{background:#873d31}
/* Secondary geographic workspace. The basemap is Google's native map, not generated artwork. */
.map-workspace{display:grid;grid-template-columns:minmax(330px,0.88fr) minmax(0,1.12fr);gap:16px;align-items:start}
.map-results,.map-panel{min-width:0;background:var(--paper);border:1px solid var(--line);border-radius:var(--radius);box-shadow:var(--shadow);overflow:hidden}
.map-results-head,.map-panel-head{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:13px 14px;border-bottom:1px solid var(--line)}
.map-results-head strong,.map-panel-head strong{font:600 19px/1.2 var(--serif);letter-spacing:-.025em}.map-results-head span,.map-panel-head span{font-size:11px;color:var(--muted)}
.map-list{display:flex;flex-direction:column;gap:9px;padding:10px;max-height:min(66vh,720px);overflow:auto}
.map-item{display:grid;grid-template-columns:88px minmax(0,1fr) 36px;grid-template-rows:auto auto;gap:8px 10px;border:1px solid var(--line);border-radius:10px;padding:10px;background:var(--paper);transition:border-color .15s ease,background .15s ease}
.map-item.selected{border-color:var(--pine);background:#f0f4eb;box-shadow:0 0 0 1px var(--pine)}.map-item .table-photo-frame{width:88px;height:66px;grid-row:1/3}.map-item .table-title{align-self:start}.map-item .address{font-size:14px;line-height:1.35}.map-item .inline-heart{align-self:start}.map-item .secondary{font-size:11px}.map-item .map-inline-stats{grid-column:2/4}
.map-inline-stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:5px;border-top:1px solid var(--line);padding-top:7px}.map-inline-stats div{min-width:0}.map-inline-stats small{display:block;color:var(--muted);font-size:9px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.map-inline-stats strong{font-size:13px;white-space:nowrap;letter-spacing:-.025em;font-variant-numeric:tabular-nums}.map-inline-stats .key{color:var(--pine-dark)}.map-item-actions{grid-column:2/4;display:flex;justify-content:space-between;align-items:center;gap:6px}.map-item-actions .btn{min-height:29px;padding:4px 7px;font-size:11px}.map-item-actions .location-status{color:var(--muted);font-size:10px}
.map-panel{position:sticky;top:84px}.map-panel-head .btn{min-height:30px;padding:5px 8px}
.map-canvas{position:relative;aspect-ratio:640/520;background:#e5e9e0;overflow:hidden;touch-action:none;cursor:grab}
.map-canvas.dragging{cursor:grabbing}.map-image{position:absolute;inset:0;display:block;width:100%;height:100%;object-fit:fill;pointer-events:none}
.map-pins{position:absolute;inset:0;pointer-events:none}.map-pin{position:absolute;z-index:2;transform:translate(-50%,-100%);pointer-events:auto;border:1px solid #d4d8cf;background:var(--paper);color:var(--pine-dark);border-radius:18px;box-shadow:0 3px 10px #173b322b;padding:6px 9px;font-size:11px;font-weight:700;white-space:nowrap;font-variant-numeric:tabular-nums}
.map-pin::after{content:"";position:absolute;left:50%;bottom:-5px;width:8px;height:8px;background:inherit;border-right:1px solid #d4d8cf;border-bottom:1px solid #d4d8cf;transform:translateX(-50%) rotate(45deg);z-index:-1}
.map-pin.uncertain{color:#8b471f;background:#fff7ea;border-color:#ead7bd}.map-pin.archived{color:#67736d;background:#edf0eb}.map-pin.selected{z-index:4;background:var(--pine);color:white;border-color:var(--pine);box-shadow:0 0 0 5px #17604c35,0 3px 10px #173b322b}.map-pin.cluster{background:var(--pine-dark);color:white;border-color:var(--pine-dark);border-radius:50%;width:36px;height:36px;padding:0;transform:translate(-50%,-50%)}.map-pin.cluster::after{display:none}
.map-overlay{position:absolute;top:10px;left:10px;z-index:5;max-width:calc(100% - 72px);background:var(--paper);border:1px solid var(--line);border-radius:8px;padding:8px 10px;color:var(--muted);font-size:11px;box-shadow:var(--shadow);pointer-events:none}
.map-controls{position:absolute;top:10px;right:10px;z-index:6;display:flex;flex-direction:column;gap:5px}.map-controls button{border:1px solid #c7cec2;border-radius:7px;width:35px;height:35px;background:var(--paper);display:grid;place-items:center;color:var(--pine-dark);font-size:22px;box-shadow:var(--shadow)}.map-controls button:hover{background:var(--soft)}
.map-caption{padding:10px 13px;font-size:11px;color:var(--muted);border-top:1px solid var(--line);line-height:1.5}
.map-caption strong{color:var(--ink);font-weight:650}.map-caption .btn{margin-top:6px}.map-legend{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-top:5px;font-size:10px}.map-legend i{width:8px;height:8px;background:var(--pine);border-radius:50%;display:inline-block;margin-right:4px}.map-legend .uncertain{background:#ba7838}.map-legend .archived{background:#87918a}
/* Details are a focused native drawer: existing scroll, notes and status semantics. */
dialog{position:fixed;inset:0 0 0 auto;margin:0;width:min(760px,100%);height:100vh;height:100dvh;max-width:100%;max-height:100%;border:0;border-left:1px solid var(--line);border-radius:16px 0 0 16px;padding:0;color:var(--ink);background:var(--paper);box-shadow:-18px 0 70px #2033282a;overflow:auto}dialog::backdrop{background:#152b2350}
dialog[open]{animation:drawer-in .18s ease-out}@keyframes drawer-in{from{transform:translateX(16px);opacity:.6}to{transform:translateX(0);opacity:1}}
.detail-head{position:sticky;top:0;background:var(--paper);border-bottom:1px solid var(--line);padding:20px 24px;z-index:3;display:flex;justify-content:space-between;align-items:start;gap:16px}.detail-head h2{font:600 31px/1.12 var(--serif);letter-spacing:-.04em}
.detail-body{padding:20px 24px 32px}.detail-actions{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:16px}.detail-actions label{font-size:11px;color:var(--muted)}.detail-actions .status-select{width:auto}
.detail-media{height:210px;border-radius:11px;overflow:hidden;position:relative;margin-bottom:14px;background:#e3e8e0}.detail-photo{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}
.detail-stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;background:var(--soft);border-radius:11px;padding:15px;margin-bottom:14px}.detail-stats>div{min-width:0}.detail-stats>div+div{border-left:1px solid #cbd6c9;padding-left:10px}.detail-stats .v{font-weight:750;font-size:23px;line-height:1.25;color:var(--pine-dark);letter-spacing:-.045em;font-variant-numeric:tabular-nums;white-space:nowrap}.detail-stats .k{font-size:10px;color:var(--muted)}
.detail-body .verdict{max-width:none}.section{margin-top:24px;padding-top:20px;border-top:1px solid var(--line)}.section h3,.next-move h3{font:600 20px/1.2 var(--serif);letter-spacing:-.025em;margin-bottom:9px}
.next-move{background:#edf1e7;padding:15px 16px;border-radius:10px;margin-top:16px}.next-move p{font-size:13px}
.facts{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:9px 16px;margin:8px 0 0}.facts div{border-bottom:1px solid #e5e7de;padding:7px 0;min-width:0}.facts dt{font-size:11px;color:var(--muted)}.facts dd{margin:3px 0 0;font-weight:650;overflow-wrap:anywhere;font-variant-numeric:tabular-nums}
.evidence{margin:0}.evidence div{display:grid;grid-template-columns:135px 1fr;gap:12px;border-bottom:1px solid #e5e7de;padding:9px 0}.evidence dt{font-weight:650;font-size:12px}.evidence dd{margin:0;color:var(--muted);font-size:12px;overflow-wrap:anywhere;white-space:pre-wrap}
.strategy-title{font-weight:700;color:var(--pine-dark);margin-bottom:9px;font-size:15px}.selected-strategy{background:var(--soft)}.strategy-evidence summary,.strategy-history summary{cursor:pointer;color:var(--pine);font-size:11px;font-weight:650;margin:8px 0}.strategy-evidence .facts{grid-template-columns:repeat(2,minmax(0,1fr));gap:3px 9px}.strategy-evidence p{overflow-wrap:anywhere;white-space:normal}.strategy-history{margin-top:12px}.scenario-table{min-width:705px}.scenario-table td{font-size:12px;padding:10px}.scenario-table th{padding:10px}.scenario-name{font-weight:650;min-width:185px}.history{color:var(--muted)}.note-area textarea{width:100%;resize:vertical;min-height:105px;line-height:1.5;font-size:13px}.note-actions{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-top:8px}.note-actions span{font-size:11px;color:var(--muted)}
@media(min-width:1550px){.listing-grid{grid-template-columns:repeat(4,minmax(0,1fr))}}
@media(max-width:1180px){.hero{grid-template-columns:1fr;gap:16px}.metrics{max-width:none}.metric .v{font-size:28px}.listing-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.filters{grid-template-columns:minmax(180px,1.5fr) repeat(3,minmax(100px,1fr));}.filters .btn{justify-self:start}.map-workspace{grid-template-columns:minmax(300px,.95fr) minmax(0,1.05fr)}.map-item{grid-template-columns:72px minmax(0,1fr) 36px;gap:6px 8px}.map-item .table-photo-frame{width:72px;height:56px}.map-inline-stats{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:730px){header{padding:0 14px}.mast{min-height:58px;gap:8px}.brand{font-size:20px;letter-spacing:.12em}.brand small{display:none}.mast-tools{gap:6px}.mast-tools .btn{padding:6px 9px;height:34px;min-height:34px;font-size:11px}.mast-tools .icon svg{width:14px;height:14px}.mast-tools .master-label{display:none}main{padding:18px 14px 24px}.hero{gap:12px;margin-bottom:14px}h1{font-size:38px}.intro{font-size:12px;margin-top:6px}.plan-panel{padding:12px 14px 10px}.plan-head{margin-bottom:10px}.metrics{grid-template-columns:repeat(2,minmax(0,1fr));row-gap:13px}.metric{padding:0 12px}.metric:nth-child(3){border-left:0;padding-left:0}.metric .v{font-size:25px}.metric .v.long{font-size:20px}.metric .k{font-size:10px;margin-top:3px}.plan-note{margin-top:10px;padding-top:8px;font-size:10px}.tabs{gap:17px}.tab{padding:10px 0;font-size:12px;gap:5px}.tab .icon svg{width:15px;height:15px}.tab .count{font-size:10px}.filters{grid-template-columns:repeat(2,minmax(0,1fr));gap:7px;margin:12px 0 0}.field.search{grid-column:1/-1}.filters .btn{width:100%}.results-line{margin:14px 0 11px;flex-wrap:wrap;gap:8px}.results-title h2{font-size:21px}.results-title span{font-size:10px}.results-tools{width:100%;justify-content:space-between}.sync{font-size:10px}.view-toggle button{padding:5px 9px;font-size:11px}.listing-grid{grid-template-columns:1fr;gap:13px}.photo-stage{height:clamp(165px,48vw,218px)}.listing-content{padding:13px 14px 12px}.map-workspace{display:flex;flex-direction:column-reverse;gap:12px}.map-panel{position:static;width:100%}.map-results{width:100%}.map-list{max-height:none}.map-item{grid-template-columns:72px minmax(0,1fr) 36px}.map-inline-stats{grid-template-columns:repeat(2,minmax(0,1fr))}.map-pin{font-size:10px;padding:5px 7px}.map-caption{font-size:10px}dialog{border-radius:0}.detail-head,.detail-body{padding:17px 15px}.detail-head h2{font-size:26px}.detail-stats{grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}.detail-stats>div:nth-child(3){border-left:0;padding-left:0}.facts{grid-template-columns:repeat(2,minmax(0,1fr))}.evidence div{grid-template-columns:1fr;gap:3px}.detail-media{height:180px}.note-actions{flex-wrap:wrap}}
@media(max-width:370px){.mast-tools .refresh-label{display:none}.tab{gap:4px}.tabs{gap:12px}.return-value{font-size:21px}}
@media(prefers-reduced-motion:reduce){*,*::before,*::after{scroll-behavior:auto!important;transition:none!important;animation:none!important}}

.decision-fields{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;margin:10px 0}.decision-fields label{display:flex;flex-direction:column;gap:4px}.decision-fields input{width:100%;min-width:0;padding:7px;border:1px solid var(--line);border-radius:6px;background:var(--paper)}.decision-output{margin:10px 0}.decision-calculator summary{cursor:pointer;font-weight:600}.tabs{flex-wrap:wrap}.section .btn{margin:8px 0}

.owner-input-actions{display:flex;gap:8px;flex-wrap:wrap}.owner-input-actions .btn{margin:4px 0}.decision-fields select{width:100%;padding:7px;border:1px solid var(--line);border-radius:6px;background:var(--paper)}

/* Shared Farhaven Finance design tokens; property imagery remains native to Acquisitions. */
:root{--canvas:#f5f7fa;--paper:#fff;--ink:#14283f;--muted:#53677b;--pine:#2157cc;--pine-dark:#1848ac;--line:#e1e7ee;--soft:#eaf1ff;--warn:#90601c;--warn-bg:#fff3dc;--sans:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",Arial,sans-serif;--serif:var(--sans);--shadow:0 2px 9px rgba(20,40,63,.035);--radius:10px}
header{background:#fff}.mast{border-bottom:1px solid var(--line)}.brand{font:750 21px/1 var(--sans);letter-spacing:-.04em;color:var(--ink)}.brand small{font-size:10px;letter-spacing:.11em;border-color:var(--line)}h1{font:750 clamp(29px,3vw,38px)/1.1 var(--sans);letter-spacing:-.045em}.hero{margin-bottom:18px}.plan-panel{background:#102641;color:white;border-color:#102641}.plan-head h2,.metric .v,.metric-return .v{color:white}.plan-head .plan-link{color:#c9dcff}.metric .k,.plan-note{color:#c2d0e1}.metric{border-color:#39536e}.plan-note{border-color:#39536e}.metric .v.negative,.metric-return .v.negative{color:#ffc0c8}.metric .v{letter-spacing:-.035em}.btn{border-color:var(--line)}.returns{background:var(--soft)}.cashflow,.area-label{color:var(--pine)}.listing-content{grid-template-rows:46px 80px 60px 44px 18px 90px minmax(38px,auto)}.listing-basis{font-size:11px;font-weight:650;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;line-height:1.3}.decision-cue{font-size:11px;line-height:1.45;border-top:1px solid var(--line);padding-top:7px;min-width:0;display:flex;flex-direction:column;align-items:stretch;gap:3px}.decision-cue strong{display:block;font-size:10px;letter-spacing:.035em;text-transform:uppercase;color:var(--muted)}.decision-cue .decision-text{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;overflow-wrap:anywhere;min-height:2.9em}.listing-content:has(.decision-cue.is-expanded){grid-template-rows:46px 80px 60px 44px 18px minmax(90px,auto) minmax(38px,auto)}.decision-cue.is-expanded .decision-text{display:block;overflow:visible;-webkit-line-clamp:unset;min-height:0}.decision-toggle{align-self:flex-start;color:var(--pine);font:650 11px/1.45 var(--sans);padding:3px 0;min-height:24px;border:0;background:none;text-align:left}.decision-toggle:hover{text-decoration:underline}.decision-toggle:focus-visible{outline:2px solid var(--pine);outline-offset:2px}.decision-cue:not(.is-expanded) .decision-toggle{margin-top:auto}.decision-focus{display:grid;grid-template-columns:minmax(170px,.6fr) minmax(0,2fr) auto;align-items:center;gap:12px;border:1px solid var(--line);border-radius:10px;background:white;padding:12px 16px;margin:0 0 14px}.decision-focus .focus-k{font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:.08em;color:var(--muted)}.decision-focus .focus-address{font-weight:750;font-size:15px;display:block;margin-top:4px}.decision-focus .focus-copy{min-width:0;font-size:12px;color:var(--muted);line-height:1.45}.decision-focus .focus-copy strong{display:block;color:var(--ink);font-size:13px;margin-bottom:3px}.decision-focus .btn{margin:0}.rank-tag{color:var(--ink)}.decision-fields input:disabled{opacity:.65}.section h3,.next-move h3{font-family:var(--sans);font-size:17px}.results-title h2{font-family:var(--sans);letter-spacing:-.04em}.listing-status.active{color:#127c60}.listing-status.uncertain{color:#90601c}.area-label{font-size:10px;letter-spacing:.07em}
@media(max-width:730px){.decision-focus{grid-template-columns:1fr;gap:7px}.decision-focus .btn{justify-self:start}h1{font-size:30px}.listing-content{grid-template-rows:46px 80px 60px 44px 18px 90px minmax(38px,auto)}}


/* Direct listing links and separate analysis controls. */
a.address.listing-link{color:var(--pine);text-decoration:none}a.address.listing-link:hover{text-decoration:underline}a.address.listing-link::after{content:' ↗';font-size:.8em}a.photo-open:focus-visible,button.photo-open:focus-visible{outline:3px solid var(--pine);outline-offset:-3px}.table-actions{display:grid;gap:5px;justify-items:start}.table-actions .btn{min-height:28px;padding:4px 9px}.map-action-buttons{display:flex;gap:5px;flex-shrink:0}.map-item-actions{flex-wrap:wrap}
</style>
</head>
<body>
<header><div class="mast"><div class="brand">FARHAVEN <small>Detroit real estate investment desk</small></div><div class="mast-tools"><button class="btn" id="refresh" type="button" aria-label="Refresh"><span class="icon" data-glyph="refresh"></span><span class="refresh-label">Refresh</span></button><a id="masterLink" class="btn primary" target="_blank" rel="noopener noreferrer" href="https://docs.google.com/spreadsheets/d/1TWkwM9AneI_1ueeb6y4EbbbkWyQb9m6itDNV60c5Sjw/edit" aria-label="Open master sheet"><span class="icon" data-glyph="sheet"></span><span class="master-label">Master sheet</span><span class="icon" data-glyph="external"></span></a></div></div></header>
<main id="main">
<section class="hero" aria-label="Deal watchlist overview"><div><h1>Deal Watchlist</h1><p class="intro">Detroit-area investment opportunities · Estimated returns require verification.</p></div>
<section class="plan-panel" aria-labelledby="planHeading"><div class="plan-head"><h2 id="planHeading">My deal plan</h2><button type="button" id="planSaved" class="plan-link">View saved <span class="icon" data-glyph="arrow"></span></button></div><div class="metrics" id="planMetrics" aria-live="polite" aria-atomic="true"><div class="metric metric-return"><div class="v" id="planCf">—</div><div class="k">Est. net / mo</div></div><div class="metric"><div class="v" id="planCash">—</div><div class="k">Total cash needed</div></div><div class="metric"><div class="v" id="planCount">—</div><div class="k">Saved deals</div></div><div class="metric metric-return"><div class="v" id="planCoc">—</div><div class="k">Blended CoC · upfront</div></div></div><p id="planNote" class="plan-note" aria-live="polite">Loading your saved deals…</p></section></section>
<section id="decisionFocus" class="decision-focus" aria-label="Top acquisition decision" hidden></section><nav class="tabs" aria-label="Deal views" id="tabs"><button class="tab" data-tab="best" aria-pressed="true"><span class="icon" data-glyph="bars"></span>Best <span class="count" id="nBest"></span></button><button class="tab" data-tab="section8" aria-pressed="false"><span class="icon" data-glyph="house"></span>Section 8 <span class="count" id="nSection8"></span></button><button class="tab" data-tab="motivated" aria-pressed="false"><span class="icon" data-glyph="search"></span>Motivated Sellers <span class="count" id="nMotivated"></span></button><button class="tab" data-tab="pipeline" aria-pressed="false"><span class="icon" data-glyph="layers"></span>Pipeline <span class="count" id="nPipeline"></span></button><button class="tab" data-tab="saved" aria-pressed="false"><span class="icon" data-glyph="heart"></span>Saved <span class="count" id="nSaved"></span></button><button class="tab" data-tab="archive" aria-pressed="false"><span class="icon" data-glyph="archive"></span>Archive <span class="count" id="nArchive"></span></button></nav>
<div class="filters"><div class="field search"><label for="search">Find a property</label><div class="search-wrap"><span class="icon" data-glyph="search"></span><input id="search" type="search" placeholder="Address, area, city or ZIP"></div></div><div class="field"><label for="area">Area</label><select id="area"><option value="">All areas</option></select></div><div class="field"><label for="city">City</label><select id="city"><option value="">All cities</option></select></div><div class="field"><label for="rehab">Max rehab</label><select id="rehab"><option value="">Any</option><option value="0">No rehab</option><option value="5000">$5,000</option><option value="10000">$10,000</option><option value="20000">$20,000</option></select></div><div class="field"><label for="cash">Max cash</label><select id="cash"><option value="">Any</option><option value="40000">$40,000</option><option value="60000">$60,000</option><option value="100000">$100,000</option></select></div><div class="field"><label for="minCf">Min net / mo</label><select id="minCf"><option value="">Any</option><option value="150">$150+</option><option value="350">$350+</option><option value="1000">$1,000+</option><option value="1500">$1,500+</option><option value="2000">$2,000+</option></select></div><div class="field"><label for="motivation">Seller signals</label><select id="motivation"><option value="">Any</option><option value="yes">Motivated / flexible</option></select></div><div class="field"><label for="sort">Sort</label><select id="sort"><option value="rank">Scout order</option><option value="cf">Net cash flow</option><option value="coc">Cash-on-cash</option><option value="rehab">Lowest rehab</option><option value="cash">Lowest cash</option><option value="ask">Lowest price</option></select></div><button class="btn small" id="clearFilters">Reset</button></div>
<section id="section8Controls" aria-label="Section 8 scan and filter" hidden><div class="field"><label for="section8Class">Section 8 results</label><select id="section8Class"><option value="top">Top 5 opportunities</option><option value="passes">Modeled and verified passes</option><option value="negotiation">Negotiation opportunities</option><option value="verified">Verified winners</option><option value="all">All passing and negotiation cases</option><option value="research">Calculated research — latest saved</option><option value="missing">Missing evidence</option></select></div><div class="section8-scan"><div id="section8Coverage" aria-live="polite"></div><div id="section8LastScan" class="secondary"></div><details id="section8Details" hidden><summary>Scan details and outstanding blockers</summary><div id="section8ScanDetails" class="secondary"></div></details></div></section><div class="results-line"><div class="results-title"><h2 id="sectionTitle">Best opportunities</h2><span id="resultCount" aria-live="polite">Loading…</span></div><div class="results-tools"><span class="sync" id="lastRefresh" aria-live="polite">Connecting…</span><div class="view-toggle" id="viewToggle" aria-label="Display mode"><button type="button" data-view="cards" aria-pressed="true"><span class="icon" data-glyph="cards"></span>Cards</button><button type="button" data-view="table" aria-pressed="false"><span class="icon" data-glyph="table"></span>Table</button><button type="button" data-view="map" aria-pressed="false"><span class="icon" data-glyph="pin"></span>Map</button></div></div></div>
<section id="dealCards" class="listing-grid" aria-label="Properties"></section>
<div class="table-frame" id="tableView" tabindex="0" aria-label="Scrollable deal comparison" hidden><table aria-describedby="resultCount"><thead><tr><th class="rank" scope="col">#</th><th scope="col">Property</th><th scope="col" class="num">Ask / target</th><th scope="col" class="num">Rehab</th><th scope="col" class="num">Cash upfront</th><th scope="col" class="num">Est. net / mo</th><th scope="col" class="num">Est. CoC</th><th scope="col">Scout verdict</th><th scope="col">My status</th></tr></thead><tbody id="dealRows"></tbody></table></div>
<section class="map-workspace" id="mapView" aria-label="Property map and results" hidden><div class="map-results"><div class="map-results-head"><strong>Properties</strong><span id="mapCount" aria-live="polite"></span></div><div class="map-list" id="mapList"></div></div><div class="map-panel"><div class="map-panel-head"><strong>Detroit area</strong><button type="button" id="mapFit" class="btn small">Fit results</button></div><div id="mapCanvas" class="map-canvas" tabindex="0" aria-label="Map; use arrow keys to pan and plus/minus to zoom"><img id="mapImage" class="map-image" alt="Google map of Detroit-area properties" hidden draggable="false"><div id="mapPins" class="map-pins"></div><div id="mapOverlay" class="map-overlay" role="status">Loading map…</div><div class="map-controls"><button id="mapZoomIn" type="button" aria-label="Zoom in">+</button><button id="mapZoomOut" type="button" aria-label="Zoom out">−</button></div></div><div class="map-caption"><strong id="mapStatus" role="status">Select Map to match property locations.</strong><p>Locations are address matches, not listing-status verification. Cash flow labels are estimates.</p><div class="map-legend"><span><i></i>Reported active</span><span><i class="uncertain"></i>Status uncertain</span><span><i class="archived"></i>Archive</span></div><button class="btn small" id="mapRetry" type="button" hidden>Retry map</button></div></div></section>
<div class="empty" id="empty"><strong>Loading watchlist</strong></div>
<details class="foot"><summary>Scan activity & evidence</summary><p id="logDate">—</p><div id="logResult" class="log-result">—</div><p id="logGaps"></p><p>Returns are estimates. Sheet refresh is not a new listing-status check.</p></details>
</main>
<dialog id="details" aria-labelledby="detailTitle"><div class="detail-head"><div><p class="eyebrow" id="detailKicker">Property review</p><h2 id="detailTitle">Deal details</h2></div><button id="closeDetails" class="btn small" type="button" aria-label="Close deal details">Close &#215;</button></div><div class="detail-body" id="detailBody"></div></dialog>
<div id="toast" class="toast" role="status" aria-live="polite" hidden></div>
<script>
${decisionMath.toString()}
${refinanceMath.toString()}
(function(){
'use strict';
const $=id=>document.getElementById(id);
const state={data:null,tab:'best',view:'cards',busy:false,detailId:null,detailSeq:0,noteDraft:null,map:{rows:[],key:null,generation:0,request:0,points:new Map(),selected:null,view:{lat:42.36,lng:-83.13,zoom:10},base:null,loading:false,drawing:false,error:'',baseError:'',touched:false}};
const MAP_W=640,MAP_H=520,DEFAULT_VIEW={lat:42.36,lng:-83.13,zoom:10};
const fmt=new Intl.NumberFormat('en-US',{style:'currency',currency:'USD',maximumFractionDigits:0});
const money=v=>typeof v==='number'&&Number.isFinite(v)?fmt.format(v):'—';
const pct=v=>typeof v==='number'&&Number.isFinite(v)?(100*v).toFixed(1)+'%':'—';
const n=v=>typeof v==='number'&&Number.isFinite(v)?String(v):'—';
const text=v=>v===null||v===undefined||v===''?'—':String(v);
const el=(tag,cls,t)=>{const x=document.createElement(tag);if(cls)x.className=cls;if(t!==undefined)x.textContent=t;return x;};
const safeUrl=v=>{try{const u=new URL(v);return u.protocol==='https:'&&!u.username&&!u.password?u.href:null;}catch(e){return null;}};
const saved=d=>d.saved===true;
const getDeal=id=>state.data&&state.data.deals.find(d=>d.id===id);
const best=()=>state.data?state.data.bestIds.map(getDeal).filter(d=>d&&!d.archived&&(!d.occupancyPolicy||d.caretakerTargetsMet===true)):[];
const section8Label=s=>({all_cash:'All cash',cash_brrrr:'Cash-funded BRRRR',bridge_brrrr:'Bridge-funded BRRRR'}[s]||s);
function section8View(d){
 const r=d.section8,w=r.winner||r.negotiation_case||r.alternatives[0],label=!r.current?'Dated research '+r.as_of+' — recheck required':r.qualifies?'Verified winner':r.modeled?'Conservative modeled pass':r.negotiation?'Negotiation opportunity':w?'Research — not a financial pass':'Research — missing evidence';
 if(!w)return {...d,section8View:true,operator:'Section 8',archived:false,ownerWorking:false,researchHeadline:false,research:null,residents:null,target:null,rehab:r.inputs?.rehab??null,cash:null,cf:null,coc:null,rent:r.inputs?.rent??null,refi:false,cashRemaining:null,funding:label,strategyName:label,strategyWarning:null,confidence:label,decision:label,rank:null,section8Class:label,next:'Open evidence: '+r.blockers.join(', ')};
 const s=w.stress,a=w.expected;
 return {...d,section8View:true,operator:'Section 8',archived:false,ownerWorking:false,researchHeadline:false,research:null,residents:null,
 target:w.price,rehab:s.rehab,cash:s.peak_cash,cf:s.net_cf,coc:s.coc,rent:s.rent,refi:w.strategy!=='all_cash',cashRemaining:s.retained,
 funding:section8Label(w.strategy)+' · '+label,strategyName:section8Label(w.strategy),strategyWarning:null,confidence:label,decision:label,rank:null,
 section8Case:w,section8Class:label, next:'Expected '+money(a.net_cf)+'/mo · '+(a.retained<=0?'capital recovered':pct(a.coc)+' CoC')+'; stressed '+money(s.net_cf)+'/mo · '+(s.retained<=0?'capital recovered':pct(s.coc)+' CoC')+'; peak '+money(Math.max(a.peak_cash,s.peak_cash))+'; retained '+money(Math.max(0,a.retained))+' / '+money(Math.max(0,s.retained))+'; rehab '+money(a.rehab)+' / '+money(s.rehab)+'; ARV '+money(r.inputs?.arv)+'; rent '+money(a.rent)+' / '+money(s.rent)+'; months '+n(a.months)+' / '+n(s.months)+'; max modeled offer '+money(r.max_safe_offer)+'. '+(r.blockers.length?'Open evidence: '+r.blockers.join(', '):'Confirm actual liquidity and execution before purchase.')};
}
const section8Winners=()=>state.data.deals.filter(d=>d.section8?.qualifies||d.section8?.modeled||d.section8?.negotiation).map(section8View).sort((a,b)=>Number(b.section8.qualifies)-Number(a.section8.qualifies)||Number(b.section8.modeled)-Number(a.section8.modeled)||Number(b.refi)-Number(a.refi)||(a.refi?Math.max(0,a.cashRemaining)-Math.max(0,b.cashRemaining):(b.coc??0)-(a.coc??0))||b.cf-a.cf||a.cash-b.cash).map((d,i)=>({...d,rank:i+1}));
const section8Research=()=>state.data.deals.filter(d=>(d.section8?.current||d.section8?.researchVisible)&&!d.section8?.qualifies&&!d.section8?.modeled&&!d.section8?.negotiation).map(section8View).sort((a,b)=>(b.coc??-Infinity)-(a.coc??-Infinity)||(b.cf??-Infinity)-(a.cf??-Infinity));
const section8Only=d=>d.stage==='SECTION 8 RESEARCH'&&!d.operator;
const groups=()=>({best:best(),section8:(['research','missing'].includes($('section8Class')?.value)?section8Research():section8Winners()),motivated:state.data.deals.filter(d=>!d.archived&&!section8Only(d)&&sellerSignals(d)),pipeline:state.data.deals.filter(d=>!d.archived&&!section8Only(d)),saved:state.data.deals.filter(d=>saved(d)),archive:state.data.deals.filter(d=>d.archived)});
// Selection follows explicit favorites (or the existing legacy favorite state).
// Aggregate the stored, paired model numbers, not the visible filter results.
// Missing input must never be silently treated as zero. A negative cash requirement
// is not a valid capital denominator, while zero cash can be a legitimate case.
function summarizeSavedPlan(deals){
 const selected=deals.filter(d=>saved(d)&&!d.archived),archived=deals.filter(d=>saved(d)&&d.archived).length;
 const validCf=d=>typeof d.cf==='number'&&Number.isFinite(d.cf);
 const validCash=d=>typeof d.cash==='number'&&Number.isFinite(d.cash)&&d.cash>=0;
 const missing=selected.filter(d=>!validCf(d)||!validCash(d)).length;
 const total=(key,valid)=>{
  if(!selected.every(valid))return null;
  const value=selected.reduce((sum,d)=>sum+d[key],0);return Number.isFinite(value)?value:null;
 };
 const cf=total('cf',validCf),cash=total('cash',validCash);
 const coc=cf!==null&&cash!==null&&cash>0?cf*12/cash:null;
 const summary={count:selected.length,archived,missing,cf,cash,coc:Number.isFinite(coc)?coc:null};
 if(selected.some(d=>d.refi)){
  const valid=d=>d.refi?typeof d.cashRemaining==='number'&&Number.isFinite(d.cashRemaining):validCash(d);
  const remaining=selected.every(valid)?selected.reduce((sum,d)=>sum+(d.refi?Math.max(0,d.cashRemaining):d.cash),0):null;
  summary.remaining=Number.isFinite(remaining)?remaining:null;
  summary.retainedCoc=cf!==null&&summary.remaining!==null&&summary.remaining>0?cf*12/summary.remaining:null;
 }
 return summary;
}
function renderPlan(deals){
 const p=summarizeSavedPlan(deals);
 for(const [id,value] of [['planCf',money(p.cf)],['planCash',money(p.cash)],['planCount',String(p.count)],['planCoc',pct(p.coc)]]){
  const node=$(id);node.textContent=value;node.classList.toggle('long',value.length>8);
 }
 $('planCf').classList.toggle('negative',p.cf!==null&&p.cf<0);
 $('planCoc').classList.toggle('negative',p.coc!==null&&p.coc<0);
 let note=p.count?'Projected if all selected deals close and stabilize.':'Heart properties to build your deal plan.';if(deals.some(d=>saved(d)&&!d.archived&&d.researchHeadline))note+=' Includes conditional research terms, not committed returns.';if(deals.some(d=>saved(d)&&!d.archived&&d.ownerWorking))note+=' Includes saved owner working cases pending re-screen.';
 if(p.missing)note+=' '+p.missing+' '+(p.missing===1?'deal needs':'deals need')+' estimates; incomplete totals hidden.';
 if(p.archived)note+=' '+p.archived+' archived '+(p.archived===1?'favorite':'favorites')+' excluded.';
 if(Object.hasOwn(p,'remaining'))note+=' After refi: '+money(p.remaining)+' capital retained · '+(p.remaining===0?'full recovery':pct(p.retainedCoc)+' blended retained CoC')+'. No excess proceeds counted toward another deal.';
 $('planNote').textContent=note;
}
function call(method,...args){return new Promise((resolve,reject)=>{if(!window.google||!google.script||!google.script.run){reject(new Error('Open the deployed Google Apps Script web app to connect to your spreadsheet.'));return;}const r=google.script.run.withSuccessHandler(resolve).withFailureHandler(e=>reject(new Error(e&&e.message?e.message:String(e))));if(typeof r[method]!=='function'){reject(new Error('Dashboard connection is out of date. Reload the page and retry.'));return;}r[method](...args);});}
let toastTimer;
function notify(message,error=false){const x=$('toast');x.textContent=message;x.classList.toggle('error',error);x.hidden=false;clearTimeout(toastTimer);toastTimer=setTimeout(()=>x.hidden=true,error?10000:3600);}
function busy(v){state.busy=v;$('refresh').disabled=v;$('main').setAttribute('aria-busy',String(v));document.querySelectorAll('.status-select,.note-save,.heart').forEach(x=>x.disabled=v);}
function payloadKey(d){return JSON.stringify([d.deals,d.bestIds,d.guidance,d.rankedAt,d.lastLog,d.ownerStates]);}
async function load(silent=false){
 if(state.busy||$('details').open)return;
 busy(true);
 try{const fresh=await call('getDashboard'),changed=!state.data||payloadKey(fresh)!==payloadKey(state.data);state.data=fresh;
  if(changed)renderAll();else $('lastRefresh').textContent='Synced '+fresh.refreshedAt;
  if(!silent)notify('Watchlist refreshed.');
 }catch(e){
  $('lastRefresh').textContent='Refresh failed';
  if(!state.data){$('empty').hidden=false;$('empty').replaceChildren(el('strong','', 'Could not load the tracker'),el('div','',e.message));$('resultCount').textContent='No data loaded';}
  if(!silent||!state.data)notify(e.message,true);
 }finally{busy(false);}
}
function dealArea(d){return d.area||'Unclassified';}
function fillFilter(id,label,values){
 const select=$(id),old=select.value;select.replaceChildren(new Option(label,''));
 [...new Set(values.filter(Boolean))].sort().forEach(v=>select.add(new Option(v,v)));
 select.value=[...select.options].some(o=>o.value===old)?old:'';
}
function renderGeographyFilters(){
 const deals=state.data.deals;
 fillFilter('area','All areas',deals.map(dealArea));
 const area=$('area').value;
 fillFilter('city','All cities',deals.filter(d=>!area||dealArea(d)===area).map(d=>d.city));
}
function chooseArea(area){
 $('area').value=area;$('city').value='';
 renderGeographyFilters();renderRows();
}
function areaLabel(d){
 const b=el('button','area-label',dealArea(d));b.type='button';
 b.setAttribute('aria-label','Filter by area: '+dealArea(d));b.title='Show '+dealArea(d)+' properties in this view';
 b.addEventListener('click',()=>chooseArea(dealArea(d)));return b;
}
function renderFocus(){
 const node=$('decisionFocus'),top=state.tab==='section8'?null:groups().best[0],data=state.data;node.replaceChildren();node.hidden=!top;
 if(!top)return;
 const left=el('div'),copy=el('div','focus-copy'),button=el('button','btn primary','Analyze priority');
 left.append(el('div','focus-k','Last-ranked priority'),el('strong','focus-address',top.address));
 const source=top.ownerWorking?'Owner inputs changed; shortlist re-screen pending.':top.research?.risk||top.confidence||'Verify assumptions.';
 copy.append(el('strong','',top.ownerWorking?'Review saved rent and occupancy':text(top.research?.next||top.next)),el('span','',source+' · Best ranked '+text(data.rankedAt||'date not recorded')+' · Sheet sync is not a listing check.'));
 button.type='button';button.addEventListener('click',()=>openDetails(top.id));node.append(left,copy,button);
}
function payingLabel(d){
 if(d.section8View)return 'Voucher contract rent (stressed)';
 const count=d.residents;
 if(d.occupancyPolicy){if(!d.caretakerApplies)return 'Conventional rental';if(Number.isInteger(count))return count+' paying'+(d.caretaker?' + 1 caretaker':' · no live-in');}
 if(!Number.isInteger(count)||count<=0)return 'Paying capacity not established';
 const c=d.ownerWorking?null:d.researchHeadline?d.research?.caretaker:d.research?.primaryCase?.caretaker;
 return count+' modeled paying'+(c===1?' + caretaker':c===0?' · no live-in':'');
}

function renderAll(){
 const d=state.data,g=groups();
 renderPlan(d.deals);renderFocus();
 ['best','section8','motivated','pipeline','saved','archive'].forEach(k=>$('n'+k[0].toUpperCase()+k.slice(1)).textContent=g[k].length);
 $('lastRefresh').textContent='Synced '+d.refreshedAt;
 const log=d.lastLog;$('logDate').textContent=log?log.date+' · '+log.type:'No scan log yet';$('logResult').textContent=log?log.result:'—';$('logGaps').textContent=log?log.gaps:'';
 renderGeographyFilters();
 renderRows();
}
function statusSelect(d){
 const s=el('select','status-select');s.setAttribute('aria-label','My status for '+d.address);
 const opts=state.data.ownerStates.slice();if(!opts.includes(d.ownerStatus))opts.unshift(d.ownerStatus);
 opts.forEach(v=>s.add(new Option(v,v)));s.value=d.ownerStatus;s.disabled=state.busy;
 s.addEventListener('change',()=>changeStatus(d.id,(getDeal(d.id)||d).ownerStatus,s.value,s));return s;
}
const descriptions={best:'Best opportunities',section8:'Section 8 · conservative opportunities',motivated:'Motivated sellers',pipeline:'Deal pipeline',saved:'Saved properties',archive:'Archive'};
function glyph(kind){
 const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg'),p=document.createElementNS(ns,'path');
 svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('aria-hidden','true');
 const paths={heart:'M12 20.4 4.5 12.9C.1 8.5 6.3 2.3 10.7 6.7L12 8l1.3-1.3c4.4-4.4 10.6 1.8 6.2 6.2Z',house:'M3 10.5 12 3l9 7.5v10H3z M9 20.5v-7h6v7',bars:'M4 20V12h4v8M10 20V7h4v13M16 20V3h4v17M2 21h20',layers:'M12 3 2 8l10 5 10-5-10-5z M2 12l10 5 10-5M2 16l10 5 10-5',archive:'M3 4h18v5H3z M5 9v11h14V9M9 13h6',refresh:'M20 11a8 8 0 1 0-2 6M20 4v7h-7',sheet:'M4 3h16v18H4z M4 9h16M10 9v12M4 15h16',external:'M13 3h8v8M21 3l-11 11M10 3H3v18h18v-7',search:'M15.5 15.5 21 21M10 3a7 7 0 1 0 0 14 7 7 0 0 0 0-14Z',info:'M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20zM12 11v6M12 7v.2',cards:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',table:'M3 5h18M3 12h18M3 19h18M3 3v18M9 3v18',pin:'M12 22S4 13.8 4 9a8 8 0 1 1 16 0c0 4.8-8 13-8 13zM12 6a3 3 0 1 0 0 6 3 3 0 0 0 0-6z',arrow:'M4 12h15M13 6l6 6-6 6'};
 p.setAttribute('d',paths[kind]||paths.house);
 p.setAttribute('fill','none');p.setAttribute('stroke','currentColor');p.setAttribute('stroke-width','1.65');p.setAttribute('stroke-linecap','round');p.setAttribute('stroke-linejoin','round');svg.append(p);return svg;
}
function updateHeart(heart,d){
 const is=saved(d);heart.setAttribute('aria-label',(is?'Unsave ':'Save ')+d.address);heart.setAttribute('aria-pressed',String(is));heart.title=is?'Remove from Saved':'Save property';
}
function makeHeart(d,inline=false){
 const heart=el('button','heart'+(inline?' inline-heart':''));heart.type='button';heart.dataset.dealId=d.id;heart.append(glyph('heart'));updateHeart(heart,d);heart.disabled=state.busy;
 heart.addEventListener('click',()=>{const current=getDeal(d.id);if(current)changeFavorite(d.id,saved(current),!saved(current));});
 return heart;
}
function syncDetailHeart(id){
 const d=getDeal(id);if(!d||state.detailId!==id||!$('details').open)return;
 const button=$('detailBody').querySelector('.heart');if(button)updateHeart(button,d);
}
function imageSource(d){
 const v=d.photo||'';return safeUrl(v)&&/\.(?:jpe?g|png|webp|avif)(?:[?#].*)?$/i.test(v)?v:null;
}
// A direct, stored listing URL is the only external destination; no guessed search URL.
function listingLink(d,cls,label,aria){
 const url=safeUrl(d.url),node=el(url?'a':'button',cls,label);
 if(url){node.href=url;node.target='_blank';node.rel='noopener noreferrer';node.classList.add('listing-link');node.title='Open original listing in a new tab';if(aria)node.setAttribute('aria-label',aria+' (opens in a new tab)');}
 else{node.type='button';node.title='Listing link unavailable — open underwriting';node.setAttribute('aria-label',aria?'View underwriting for '+d.address:d.address);node.addEventListener('click',()=>openDetails(d.id));}
 return node;
}
function detailsButton(d,cls='btn small'){
 const b=el('button',cls,'Details');b.type='button';b.setAttribute('aria-label','Details for '+d.address);b.addEventListener('click',()=>openDetails(d.id));return b;
}

function makePhoto(d){
 const stage=el('div','photo-stage'),fallback=el('div','photo-fallback');fallback.append(glyph('house'),el('span','','Photo unavailable'));
 const url=imageSource(d);
 const missing=()=>{stage.classList.add('missing-photo');fallback.hidden=false;const img=stage.querySelector('img');if(img)img.remove();const credit=stage.querySelector('.photo-credit');if(credit)credit.remove();};
 stage.append(fallback);
 if(url){fallback.hidden=true;const img=el('img');img.alt='Listing photo of '+d.address;img.loading='lazy';img.decoding='async';img.referrerPolicy='no-referrer';img.addEventListener('error',missing,{once:true});img.src=url;stage.append(img,el('span','photo-credit','Listing photo'));}
 else missing();
 stage.append(listingLink(d,'photo-open','','Open listing for '+d.address));
 if(d.rank!==null&&d.rank!==undefined)stage.append(el('span','rank-tag','#'+d.rank+' · Scout'));
 stage.append(makeHeart(d));
 return stage;
}
function stat(label,value,negative=false){
 const div=el('div');div.append(el('div','return-label',label),el('div','return-value'+(negative?' negative':''),value));return div;
}
function conciseDecision(d){
 if(/^pass\b/i.test(d.decision||''))return /full.gut/i.test(d.decision)?'Pass · Full gut':'Pass';
 if(d.occupancyPolicy&&typeof d.cf==='number'&&!d.caretakerTargetsMet)return 'Below targets';
 if(d.gate==='BUY READY')return 'Buy ready';
 if(/execution.risk/i.test(d.decision||''))return 'Execution risk';
 if(/qualifies.at.ask/i.test(d.decision||''))return 'Meets modeled targets';
 if(/negotiation/i.test(d.decision||''))return 'Negotiation required';
 if(/near.target/i.test(d.decision||''))return 'Near targets';
 if(/below.target/i.test(d.decision||''))return 'Below targets';
 return d.decision?'Review':'Needs review';
}
function availabilityText(d){const value=(d.availability||'').trim();return !value||/^(unverified|unknown)$/i.test(value)?'Unverified':value==='Active'&&!d.checked?'Reported active':value;}
function availabilityClass(d){return (d.availability||'').toLowerCase()==='active'?' active':/unverified|unknown|reported/i.test(availabilityText(d))?' uncertain':'';}
function availabilityTitle(d){return 'Listing status: '+availabilityText(d)+(d.checked?' · Last status check: '+d.checked:' · Status check not recorded');}
function cocLabel(d){if(d.section8View)return 'Stressed CoC';return d.ownerWorking?(d.refi?'Working retained CoC':'Working CoC'):d.researchHeadline?'Scenario CoC':d.refi?'Post-refi CoC':'Est. CoC';}
function cocDisplay(d){return d.refi&&typeof d.cashRemaining==='number'&&d.cashRemaining<=0?'Recovered':pct(d.coc);}
function sellerSignals(d){const marker=' | Seller signals: ';const v=String(d.next||'').split(marker)[1];const a=Array.isArray(d.research?.signals)?d.research.signals.filter(x=>typeof x==='string'):[];if(v)a.push(...v.split(' | ')[0].split(', '));return [...new Set(a)].join(', ');}
function motivationLabel(d){const node=el('span','secondary','Seller signals: '+sellerSignals(d));node.title=sellerSignals(d);return node;}
function fundingLine(d){if(d.section8View)return d.funding;if(d.archived)return conciseDecision(d);if(d.occupancyPolicy&&typeof d.cf==='number'&&!d.caretakerTargetsMet)return 'Below targets at current occupancy';if(d.ownerWorking)return d.ownerInputError?'Owner inputs need review':d.rentInputBasis+' · re-screen pending';if(d.researchHeadline)return 'Conditional: '+(d.funding||'Research case');if(/^pass\b/i.test(d.decision||''))return conciseDecision(d);return d.strategyWarning?'Strategy review needed':d.strategyName?(d.strategyStatus==='research'?'Investigate: ':'Pursue: ')+d.strategyName:d.funding||conciseDecision(d);}
function section8Comparison(d){
 const r=d.section8,price=d.section8Case?.price??r.ask_basis,offers=(r.offer_cases||[]).filter(a=>a.price===price),atPrice=[...offers,...r.alternatives.filter(a=>a.price===price)];
 const cash=atPrice.find(a=>a.strategy==='all_cash'),refis=atPrice.filter(a=>a.strategy==='cash_brrrr'||a.strategy==='bridge_brrrr');
 const chosen=d.section8Case&&d.section8Case.strategy!=='all_cash'?d.section8Case:null;
 const refi=chosen||refis.slice().sort((a,b)=>Number(b.pass===true)-Number(a.pass===true)||Number(b.funding_verified===true)-Number(a.funding_verified===true)||(b.stress?.net_cf??-Infinity)-(a.stress?.net_cf??-Infinity)||(a.stress?.retained??Infinity)-(b.stress?.retained??Infinity))[0];
 const box=el('div','section8-comparison');box.style.cssText='border:1px solid #dfe5eb;border-radius:8px;padding:10px;display:grid;gap:10px';
 box.append(el('strong','','Cash vs BRRRR · '+money(price)),el('span','secondary','Expected / downside · estimates, not loan approval'));
 for(const [label,c] of [['All cash',cash],['BRRRR',refi]]){
  const row=el('div');row.style.cssText='display:grid;gap:4px';row.append(el('strong','',c?section8Label(c.strategy):label));
  if(!c?.expected||!c?.stress){row.append(el('span','secondary','Not underwritten at this price'));box.append(row);continue;}
  const a=c.expected,b=c.stress,why=[...(a.blockers||[]),...(b.blockers||[])];
  const isRefi=c.strategy!=='all_cash',gate=c.pass===true?'Modeled pass'+(isRefi&&!c.funding_verified?' · funding unverified':''):why.includes('below_lender_minimum')||why.includes('bridge_below_minimum')?'Blocked · below lender minimum':'Fails return, capital or other criteria';
  row.append(el('span','secondary',gate));
  const metrics=el('div');metrics.style.cssText='display:grid;grid-template-columns:1fr 1fr;gap:5px 8px;font-size:12px';
  for(const [k,v] of [['Net / mo',money(a.net_cf)+' / '+money(b.net_cf)],['Cash left',money(a.retained)+' / '+money(b.retained)],['Peak cash',money(a.peak_cash)+' / '+money(b.peak_cash)],['CoC',pct(a.coc)+' / '+pct(b.coc)]]){const x=el('div');x.append(el('div','secondary',k),el('strong','',v));metrics.append(x);}
  row.append(metrics);if(isRefi)row.append(el('span','secondary','Modeled exit loan: '+money(a.loan)+' / '+money(b.loan)));box.append(row);
 }return box;
}
function makeCard(d){
 const card=el('article','listing');card.append(makePhoto(d));const content=el('div','listing-content');
 const priceBlock=el('div','price-block'),price=el('div','price-line'),availability=el('div','listing-status'+availabilityClass(d),availabilityText(d));availability.title=availabilityTitle(d);price.append(el('div','ask-price',money(d.ask)),availability);priceBlock.append(price);
 const target=el('div','target-line',[d.section8View?'Max safe '+money(d.section8.max_safe_offer):d.target!==null&&d.target!==undefined&&d.target!==d.ask?'Target '+money(d.target):'',d.refi?'After refi: '+money(Math.max(0,d.cashRemaining))+' retained':''].filter(Boolean).join(' · '));target.title=target.textContent;priceBlock.append(target);content.append(priceBlock);
 const address=el('div','listing-address'),btn=listingLink(d,'address',d.address);const meta=el('div','listing-meta',[d.city+(d.zip?' '+d.zip:''),n(d.beds)+' bd',n(d.baths)+' ba'].join(' · '));meta.title=meta.textContent;address.append(areaLabel(d),btn,meta);if(sellerSignals(d)){meta.textContent+=' · Motivated';meta.title+=' · '+sellerSignals(d);}if(d.ownerWorking){meta.textContent+=' · Owner inputs';meta.title+=' · '+d.rentInputBasis;}else if(d.researchHeadline){meta.textContent+=' · Conditional';meta.title+=' · '+(d.research?.risk||'Unverified scenario');}const basis=el('div','listing-basis',payingLabel(d)+' · '+money(d.rent)+'/mo owner rent');basis.title=basis.textContent+' · '+d.rentInputBasis;address.append(basis);content.append(address);
 const returns=el('div','returns');returns.append(stat(d.section8View?'Stressed net / mo':d.ownerWorking?'Working net / mo':'Est. net / mo',money(d.cf),d.cf!==null&&d.cf<0),stat(cocLabel(d),cocDisplay(d),d.coc!==null&&d.coc<0));content.append(returns);
 const costs=el('div','cost-row');costs.append(stat(d.section8View?'Stressed peak cash':'Cash upfront',money(d.cash)),stat(d.section8View?'Stressed rehab':'Rehab',money(d.rehab)));content.append(costs);
 if(d.section8View)content.append(section8Comparison(d));
 const verdict=el('div','card-verdict'+(/^pass\b/i.test(d.decision||'')?' blocked':''),fundingLine(d));verdict.title=[fundingLine(d),d.research?.risk,d.confidence,d.refi?'Capital remaining after refi: '+money(Math.max(0,d.cashRemaining)):null].filter(Boolean).join(' · ');content.append(verdict);
 const cue=el('div','decision-cue'),cueText=d.ownerWorking?'Re-screen with saved rent and occupancy':text(d.research?.next||d.next),copy=el('span','decision-text',cueText);copy.id='decision-text-'+String(d.id);cue.append(el('strong','','Decision point'),copy);if(cueText!=='—'){const toggle=el('button','decision-toggle','Read more');toggle.type='button';toggle.setAttribute('aria-expanded','false');toggle.setAttribute('aria-controls',copy.id);toggle.setAttribute('aria-label','Read more about '+d.address);toggle.addEventListener('click',()=>{const expanded=cue.classList.toggle('is-expanded');toggle.textContent=expanded?'Show less':'Read more';toggle.setAttribute('aria-expanded',String(expanded));toggle.setAttribute('aria-label',(expanded?'Show less about ':'Read more about ')+d.address);});cue.append(toggle);}content.append(cue);
 const actions=el('div','card-actions'),details=detailsButton(d,'btn primary');details.append(glyph('arrow'));details.lastChild.style.width='15px';details.lastChild.style.height='15px';actions.append(statusSelect(d),details);content.append(actions);card.append(content);return card;
}
function tableThumbnail(d){
 const frame=el('div','table-photo-frame'),fallback=el('div','thumb-fallback');fallback.append(glyph('house'));fallback.setAttribute('role','img');fallback.setAttribute('aria-label','Photo unavailable');fallback.title='Photo unavailable';frame.append(fallback);
 const url=imageSource(d);
 if(url){const img=el('img','table-photo');img.alt='Listing photo of '+d.address;img.loading='lazy';img.decoding='async';img.referrerPolicy='no-referrer';fallback.hidden=true;img.addEventListener('error',()=>{img.remove();fallback.hidden=false;},{once:true});img.src=url;frame.append(img);}
 frame.append(listingLink(d,'photo-open','','Open listing for '+d.address));return frame;
}
function renderRows(){
 if(!state.data)return;
 const g=groups(),q=$('search').value.trim().toLowerCase(),area=$('area').value,city=$('city').value,rehab=$('rehab').value,cash=$('cash').value,minCf=$('minCf').value,motivation=$('motivation').value,sort=$('sort').value;
 $('sectionTitle').textContent=descriptions[state.tab];$('section8Controls').hidden=state.tab!=='section8';
 if(state.tab==='section8'){const records=state.data.deals.map(d=>d.section8).filter(r=>r&&r.current),all=state.data.deals.map(d=>d.section8).filter(Boolean),counts={};records.forEach(r=>counts[r.status]=(counts[r.status]||0)+1);$('section8Coverage').textContent='Current records: '+records.length+' · verified '+(counts.verified_model_pass||0)+' · modeled '+(counts.modeled_pass_needs_proof||0)+' · negotiation '+(counts.conditional_offer||0)+' · fail '+(counts.fails_stress||0)+' · needs research '+(counts.needs_evidence||0)+' · stale '+(all.length-records.length);
 const log=state.data.section8Log,shortStatus=String(log?.result||'').slice(0,180);$('section8LastScan').textContent=log?'Last scan: '+log.date+' — '+shortStatus+(String(log.result||'').length>180?'…':''):'No completed Section 8 coverage report.';
 $('section8Details').hidden=!log||!log.gaps;$('section8ScanDetails').textContent=log?(String(log.result||'')+'\n'+String(log.gaps||'')):'';
}
 let rows=g[state.tab].filter(d=>(!motivation||Boolean(sellerSignals(d)))&&(!q||[d.address,dealArea(d),d.city,d.zip,d.operator].join(' ').toLowerCase().includes(q))&&(!area||dealArea(d)===area)&&(!city||d.city===city)&&(!rehab||typeof d.rehab==='number'&&d.rehab<=Number(rehab))&&(!cash||typeof d.cash==='number'&&d.cash<=Number(cash))&&(!minCf||typeof d.cf==='number'&&d.cf>=Number(minCf)));
 if(state.tab==='section8'){const mode=$('section8Class').value;rows=rows.filter(d=>mode==='research'&&d.section8.alternatives.length>0||mode==='missing'&&d.section8.alternatives.length===0||mode==='all'||mode==='top'||mode==='negotiation'&&d.section8.negotiation||mode==='verified'&&d.section8.qualifies||mode==='passes'&&(d.section8.qualifies||d.section8.modeled));}
 if(sort==='rank'){rows.sort((a,b)=>(a.rank??9999)-(b.rank??9999)||(state.tab==='motivated'?(b.coc??-Infinity)-(a.coc??-Infinity):0));}else{const desc=sort==='cf'||sort==='coc';rows.sort((a,b)=>{const av=a[sort],bv=b[sort];if(av===null)return bv===null?0:1;if(bv===null)return -1;return desc?bv-av:av-bv;});}
 if(state.tab==='section8'&&$('section8Class').value==='top')rows=rows.slice(0,5);
 $('resultCount').textContent=state.tab==='section8'?rows.length+' shown · '+g.section8.length+' records in this view · '+state.data.deals.filter(d=>d.section8?.current).length+' current records':rows.length+' of '+g[state.tab].length+' properties';
 $('decisionFocus').hidden=state.tab==='section8'||!$('decisionFocus').childElementCount;
 const tbody=$('dealRows'),cards=$('dealCards');tbody.replaceChildren();cards.replaceChildren();
 const cardView=state.view==='cards',mapView=state.view==='map';cards.hidden=!cardView;$('tableView').hidden=state.view!=='table'||!rows.length;$('mapView').hidden=!mapView||!rows.length;
 if(mapView){if(rows.length)renderMap(rows);else leaveMap();}
 else {leaveMap();}
 if(cardView)rows.forEach(d=>cards.append(makeCard(d)));
 else if(!mapView)rows.forEach(d=>{
  const tr=el('tr');tr.append(el('td','rank',d.rank??'—'));
  const addr=el('td','address-cell'),btn=listingLink(d,'address',d.address);const title=el('div','table-title'),meta=el('div','secondary',d.city+' · '+n(d.beds)+' bd / '+n(d.baths)+' ba'),availability=el('div','secondary',availabilityText(d));meta.title=meta.textContent;availability.title=availabilityTitle(d);title.append(areaLabel(d),btn,meta,availability);if(sellerSignals(d))title.append(motivationLabel(d));const wrap=el('div','table-address');wrap.append(tableThumbnail(d),title,makeHeart(d,true));addr.append(wrap);tr.append(addr);
  const price=el('td','num',money(d.ask));if(d.target!==null&&d.target!==d.ask)price.append(el('div','secondary','Target '+money(d.target)));const capital=el('td','num',money(d.cash)),returnCell=el('td','num',cocDisplay(d));
  if(d.refi){capital.append(el('div','secondary','Retained '+money(Math.max(0,d.cashRemaining))));returnCell.append(el('div','secondary','Post-refi'));}
  tr.append(price,el('td','num',money(d.rehab)),capital,el('td','num cashflow'+(d.cf!==null&&d.cf<0?' negative':''),money(d.cf)),returnCell);
  const decision=el('td','verdict',fundingLine(d)||'Needs review');if(d.checked)decision.append(el('div','secondary','Checked '+d.checked));tr.append(decision);
  const own=el('td'),actions=el('div','table-actions');actions.append(statusSelect(d),detailsButton(d));own.append(actions);tr.append(own);tbody.append(tr);
 });
 const empty=$('empty');empty.hidden=rows.length>0;if(!rows.length)empty.replaceChildren(el('strong','',state.tab==='section8'?'No qualifying Section 8 opportunities in this view':'No matching properties'),el('div','',state.tab==='section8'?'No eligible opportunity matches the current filters. Incomplete or stale coverage does not establish that the market has no deals. Select Calculated research to inspect prior cases, or Missing evidence to see blockers. Failed cases are not offers.':'Reset filters or switch views.'));
}

const mapKey=d=>JSON.stringify([d.address||'',d.city||'',d.zip||'']);
const validPoint=p=>p&&typeof p.lat==='number'&&typeof p.lng==='number'&&Number.isFinite(p.lat)&&Number.isFinite(p.lng)&&p.lat>=41.7&&p.lat<=43.3&&p.lng>=-84.5&&p.lng<=-82.2;
const pointFor=d=>{const p=state.map.points.get(d.id);return p&&p.key===mapKey(d)?p.point:null;};
const knownLocation=d=>state.map.points.get(d.id)?.key===mapKey(d);
function world(p){const rad=Math.max(-85,Math.min(85,p.lat))*Math.PI/180;return{x:(p.lng+180)/360*256,y:(1-Math.log(Math.tan(rad)+1/Math.cos(rad))/Math.PI)/2*256};}
function fromWorld(p){return{lat:Math.atan(Math.sinh(Math.PI*(1-2*p.y/256)))*180/Math.PI,lng:p.x/256*360-180};}
function clampView(v){return{lat:Math.max(41.7,Math.min(43.3,v.lat)),lng:Math.max(-84.5,Math.min(-82.2,v.lng)),zoom:Math.max(8,Math.min(17,Math.round(v.zoom)))};}
function fitView(rows){const points=rows.map(pointFor).filter(validPoint);if(!points.length)return {...DEFAULT_VIEW};if(points.length===1)return {...points[0],zoom:13};const w=points.map(world),xs=w.map(p=>p.x),ys=w.map(p=>p.y),x0=Math.min(...xs),x1=Math.max(...xs),y0=Math.min(...ys),y1=Math.max(...ys);const z=Math.floor(Math.min(Math.log2((MAP_W-164)/Math.max(x1-x0,1e-8)),Math.log2((MAP_H-164)/Math.max(y1-y0,1e-8)),15));return clampView({...fromWorld({x:(x0+x1)/2,y:(y0+y1)/2}),zoom:z});}
function project(p,v){const a=world(p),b=world(v),scale=2**v.zoom;return{x:MAP_W/2+(a.x-b.x)*scale,y:MAP_H/2+(a.y-b.y)*scale};}
function within(p){return p.x>=12&&p.x<=MAP_W-12&&p.y>=36&&p.y<=MAP_H-34;}
function leaveMap(){const m=state.map;if(m.key!==null){m.key=null;m.generation++;m.request++;m.loading=false;m.drawing=false;}}
function mapStatus(){
 const m=state.map,mapped=m.rows.filter(d=>validPoint(pointFor(d))).length,known=m.rows.filter(knownLocation).length;
 $('mapCount').textContent=mapped+' of '+m.rows.length+' located';
 const status=m.error||m.baseError||(m.loading?'Matching addresses · '+known+' of '+m.rows.length:(mapped+' of '+m.rows.length+' locations matched'+(mapped<m.rows.length?' · '+(m.rows.length-mapped)+' unmapped':'')));
 $('mapStatus').textContent=status;
 $('mapRetry').hidden=!(m.error||m.baseError);
 const overlay=$('mapOverlay');overlay.hidden=!(m.loading||m.drawing||!m.base||m.error||m.baseError);
 overlay.textContent=m.error||m.baseError||(m.drawing?'Loading map…':m.loading?'Matching property addresses…':'Map unavailable');
 $('mapZoomIn').disabled=m.view.zoom>=17||!m.base;
 $('mapZoomOut').disabled=m.view.zoom<=8||!m.base;
}
function mapList(){
 const m=state.map,container=$('mapList'),scroll=container.scrollTop;container.replaceChildren();
 for(const d of m.rows){
  const item=el('article','map-item'+(m.selected===d.id?' selected':''));item.dataset.mapId=d.id;
  const thumb=tableThumbnail(d),title=el('div','table-title'),address=listingLink(d,'address',d.address);
  const meta=el('div','secondary',[d.city,n(d.beds)+' bd',n(d.baths)+' ba'].join(' · '));meta.title=meta.textContent;
  const availability=el('div','secondary',availabilityText(d));availability.title=availabilityTitle(d);title.append(areaLabel(d),address,meta,availability);if(sellerSignals(d))title.append(motivationLabel(d));if(d.strategyName)title.append(el('div','secondary',fundingLine(d)));item.append(thumb,title,makeHeart(d,true));
  const stats=el('div','map-inline-stats');[['Ask',money(d.ask)],['Est. net / mo',money(d.cf)],[cocLabel(d),cocDisplay(d)],['Upfront cash',money(d.cash)],['Rehab',money(d.rehab)]].forEach(([label,val],i)=>{if(i===0)return;const cell=el('div');cell.append(el('small','',label),el('strong',i===1||i===2?'key':'',val));stats.append(cell);});
  const controls=el('div','map-item-actions'),caption=el('span','location-status',money(d.ask)+' · '+d.ownerStatus+' · '+(validPoint(pointFor(d))?'Location matched':knownLocation(d)?'Unmapped':'Location pending'));
  const locate=el('button','btn small','Locate');locate.type='button';locate.setAttribute('aria-label','Show '+d.address+' on map');locate.setAttribute('aria-pressed',String(m.selected===d.id));locate.disabled=!validPoint(pointFor(d));locate.addEventListener('click',()=>selectMapDeal(d.id,false));const actions=el('div','map-action-buttons');actions.append(locate,detailsButton(d));controls.append(caption,actions);item.append(stats,controls);container.append(item);
 }
 container.scrollTop=scroll;
}
function renderPins(){
 const m=state.map,layer=$('mapPins');layer.replaceChildren();if(!m.base)return;
 const view=m.base.view,visible=m.rows.map(d=>({d,point:pointFor(d)})).filter(x=>validPoint(x.point)).map(x=>({...x,pos:project(x.point,view)})).filter(x=>within(x.pos));
 const bins=new Map();for(const x of visible){const key=x.d.id===m.selected||view.zoom>=14?'single:'+x.d.id:Math.floor(x.pos.x/54)+':'+Math.floor(x.pos.y/54);if(!bins.has(key))bins.set(key,[]);bins.get(key).push(x);}
 for(const members of bins.values()){
  const cluster=members.length>1,x=members.reduce((a,b)=>a+b.pos.x,0)/members.length,y=members.reduce((a,b)=>a+b.pos.y,0)/members.length,d=members[0].d;
  const cls=cluster?' cluster':d.id===m.selected?' selected':d.archived?' archived':(d.availability||'').toLowerCase()==='active'?'':' uncertain';
  const button=el('button','map-pin'+cls,cluster?String(members.length):(d.rank?'#'+d.rank+' · ':'')+(typeof d.cf==='number'?money(d.cf)+'/mo':'Property'));
  button.type='button';button.style.left=(x/MAP_W*100)+'%';button.style.top=(y/MAP_H*100)+'%';
  button.setAttribute('aria-label',cluster?members.length+' nearby properties; zoom in':'Select '+d.address+' on map');button.title=cluster?'Zoom into '+members.length+' properties':d.address+' · '+availabilityText(d);if(!cluster)button.setAttribute('aria-pressed',String(m.selected===d.id));
  button.addEventListener('click',()=>{if(cluster){m.touched=true;drawMap(clampView({lat:members.reduce((a,b)=>a+b.point.lat,0)/members.length,lng:members.reduce((a,b)=>a+b.point.lng,0)/members.length,zoom:view.zoom+2}));}else selectMapDeal(d.id,true);});layer.append(button);
 }
}
function selectMapDeal(id,fromPin){
 const m=state.map,d=m.rows.find(x=>x.id===id);if(!d)return;
 m.selected=id;mapList();renderPins();const item=[...$('mapList').children].find(x=>x.dataset.mapId===id);
 if(fromPin&&item)item.scrollIntoView({block:'nearest',behavior:'instant'});
 if(!fromPin){const point=pointFor(d);if(validPoint(point)&&(!m.base||!within(project(point,m.base.view)))){m.touched=true;drawMap(clampView({...point,zoom:m.view.zoom}));}}
}
async function drawMap(view){
 const m=state.map;if(state.view!=='map'||m.key===null)return;
 view=clampView(view);m.view=view;const generation=m.generation,seq=++m.request;m.drawing=true;m.baseError='';mapStatus();
 try{
  const res=await call('getDashboard',{op:'map',view});
  if(m.generation!==generation||m.request!==seq||state.view!=='map')return;
  if(res?.width!==MAP_W||res?.height!==MAP_H||typeof res.base64!=='string'||!/^iVBORw0KGgo[A-Za-z0-9+/=]+$/.test(res.base64)||res.base64.length>2500000)throw new Error('Map image unavailable. Retry or use Cards/Table.');
  const image=$('mapImage');
  // Load and decode before moving pins; an old response never shifts a newer view.
  const source='data:image/png;base64,'+res.base64,decoded=new Image();decoded.src=source;await decoded.decode();
  if(m.generation!==generation||m.request!==seq||state.view!=='map')return;
  if(decoded.naturalWidth!==MAP_W||decoded.naturalHeight!==MAP_H)throw new Error('Unexpected basemap size. Retry map.');
  m.base={view};image.src=source;image.hidden=false;renderPins();
 }catch(e){if(m.generation===generation&&m.request===seq)m.baseError=e.message||'Map unavailable.';}
 finally{if(m.generation===generation&&m.request===seq){m.drawing=false;mapStatus();}}
}
async function matchLocations(generation){
 const m=state.map,remaining=m.rows.filter(d=>!knownLocation(d));m.loading=remaining.length>0;m.error='';mapStatus();
 try{
  if(!remaining.length){await drawMap(fitView(m.rows));return;}
  for(let i=0;i<remaining.length;i+=12){
   if(m.generation!==generation||state.view!=='map')return;
   const batch=remaining.slice(i,i+12),res=await call('getDashboard',{op:'locations',ids:batch.map(d=>d.id)});
   if(m.generation!==generation||state.view!=='map')return;
   if(!Array.isArray(res?.locations)||res.locations.length!==batch.length)throw new Error('Map connection unavailable. Reload the dashboard or retry.');
   for(const d of batch){
    const matches=res.locations.filter(p=>p.id===d.id&&p.key===mapKey(d));
    if(matches.length!==1||matches[0].point!==null&&!validPoint(matches[0].point))throw new Error('Map address response could not be matched. Refresh and retry.');
    m.points.set(d.id,{key:mapKey(d),point:matches[0].point});
   }
   mapList();mapStatus();renderPins();
   if(i===0&&remaining.length>12&&!m.touched)await drawMap(fitView(m.rows));
  }
  if(m.generation===generation&&state.view==='map'&&!m.touched)await drawMap(fitView(m.rows));
 }catch(e){if(m.generation===generation){m.error=e.message||'Location lookup unavailable.';if(!m.base)await drawMap(fitView(m.rows));}}
 finally{if(m.generation===generation){m.loading=false;mapList();mapStatus();renderPins();}}
}
function renderMap(rows){
 const m=state.map,key=JSON.stringify(rows.map(d=>[d.id,mapKey(d)]).sort((a,b)=>a[0].localeCompare(b[0])));
 m.rows=rows;
 if(!rows.some(d=>d.id===m.selected))m.selected=null;
 if(m.key!==key){m.generation++;m.request++;m.key=key;m.base=null;m.drawing=false;m.error='';m.baseError='';m.touched=false;m.view={...DEFAULT_VIEW};$('mapImage').hidden=true;$('mapImage').removeAttribute('src');$('mapPins').replaceChildren();mapList();matchLocations(m.generation);}
 else{mapList();renderPins();mapStatus();}
}
function panMap(dx,dy){const m=state.map,v=m.view,b=world(v),factor=2**v.zoom;m.touched=true;drawMap(clampView({...fromWorld({x:b.x+dx/factor,y:b.y+dy/factor}),zoom:v.zoom}));}
function zoomMap(delta){const m=state.map;m.touched=true;drawMap({...m.view,zoom:m.view.zoom+delta});}
$('mapFit').addEventListener('click',()=>{state.map.touched=true;drawMap(fitView(state.map.rows));});
$('mapZoomIn').addEventListener('click',()=>zoomMap(1));$('mapZoomOut').addEventListener('click',()=>zoomMap(-1));
$('mapRetry').addEventListener('click',()=>{const m=state.map;m.generation++;m.request++;m.touched=false;m.drawing=false;matchLocations(m.generation);});
let drag=null;const mapCanvas=$('mapCanvas');
mapCanvas.addEventListener('pointerdown',e=>{if(e.button!==0||e.target.closest('button')||!state.map.base)return;drag={x:e.clientX,y:e.clientY,id:e.pointerId};mapCanvas.setPointerCapture(e.pointerId);mapCanvas.classList.add('dragging');});
mapCanvas.addEventListener('pointerup',e=>{if(!drag||drag.id!==e.pointerId)return;const b=mapCanvas.getBoundingClientRect(),dx=(drag.x-e.clientX)*MAP_W/b.width,dy=(drag.y-e.clientY)*MAP_H/b.height;drag=null;mapCanvas.classList.remove('dragging');if(Math.abs(dx)+Math.abs(dy)>5)panMap(dx,dy);});
mapCanvas.addEventListener('pointercancel',()=>{drag=null;mapCanvas.classList.remove('dragging');});
mapCanvas.addEventListener('keydown',e=>{if(e.target!==mapCanvas||!state.map.base)return;const moves={ArrowLeft:[-90,0],ArrowRight:[90,0],ArrowUp:[0,-90],ArrowDown:[0,90]};if(moves[e.key]){e.preventDefault();panMap(...moves[e.key]);}else if(e.key==='+'||e.key==='='){e.preventDefault();zoomMap(1);}else if(e.key==='-'){e.preventDefault();zoomMap(-1);}});

async function changeFavorite(id,expected,next){
 if(state.busy||expected===next)return;
 busy(true);
 try{
  const res=await call('setDealStatus',id,expected,next,'favorite'),d=getDeal(id);
  if(!d||res.id!==id||res.saved!==next)throw new Error('Saved state could not be confirmed. Refresh and retry.');
  d.saved=res.saved;renderAll();syncDetailHeart(id);notify(res.saved?'Property saved.':'Property removed from Saved.');
 }catch(e){
  notify(e.message,true);
  try{state.data=await call('getDashboard');renderAll();syncDetailHeart(id);}catch(ignore){}
 }finally{busy(false);}
}
async function changeStatus(id,expected,next,control){
 if(state.busy){control.value=expected;return;}if(expected===next)return;
 busy(true);try{const res=await call('setDealStatus',id,expected,next);const d=getDeal(id);if(d){d.ownerStatus=res.status;d.archived=['Pass','Closed','Owned'].includes(res.status)||['sold','off market','withdrawn','expired','owned','pending','under contract'].includes((d.availability||'').toLowerCase())||/^pass\b/i.test(d.decision)||/^pass\b/i.test(d.stage);}notify('Saved: '+res.status);state.data=await call('getDashboard');renderAll();if(state.detailId===id&&$('details').open){const selected=$('detailBody').querySelector('.status-select');if(selected)selected.value=res.status;syncDetailHeart(id);}}catch(e){control.value=expected;notify(e.message,true);try{state.data=await call('getDashboard');renderAll();}catch(ignore){}}finally{busy(false);}
}
function factGroup(facts){const dl=el('dl','facts');facts.forEach(([label,value])=>{const div=el('div');div.append(el('dt','',label),el('dd','',value));dl.append(div);});return dl;}
function section(title){const s=el('section','section');s.append(el('h3','',title));return s;}
async function openDetails(id){
 if(state.busy)return;state.detailId=id;state.noteDraft=null;const seq=++state.detailSeq,d=getDeal(id);$('detailTitle').textContent=d?d.address:'Deal details';$('detailKicker').textContent='Property review';$('detailBody').replaceChildren(el('p','secondary','Loading underwriting…'));if(!$('details').open)$('details').showModal();
 try{const data=await call('getDealDetails',id);if(seq!==state.detailSeq||!$('details').open)return;renderDetails(data);}catch(e){if(seq===state.detailSeq)$('detailBody').replaceChildren(el('p','',e.message));}
}

function strategyTable(rows,extended,selectedId){
 const wrap=el('div','table-frame'),t=el('table','scenario-table'),head=el('thead'),hr=el('tr');
 const labels=extended?['Strategy','Upfront','Retained','Net / mo','CoC','First year','Selection']:['Scenario','Price','Rehab','Cash','Net / mo','CoC','Selection'];
 labels.forEach((k,i)=>{const th=el('th',i>0&&i<6?'num':'',k);th.scope='col';hr.append(th);});head.append(hr);const tb=el('tbody');
 rows.forEach(x=>{
  const chosen=extended&&x.strategyId===selectedId;
  const tr=el('tr',chosen?'selected-strategy':(x.selection==='HISTORICAL'||x.pursuit==='HISTORICAL')?'history':'');
  const title=el('td','scenario-name',x.name||'Scenario');
  if(extended)title.append(el('div','secondary',money(x.price)+' price · '+money(x.rehab)+' rehab'));
  if(x.reason)title.append(el('div','secondary',x.reason));
  if(extended){
   const disclosure=el('details','strategy-evidence'),summary=el('summary','','Inputs & evidence');disclosure.append(summary);
   const facts=[['Owner rent',money(x.rent)],['Taxes / yr',money(x.taxes)],['Insurance / yr',money(x.insurance)],['Other / mo',money(x.other)],['Reserve',pct(x.reserve)],['Closing + hold',money(x.closing)],['Acquisition loan',money(x.loan)],['Debt / mo',money(x.debt)],['Rate / term',pct(x.rate)+' / '+n(x.term)+' yr'],['Upfront CoC',pct(x.coc)],['Analyzed',x.analysisDate]];
   if(x.type==='brrrr'||x.type==='cash_to_refi')facts.push(['ARV',money(x.arv)],['Exit loan',money(x.exitLoan)],['Bridge payoff',money(x.payoff)],['Refi fees',money(x.refiFees)],['Cash before refi',money(x.beforeRefi)],['Net refi proceeds',money(x.proceeds)],['Excess recovery',money(Math.max(0,-x.remaining))]);
   disclosure.append(factGroup(facts),el('p','secondary',text(x.basis)),el('p','secondary',text(x.evidence)));title.append(disclosure);
   const retained=x.remaining>0?money(x.remaining):'$0',isRefi=x.type==='brrrr'||x.type==='cash_to_refi';
   const ret=isRefi&&x.remaining<=0?'Full recovery':pct(isRefi?x.retainedCoc:x.coc);
   tr.append(title,el('td','num',money(x.cash)),el('td','num',retained),el('td','num',money(x.cf)),el('td','num',ret),el('td','num',pct(x.firstYear)),el('td','',chosen?(x.strategyFeasibility==='research'?'Investigate':'Pursue'):x.pursuit==='HISTORICAL'?'Historical':x.strategyFeasibility==='research'?'Conditional':'Compare'));
  }else tr.append(title,el('td','num',money(x.price)),el('td','num',money(x.rehab)),el('td','num',money(x.cash)),el('td','num',money(x.cf)),el('td','num',pct(x.coc)),el('td','',text(x.selection)));
  tb.append(tr);
 });t.append(head,tb);wrap.append(t);return wrap;
}
function renderStrategySection(data){
 const sc=section('Investment strategies'),comparison=data.comparison;
 if(comparison?.error)sc.append(el('p','secondary',comparison.error+'. The current card uses legacy purchase estimates.'));
 if(comparison?.current?.length){
  sc.append(el('p','secondary','Pursuit is a research recommendation, not financing approval. Refi returns use retained capital; upfront cash remains the conservative liquidity requirement.'),strategyTable(comparison.current,true,data.deal.strategyId));
  if(!comparison.current.some(x=>x.type==='brrrr'||x.type==='cash_to_refi'))sc.append(el('p','secondary','Refinance not modeled: supply supported acquisition, ARV and exit terms.'));
  sc.append(el('p','secondary','Seller financing, subject-to or partnerships require actual terms and a compatible financial model.'));
  if(comparison.history?.length||data.scenarios.length){
   const previous=el('details','strategy-history');previous.append(el('summary','','Previous and legacy financing cases'));
   if(data.scenarios.length)previous.append(strategyTable(data.scenarios,false,null));
   if(comparison.history?.length)previous.append(strategyTable(comparison.history,true,null));
   sc.append(previous);
  }
 }else{
  if(data.scenarios.length)sc.append(strategyTable(data.scenarios,false,null));
  else sc.append(el('p','secondary','No stored financing scenario yet.'));
  if(comparison?.history?.length)sc.append(el('p','secondary','Historical strategy comparisons'),strategyTable(comparison.history,true,null));
 }
 return sc;
}


function decisionScenarioTable(rows){
 const wrap=el('div','table-frame'),t=el('table','scenario-table'),h=el('thead'),hr=el('tr');
 ['Case','Price','Owner rent','Cash','Net / mo','CoC'].forEach(x=>hr.append(el('th','',x)));h.append(hr);t.append(h);const b=el('tbody');
 rows.forEach(([name,i])=>{const a=decisionMath(i);if(!a)return;const r=el('tr');[name,money(i.price),money(i.rent),money(a.cash),money(a.net),pct(a.coc)].forEach(x=>r.append(el('td','',x)));b.append(r);});
 t.append(b);wrap.append(t);return wrap;
}
function decisionFields(form,defs,initial,onChange){
 const controls={};
 defs.forEach(([key,label,scale])=>{
  const w=el('label','field'),name=el('span','',label),inp=el('input');inp.type='number';inp.min='0';inp.step=scale===100?'0.1':key.toLowerCase().includes('term')?'1':'100';
  inp.value=typeof initial[key]==='number'?String(Math.round(initial[key]*scale*100)/100):'';inp.setAttribute('aria-label',label);w.append(name,inp);form.append(w);controls[key]={inp,scale};inp.addEventListener('input',onChange);
 });
 return ()=>Object.fromEntries(Object.entries(controls).map(([k,{inp,scale}])=>[k,inp.value.trim()===''?null:Number(inp.value)/scale]));
}
function decisionCalculator(start,funding){
 const section=el('details','section decision-calculator');section.append(el('summary','','Interactive underwriting calculator'),el('p','secondary','What-if only; no saved assumptions, offers or lender approvals change. Taxes and insurance stay fixed unless edited.'));
 const form=el('div','decision-fields'),out=el('div','decision-output'),exit=el('details','section');exit.append(el('summary','','BRRRR / refinance sensitivity'),el('p','secondary','Set supported ARV, exit loan terms, fees and existing payoff. No approval, appraisal or cash-out seasoning is assumed.'));
 const ef=el('div','decision-fields'),eo=el('div','decision-output');
 let read,readExit;
 function update(){
  const i={...start,...read()},a=decisionMath(i);out.replaceChildren();eo.replaceChildren();
  if(!a){out.append(el('p','secondary','Enter all purchase and expense inputs to calculate.'));return;}
  out.append(factGroup([['Upfront cash',money(a.cash)],['Monthly P&I',money(a.debt)],['Net / month',money(a.net)],['CoC',pct(a.coc)],['Pre-debt yield',pct(a.preDebtYield)]]));
  out.append(el('p','secondary',a.loan>0&&a.loan<75000?'Loan below $75k standard DSCR minimum; separate lender or seller mortgage required.':'Illustrative financing; check lender and operator terms.'));
  const labels=el('div','table-frame'),table=el('table','scenario-table'),head=el('tr');['Threshold','Max price at this rent','Min rent at this price'].forEach(x=>head.append(el('th','',x)));table.append(head);
  a.thresholds.forEach(t=>{const r=el('tr');r.append(el('td','',t.label+' ('+money(t.cf)+' / '+pct(t.coc)+')'),el('td','',t.price===null?'Not attainable / unbounded':money(t.price)),el('td','',money(t.rent)));table.append(r);});labels.append(table);out.append(labels,el('p','secondary','Mathematical ceilings only; fixed costs and financing assumed. No implied seller acceptance or lender eligibility.'));
  const x=refinanceMath({...i,...readExit()});if(!x){eo.append(el('p','secondary','Enter all refinance inputs.'));return;}
  eo.append(factGroup([['Exit loan',money(x.exitLoan)],['Net proceeds after fees/payoff',money(x.proceeds)],['Capital retained',money(Math.max(0,x.remaining))],['Excess cash recovered',money(Math.max(0,-x.remaining))],['Post-refi net / month',money(x.net)],['Retained CoC',x.coc===null?'N/A — full recovery':pct(x.coc)]]),el('p','secondary','Upfront cash is not the same as retained capital. Any additional carry, draw timing, fees or exit shortfall must be funded.'));
 }
 const defs=[['price','Purchase price',1],['rent','Owner rent / mo',1],['rehab','Rehab & setup',1],['closing','Closing + hold',1],['ltv','Loan-to-price %',100],['rate','Interest %',100],['term','Amortization years',1],['taxes','Taxes / year',1],['insurance','Insurance / year',1],['other','Other costs / mo',1],['reserve','Reserve %',100]];
 read=decisionFields(form,defs,start,update);
 readExit=decisionFields(ef,[['arv','ARV',1],['exitLtv','Exit LTV %',100],['exitRate','Exit interest %',100],['exitTerm','Exit amortization years',1],['refiFees','Refinance fees',1],['payoff','Acquisition loan payoff',1]],{arv:start.arv,exitLtv:.75,exitRate:.075,exitTerm:30,refiFees:null,payoff:decisionMath(start)?.loan},update);
 exit.append(ef,eo);section.append(form,out,exit);update();return section;
}
function renderOwnerInputs(data){
 const d=data.deal,o=d.ownerInputs,node=section('Rent & paying residents');
 if(!d.ownerInputsEnabled){node.append(el('p','secondary','Persistent owner inputs are not installed. Use the what-if calculator below.'));return node;}
 if(d.archived){node.append(el('p','secondary','Archived property; owner inputs retained.'));return node;}
 const form=el('div','decision-fields'),make=(title,control)=>{const label=el('label','field');label.append(el('span','',title),control);control.setAttribute('aria-label',title);form.append(label);return control;};
 const mode=make('Rent basis',el('select')),rent=make('Owner rent override / mo',el('input')),paying=make(d.occupancyPolicy?'Total resident slots (incl. caretaker)':'Paying residents override',el('input')),source=make('Source / operator / date',el('input'));
 [['auto','Calculated rent'],['operator_quote','Operator quote'],['owner_estimate','My estimate'],['signed_lease','Signed lease']].forEach(([v,t])=>mode.add(new Option(t,v)));
 mode.value=o&&!o.invalid?o.mode:(d.occupancyPolicy&&typeof d.legacyFixedRent==='number'?'owner_estimate':'auto');rent.type='number';rent.min='0';rent.max='1000000';rent.step='0.01';rent.placeholder='Blank = calculated';rent.value=o&&!o.invalid&&typeof o.amount==='number'?String(o.amount):(!o&&d.occupancyPolicy&&typeof d.legacyFixedRent==='number'?String(d.legacyFixedRent):'');
 paying.type='number';paying.min='1';paying.max='100';paying.step='1';
 paying.placeholder=typeof (d.occupancyPolicy?d.modelCapacity:d.modelPaying)==='number'?String(d.occupancyPolicy?d.modelCapacity:d.modelPaying):'Use model count';
 paying.value=d.occupancyPolicy?(Number.isInteger(d.capacityInput)?String(d.capacityInput):''):(o&&!o.invalid&&Number.isInteger(o.paying)?String(o.paying):'');
 const caretaker=el('input');caretaker.type='checkbox';caretaker.checked=d.occupancyPolicy&&d.caretakerApplies&&d.caretaker;
 if(d.occupancyPolicy&&d.caretakerApplies){const toggle=el('label','field caretaker-toggle');toggle.style.cssText='display:flex;align-items:center;gap:10px;flex-direction:row;justify-content:space-between';caretaker.style.cssText='width:20px;height:20px;accent-color:var(--green);flex:none';toggle.append(el('span','','Live-in caretaker'),caretaker);caretaker.setAttribute('aria-label','Live-in caretaker');form.append(toggle);}
 if(d.occupancyPolicy&&!d.caretakerApplies){paying.disabled=true;caretaker.checked=false;}
 source.maxLength=1000;source.placeholder='e.g. Brandon text, Nov 27';source.value=o&&!o.invalid?o.source:(!o&&d.occupancyPolicy&&typeof d.legacyFixedRent==='number'?'Existing fixed owner rent; retained from master':'');
 const preview=el('p','secondary'),buttons=el('div','owner-input-actions'),save=el('button','btn primary','Save inputs'),reset=el('button','btn','Use calculated rent');save.type=reset.type='button';
 const slots=()=>paying.value.trim()===''?(d.occupancyPolicy?d.modelCapacity:d.modelPaying):Number(paying.value);
 const count=()=>Number.isInteger(slots())?Math.max(0,slots()-Number(d.occupancyPolicy&&caretaker.checked)):null;
 const calc=()=>{const n=count(),rate=data.facts.gross,share=data.facts.share;return Number.isInteger(n)&&n>=0&&typeof rate==='number'&&typeof share==='number'?n*rate*share:null;};
 function redraw(){rent.disabled=mode.value==='auto';preview.textContent=(d.occupancyPolicy&&d.caretakerApplies&&count()!==null?count()+' paying'+(caretaker.checked?' + 1 caretaker':' · no live-in')+' · ':'')+'Calculated owner rent: '+money(calc())+'/mo. '+(mode.value==='auto'||rent.value.trim()===''?'This is the normal model.':'Fixed owner rent stays unchanged; confirm the quote applies to this occupancy.');}
 function payload(){const auto=mode.value==='auto'||rent.value.trim()==='',v={mode:auto?'auto':mode.value,amount:auto?null:Number(rent.value),paying:paying.value.trim()===''?null:Number(paying.value),source:auto?'':source.value};if(d.occupancyPolicy){v.paying=!auto&&o&&!o.invalid&&o.mode===v.mode&&o.amount===v.amount&&o.source===v.source?o.paying:(Number.isInteger(count())&&count()>0?count():null);v.capacity=d.caretakerApplies&&paying.value.trim()!==''?Number(paying.value):null;v.caretaker=Boolean(d.caretakerApplies&&caretaker.checked);v.occupancyExpected={capacity:d.capacityInput,caretaker:d.caretakerInput};}return v;}
 async function persist(forceAuto){
  if(state.busy)return;
  if(state.noteDraft&&state.noteDraft.element.value!==state.noteDraft.original){notify('Save your note before changing underwriting inputs.',true);return;}
  if(forceAuto){mode.value='auto';rent.value='';source.value='';redraw();}
  const next=payload();save.disabled=reset.disabled=true;busy(true);
  try{
   await call('setDealStatus',d.id,data.ownerInputsRaw||'',next,'underwriting');
   state.data=await call('getDashboard');renderAll();const fresh=await call('getDealDetails',d.id);
   if(state.detailId===d.id&&$('details').open)renderDetails(fresh);
   notify('Inputs saved. Working returns refreshed; shortlist re-screen pending.');
  }catch(e){notify(e.message,true);}
  finally{save.disabled=reset.disabled=false;busy(false);}
 }
 mode.addEventListener('change',redraw);rent.addEventListener('input',redraw);paying.addEventListener('input',redraw);caretaker.addEventListener('change',redraw);save.addEventListener('click',()=>persist(false));reset.addEventListener('click',()=>persist(true));buttons.append(save,reset);
 node.append(el('p','secondary',d.occupancyPolicy?'One live-in caretaker is assumed by default. Total slots includes the caretaker; uncheck only if the operator confirms no live-in is needed. A fixed owner-rent quote is not reduced again. These inputs persist.':'Use calculated rent when no specific quote is available. Save a property-specific owner rent when the operator gives you a number. These inputs persist; the what-if calculator does not.'),form,preview,buttons);
 if(o&&!o.invalid){node.append(el('p','secondary','Saved: '+d.rentInputBasis+' · '+text(o.updated_at.slice(0,10))+(o.source?' · '+o.source:'')));if(Array.isArray(o.history)&&o.history.length){const h=el('details','strategy-history');h.append(el('summary','','Prior inputs'));for(const prior of o.history.slice().reverse())h.append(el('p','secondary',text(prior.updated_at?.slice(0,10))+' · '+text(prior.mode)+' · '+(prior.amount===null?'Calculated':money(prior.amount))+' · '+text(prior.source)));node.append(h);}}
 if(d.publishedEstimate){node.append(factGroup([['Last published rent',money(d.publishedEstimate.rent)],['Working owner rent',money(d.rent)],['Last published net / mo',money(d.publishedEstimate.cf)],['Working net / mo',money(d.cf)]]),el('p','secondary','The displayed working case is not a new validated shortlist ranking. Original published numbers remain intact.'));}
 if(d.ownerInputError||d.ownerInputWarning)node.append(el('p','secondary',d.ownerInputError||d.ownerInputWarning));
 redraw();return node;
}

function renderDecisionSection(data){
 const d=data.deal,f=data.facts,o=d.research,base=d.decisionInputs||{price:d.ask,rehab:d.rehab,closing:f.closing,rent:d.rent,taxes:f.taxes,insurance:f.insurance,other:f.other,reserve:f.reserve,ltv:f.ltv,rate:f.rate,term:30};
 const c=d.researchCase,proposal=d.ownerCase?.inputs||(d.occupancyPolicy?{...base,rent:d.rent}:c?.inputs||base),sc=section('Decision brief');
 if(o){sc.append(el('p','verdict',text(o.next)),el('p','secondary',text(o.risk)),el('p','secondary','Research '+text(o.date)+' · '+text(o.basis)));
  if(o.listing)sc.append(el('p','secondary',o.listing));
  if(sellerSignals(d))sc.append(el('p','secondary','Seller signals: '+sellerSignals(d)));
  if(typeof o.paying==='number')sc.append(factGroup([['Paying residents in research',n(o.paying)],['Live-in caretaker',typeof o.caretaker==='number'?n(o.caretaker):'Not established']]));
  if(o.source&&safeUrl(o.source)){const a=el('a','btn small','Research source');a.href=safeUrl(o.source);a.target='_blank';a.rel='noopener noreferrer';sc.append(a);}
 }else sc.append(el('p','secondary','No property-specific decision research yet. Standard room count and terms are hypotheses, not operator commitments.'));
 const rows=[['At asking / stored rent',base]];
 if(typeof base.rent==='number'&&typeof f.gross==='number'&&typeof f.share==='number'&&typeof d.beds==='number'&&d.beds>1&&typeof d.decisionInputs?.rent==='number'&&Math.abs(base.rent-d.beds*f.gross*f.share)<1)rows.push(['One fewer paying resident',{...base,rent:Math.max(0,base.rent-f.gross*f.share)}]);
 if(c){rows.push([d.occupancyPolicy?'Prior research scenario (original assumptions)':'Recent scout research case',c.inputs]);if(typeof o.rent==='number')rows.push(['Research rent at asking',{...c.inputs,price:d.ask}]);}if(d.ownerCase?.inputs)rows.push([d.occupancyPolicy?'Current occupancy / rent case':'Saved owner working case',d.ownerCase.inputs]);
 if(decisionMath(proposal)){rows.push(['All cash, same terms',{...proposal,ltv:0,rate:0}]);if(d.ask>=93750||proposal.price>=93750)rows.push(['80% DSCR illustration',{...proposal,ltv:.8,rate:.075}]);}
 sc.append(decisionScenarioTable(rows));
 const a=decisionMath(proposal);
 if(a)sc.append(factGroup([['Rent for minimum targets',money(a.thresholds[0].rent)],['Max mathematical price',money(a.thresholds[0].price)],['Strong price ceiling',money(a.thresholds[1].price)],['Home-run price ceiling',money(a.thresholds[2].price)]]),el('p','secondary','Thresholds hold all costs and terms fixed. A mathematical price is not an offer recommendation.'));
 if(o?.arv||base.arv)sc.append(factGroup([['ARV (estimate)',money(o?.arv||base.arv)],['ARV range',o?.arvLow&&o?.arvHigh?money(o.arvLow)+' – '+money(o.arvHigh):'Not established'],['ARV basis',text(o?.arvBasis||'Stored estimate; verify comps')]]));
 else sc.append(el('p','secondary','ARV not established; do not assume cash-out value.'));
 if(o?.next&&!d.archived){const msg='Hi Mike, can you look into '+d.address+'? '+o.next+(d.url?' '+d.url:'');const b=el('button','btn small','Copy agent instructions');b.type='button';b.addEventListener('click',async()=>{try{await navigator.clipboard.writeText(msg);notify('Copied draft.');}catch(e){notify('Clipboard blocked; select the draft below.',true);draft.open=true;}});const draft=el('details','strategy-history');draft.append(el('summary','','Agent draft (not sent)'),el('p','',msg));sc.append(b,draft);}
 sc.append(decisionCalculator(proposal,d.funding));return sc;
}
function renderAlternativeSection(d){
 const sc=section('Compare with saved alternatives'),others=state.data?.deals?.filter(x=>x.id!==d.id&&!x.archived&&saved(x)&&typeof x.cash==='number'&&x.cash>0&&typeof x.cf==='number')||[];
 if(!others.length){sc.append(el('p','secondary','Save other properties to compare capital efficiency.'));return sc;}
 const wrap=el('div','table-frame'),t=el('table','scenario-table'),hr=el('tr');['Property','Upfront','Net / mo','Net per $10k cash'].forEach(x=>hr.append(el('th','',x)));t.append(hr);
 [d,...others.sort((a,b)=>b.cf/b.cash-a.cf/a.cash).slice(0,5)].forEach(x=>{const r=el('tr');[x.address,money(x.cash),money(x.cf),typeof x.cash==='number'&&x.cash>0&&typeof x.cf==='number'?money(x.cf/x.cash*10000):'—'].forEach(z=>r.append(el('td','',z)));t.append(r);});
 wrap.append(t);sc.append(wrap,el('p','secondary','Uses each property’s displayed scenario and peak cash. Conditional returns and capacity require confirmation. Not a recommendation to deploy capital.' ));return sc;
}

function renderSection8Details(d){
 const r=d.section8,sc=section('Section 8 · expected and combined downside');
 if(!r){sc.append(el('p','secondary','No canonical Section 8 underwriting result yet.'));return sc;}
 sc.append(el('p','secondary',r.status.replaceAll('_',' ')+' · '+r.as_of+(r.current?'':' · stale or unavailable')+' · modeled maximum offer '+money(r.max_safe_offer)));
 if(r.blockers.length)sc.append(el('p','secondary','Open evidence: '+r.blockers.join(', ')));
 const wrap=el('div','table-frame'),t=el('table','scenario-table'),h=el('tr');
 ['Strategy / price','Case','Net/mo','CoC','Peak cash','Retained','Loan','Rehab','Rent','Months'].forEach(k=>h.append(el('th','',k)));t.append(h);
 [...r.alternatives,...(r.offer_cases||[]).filter(a=>a.price!==r.ask_basis)].forEach(a=>[['Expected',a.expected],['Downside',a.stress]].forEach(([label,x])=>{
  if(!x)return;const tr=el('tr');
  [section8Label(a.strategy)+' '+money(a.price)+(a===r.winner?' · selected':''),label+(x.pass?' · pass':' · fail'),money(x.net_cf),x.retained<=0?'Recovered':pct(x.coc),money(x.peak_cash),money(Math.max(0,x.retained)),money(x.loan),money(x.rehab),money(x.rent),n(x.months)].forEach(v=>tr.append(el('td','',v)));t.append(tr);
 }));
 if(r.alternatives.length){wrap.append(t);sc.append(wrap);}
 if(r.inputs){const dl=el('dl','evidence');Object.entries(r.inputs).forEach(([k,v])=>{dl.append(el('dt','',k.replaceAll('_',' ')),el('dd','',typeof v==='object'?JSON.stringify(v):String(v)));});sc.append(dl);}
 sc.append(el('p','secondary','No automatic offer or guarantee. Confirm actual loan eligibility, portfolio liquidity, legal use, title and scope. All-cash uses total invested cash; BRRRR uses unrecovered capital.'));
 return sc;
}
function renderDetails(data){
 const d=data.deal,f=data.facts,body=$('detailBody');body.replaceChildren();$('detailTitle').textContent=d.address;$('detailKicker').textContent=[dealArea(d),d.city,d.zip,d.rank?'Scout rank '+d.rank:'Property review'].filter(Boolean).join(' / ');
 const actions=el('div','detail-actions'),lab=el('label','','My status');const s=statusSelect(d);s.id='detailStatus';lab.htmlFor=s.id;actions.append(lab,s,makeHeart(d,true));const url=safeUrl(d.url);if(url){const a=el('a','btn small','Open listing ↗');a.href=url;a.target='_blank';a.rel='noopener noreferrer';actions.append(a);}body.append(actions);
 const media=el('div','detail-media'),fallback=el('div','photo-fallback');fallback.append(glyph('house'),el('span','','Photo unavailable'));media.append(fallback);const primaryPhoto=imageSource(d);if(primaryPhoto){const img=el('img','detail-photo');img.alt='Listing photo of '+d.address;img.referrerPolicy='no-referrer';fallback.hidden=true;img.addEventListener('error',()=>{img.remove();fallback.hidden=false;},{once:true});img.src=primaryPhoto;media.append(img);}body.append(media);
 if(d.strategyName||d.researchHeadline)body.append(el('p','strategy-title',fundingLine(d)));
 const stats=el('div','detail-stats');[['Est. net / month',money(d.cf)],[cocLabel(d),cocDisplay(d)],['Cash upfront',money(d.cash)],['Rehab',money(d.rehab)]].forEach(([k,v])=>{const x=el('div');x.append(el('div','k',k),el('div','v',v));stats.append(x);});body.append(stats);
 if(d.refi)body.append(el('p','secondary','Capital remaining after refi: '+money(Math.max(0,d.cashRemaining))+' · Upfront CoC: '+pct(d.upfrontCoc)+(d.cashRemaining<0?' · Excess recovery: '+money(-d.cashRemaining):'')));
 body.append(el('p','verdict',text(d.confidence)),el('p','secondary','Availability: '+text(d.availability)+' · Last status check: '+text(d.checked)+' · Buy-ready gate: '+text(d.gate)));
 const next=el('div','next-move');next.append(el('h3','','Next move'),el('p','',d.ownerWorking?'Re-screen with saved owner inputs; prior scout action: '+text(d.research?.next||d.next):text(d.research?.next||d.next)));body.append(next);
 if(state.tab==='section8'||d.section8)body.append(renderSection8Details(d));
 body.append(renderOwnerInputs(data),renderDecisionSection(data),renderStrategySection(data),renderAlternativeSection(d));
 const facts=section('Underwriting inputs');facts.append(el('p','secondary','Base purchase inputs below; selected financing scenarios may differ.'),factGroup([['Asking',money(d.ask)],['Recommended price',money(d.target)],['Bedrooms / baths',n(d.beds)+' / '+n(d.baths)],['Paying residents (displayed case)',n(d.residents)],['Owner rent (recommended)',money(d.rent)],['Gross / resident',money(f.gross)],['Owner share',pct(f.share)],['Closing + hold',money(f.closing)],['Total project cost',money(f.total)],['Taxes / year',money(f.taxes)],['Insurance / year',money(f.insurance)],['Other owner costs / mo',money(f.other)],['Reserve',pct(f.reserve)],['Purchase LTV',pct(f.ltv)],['Interest rate',pct(f.rate)],['Loan',money(f.loan)],['Debt / month',money(f.debt)],['Funding',text(d.funding)]]));body.append(facts);
 const ev=section('Evidence & open risks'),dl=el('dl','evidence'),labels={notes:'Scout notes',why:'Funding rationale',alternative:'Alternative',killer:'Deal killer',ask:'Ask evidence',rehab:'Rehab source',rent:'Rent source',photoReview:'Photo review',rentEvidence:'Rent evidence',seller:'Seller terms',rehabEvidence:'Rehab evidence',funding:'Funding evidence',legal:'Legal capacity'};Object.entries(data.evidence).forEach(([key,val])=>{if(val){const row=el('div');row.append(el('dt','',labels[key]||key),el('dd','',val));dl.append(row);}});if(dl.children.length)ev.append(dl);else ev.append(el('p','secondary','Evidence not yet recorded.'));body.append(ev);
 const notes=section('My note');notes.classList.add('note-area');const ta=el('textarea');ta.id='ownerNote';ta.setAttribute('aria-label','My note for '+d.address);ta.maxLength=4000;ta.placeholder='Questions to ask, an offer to consider, or your own assessment.';ta.value=data.ownerNote||'';state.noteDraft={id:d.id,original:ta.value,element:ta};const nr=el('div','note-actions'),help=el('span','',"Saved in the sheet's owner-status cell note; visible to people with sheet access."),save=el('button','btn primary note-save','Save note');save.type='button';save.disabled=state.busy;save.addEventListener('click',async()=>{if(state.busy)return;busy(true);try{const res=await call('saveDealNote',d.id,state.noteDraft.original,ta.value);state.noteDraft.original=res.note;notify('Note saved.');}catch(e){notify(e.message,true);}finally{busy(false);}});nr.append(help,save);notes.append(ta,nr);body.append(notes);
}
function closeDetails(){if(state.busy){notify('Wait for the current save to finish.');return;}const draft=state.noteDraft;if(draft&&draft.element.value!==draft.original&&!confirm('Discard the unsaved note?'))return;$('details').close();}
$('closeDetails').addEventListener('click',closeDetails);$('details').addEventListener('cancel',e=>{e.preventDefault();closeDetails();});$('details').addEventListener('close',()=>{state.detailId=null;state.noteDraft=null;state.detailSeq++;});
$('refresh').addEventListener('click',()=>load());$('clearFilters').addEventListener('click',()=>{['search','area','city','rehab','cash','minCf','motivation'].forEach(x=>$(x).value='');$('sort').value='rank';if(state.data)renderGeographyFilters();renderRows();});
$('section8Class').addEventListener('change',renderRows);
$('tabs').addEventListener('click',e=>{const b=e.target.closest('[data-tab]');if(!b||!state.data)return;state.tab=b.dataset.tab;if(state.tab==='section8'){['search','area','city','rehab','cash','minCf','motivation'].forEach(x=>$(x).value='');$('sort').value='rank';$('section8Class').value='top';}document.querySelectorAll('[data-tab]').forEach(x=>x.setAttribute('aria-pressed',String(x===b)));renderRows();});
$('planSaved').addEventListener('click',()=>{if(state.data)document.querySelector('[data-tab=saved]').click();});
$('area').addEventListener('change',()=>{if(state.data)renderGeographyFilters();renderRows();});$('search').addEventListener('input',renderRows);['city','rehab','cash','minCf','motivation','sort'].forEach(x=>$(x).addEventListener('change',renderRows));
$('viewToggle').addEventListener('click',e=>{const b=e.target.closest('[data-view]');if(!b)return;state.view=b.dataset.view;document.querySelectorAll('[data-view]').forEach(x=>x.setAttribute('aria-pressed',String(x===b)));renderRows();});
document.querySelectorAll('[data-glyph]').forEach(node=>node.append(glyph(node.dataset.glyph)));
function autoRefresh(){if(document.visibilityState!=='visible'||state.busy||$('details').open||['INPUT','SELECT','TEXTAREA','BUTTON'].includes(document.activeElement?.tagName))return;load(true);}
setInterval(autoRefresh,60000);
document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='visible')autoRefresh();});
load(true);
})();
</script></body></html>`;
