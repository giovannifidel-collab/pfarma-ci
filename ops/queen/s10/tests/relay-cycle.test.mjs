import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync,existsSync,mkdtempSync,writeFileSync,rmSync,mkdirSync} from 'node:fs';
import {execFileSync} from 'node:child_process';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {runInNewContext} from 'node:vm';
import {createRequire} from 'node:module';
import {decideWorldSnapshotPublication as decide} from '../world-observation-publication.mjs';

const require=createRequire(import.meta.url);
const workflow='.github/workflows/hive-world-sync.yml';
const snapshot=readFileSync(workflow,'utf8').split("node <<'NODE'\n")[1].split('\n          NODE')[0];
test('120 ticks with real relay commits, mocked private checkouts and HTTP',async t=>{
  const dir=mkdtempSync(join(tmpdir(),'world-test-'));
  t.after(()=>rmSync(dir,{recursive:true,force:true}));
  const git=(...args)=>execFileSync('git',args,{cwd:dir});
  git('init','-q');
  const save=(path,value)=>{
    writeFileSync(join(dir,path),value);
    git('add',path);
    git('-c','user.name=QA','-c','user.email=test@example.invalid','-c','commit.gpgsign=false','commit','-qm','test');
  };
  mkdirSync(join(dir,'src'));
  save('src/file','a');
  let field='a'.repeat(40),outcome='success',status=200,previous,world;
  const counts={SEMANTIC:0,HEARTBEAT:0,SKIP:0};
  const tick=async minute=>{
    const now=Date.UTC(2026,11,30,0,minute);
    const head=git('rev-parse','HEAD').toString().trim();
    const fs={
      existsSync:p=>p==='_sources/hive-field',
      readFileSync:()=>{throw Error('absent')},
      writeFileSync:(path,data)=>{assert.equal(path,'hive-world-state.json'); world=JSON.parse(data)}
    };
    const cp={execFileSync:(cmd,args)=>{
      assert.equal(cmd,'git');
      if(args[1]==='_sources/hive-field')return args.at(-1)==='HEAD'?field:'true';
      return args[0]==='ls-tree'?git(...args):head;
    }};
    world=null;
    await runInNewContext(snapshot,{
      require:n=>n==='fs'?fs:n==='child_process'?cp:require(n),
      process:{env:{OUTCOME_FIELD:outcome},exit:()=>{throw Error('snapshot failed')}},
      console,AbortSignal,Date:class extends Date{constructor(){super(now)}},
      fetch:async url=>({status:url.includes('hive-field')?status:200,ok:true,json:async()=>({})})
    });
    assert.equal(world.projects.razzo.source.sha,head);
    const result=decide(previous,world,{nowMs:now}).status;
    assert.notEqual(result,'DENY');
    counts[result]++;
    if(result!=='SKIP'){
      save('hive-world-state.json',JSON.stringify(world));
      previous=world;
    }
    return result;
  };
  for(let i=0;i<120;i++)await tick(i);
  t.diagnostic(JSON.stringify({...counts,fieldPresent:!!world.projects['hive-field']}));
  assert.deepEqual(counts,{SEMANTIC:1,HEARTBEAT:11,SKIP:108});
  assert.equal(world.projects['hive-field'].source.sha,field);
  save('src/file','b');
  assert.equal(await tick(120),'SEMANTIC');
  field='b'.repeat(40);
  assert.equal(await tick(121),'SEMANTIC');
  status=403;
  assert.equal(await tick(122),'SEMANTIC');
  assert.equal(world.projects['hive-field'].runtime[0].reachable,false);
  outcome='failure';
  assert.equal(await tick(123),'SEMANTIC');
  assert.equal(world.projects['hive-field'].source.available,false);
  assert.equal(await tick(124),'SKIP');
  assert.equal(existsSync('.github/workflows/hive-field-world-overlay.yml'),false);
});
