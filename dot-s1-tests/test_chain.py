import base64, contextlib, io, json, os, pathlib, tempfile, time, unittest, urllib.request, yaml
from unittest.mock import patch
ROOT=pathlib.Path(__file__).parent
workflow = ROOT.parent/'.github/workflows/queen-s1-event-ingress.yml'
if not workflow.exists(): workflow = ROOT/'workflow.yml'
doc=yaml.load(workflow.read_text(),Loader=yaml.BaseLoader)
script=doc['jobs']['dot-s1-staging-publisher']['steps'][0]['run'].split("<<'PY'\n",1)[1].rsplit('\nPY',1)[0]
N='aae32c9d29b24819919f81dcf9545a783'; B='dot/s1-v3-aea3c9d2'; E=1796594100
repo='giovannifidel-collab/pfarma-ci'; uri=f'https://api.github.com/repos/{repo}/'; prefix=f'dot-s1/{N}/'
pr={i:1429 for i in range(1,8)}
prhead={1428:'da5125bb3ff763b7c4ded9894d6207a0c012be13',1429:'e1ecac7d66c488893454f0a8c506bcfbd6265aa1'}
heads={i:format(i,'040x') for i in range(1,8)}
parents={i:format(i+10,'040x') for i in range(1,8)}
class Response(io.StringIO): pass
class Tests(unittest.TestCase):
 def setUp(self):
  self.files={};self.runs={};self.comments={};self.claims=set();self.grant=True
 def unit(self,i,mutate=None):
  ev={'repository':{'full_name':repo,'id':1308677897},'ref':'refs/heads/'+B,'sender':{'id':305755860},'after':heads[i],'commits':[{}]}
  inp={'nonce':N,'phase':i,'expires':E,'target_pr':pr.get(i,1428)}
  if i>1: inp.update(parent=parents[i],t1={**self.files[('receipt-'+str(i-1)+'.json',parents[i])]})
  if mutate: mutate(inp,ev)
  self.files[(f'stage-{i}.json',heads[i])]=inp
  def fake(req,timeout):
   path=req.full_url[len(uri):]
   m=req.get_method()
   if path==f'commits/{heads[i]}': x={'sha':heads[i],'files':[{'filename':prefix+f'stage-{i}.json','status':'added'}],'parents':[{'sha':parents[i]}]}
   elif path.startswith('contents/') and m=='GET':
    s=path[len('contents/')+len(prefix):].split('?ref=')
    x={'content':base64.b64encode(json.dumps({'nonce':N,'expires':E,'enabled':self.grant} if s==['grant.json',B] else self.files[tuple(s)]).encode()).decode()}
   elif path.startswith('contents/') and m=='PUT':
    if path in self.claims: raise RuntimeError('duplicate reservation')
    self.claims.add(path); val=json.loads(req.data); a=json.loads(base64.b64decode(val['content']))
    self.files[(f'claim-{i}.json',parents[i+1])]=a; x={}
   elif path.startswith('pulls/'):
    k=int(path.split('/')[1]);x={'draft':True,'state':'open','user':{'id':305755860},'head':{'sha':prhead[k]}}
   elif path.startswith('actions/runs/'):
    x=self.runs[int(path.split('/')[-1])]
   elif m=='POST' and path.endswith('/comments'):
    k=int(path.split('/')[1]); self.assertEqual(k,pr[i])
    x={'id':100+i,'issue_url':uri+f'issues/{k}','user':{'id':41898282,'type':'Bot'},'body':json.loads(req.data)['body'],'created_at':f'2026-12-06T19:00:0{i}Z','updated_at':f'2026-12-06T19:00:0{i}Z'}
    self.comments[x['id']]=x
   elif path.startswith('issues/comments/'):x=self.comments[int(path.split('/')[-1])]
   else: raise AssertionError(path)
   return Response(json.dumps(x))
  with tempfile.NamedTemporaryFile(mode='w+') as f:
   json.dump(ev,f);f.flush()
   with patch.dict(os.environ,{'GITHUB_SHA':heads[i],'GITHUB_EVENT_PATH':f.name,'GITHUB_RUN_ID':str(50+i),'GH_TOKEN':'dummy'}), patch.object(urllib.request,'urlopen',fake),patch.object(time,'time',return_value=E-60),contextlib.redirect_stdout(io.StringIO()):
    exec(compile(script,'<publisher>','exec'),{})
  self.runs[50+i]={'id':50+i,'head_sha':heads[i],'head_branch':B,'event':'push','conclusion':'success','run_attempt':1,'actor':{'id':305755860},'path':'.github/workflows/queen-s1-event-ingress.yml'}
  self.files[(f'receipt-{i}.json',parents[i+1])]={'nonce':N,'phase':i,'run':50+i,'comment':100+i,'delivery':f'00000000-0000-0000-0000-00000000000{i}','comment_at':f'2026-12-06T19:00:0{i}Z','head':heads[i],'checkpoint':f'00000000-0000-0001-0000-00000000000{i}'}
 def test_six_real_publisher_gate_transitions_no_fixed_four_stop(self):
  for i in range(1,7): self.unit(i)
  self.assertEqual(len(self.claims),6);self.assertEqual(len(self.comments),6)
 def test_revocation_prevents_next_publication(self):
  self.unit(1);self.grant=False
  with self.assertRaises(SystemExit): self.unit(2)
  self.assertEqual(len(self.comments),1)
 def test_edited_previous_checkpoint_rejected_before_claim(self):
  self.unit(1)
  with self.assertRaises(SystemExit): self.unit(2,lambda p,e:p['t1'].update(checkpoint='00000000-0000-0000-0000-000000000009'))
  self.assertEqual(len(self.claims),1)
 def test_current_branch_receipt_cannot_replace_parent(self):
  self.unit(1);self.unit(2)
  with self.assertRaises(SystemExit): self.unit(3,lambda p,e:p.update(parent=parents[4]))
  self.assertEqual(len(self.claims),2)
 def test_uncertified_previous_publisher_stops(self):
  self.unit(1);self.runs[51]['conclusion']=None
  with self.assertRaises(SystemExit): self.unit(2)
  self.assertEqual(len(self.comments),1)
 def test_wrong_owner_and_duplicate_rejected(self):
  with self.assertRaises(SystemExit): self.unit(1,lambda p,e:e.update(sender={'id':1}))
  self.unit(1)
  with self.assertRaisesRegex(RuntimeError,'duplicate'): self.unit(1)
  self.assertEqual(len(self.comments),1)
if __name__=='__main__':unittest.main()
