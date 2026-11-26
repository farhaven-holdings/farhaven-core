// Deploy only the existing private Farhaven web app. No third-party runtime packages.
// Auth: the user's modern clasp login JSON (stored only in GitHub Actions secrets).
import {readFile,appendFile} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
import {isDeepStrictEqual} from 'node:util';
import {setTimeout as sleep} from 'node:timers/promises';

const OWNER='nikhil@farhavenholdings.com';
const MASTER='1TWkwM9AneI_1ueeb6y4EbbbkWyQb9m6itDNV60c5Sjw';
const API='https://script.googleapis.com/v1';
const demand=(condition,message)=>{if(!condition)throw new Error(message);};
const normalized=s=>s.replace(/\r\n/g,'\n').trimEnd();
const sameCode=(a,b)=>normalized(a)===normalized(b);
function identifyCode(code){
  demand(typeof code==='string'&&code.includes("const MASTER_ID = '"+MASTER+"'")&&code.includes("const OWNER_EMAIL = '"+OWNER+"'")&&code.includes('function requireOwner_()'),'Code is not the expected Farhaven dashboard.');
}
export function claspCredential(raw){
  let json;try{json=JSON.parse(raw);}catch{throw new Error('CLASPRC_JSON is not valid JSON. Copy the complete clasp credentials file into the secret.');}
  const legacy=json?.token&&json?.oauth2ClientSettings?{...json.token,client_id:json.oauth2ClientSettings.clientId,client_secret:json.oauth2ClientSettings.clientSecret}:null;
  const c=json?.tokens?.default||legacy||json;
  demand(c&&['client_id','client_secret','refresh_token'].every(k=>typeof c[k]==='string'&&c[k].length>0),'CLASPRC_JSON lacks refresh credentials. Re-run current clasp login and replace the secret.');
  return c;
}
async function responseJSON(url,options,label){
  let response;
  try{response=await fetch(url,{...options,redirect:'error',signal:AbortSignal.timeout(45000)});}
  catch{throw new Error(label+' could not connect; no credential details logged.');}
  // Never print API bodies or exception objects: they can contain secret material.
  demand(response.ok,label+' failed (HTTP '+response.status+'). Check authorization, API access and target IDs.');
  try{return await response.json();}catch{throw new Error(label+' returned invalid JSON.');}
}
export function contentModel(content,scriptId){
  demand(content?.scriptId===scriptId&&Array.isArray(content.files)&&content.files.length===2,'Unexpected project files; refusing to overwrite a non-dashboard project or unrelated files.');
  const code=content.files.find(f=>f.name==='Code'&&f.type==='SERVER_JS');
  const manifest=content.files.find(f=>f.name==='appsscript'&&f.type==='JSON');
  demand(code&&manifest&&typeof manifest.source==='string','Expected Code.gs and appsscript.json.');
  identifyCode(code.source);
  let parsed;try{parsed=JSON.parse(manifest.source);}catch{throw new Error('Invalid live Apps Script manifest.');}
  demand(parsed&&typeof parsed==='object'&&!Array.isArray(parsed),'Invalid live Apps Script manifest.');
  return {code:code.source,manifest:parsed};
}
function deploymentModel(deployment,scriptId,deploymentId){
  const c=deployment?.deploymentConfig,e=deployment?.entryPoints;
  demand(deployment?.deploymentId===deploymentId&&c?.scriptId===scriptId&&Number.isInteger(c.versionNumber)&&c.versionNumber>0&&c.manifestFileName==='appsscript','Target must be an existing versioned deployment of the specified project.');
  demand(Array.isArray(e)&&e.length===1&&e[0].entryPointType==='WEB_APP','Target must be a single web-app deployment.');
  const app=e[0].webApp,p=app?.entryPointConfig;
  demand(p?.access==='MYSELF'&&['USER_ACCESSING','USER_DEPLOYING'].includes(p.executeAs),'Deployment is not owner-only; refusing to change it.');
  let u;try{u=new URL(app.url);}catch{throw new Error('Existing web-app URL is invalid.');}
  demand(u.origin==='https://script.google.com'&&u.pathname.endsWith('/s/'+deploymentId+'/exec')&&!u.search&&!u.hash,'Deployment URL does not match the configured ID.');
  return {version:c.versionNumber,url:app.url,config:{access:p.access,executeAs:p.executeAs},updateTime:deployment.updateTime};
}
const withoutWebapp=m=>Object.fromEntries(Object.entries(m).filter(([k])=>k!=='webapp'));
function safeManifest(head,live,config){
  demand(isDeepStrictEqual(withoutWebapp(head),withoutWebapp(live)),'Unpublished manifest changes detected. Reconcile in Apps Script before deploying.');
  for(const m of [head,live]){
    if(m.webapp!==undefined)demand(isDeepStrictEqual(m.webapp,config),'Manifest access differs from private live deployment; refusing to change it.');
    demand(!m.executionApi&&!m.addOns,'Unexpected executable or add-on configuration.');
  }
  return {...head,webapp:config};
}
// Recovery never repeats a failed PUT blindly. First inspect the live version and
// any already-created immutable release. Only retry GETs while propagation catches up.
async function stagedVersion(request,root,scriptId,before,code,manifest,log){
  let pageToken='',candidates=[];
  for(let page=0;page<4;page++){
    const result=await request('GET',root+'/versions?pageSize=50'+(pageToken?'&pageToken='+encodeURIComponent(pageToken):''));
    demand(result&&Array.isArray(result.versions||[]),'Unexpected versions-list response.');
    candidates.push(...(result.versions||[]).filter(v=>v.scriptId===scriptId&&Number.isInteger(v.versionNumber)&&v.versionNumber>before.version&&/^Farhaven dashboard [a-f0-9]{12}$/.test(v.description||'')));
    pageToken=result.nextPageToken||'';
    if(!pageToken)break;
  }
  demand(!pageToken,'Version history exceeds bounded recovery scan; inspect Apps Script before continuing.');
  const unique=[...new Map(candidates.map(v=>[v.versionNumber,v])).values()].sort((a,b)=>b.versionNumber-a.versionNumber);
  demand(unique.length<=20,'Too many unpublished release candidates; inspect Apps Script before continuing.');
  for(const v of unique){
    const content=contentModel(await request('GET',root+'/content?versionNumber='+v.versionNumber),scriptId);
    if(sameCode(content.code,code)&&isDeepStrictEqual(content.manifest,manifest)){
      log('Recovered existing immutable release version '+v.versionNumber+'; no duplicate version will be created.');
      return v;
    }
  }
  return null;
}
async function verifyPromotion({request,target,scriptId,deploymentId,before,wanted,wait,log}){
  for(const delay of [0,1000,2000,4000,8000,16000,30000]){
    if(delay)await wait(delay);
    const after=deploymentModel(await request('GET',target),scriptId,deploymentId);
    const urlSame=after.url===before.url,configSame=isDeepStrictEqual(after.config,before.config);
    log('Deployment readback: expected version '+wanted+', observed '+after.version+'; URL unchanged='+urlSame+'; execution/access unchanged='+configSame+'.');
    demand(urlSame,'Deployment URL changed unexpectedly; inspect Apps Script before any further mutation.');
    demand(configSame,'Deployment execution/access changed unexpectedly; inspect Apps Script before any further mutation.');
    if(after.version===wanted)return after;
    demand(after.version===before.version,'Unexpected deployed version '+after.version+'; inspect Apps Script before any further mutation.');
  }
  throw new Error('Deployment readback still reports the previous version after bounded verification. Inspect live deployment; no additional update request was sent.');
}
export async function deployDashboard({request,scriptId,deploymentId,code,revision,assertCurrent=async()=>{},wait=sleep,log=()=>{}}){
  demand(/^[A-Za-z0-9_-]{20,200}$/.test(scriptId||'')&&/^[A-Za-z0-9_-]{20,200}$/.test(deploymentId||'')&&scriptId!==deploymentId,'Missing or invalid Apps Script target secrets.');
  demand(/^[a-f0-9]{40}$/.test(revision||''),'Invalid Git revision.');
  identifyCode(code);
  const root='/projects/'+encodeURIComponent(scriptId),target=root+'/deployments/'+encodeURIComponent(deploymentId);
  await assertCurrent();
  const before=deploymentModel(await request('GET',target),scriptId,deploymentId);
  const live=contentModel(await request('GET',root+'/content?versionNumber='+before.version),scriptId);
  const head=contentModel(await request('GET',root+'/content'),scriptId);
  demand(sameCode(head.code,live.code)||sameCode(head.code,code),'Unpublished Code.gs edits detected. Reconcile in Apps Script before deploying.');
  const manifest=safeManifest(head.manifest,live.manifest,before.config);
  const liveMatches=sameCode(live.code,code)&&isDeepStrictEqual({...live.manifest,webapp:before.config},manifest);
  const headMatches=sameCode(head.code,code)&&isDeepStrictEqual(head.manifest,manifest);
  log('Release preflight: live version '+before.version+'; deployed code matches main='+liveMatches+'; editor matches main='+headMatches+'; owner-only access confirmed.');
  if(liveMatches){
    await assertCurrent();
    const confirm=deploymentModel(await request('GET',target),scriptId,deploymentId);
    demand(isDeepStrictEqual(confirm,before),'Deployment changed during current-version verification; no changes made.');
    return {changed:false,version:before.version,previousVersion:before.version,url:before.url};
  }
  // An already-staged HEAD may be the result of a prior interrupted release.
  const recovered=headMatches?await stagedVersion(request,root,scriptId,before,code,manifest,log):null;
  await assertCurrent();
  const now=deploymentModel(await request('GET',target),scriptId,deploymentId);
  demand(isDeepStrictEqual(now,before),'Deployment changed concurrently. Re-run from main.');
  const fresh=contentModel(await request('GET',root+'/content'),scriptId);
  demand(sameCode(head.code,fresh.code)&&isDeepStrictEqual(head.manifest,fresh.manifest),'Apps Script editor changed concurrently. Re-run after reconciliation.');
  if(!sameCode(head.code,code)||!isDeepStrictEqual(head.manifest,manifest)){
    await request('PUT',root+'/content',{files:[{name:'Code',type:'SERVER_JS',source:code},{name:'appsscript',type:'JSON',source:JSON.stringify(manifest,null,2)}]});
  }
  const saved=contentModel(await request('GET',root+'/content'),scriptId);
  demand(sameCode(saved.code,code)&&isDeepStrictEqual(saved.manifest,manifest),'HEAD readback mismatch. Existing live deployment was not updated.');
  const description='Farhaven dashboard '+revision.slice(0,12);
  const version=recovered||await request('POST',root+'/versions',{description});
  demand(version?.scriptId===scriptId&&Number.isInteger(version.versionNumber)&&version.versionNumber>before.version,'Version creation could not be verified.');
  const immutable=contentModel(await request('GET',root+'/content?versionNumber='+version.versionNumber),scriptId);
  demand(sameCode(immutable.code,code)&&isDeepStrictEqual(immutable.manifest,manifest),'Version content mismatch. Existing live deployment was not updated.');
  await assertCurrent();
  const latest=deploymentModel(await request('GET',target),scriptId,deploymentId);
  demand(isDeepStrictEqual(latest,before),'Deployment changed concurrently; new version was not published.');
  log('Promoting verified immutable version '+version.versionNumber+' from live version '+before.version+'.');
  await request('PUT',target,{deploymentConfig:{scriptId,versionNumber:version.versionNumber,manifestFileName:'appsscript',description}});
  const after=await verifyPromotion({request,target,scriptId,deploymentId,before,wanted:version.versionNumber,wait,log});
  const deployed=contentModel(await request('GET',root+'/content?versionNumber='+after.version),scriptId);
  demand(sameCode(deployed.code,code)&&isDeepStrictEqual(deployed.manifest,manifest),'Deployed immutable version does not match tested code; inspect Apps Script.');
  return {changed:true,version:after.version,previousVersion:before.version,url:after.url};
}

async function main(){
  demand(process.env.GITHUB_ACTIONS==='true'&&process.env.GITHUB_REF==='refs/heads/main'&&process.env.GITHUB_REPOSITORY==='farhaven-holdings/farhaven-core','Deploy only from the trusted repository main branch in Actions.');
  const scriptId=process.env.APPS_SCRIPT_ID,deploymentId=process.env.APPS_SCRIPT_DEPLOYMENT_ID,revision=process.env.GITHUB_SHA;
  demand(/^[A-Za-z0-9_-]{20,200}$/.test(scriptId||'')&&/^[A-Za-z0-9_-]{20,200}$/.test(deploymentId||''),'Missing or invalid target secrets.');
  const c=claspCredential(process.env.CLASPRC_JSON);
  // Always refresh rather than trusting an expired cached access token. No secrets are written to disk.
  for(const secret of [c.client_secret,c.refresh_token,c.access_token,c.id_token])if(typeof secret==='string'&&secret&&!/[\r\n]/.test(secret))console.log('::add-mask::'+secret);
  const token=await responseJSON('https://oauth2.googleapis.com/token',{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:new URLSearchParams({client_id:c.client_id,client_secret:c.client_secret,refresh_token:c.refresh_token,grant_type:'refresh_token'})},'Google OAuth refresh');
  demand(typeof token.access_token==='string'&&token.access_token&&!/[\r\n]/.test(token.access_token),'Google refresh returned no usable access token.');
  console.log('::add-mask::'+token.access_token);
  const headers={Authorization:'Bearer '+token.access_token,'Content-Type':'application/json'};
  const user=await responseJSON('https://www.googleapis.com/oauth2/v2/userinfo',{headers},'Google owner identity check');
  demand(user.email?.toLowerCase()===OWNER&&user.verified_email===true,'Google authorization is not the verified Farhaven owner.');
  const request=(method,path,body)=>responseJSON(API+path,{method,headers,...(body?{body:JSON.stringify(body)}:{})},'Apps Script '+method+' request');
  const assertCurrent=async()=>{
    demand(process.env.GH_TOKEN,'Missing read-only GitHub token.');
    const ref=await responseJSON('https://api.github.com/repos/farhaven-holdings/farhaven-core/git/ref/heads/main',{headers:{Authorization:'Bearer '+process.env.GH_TOKEN,Accept:'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28'}},'Current main revision check');
    demand(ref.object?.sha===revision,'Main advanced during this run; deploy only the latest tested main revision.');
  };
  const code=await readFile(new URL('./Code.gs',import.meta.url),'utf8');
  const result=await deployDashboard({request,scriptId,deploymentId,revision,code,assertCurrent,log:message=>console.log(message)});
  const message=(result.changed?'Updated private deployment':'Already current')+' at version '+result.version+' (previous '+result.previousVersion+'). URL and access preserved.';
  console.log(message);
  if(process.env.GITHUB_STEP_SUMMARY)await appendFile(process.env.GITHUB_STEP_SUMMARY,'### Apps Script release\n\n'+message+'\n\nCommit: '+revision+'\n');
}
if(process.argv[1]&&fileURLToPath(import.meta.url)===process.argv[1]){
  main().catch(e=>{console.error(e instanceof Error?e.message:'Unexpected deployment error; no credential details logged.');process.exitCode=1;});
}
