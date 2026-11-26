/**
 * Farhaven Acquisitions | single-file Google Apps Script web app.
 * Deploy as the accessing user, access Only myself. No external data services.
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
  return HtmlService.createHtmlOutput(APP_HTML).setTitle('Farhaven | Acquisitions')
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
function context_() {
  const book=SpreadsheetApp.openById(MASTER_ID);
  const deals=sheet_(book,'Deals'), best=sheet_(book,'BEST OPPORTUNITIES');
  const dv=values_(deals,71), bv=best.getRange(4,1,147,16).getValues();
  header_(dv[0],SCHEMA.deals,'Deals');header_(bv[0],SCHEMA.best,'BEST OPPORTUNITIES');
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
  return {book:book,deals:deals,best:best,dealMap:dealMap,bestMap:bestMap,bestIds:bestIds};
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
function rowModel_(c,id) {
  const r=c.dealMap[id].values, pos=c.bestIds.indexOf(id);
  const decision=str_(r[49]), availability=str_(r[11]), owner=currentStatus_(c,id);
  const archived=CLOSED_PUBLIC.includes(availability.toLowerCase()) || ['Pass','Closed','Owned'].includes(owner) || /^pass\b/i.test(decision) || /^pass\b/i.test(str_(r[12]));
  return {
    id:id,address:str_(r[1]),city:str_(r[2]),zip:str_(r[4]),beds:num_(r[6]),baths:num_(r[7]),residents:num_(r[8]),
    operator:str_(r[10]||r[9]),availability:availability,stage:str_(r[12]),decision:decision,ownerStatus:owner,saved:favorite_(c,id),
    ask:num_(r[13]),target:num_(r[57]),rehab:num_(r[15]),cash:num_(r[51]),cf:num_(r[52]),coc:num_(r[53]),rent:num_(r[58]),
    funding:str_(r[48]),confidence:str_(r[38]),lastSeen:str_(r[39]),checked:str_(r[40]),next:str_(r[41]),url:str_(r[42]),
    rank:pos<0?null:pos+1,archived:archived,gate:str_(r[65]),photo:photoUrl_(r[43])
  };
}
function dashboard_(c) {
  const deals=Object.keys(c.dealMap).map(function(id){return rowModel_(c,id);});
  const log=values_(sheet_(c.book,'Scan Log'),12);
  header_(log[0],SCHEMA.log,'Scan Log');
  const logs=log.slice(1).filter(function(r){return r[0];});
  const last=logs.length?logs[logs.length-1]:null;
  return {deals:deals,bestIds:c.bestIds,ownerStates:OWNER_STATES.slice(),
    guidance:str_(c.best.getRange('A2').getValue()),
    lastLog:last?{date:str_(last[0]),type:str_(last[1]),result:str_(last[2]),gaps:str_(last[11])}:null,
    refreshedAt:Utilities.formatDate(new Date(),'America/Detroit','MMM d, h:mm a')+' ET',
    sheetUrl:'https://docs.google.com/spreadsheets/d/'+MASTER_ID+'/edit'
  };
}
function getDashboard() { requireOwner_();return dashboard_(context_()); }
function getDealDetails(id) {
  requireOwner_();
  const c=context_(), entry=entry_(c,id),r=entry.values;
  const f=values_(sheet_(c.book,'Financing Options'),23);header_(f[0],SCHEMA.finance,'Financing Options');
  const scenarios=f.slice(1).filter(function(x){return str_(x[0])===id;}).map(function(x){
    return {name:str_(x[2]),price:num_(x[3]),rehab:num_(x[4]),closing:num_(x[5]),rent:num_(x[6]),taxes:num_(x[7]),insurance:num_(x[8]),other:num_(x[9]),reserve:num_(x[10]),ltv:num_(x[11]),rate:num_(x[12]),loan:num_(x[13]),cash:num_(x[14]),debt:num_(x[15]),cf:num_(x[16]),coc:num_(x[17]),feasibility:str_(x[18]),confidence:str_(x[19]),selection:str_(x[20]),reason:str_(x[21]),evidence:str_(x[22])};
  });
  const order=function(s){return s.selection==='RECOMMENDED'?0:s.selection==='HISTORICAL'?2:1;};
  scenarios.sort(function(a,b){return order(a)-order(b);});
  return {deal:rowModel_(c,id),ownerNote:str_(c.deals.getRange(entry.row,70).getNote()),
    facts:{total:num_(r[32]),taxes:num_(r[21]),insurance:num_(r[22]),other:num_(r[23]),reserve:num_(r[24]),ltv:num_(r[25]),rate:num_(r[26]),loan:num_(r[27]),debt:num_(r[29]),gross:num_(r[17]),share:num_(r[18]),closing:num_(r[16])},
    evidence:{notes:str_(r[47]),why:str_(r[50]),alternative:str_(r[55]),killer:str_(r[56]),ask:str_(r[44]),rehab:str_(r[45]),rent:str_(r[46]),photoReview:str_(r[60]),rentEvidence:str_(r[61]),seller:str_(r[62]),rehabEvidence:str_(r[63]),funding:str_(r[64]),legal:str_(r[66])},
    scenarios:scenarios};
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
:root{color-scheme:light;--canvas:#f5f7f5;--paper:#fff;--ink:#192b26;--muted:#53655e;--pine:#174e41;--pine-dark:#123b32;--line:#d5dfda;--soft:#eaf2ed;--warn:#884b24;--warn-bg:#fbf3e6;--sans:"Aptos","Segoe UI",Arial,sans-serif;--serif:Georgia,"Times New Roman",serif;--radius:7px}
*{box-sizing:border-box}body{margin:0;background:var(--canvas);color:var(--ink);font:14px/1.55 var(--sans);-webkit-font-smoothing:antialiased}a{color:var(--pine);text-underline-offset:3px}button,input,select,textarea{font:inherit;color:inherit}button,select,a{touch-action:manipulation}button{cursor:pointer}button:disabled,select:disabled{cursor:wait;opacity:.62}button:focus-visible,a:focus-visible,input:focus-visible,select:focus-visible,textarea:focus-visible{outline:3px solid #388c70;outline-offset:3px}
header{background:var(--pine-dark);color:white;padding:0 32px}.mast{max-width:1370px;margin:auto;min-height:65px;display:flex;align-items:center;gap:18px;justify-content:space-between}.brand{display:flex;align-items:center;gap:14px;font-size:14px;font-weight:750;letter-spacing:.21em}.brand small{font:400 12px var(--sans);letter-spacing:0;color:#c7dcd4;border-left:1px solid #597a6f;padding-left:14px}.mast-tools{display:flex;align-items:center;gap:17px}.mast-tools a{color:#e0eee8;text-decoration:none;font-size:13px}.mast-tools a:hover{text-decoration:underline}
main{max-width:1370px;padding:40px 32px 50px;margin:0 auto}.hero{display:grid;grid-template-columns:minmax(0,1fr) minmax(300px,440px);gap:32px;align-items:end;padding-bottom:28px;border-bottom:1px solid var(--line)}.eyebrow{margin:0 0 12px;text-transform:uppercase;letter-spacing:.15em;font-weight:750;font-size:11px;color:var(--pine)}h1,h2,h3,p{margin:0}h1{font:400 49px/1.06 var(--serif);letter-spacing:-.045em}h2{font:400 31px/1.17 var(--serif);letter-spacing:-.025em}h3{font-size:15px;line-height:1.3}p{max-width:72ch}.intro{color:var(--muted);max-width:57ch;margin-top:13px;font-size:15px}.hero-aside{border-left:1px solid var(--line);padding-left:24px}.hero-aside .label{color:var(--muted);font-size:12px}.hero-aside .large{font-size:37px;font-weight:700;letter-spacing:-.055em;font-variant-numeric:tabular-nums;line-height:1.12;color:var(--pine)}.hero-aside .small{margin-top:6px;color:var(--muted);font-size:12px}.metrics{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));padding:22px 0;gap:0;border-bottom:1px solid var(--line)}.metric{padding:1px 24px;border-left:1px solid var(--line)}.metric:first-child{border-left:0;padding-left:0}.metric:last-child{padding-right:0}.metric .k{font-size:12px;color:var(--muted)}.metric .v{font-size:29px;font-weight:690;font-variant-numeric:tabular-nums;letter-spacing:-.04em;margin-top:2px;line-height:1.2}.metric .sub{font-size:11px;color:var(--muted);margin-top:5px}.guidance{margin-top:20px;padding:11px 14px;background:var(--warn-bg);border:1px solid #e7d5bd;border-radius:var(--radius);color:var(--warn);font-size:13px}.guidance strong{font-weight:700}.toolbar{display:flex;align-items:center;justify-content:space-between;gap:18px;margin-top:34px}.toolbar .heading p{font-size:13px;color:var(--muted);margin-top:5px}.tabs{display:flex;gap:20px;border-bottom:1px solid var(--line);margin-top:16px;overflow:auto}.tab{background:transparent;border:0;border-bottom:2px solid transparent;padding:13px 0 11px;color:var(--muted);white-space:nowrap;font-weight:600}.tab[aria-pressed=true]{border-bottom-color:var(--pine);color:var(--pine)}.tab .count{font-size:11px;color:var(--muted);margin-left:5px;font-variant-numeric:tabular-nums}
.filters{display:flex;align-items:end;gap:12px;flex-wrap:wrap;margin:18px 0 13px}.field{display:flex;flex-direction:column;gap:5px;min-width:120px}.field label{font-size:11px;color:var(--muted);font-weight:650}.field.search{flex:1;min-width:200px}.field input,.field select,.status-select,textarea{border:1px solid #b8c8bf;border-radius:var(--radius);background:var(--paper);padding:10px 11px;min-height:42px;max-width:100%}.field select{padding-right:26px}.field input::placeholder{color:#65776e}.btn{display:inline-flex;align-items:center;justify-content:center;gap:8px;min-height:42px;border:1px solid #b8c8bf;background:var(--paper);border-radius:var(--radius);padding:8px 13px;font-weight:600;white-space:nowrap}.btn:hover{background:var(--soft)}.btn.primary{border-color:var(--pine);background:var(--pine);color:white}.btn.primary:hover{background:var(--pine-dark)}.btn.on-dark{border-color:#78978b;color:white;background:transparent}.btn.on-dark:hover{background:#2d584c}.btn.small{min-height:38px;padding:6px 10px;font-size:12px}.btn.link{background:transparent;border-color:transparent;color:var(--pine);padding:6px 0}.btn.link:hover{text-decoration:underline}.results-line{display:flex;justify-content:space-between;gap:15px;align-items:center;color:var(--muted);font-size:12px;margin:8px 0}
.table-frame{background:var(--paper);border:1px solid var(--line);border-radius:var(--radius);overflow:auto}.table-frame:focus{outline:2px solid var(--pine);outline-offset:2px}table{border-collapse:collapse;width:100%;min-width:985px;font-variant-numeric:tabular-nums;text-align:left}thead th{padding:12px 13px;background:#e9efeb;color:#40544b;font-size:11px;line-height:1.3;letter-spacing:.035em;font-weight:700;white-space:nowrap}tbody td{padding:15px 13px;border-top:1px solid #e4eae6;vertical-align:middle;font-size:13px}tbody tr:hover{background:#f4f8f5}.num{text-align:right;white-space:nowrap}.rank{color:var(--muted);font-size:12px;width:36px;text-align:center}.address-cell{min-width:205px;max-width:275px}.address{border:0;padding:0;text-align:left;background:none;font-weight:720;font-size:15px;color:var(--ink);line-height:1.25}.address:hover{color:var(--pine);text-decoration:underline}.secondary{color:var(--muted);font-size:12px;margin-top:4px;line-height:1.4}.verdict{font-size:11px;color:var(--warn);line-height:1.35;max-width:160px}.status-select{width:126px;padding:7px 8px;min-height:39px;font-size:12px}.cashflow{color:var(--pine);font-size:17px;font-weight:720;letter-spacing:-.02em}.negative{color:#9d3c32}.empty{padding:36px 25px;text-align:center;color:var(--muted)}.empty strong{display:block;color:var(--ink);font-size:17px;margin-bottom:6px}.foot{border-top:1px solid var(--line);margin-top:35px;padding-top:22px;display:grid;grid-template-columns:minmax(180px,260px) 1fr;gap:22px}.foot h3{font-weight:700}.foot p{color:var(--muted);font-size:12px;margin-top:6px}.log-result{font-weight:650}.toast{position:fixed;bottom:22px;right:22px;max-width:min(450px,calc(100% - 44px));background:var(--pine-dark);color:white;padding:14px 17px;border-radius:var(--radius);box-shadow:0 5px 18px #16342b22;z-index:9}.toast.error{background:#873d31}.hidden,[hidden]{display:none!important}.loading{opacity:.65}
dialog{border:0;border-radius:var(--radius);padding:0;width:min(880px,calc(100% - 32px));max-height:90vh;color:var(--ink);background:var(--paper);box-shadow:0 18px 75px #0c251c35}dialog::backdrop{background:#152b23a6}.detail-head{position:sticky;top:0;background:var(--paper);border-bottom:1px solid var(--line);padding:23px 28px;z-index:1;display:flex;justify-content:space-between;align-items:start;gap:16px}.detail-head h2{margin-top:5px}.detail-body{padding:24px 28px 30px}.detail-actions{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:20px}.detail-actions label{font-size:12px;color:var(--muted)}.detail-actions .status-select{width:auto}.detail-stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:18px;border-block:1px solid var(--line);padding:16px 0;margin-bottom:20px}.detail-stats .v{font-weight:700;font-size:24px;font-variant-numeric:tabular-nums;letter-spacing:-.04em}.detail-stats .k{font-size:11px;color:var(--muted)}.section{margin-top:25px;padding-top:22px;border-top:1px solid var(--line)}.section h3{margin-bottom:10px}.next-move{background:var(--soft);padding:15px 17px;border-radius:var(--radius);margin-top:14px}.next-move p{margin-top:6px}.facts{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px 20px;margin:0}.facts div{border-bottom:1px solid #e5ebe7;padding:6px 0}.facts dt{color:var(--muted);font-size:11px}.facts dd{margin:2px 0 0;font-weight:650;font-variant-numeric:tabular-nums}.evidence{margin:0}.evidence div{display:grid;grid-template-columns:145px 1fr;gap:12px;border-bottom:1px solid #e5ebe7;padding:9px 0}.evidence dt{font-weight:650;font-size:12px}.evidence dd{margin:0;color:var(--muted);font-size:12px;overflow-wrap:anywhere;white-space:pre-wrap}.scenario-table{min-width:705px}.scenario-table td{font-size:12px;padding:10px}.scenario-table th{padding:10px}.scenario-name{font-weight:650;min-width:185px}.history{color:var(--muted)}.note-area textarea{width:100%;resize:vertical;min-height:95px;line-height:1.5}.note-actions{display:flex;align-items:center;justify-content:space-between;gap:15px;margin-top:8px}.note-actions span{color:var(--muted);font-size:12px}.sr-only{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}
@media(max-width:850px){header{padding:0 18px}main{padding:28px 18px 35px}.hero{grid-template-columns:1fr;gap:18px}.hero-aside{border-left:0;padding-left:0}.hero h1{font-size:39px}.metrics{grid-template-columns:repeat(2,minmax(0,1fr));row-gap:20px}.metric:nth-child(3){border-left:0;padding-left:0}.metric{padding:0 15px}.metric .v{font-size:25px}.toolbar{margin-top:26px;align-items:start}.field.search{flex:1 1 100%}.field{flex:1;min-width:125px}.foot{grid-template-columns:1fr}.mast-tools{gap:9px}.brand small{display:none}.detail-head,.detail-body{padding:19px}.detail-stats{grid-template-columns:repeat(2,minmax(0,1fr))}.facts{grid-template-columns:repeat(2,minmax(0,1fr))}.evidence div{grid-template-columns:1fr;gap:3px}.tabs{gap:20px}}
@media(max-width:420px){.mast{min-height:61px}.brand{font-size:12px;letter-spacing:.13em}.mast-tools a{display:none}.hero h1{font-size:36px}.hero-aside .large{font-size:32px}h2{font-size:27px}.toolbar{display:block}.toolbar>.btn{margin-top:12px}.filters{gap:9px}.field{min-width:0;flex:1 1 44%}.detail-head h2{font-size:24px}.detail-head .btn{padding:7px 9px}.toast{right:12px;bottom:12px}}
@media(prefers-reduced-motion:reduce){*,*::before,*::after{scroll-behavior:auto!important;transition:none!important}}

/* V2: listing-first acquisition workspace */
:root{--canvas:#f5f7f6;--paper:#fff;--ink:#172a24;--muted:#5a6962;--pine:#17604c;--pine-dark:#173b32;--line:#dce4df;--soft:#edf5f0;--warn:#85451f;--warn-bg:#fff5e9;--radius:10px;--sans:"Inter","Segoe UI",Arial,sans-serif}
body{font-size:14px;line-height:1.45}
header{position:sticky;top:0;z-index:5;padding:0 30px;box-shadow:0 1px 0 #0b3027;background:var(--pine-dark)}
.mast{min-height:58px;max-width:1500px}.brand{font-size:13px;letter-spacing:.15em}.brand small{font-size:12px}
main{max-width:1500px;padding:22px 30px 36px}
.topline{display:flex;align-items:center;justify-content:space-between;gap:16px;margin-bottom:14px}
h1{font:750 27px/1.2 var(--sans);letter-spacing:-.045em}h2{font:710 20px/1.25 var(--sans);letter-spacing:-.025em}
.top-actions{display:flex;align-items:center;gap:10px;color:var(--muted);font-size:11px;white-space:nowrap}
.metrics{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:0;padding:10px 0 12px;border:1px solid var(--line);background:var(--paper);border-radius:var(--radius);margin-bottom:13px}
.metric{padding:1px 17px}.metric:first-child{padding-left:17px}.metric:last-child{padding-right:17px}.metric .v{font-size:24px;line-height:1.15;margin:3px 0 0}.metric .k{font-size:11px;font-weight:650}.metric .sub{font-size:11px;margin:3px 0 0}.metric-return .v{color:var(--pine)}
.guidance{margin:0 0 13px;padding:9px 12px;font-size:12px;border-color:#e8d8c4}
.tabs{margin:0;gap:24px}.tab{padding:10px 0 9px;font-size:13px}.tab .count{font-size:12px;background:#e9eeea;padding:2px 6px;border-radius:5px}.tab[aria-pressed=true] .count{background:#dbece3;color:var(--pine)}
.filters{margin:12px 0 10px;gap:9px;display:grid;grid-template-columns:minmax(180px,2fr) repeat(5,minmax(112px,1fr)) auto;align-items:end}
.field{min-width:0;gap:4px}.field.search{min-width:0}.field label{font-size:10px;letter-spacing:.01em}.field input,.field select{min-height:38px;padding:8px 10px;font-size:12px;width:100%;border-color:#c9d5cc;border-radius:6px}
.field select{padding-right:24px}.filters .btn{min-height:38px;font-size:12px;padding:7px 12px}.btn{border-radius:7px}.btn.small{min-height:34px}
.results-line{margin:15px 0 11px;align-items:center}.results-title{display:flex;align-items:baseline;gap:10px;flex-wrap:wrap}.results-title h2{color:var(--ink);font-size:20px}.results-title span{font-size:12px}
.view-toggle{display:flex;background:white;border:1px solid #c9d5cc;border-radius:7px;overflow:hidden;flex-shrink:0}
.view-toggle button{background:transparent;border:0;padding:6px 12px;min-height:33px;color:var(--muted);font-size:12px;font-weight:650}.view-toggle button+button{border-left:1px solid #c9d5cc}.view-toggle button[aria-pressed=true]{background:#e5f0e9;color:var(--pine)}
.listing-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px;align-items:stretch}
.listing{min-width:0;border:1px solid var(--line);border-radius:var(--radius);overflow:hidden;background:#fff;display:flex;flex-direction:column;box-shadow:0 2px 4px #1e3f2510}
.listing:hover{border-color:#aabdb0;box-shadow:0 4px 12px #1e3f2516}.photo-stage{position:relative;background:#e4ece7;height:clamp(150px,15vw,200px);flex:none;overflow:hidden}.photo-stage.missing-photo{background:#e7eee9}
.photo-stage img{position:absolute;inset:0;display:block;width:100%;height:100%;object-fit:cover}.photo-fallback{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:6px;color:#71857a;background:repeating-linear-gradient(125deg,#e7eee9,#e7eee9 18px,#eaf0ec 18px,#eaf0ec 36px);font-size:11px}.photo-fallback svg{width:32px;height:32px;opacity:.75}
.photo-open{border:0;position:absolute;inset:0;width:100%;height:100%;background:transparent;cursor:pointer;z-index:1}.rank-tag{position:absolute;z-index:2;top:11px;left:11px;padding:4px 8px;background:#fff;color:var(--ink);font-size:11px;font-weight:750;border-radius:5px;box-shadow:0 1px 4px #173b3233;pointer-events:none}
.heart{position:absolute;z-index:3;top:9px;right:9px;display:grid;place-items:center;width:38px;height:38px;min-width:38px;border-radius:50%;background:#fff;border:1px solid #c7d4cc;color:var(--pine);box-shadow:0 2px 8px #173b3222}.heart svg{height:20px;width:20px;stroke:currentColor;stroke-width:1.8;stroke-linejoin:round}.heart svg path{fill:none}.heart[aria-pressed=true]{color:#d72b45;background:#fff;border-color:#e4b2bb}.heart[aria-pressed=true] svg path{fill:currentColor;stroke:currentColor}.heart:hover{background:#f3f6f4}.heart[aria-pressed=true]:hover{background:#fff0f2}.heart:disabled{opacity:.75}.heart.inline-heart{position:static;flex-shrink:0;box-shadow:none;min-width:38px}.table-address .inline-heart{width:34px;height:34px;min-width:34px}
.photo-credit{position:absolute;bottom:8px;right:10px;color:#fff;background:#172a24b8;font-size:10px;padding:3px 6px;border-radius:4px;z-index:2;pointer-events:none}
.listing-content{display:grid;flex:1;grid-template-rows:46px 40px 58px 48px 16px 36px;padding:13px 15px 12px;gap:7px;min-width:0}.price-block{display:grid;grid-template-rows:29px 15px;gap:2px;min-width:0}.listing-address{min-width:0;display:flex;flex-direction:column;justify-content:start;gap:2px}.listing-address .address,.listing-meta,.listing-status,.target-line,.card-verdict{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0}.listing-address .address{max-width:100%;width:fit-content}.listing-status{max-width:48%}.price-line{display:flex;align-items:center;justify-content:space-between;gap:10px}.ask-price{font-size:24px;font-weight:770;letter-spacing:-.045em;line-height:1.15;font-variant-numeric:tabular-nums}.listing-status{font-size:11px;font-weight:650;color:var(--warn);text-align:right}.listing-status.active{color:var(--pine)}
.listing .address{font-size:15px;font-weight:700;line-height:1.3}.listing-meta{color:var(--muted);font-size:12px;line-height:1.4;margin:0}.target-line{font-size:11px;color:var(--muted);line-height:15px;margin:0}
.returns{display:grid;grid-template-columns:1fr 1fr;background:#edf5f0;border-radius:6px;padding:8px 11px;gap:10px;margin-top:0}.return-label{color:#43594e;font-size:10px;font-weight:650}.return-value{font-size:23px;font-weight:750;line-height:1.15;letter-spacing:-.045em;font-variant-numeric:tabular-nums;color:var(--pine)}.return-value.negative{color:#9d3c32}.returns>div+div{border-left:1px solid #cadbce;padding-left:12px}
.cost-row{display:grid;grid-template-columns:1fr 1fr;gap:10px;border-bottom:1px solid #e3e9e4;padding:4px 0 7px}.cost-row .return-value{font-size:16px;color:var(--ink);letter-spacing:-.025em}.cost-row .return-label{font-size:11px;color:var(--muted)}
.card-verdict{font-size:11px;font-weight:650;color:var(--muted);min-height:15px}.card-verdict.blocked{color:#9d3c32}
.card-actions{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:7px;margin-top:0;align-items:center}.card-actions .status-select{width:100%;font-size:12px;border-radius:6px;padding:7px 8px;min-height:36px}.card-actions .btn{min-height:36px;font-size:12px;padding:6px 11px}.listing-details{margin:0;padding:0;background:transparent;border:0;display:block;text-align:left;font-weight:650;color:var(--pine)}
.address-cell{width:330px;min-width:310px;max-width:350px}.table-photo-frame{width:76px;height:54px;border-radius:6px;background:#e7eee9;position:relative;overflow:hidden;display:grid;place-items:center}.table-photo{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;display:block}.thumb-fallback{display:grid;place-items:center;width:100%;height:100%;color:#71857a;background:repeating-linear-gradient(125deg,#e7eee9,#e7eee9 12px,#eaf0ec 12px,#eaf0ec 24px)}.thumb-fallback svg{width:23px;height:23px;opacity:.8}.table-address{display:grid;grid-template-columns:76px minmax(0,1fr) 34px;align-items:center;gap:10px}.table-title{min-width:0}.table-title .address,.table-title .secondary{display:block;max-width:100%;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.table-title .secondary{margin-top:2px}.table-address .inline-heart{justify-self:end}.table-address .address{width:fit-content}.table-frame{border-radius:9px}tbody td{padding:12px}.empty{border:1px dashed #c8d6cc;border-radius:8px;background:var(--paper);padding:35px 16px}.foot{display:block;margin-top:24px;padding-top:12px}.foot summary{color:var(--muted);cursor:pointer;font-size:12px;font-weight:650}.foot .log-result{margin-top:8px}.detail-photo{width:100%;max-height:270px;object-fit:cover;border-radius:8px;margin-bottom:14px}.detail-head h2{font:730 25px/1.25 var(--sans);letter-spacing:-.035em}.detail-body .verdict{max-width:none}
@media(min-width:1550px){.listing-grid{grid-template-columns:repeat(4,minmax(0,1fr))}}
@media(max-width:1150px){.filters{grid-template-columns:minmax(180px,1.6fr) repeat(3,minmax(110px,1fr));}.listing-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.filters .btn{width:fit-content}}
@media(max-width:730px){header{padding:0 16px}.mast{min-height:52px}.mast-tools a{display:none}.mast .brand small{display:none}main{padding:14px 14px 24px}.topline{margin-bottom:11px}.topline h1{font-size:23px}.top-actions{font-size:10px}.metrics{grid-template-columns:repeat(3,minmax(0,1fr));padding:10px 0;row-gap:11px}.metric{padding:0 10px}.metric:first-child,.metric:nth-child(4){padding-left:10px;border-left:0}.metric:nth-child(3){border-left:1px solid var(--line);padding-left:10px}.metric:last-child{padding-right:10px}.metric .v{font-size:21px}.metric .sub{display:none}.metrics .metric:nth-child(4),.metrics .metric:nth-child(5){display:none}.guidance{font-size:11px;padding:8px 10px}.tabs{gap:17px}.tab{font-size:12px}.filters{grid-template-columns:repeat(2,minmax(0,1fr));gap:7px}.field.search{grid-column:1/-1}.results-title h2{font-size:18px}.results-title{gap:5px}.results-title span{font-size:11px}.view-toggle button{padding:6px 9px}.listing-grid{grid-template-columns:1fr;gap:12px}.listing .photo-stage{height:clamp(150px,48vw,200px)}.listing-content{padding:12px 14px}.listing .return-value{font-size:22px}.listing .cost-row .return-value{font-size:16px}.results-line{margin-top:13px;gap:6px;flex-wrap:wrap}.detail-head,.detail-body{padding:16px}.detail-stats .v{font-size:23px}.foot{margin-top:18px}}

</style>
</head>
<body>
<header><div class="mast"><div class="brand">FARHAVEN <small>Investment desk</small></div><div class="mast-tools"><a id="masterLink" target="_blank" rel="noopener noreferrer" href="https://docs.google.com/spreadsheets/d/1TWkwM9AneI_1ueeb6y4EbbbkWyQb9m6itDNV60c5Sjw/edit">Open master sheet &#8599;</a><button class="btn on-dark small" id="refresh">Refresh</button></div></div></header>
<main id="main">
<div class="topline"><h1>Acquisitions</h1><div class="top-actions"><span id="lastRefresh" aria-live="polite">Connecting…</span></div></div>
<section class="metrics" aria-label="Pipeline summary"><div class="metric"><div class="k">Tracked</div><div class="v" id="mTotal">—</div></div><div class="metric metric-return"><div class="k">Best net / mo</div><div class="v" id="heroCf">—</div></div><div class="metric metric-return"><div class="k">Best CoC</div><div class="v" id="mCoc">—</div></div><div class="metric"><div class="k">Shortlist</div><div class="v" id="mBest">—</div></div><div class="metric"><div class="k">Saved</div><div class="v" id="mSaved">—</div></div></section>
<div class="guidance" id="guidance" role="status">Loading tracker status…</div>
<nav class="tabs" aria-label="Deal views" id="tabs"><button class="tab" data-tab="best" aria-pressed="true">Best <span class="count" id="nBest"></span></button><button class="tab" data-tab="pipeline" aria-pressed="false">Pipeline <span class="count" id="nPipeline"></span></button><button class="tab" data-tab="saved" aria-pressed="false">Saved <span class="count" id="nSaved"></span></button><button class="tab" data-tab="archive" aria-pressed="false">Archive <span class="count" id="nArchive"></span></button></nav>
<div class="filters"><div class="field search"><label for="search">Search</label><input id="search" type="search" placeholder="Address, city or ZIP"></div><div class="field"><label for="city">Market</label><select id="city"><option value="">All markets</option></select></div><div class="field"><label for="rehab">Max rehab</label><select id="rehab"><option value="">Any</option><option value="0">No rehab</option><option value="5000">$5,000</option><option value="10000">$10,000</option><option value="20000">$20,000</option></select></div><div class="field"><label for="cash">Max cash</label><select id="cash"><option value="">Any</option><option value="40000">$40,000</option><option value="60000">$60,000</option><option value="100000">$100,000</option></select></div><div class="field"><label for="minCf">Min net / mo</label><select id="minCf"><option value="">Any</option><option value="1000">$1,000+</option><option value="1500">$1,500+</option><option value="2000">$2,000+</option></select></div><div class="field"><label for="sort">Sort</label><select id="sort"><option value="rank">Scout order</option><option value="cf">Net cash flow</option><option value="coc">Cash-on-cash</option><option value="rehab">Lowest rehab</option><option value="cash">Lowest cash</option><option value="ask">Lowest price</option></select></div><button class="btn small" id="clearFilters">Reset</button></div>
<div class="results-line"><div class="results-title"><h2 id="sectionTitle">Best opportunities</h2><span id="resultCount" aria-live="polite">Loading…</span></div><div class="view-toggle" id="viewToggle" aria-label="Display mode"><button type="button" data-view="cards" aria-pressed="true">Cards</button><button type="button" data-view="table" aria-pressed="false">Table</button></div></div>
<section id="dealCards" class="listing-grid" aria-label="Properties"></section>
<div class="table-frame" id="tableView" tabindex="0" aria-label="Scrollable deal comparison" hidden><table aria-describedby="resultCount"><thead><tr><th class="rank" scope="col">#</th><th scope="col">Property</th><th scope="col" class="num">Ask / target</th><th scope="col" class="num">Rehab</th><th scope="col" class="num">Cash needed</th><th scope="col" class="num">Net / mo</th><th scope="col" class="num">CoC</th><th scope="col">Scout verdict</th><th scope="col">My status</th></tr></thead><tbody id="dealRows"></tbody></table></div>
<div class="empty" id="empty"><strong>Loading watchlist</strong></div>
<details class="foot"><summary>Scan activity & evidence</summary><p id="logDate">—</p><div id="logResult" class="log-result">—</div><p id="logGaps"></p><p>Returns are estimates. Sheet refresh is not a new listing-status check.</p></details>
</main>
<dialog id="details" aria-labelledby="detailTitle"><div class="detail-head"><div><p class="eyebrow" id="detailKicker">Property review</p><h2 id="detailTitle">Deal details</h2></div><button id="closeDetails" class="btn small" type="button" aria-label="Close deal details">Close &#215;</button></div><div class="detail-body" id="detailBody"></div></dialog>
<div id="toast" class="toast" role="status" aria-live="polite" hidden></div>
<script>
(function(){
'use strict';
const $=id=>document.getElementById(id);
const state={data:null,tab:'best',view:'cards',busy:false,detailId:null,detailSeq:0,noteDraft:null};
const fmt=new Intl.NumberFormat('en-US',{style:'currency',currency:'USD',maximumFractionDigits:0});
const money=v=>typeof v==='number'&&Number.isFinite(v)?fmt.format(v):'—';
const pct=v=>typeof v==='number'&&Number.isFinite(v)?(100*v).toFixed(1)+'%':'—';
const n=v=>typeof v==='number'&&Number.isFinite(v)?String(v):'—';
const text=v=>v===null||v===undefined||v===''?'—':String(v);
const el=(tag,cls,t)=>{const x=document.createElement(tag);if(cls)x.className=cls;if(t!==undefined)x.textContent=t;return x;};
const safeUrl=v=>{try{const u=new URL(v);return u.protocol==='https:'&&!u.username&&!u.password?u.href:null;}catch(e){return null;}};
const saved=d=>d.saved===true;
const getDeal=id=>state.data&&state.data.deals.find(d=>d.id===id);
const best=()=>state.data?state.data.bestIds.map(getDeal).filter(d=>d&&!d.archived):[];
const groups=()=>({best:best(),pipeline:state.data.deals.filter(d=>!d.archived),saved:state.data.deals.filter(d=>saved(d)),archive:state.data.deals.filter(d=>d.archived)});
const maxBy=(a,k)=>a.filter(d=>typeof d[k]==='number').reduce((m,d)=>!m||d[k]>m[k]?d:m,null);
function call(method,...args){return new Promise((resolve,reject)=>{if(!window.google||!google.script||!google.script.run){reject(new Error('Open the deployed Google Apps Script web app to connect to your spreadsheet.'));return;}const r=google.script.run.withSuccessHandler(resolve).withFailureHandler(e=>reject(new Error(e&&e.message?e.message:String(e))));if(typeof r[method]!=='function'){reject(new Error('Dashboard connection is out of date. Reload the page and retry.'));return;}r[method](...args);});}
let toastTimer;
function notify(message,error=false){const x=$('toast');x.textContent=message;x.classList.toggle('error',error);x.hidden=false;clearTimeout(toastTimer);toastTimer=setTimeout(()=>x.hidden=true,error?10000:3600);}
function busy(v){state.busy=v;$('refresh').disabled=v;$('main').setAttribute('aria-busy',String(v));document.querySelectorAll('.status-select,.note-save,.heart').forEach(x=>x.disabled=v);}
function payloadKey(d){return JSON.stringify([d.deals,d.bestIds,d.guidance,d.lastLog,d.ownerStates]);}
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
function renderAll(){
 const d=state.data,g=groups(),top=maxBy(g.best,'cf'),ret=maxBy(g.best,'coc');
 $('heroCf').textContent=top?money(top.cf)+'/mo':'—';
 $('mTotal').textContent=d.deals.length;$('mBest').textContent=g.best.length;$('mCoc').textContent=ret?pct(ret.coc):'—';$('mSaved').textContent=g.saved.length;
 ['best','pipeline','saved','archive'].forEach(k=>$('n'+k[0].toUpperCase()+k.slice(1)).textContent=g[k].length);
 $('guidance').textContent=d.guidance||'Preliminary estimates; verify listing status, rent, rehab and funding.';
 $('lastRefresh').textContent='Synced '+d.refreshedAt;
 const log=d.lastLog;$('logDate').textContent=log?log.date+' · '+log.type:'No scan log yet';$('logResult').textContent=log?log.result:'—';$('logGaps').textContent=log?log.gaps:'';
 const city=$('city'),old=city.value;city.replaceChildren(new Option('All markets',''));[...new Set(d.deals.map(x=>x.city).filter(Boolean))].sort().forEach(c=>city.add(new Option(c,c)));city.value=[...city.options].some(o=>o.value===old)?old:'';
 renderRows();
}
function statusSelect(d){
 const s=el('select','status-select');s.setAttribute('aria-label','My status for '+d.address);
 const opts=state.data.ownerStates.slice();if(!opts.includes(d.ownerStatus))opts.unshift(d.ownerStatus);
 opts.forEach(v=>s.add(new Option(v,v)));s.value=d.ownerStatus;s.disabled=state.busy;
 s.addEventListener('change',()=>changeStatus(d.id,(getDeal(d.id)||d).ownerStatus,s.value,s));return s;
}
const descriptions={best:'Best opportunities',pipeline:'Acquisition pipeline',saved:'Saved properties',archive:'Archive'};
function glyph(kind){
 const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg'),p=document.createElementNS(ns,'path');
 svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('aria-hidden','true');
 p.setAttribute('d',kind==='heart'?'M12 20.4 4.5 12.9C.1 8.5 6.3 2.3 10.7 6.7L12 8l1.3-1.3c4.4-4.4 10.6 1.8 6.2 6.2Z':'M3 10.5 12 3l9 7.5v10H3z M9 20.5v-7h6v7');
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
function makePhoto(d){
 const stage=el('div','photo-stage'),fallback=el('div','photo-fallback');fallback.append(glyph('house'),el('span','','Photo unavailable'));
 const url=imageSource(d);
 const missing=()=>{stage.classList.add('missing-photo');fallback.hidden=false;const img=stage.querySelector('img');if(img)img.remove();const credit=stage.querySelector('.photo-credit');if(credit)credit.remove();};
 stage.append(fallback);
 if(url){fallback.hidden=true;const img=el('img');img.alt='Listing photo of '+d.address;img.loading='lazy';img.decoding='async';img.referrerPolicy='no-referrer';img.addEventListener('error',missing,{once:true});img.src=url;stage.append(img,el('span','photo-credit','Listing photo'));}
 else missing();
 const open=el('button','photo-open');open.type='button';open.setAttribute('aria-label','View underwriting for '+d.address);open.addEventListener('click',()=>openDetails(d.id));stage.append(open);
 if(d.rank!==null&&d.rank!==undefined)stage.append(el('span','rank-tag','#'+d.rank+' · Scout'));
 stage.append(makeHeart(d));
 return stage;
}
function stat(label,value,negative=false){
 const div=el('div');div.append(el('div','return-label',label),el('div','return-value'+(negative?' negative':''),value));return div;
}
function conciseDecision(d){
 if(/^pass\b/i.test(d.decision||''))return /full.gut/i.test(d.decision)?'Pass · Full gut':'Pass';
 if(d.gate==='BUY READY')return 'Buy ready';
 if(/execution.risk/i.test(d.decision||''))return 'Execution risk';
 if(/qualifies.at.ask/i.test(d.decision||''))return 'Meets modeled targets';
 if(/negotiation/i.test(d.decision||''))return 'Negotiation required';
 if(/near.target/i.test(d.decision||''))return 'Near targets';
 if(/below.target/i.test(d.decision||''))return 'Below targets';
 return d.decision?'Review':'Needs review';
}
function makeCard(d){
 const card=el('article','listing');card.append(makePhoto(d));const content=el('div','listing-content');
 const priceBlock=el('div','price-block'),price=el('div','price-line'),availability=el('div','listing-status'+(d.availability==='Active'?' active':''),d.availability||'Unverified');availability.title=availability.textContent;price.append(el('div','ask-price',money(d.ask)),availability);priceBlock.append(price);
 const target=el('div','target-line',d.target!==null&&d.target!==undefined&&d.target!==d.ask?'Target '+money(d.target):'');priceBlock.append(target);content.append(priceBlock);
 const address=el('div','listing-address'),btn=el('button','address',d.address);btn.type='button';btn.title=d.address;btn.addEventListener('click',()=>openDetails(d.id));const meta=el('div','listing-meta',[d.city+(d.zip?' '+d.zip:''),n(d.beds)+' bd',n(d.baths)+' ba'].join(' · '));meta.title=meta.textContent;address.append(btn,meta);content.append(address);
 const returns=el('div','returns');returns.append(stat('Est. net / mo',money(d.cf),d.cf!==null&&d.cf<0),stat('Est. CoC',pct(d.coc),d.coc!==null&&d.coc<0));content.append(returns);
 const costs=el('div','cost-row');costs.append(stat('Cash needed',money(d.cash)),stat('Rehab',money(d.rehab)));content.append(costs);
 const verdict=el('div','card-verdict'+(/^pass\b/i.test(d.decision||'')?' blocked':''),conciseDecision(d));verdict.title=d.confidence||'';content.append(verdict);
 const actions=el('div','card-actions'),details=el('button','btn primary','Details');details.type='button';details.setAttribute('aria-label','Details for '+d.address);details.addEventListener('click',()=>openDetails(d.id));actions.append(statusSelect(d),details);content.append(actions);card.append(content);return card;
}
function tableThumbnail(d){
 const frame=el('div','table-photo-frame'),fallback=el('div','thumb-fallback');fallback.append(glyph('house'));fallback.setAttribute('role','img');fallback.setAttribute('aria-label','Photo unavailable');fallback.title='Photo unavailable';frame.append(fallback);
 const url=imageSource(d);
 if(url){const img=el('img','table-photo');img.alt='Listing photo of '+d.address;img.loading='lazy';img.decoding='async';img.referrerPolicy='no-referrer';fallback.hidden=true;img.addEventListener('error',()=>{img.remove();fallback.hidden=false;},{once:true});img.src=url;frame.append(img);}
 return frame;
}
function renderRows(){
 if(!state.data)return;
 const g=groups(),q=$('search').value.trim().toLowerCase(),city=$('city').value,rehab=$('rehab').value,cash=$('cash').value,minCf=$('minCf').value,sort=$('sort').value;
 $('sectionTitle').textContent=descriptions[state.tab];
 let rows=g[state.tab].filter(d=>(!q||[d.address,d.city,d.zip,d.operator].join(' ').toLowerCase().includes(q))&&(!city||d.city===city)&&(!rehab||typeof d.rehab==='number'&&d.rehab<=Number(rehab))&&(!cash||typeof d.cash==='number'&&d.cash<=Number(cash))&&(!minCf||typeof d.cf==='number'&&d.cf>=Number(minCf)));
 if(sort==='rank'){rows.sort((a,b)=>(a.rank??9999)-(b.rank??9999));}else{const desc=sort==='cf'||sort==='coc';rows.sort((a,b)=>{const av=a[sort],bv=b[sort];if(av===null)return bv===null?0:1;if(bv===null)return -1;return desc?bv-av:av-bv;});}
 $('resultCount').textContent=rows.length+' of '+g[state.tab].length+' properties';
 const tbody=$('dealRows'),cards=$('dealCards');tbody.replaceChildren();cards.replaceChildren();
 const cardView=state.view==='cards';cards.hidden=!cardView;$('tableView').hidden=cardView||!rows.length;
 if(cardView)rows.forEach(d=>cards.append(makeCard(d)));
 else rows.forEach(d=>{
  const tr=el('tr');tr.append(el('td','rank',d.rank??'—'));
  const addr=el('td','address-cell'),btn=el('button','address',d.address);btn.type='button';btn.title=d.address;btn.addEventListener('click',()=>openDetails(d.id));const title=el('div','table-title'),meta=el('div','secondary',d.city+' · '+n(d.beds)+' bd / '+n(d.baths)+' ba'),availability=el('div','secondary',d.availability||'Status unknown');meta.title=meta.textContent;availability.title=availability.textContent;title.append(btn,meta,availability);const wrap=el('div','table-address');wrap.append(tableThumbnail(d),title,makeHeart(d,true));addr.append(wrap);tr.append(addr);
  const price=el('td','num',money(d.ask));if(d.target!==null&&d.target!==d.ask)price.append(el('div','secondary','Target '+money(d.target)));tr.append(price,el('td','num',money(d.rehab)),el('td','num',money(d.cash)),el('td','num cashflow'+(d.cf!==null&&d.cf<0?' negative':''),money(d.cf)),el('td','num',pct(d.coc)));
  const decision=el('td','verdict',d.decision||'Needs review');if(d.checked)decision.append(el('div','secondary','Checked '+d.checked));tr.append(decision);
  const own=el('td');own.append(statusSelect(d));tr.append(own);tbody.append(tr);
 });
 const empty=$('empty');empty.hidden=rows.length>0;if(!rows.length)empty.replaceChildren(el('strong','','No matching properties'),el('div','','Reset filters or switch views.'));
}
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
function renderDetails(data){
 const d=data.deal,f=data.facts,body=$('detailBody');body.replaceChildren();$('detailTitle').textContent=d.address;$('detailKicker').textContent=[d.city,d.zip,d.rank?'Scout rank '+d.rank:'Property review'].filter(Boolean).join(' / ');
 const actions=el('div','detail-actions'),lab=el('label','','My status');const s=statusSelect(d);s.id='detailStatus';lab.htmlFor=s.id;actions.append(lab,s,makeHeart(d,true));const url=safeUrl(d.url);if(url){const a=el('a','btn small','Open listing ↗');a.href=url;a.target='_blank';a.rel='noopener noreferrer';actions.append(a);}body.append(actions);
 const primaryPhoto=imageSource(d);if(primaryPhoto){const img=el('img','detail-photo');img.alt='Listing photo of '+d.address;img.referrerPolicy='no-referrer';img.addEventListener('error',()=>img.remove(),{once:true});img.src=primaryPhoto;body.append(img);}
 const stats=el('div','detail-stats');[['Net / month',money(d.cf)],['Cash-on-cash',pct(d.coc)],['Cash needed',money(d.cash)],['Rehab',money(d.rehab)]].forEach(([k,v])=>{const x=el('div');x.append(el('div','k',k),el('div','v',v));stats.append(x);});body.append(stats);
 body.append(el('p','verdict',text(d.confidence)),el('p','secondary','Availability: '+text(d.availability)+' · Last status check: '+text(d.checked)+' · Buy-ready gate: '+text(d.gate)));
 const next=el('div','next-move');next.append(el('h3','','Next move'),el('p','',text(d.next)));body.append(next);
 const facts=section('Underwriting inputs');facts.append(el('p','secondary','Base purchase inputs below; selected financing scenarios may differ.'),factGroup([['Asking',money(d.ask)],['Recommended price',money(d.target)],['Bedrooms / baths',n(d.beds)+' / '+n(d.baths)],['Paying residents',n(d.residents)],['Owner rent (recommended)',money(d.rent)],['Gross / resident',money(f.gross)],['Owner share',pct(f.share)],['Closing + hold',money(f.closing)],['Total project cost',money(f.total)],['Taxes / year',money(f.taxes)],['Insurance / year',money(f.insurance)],['Other owner costs / mo',money(f.other)],['Reserve',pct(f.reserve)],['Purchase LTV',pct(f.ltv)],['Interest rate',pct(f.rate)],['Loan',money(f.loan)],['Debt / month',money(f.debt)],['Funding',text(d.funding)]]));body.append(facts);
 const sc=section('Financing scenarios');
 if(data.scenarios.length){const wrap=el('div','table-frame'),t=el('table','scenario-table'),head=el('thead'),hr=el('tr');['Scenario','Price','Rehab','Cash','Net / mo','CoC','Selection'].forEach((k,i)=>{const th=el('th',i>0&&i<6?'num':'',k);th.scope='col';hr.append(th);});head.append(hr);const tb=el('tbody');data.scenarios.forEach(x=>{const tr=el('tr',x.selection==='HISTORICAL'?'history':'');const title=el('td','scenario-name',x.name||'Scenario');if(x.reason)title.append(el('div','secondary',x.reason));tr.append(title,el('td','num',money(x.price)),el('td','num',money(x.rehab)),el('td','num',money(x.cash)),el('td','num',money(x.cf)),el('td','num',pct(x.coc)),el('td','',text(x.selection)));tb.append(tr);});t.append(head,tb);wrap.append(t);sc.append(wrap);}else sc.append(el('p','secondary','No stored financing scenario yet.'));body.append(sc);
 const ev=section('Evidence & open risks'),dl=el('dl','evidence'),labels={notes:'Scout notes',why:'Funding rationale',alternative:'Alternative',killer:'Deal killer',ask:'Ask evidence',rehab:'Rehab source',rent:'Rent source',photoReview:'Photo review',rentEvidence:'Rent evidence',seller:'Seller terms',rehabEvidence:'Rehab evidence',funding:'Funding evidence',legal:'Legal capacity'};Object.entries(data.evidence).forEach(([key,val])=>{if(val){const row=el('div');row.append(el('dt','',labels[key]||key),el('dd','',val));dl.append(row);}});if(dl.children.length)ev.append(dl);else ev.append(el('p','secondary','Evidence not yet recorded.'));body.append(ev);
 const notes=section('My note');notes.classList.add('note-area');const ta=el('textarea');ta.id='ownerNote';ta.setAttribute('aria-label','My note for '+d.address);ta.maxLength=4000;ta.placeholder='Questions to ask, an offer to consider, or your own assessment.';ta.value=data.ownerNote||'';state.noteDraft={id:d.id,original:ta.value,element:ta};const nr=el('div','note-actions'),help=el('span','',"Saved in the sheet's owner-status cell note; visible to people with sheet access."),save=el('button','btn primary note-save','Save note');save.type='button';save.disabled=state.busy;save.addEventListener('click',async()=>{if(state.busy)return;busy(true);try{const res=await call('saveDealNote',d.id,state.noteDraft.original,ta.value);state.noteDraft.original=res.note;notify('Note saved.');}catch(e){notify(e.message,true);}finally{busy(false);}});nr.append(help,save);notes.append(ta,nr);body.append(notes);
}
function closeDetails(){if(state.busy){notify('Wait for the current save to finish.');return;}const draft=state.noteDraft;if(draft&&draft.element.value!==draft.original&&!confirm('Discard the unsaved note?'))return;$('details').close();}
$('closeDetails').addEventListener('click',closeDetails);$('details').addEventListener('cancel',e=>{e.preventDefault();closeDetails();});$('details').addEventListener('close',()=>{state.detailId=null;state.noteDraft=null;state.detailSeq++;});
$('refresh').addEventListener('click',()=>load());$('clearFilters').addEventListener('click',()=>{['search','city','rehab','cash','minCf'].forEach(x=>$(x).value='');$('sort').value='rank';renderRows();});
$('tabs').addEventListener('click',e=>{const b=e.target.closest('[data-tab]');if(!b)return;state.tab=b.dataset.tab;document.querySelectorAll('[data-tab]').forEach(x=>x.setAttribute('aria-pressed',String(x===b)));renderRows();});
$('search').addEventListener('input',renderRows);['city','rehab','cash','minCf','sort'].forEach(x=>$(x).addEventListener('change',renderRows));
$('viewToggle').addEventListener('click',e=>{const b=e.target.closest('[data-view]');if(!b)return;state.view=b.dataset.view;document.querySelectorAll('[data-view]').forEach(x=>x.setAttribute('aria-pressed',String(x===b)));renderRows();});
function autoRefresh(){if(document.visibilityState!=='visible'||state.busy||$('details').open||['INPUT','SELECT','TEXTAREA','BUTTON'].includes(document.activeElement?.tagName))return;load(true);}
setInterval(autoRefresh,60000);
document.addEventListener('visibilitychange',()=>{if(document.visibilityState==='visible')autoRefresh();});
load(true);
})();
</script></body></html>`;
