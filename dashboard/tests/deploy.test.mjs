import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {claspCredential,deployDashboard} from '../deploy.mjs';

const sid='test_script_id_for_fixture_only',did='test_deployment_id_for_fixture_only',revision='a'.repeat(40);
const code=readFileSync(new URL('../Code.gs',import.meta.url),'utf8');
const oldCode=code+'\n// previous version';
const privateConfig={access:'MYSELF',executeAs:'USER_ACCESSING'};
const manifest={timeZone:'America/Detroit',runtimeVersion:'V8',webapp:privateConfig};
const root='/projects/'+sid,target=root+'/deployments/'+did;
function fixture(options={}){
  let head={code:options.headCode??oldCode,manifest:options.headManifest??manifest};
  const versions={3:{code:options.liveCode??oldCode,manifest:options.liveManifest??manifest}};
  let current=3,checks=0;const writes=[];
  const url='https://script.google.com/a/macros/farhavenholdings.com/s/'+did+'/exec';
  const copy=x=>JSON.parse(JSON.stringify(x));
  const content=x=>({scriptId:sid,files:[{name:'Code',type:'SERVER_JS',source:x.code},{name:'appsscript',type:'JSON',source:JSON.stringify(x.manifest)},...(options.extraFiles||[])]});
  const deployment=()=>({deploymentId:did,deploymentConfig:{scriptId:sid,versionNumber:current,manifestFileName:'appsscript'},entryPoints:[{entryPointType:'WEB_APP',webApp:{url,entryPointConfig:options.config??privateConfig}}],updateTime:'version-'+current});
  const request=async(method,path,body)=>{
    if(method==='GET'&&path===target)return copy(deployment());
    if(method==='GET'&&path===root+'/content')return copy(content(head));
    if(method==='GET'&&path.startsWith(root+'/content?versionNumber='))return copy(content(versions[Number(path.split('=').at(-1))]));
    writes.push({method,path,body:copy(body)});
    if(method==='PUT'&&path===root+'/content'){head={code:body.files[0].source,manifest:JSON.parse(body.files[1].source)};return content(head);}
    if(method==='POST'&&path===root+'/versions'){versions[4]=copy(head);if(options.corruptVersion)versions[4].code=oldCode;return {scriptId:sid,versionNumber:4};}
    if(method==='PUT'&&path===target){current=body.deploymentConfig.versionNumber;return deployment();}
    throw Error('Unexpected request');
  };
  const run=()=>deployDashboard({request,scriptId:sid,deploymentId:did,revision,code,assertCurrent:async()=>{checks++;if(options.staleAt===checks)throw Error('Main advanced');}});
  return {run,writes,current:()=>current,url};
}
test('modern clasp secret is parsed; invalid secrets fail without revealing values',()=>{
 const c={client_id:'fixture',client_secret:'fixture-secret',refresh_token:'fixture-token'};
 assert.deepEqual(claspCredential(JSON.stringify({tokens:{default:c}})),c);
 assert.throws(()=>claspCredential('bad'),/not valid JSON/);
 assert.throws(()=>claspCredential('{}'),/lacks refresh credentials/);
});
test('deploy only existing versioned URL after content and version readback',async()=>{
 const f=fixture();const r=await f.run();assert.equal(r.changed,true);assert.equal(r.version,4);assert.equal(r.previousVersion,3);assert.equal(r.url,f.url);
 assert.deepEqual(f.writes.map(w=>[w.method,w.path]),[['PUT',root+'/content'],['POST',root+'/versions'],['PUT',target]]);
 assert.deepEqual(JSON.parse(f.writes[0].body.files[1].source),manifest);assert.equal(f.current(),4);
});
test('already deployed code skips all writes',async()=>{
 const f=fixture({headCode:code,liveCode:code});assert.equal((await f.run()).changed,false);assert.equal(f.writes.length,0);
});
test('refuse public deployment, extra files, conflicting local edits, stale main or manifest changes before mutation',async()=>{
 for(const [opts,regex] of [[{config:{access:'ANYONE_ANONYMOUS',executeAs:'USER_DEPLOYING'}},/not owner-only/],[{extraFiles:[{name:'Other',type:'SERVER_JS',source:'other'}]},/Unexpected project files/],[{headCode:code+'// unpublished'},/Unpublished Code/],[{headManifest:{...manifest,timeZone:'UTC'}},/Unpublished manifest/],[{staleAt:1},/Main advanced/]]){
  const f=fixture(opts);await assert.rejects(f.run(),regex);assert.equal(f.writes.length,0);
 }
});
test('immutable mismatch or main advancing before promotion leaves live version unchanged',async()=>{
 for(const [opts,re] of [[{corruptVersion:true},/Version content mismatch/],[{staleAt:3},/Main advanced/]]){
  const f=fixture(opts);await assert.rejects(f.run(),re);assert.equal(f.current(),3);assert.equal(f.writes.some(x=>x.path===target),false);
 }
});
test('keep live execute-as mode and complete manifest, including absent webapp in editor',async()=>{
 const config={access:'MYSELF',executeAs:'USER_DEPLOYING'},other={timeZone:'America/Detroit',runtimeVersion:'V8'};
 const f=fixture({config,headManifest:other,liveManifest:{...other,webapp:config}});
 await f.run();assert.deepEqual(JSON.parse(f.writes[0].body.files[1].source),{...other,webapp:config});
});
