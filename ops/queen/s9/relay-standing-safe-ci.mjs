// Existing S9 level-2 grant consumer. No new grant, scheduler, mutation, provider or dispatch.
import {createHash} from 'node:crypto';
import {execFileSync} from 'node:child_process';
import {resolve} from 'node:path';
export const SAFE_CI_KIND='queen.s9.standing.safe_ci.v1';
export const POLICY_SHA='90f4fb35b8610f7738c79af0019cf1cb2582f746';
const SHA=/^[a-f0-9]{40}$/,UUID=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const deny=reason=>Object.freeze({handled:true,decision:'QUARANTINE_STANDING_SAFE_DENIED',reason,can_dispatch:false,can_retry:false,can_write:false,can_train_school:false,paid_fallback:false});
const exact=(x,k)=>x&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).sort().join(',')===k.slice().sort().join(',');
const keys=['kind','mission_id','source_sha','policy_blob_sha','project_id','level','action','paid_fallback','project_writes','auto_merge','auto_deploy','can_train_school','no_new_provider_dispatch'];
const noEffects={can_dispatch:false,can_retry:false,can_write:false,can_train_school:false,paid_fallback:false};
export function inspectSafeCI(event,source,runId){
 const p=event?.payload;
 if(p?.kind!==SAFE_CI_KIND)return {handled:false};
 if(!SHA.test(source||'')||!/^\d+$/.test(runId||'')||!exact(p,keys)||event.version!=='1'||event.type!=='queen.cycle.continue'||
 event.source!=='github.repository_dispatch'||event.id!==runId+'-1'||event.hop!==0||event.max_hops!==8||
 !UUID.test(p.mission_id||'')||event.correlation_id!==p.mission_id||p.source_sha!==source||p.policy_blob_sha!==POLICY_SHA||
 p.project_id!=='hive'||p.level!==2||p.action!=='hive.safe-ci-selftest'||p.paid_fallback!==false||p.project_writes!==false||
 p.auto_merge!==false||p.auto_deploy!==false||p.can_train_school!==false||p.no_new_provider_dispatch!==true)
 return deny('invalid_exact_safe_ci_envelope');
 return {handled:true,decision:'NEEDS_PROTECTED_ACTIVE_OWNER_GRANT',payload:p};
}
function allowed(g){return g?.allowed===true&&g.decision==='ALLOW_STANDING_HIVE_CERTIFIED_SAFE'&&UUID.test(g.grant_id||'')&&g.max_authority_level===2&&
 g.can_write_project===false&&g.can_deploy===false&&g.can_pay===false&&g.can_auto_merge===false&&g.can_train_school===false;}
export async function processSafeCI({event,source,runId,checkGrant,runSuite}={}){
 const q=inspectSafeCI(event,source,runId);
 if(q.decision!=='NEEDS_PROTECTED_ACTIVE_OWNER_GRANT')return q;
 if(typeof checkGrant!=='function'||typeof runSuite!=='function')return deny('safe_ci_dependencies_unavailable');
 const input={policy_blob_sha:POLICY_SHA,project_id:'hive',level:2,action:'hive.safe-ci-selftest'};
 try{
 const before=await checkGrant(input);
 if(!allowed(before))return deny('safe_ci_grant_denied');
 const result=await runSuite(source);
 if(!exact(result,['source_sha','suite','passed'])||result.source_sha!==source||result.suite!=='S3_CANONICAL_DELEGATION'||result.passed!==true)return deny('safe_ci_suite_failed');
 const after=await checkGrant(input);
 if(!allowed(after)||after.grant_id!==before.grant_id)return deny('safe_ci_grant_changed');
 const receipt={mission_id:q.payload.mission_id,run_id:runId,source_sha:source,grant_id:before.grant_id,suite:result.suite,passed:true,project_writes:false,model_calls:0,paid_fallback:false};
 return Object.freeze({handled:true,decision:'STANDING_SAFE_CI_VERIFIED',...receipt,receipt_sha256:createHash('sha256').update(JSON.stringify(receipt)).digest('hex'),...noEffects});
 }catch{return deny('safe_ci_unconfirmed');}
}
export function runCanonicalSuite(source,workspace,exec=execFileSync){
 if(!SHA.test(source||'')||typeof workspace!=='string'||!workspace.startsWith('/'))throw Error('safe_ci_source_invalid');
 const root=resolve(workspace,'queen-private');
 const git=(...args)=>exec('git',['-C',root,...args],{encoding:'utf8',timeout:10000,stdio:['ignore','pipe','pipe']}).trim();
 const verify=()=>git('rev-parse','HEAD')===source&&git('status','--porcelain','--untracked-files=all')==='';
 if(!verify())throw Error('safe_ci_checkout_drift');
 exec('docker',['pull','node:22'],{timeout:60000,stdio:'ignore'});
 const image=exec('docker',['image','inspect','node:22','--format','{{.Id}}'],{encoding:'utf8',timeout:10000,stdio:['ignore','pipe','pipe']}).trim();
 if(!/^sha256:[0-9a-f]{64}$/.test(image))throw Error('safe_ci_image_unverified');
 exec('docker',['run','--rm','--network','none','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges','--pids-limit','128','--memory','512m','--cpus','1','--user','1000:1000','--tmpfs','/tmp:rw,noexec,nosuid,size=32m','-v',root+':/src:ro','-w','/src',image,'node','ops/queen/delegation/validate-s3-delegation.mjs'],{timeout:90000,stdio:'ignore'});
 if(!verify())throw Error('safe_ci_checkout_drift');
 return {source_sha:source,suite:'S3_CANONICAL_DELEGATION',passed:true};
}
export async function executeSafeCIFromEnv(env,event,fetchImpl=fetch,suite=runCanonicalSuite){
 if(env.GITHUB_EVENT_NAME!=='repository_dispatch'||env.GITHUB_RUN_ATTEMPT!=='1'||env.GITHUB_REF!=='refs/heads/main'||env.GITHUB_REPOSITORY!=='giovannifidel-collab/pfarma-ci')return deny('safe_ci_trusted_relay_required');
 if(!env.CF_ACCESS_CLIENT_ID||!env.CF_ACCESS_CLIENT_SECRET||!env.HIVE_RUNTIME_BEARER_TOKEN)return deny('safe_ci_credentials_unavailable');
 const url='https://hive-alveare.pages.dev/api/queen-standing-scope';
 const checkGrant=async input=>{
 const r=await fetchImpl(url,{method:'POST',redirect:'error',headers:{Authorization:'Bearer '+env.HIVE_RUNTIME_BEARER_TOKEN,'Cf-Access-Client-Id':env.CF_ACCESS_CLIENT_ID,'Cf-Access-Client-Secret':env.CF_ACCESS_CLIENT_SECRET,'Content-Type':'application/json'},body:JSON.stringify(input),signal:AbortSignal.timeout(20000)});
 if(!r.ok)throw Error('safe_ci_grant_http_denied');return r.json();};
 return processSafeCI({event,source:env.PRIVATE_REF,runId:env.GITHUB_RUN_ID,checkGrant,runSuite:source=>suite(source,env.GITHUB_WORKSPACE)});
}
