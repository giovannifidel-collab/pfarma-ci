"""Offline harness for the actual workflow shell steps. Requires PyYAML, Bash and jq."""
from pathlib import Path
import json, os, subprocess, tempfile, yaml

steps = yaml.safe_load(Path('.github/workflows/queen-s1-event-ingress.yml').read_text())['jobs']['route']['steps']
by_id = {s['id']: s for s in steps if 'id' in s}
save = next(s for s in steps if s.get('uses') == 'actions/cache/save@v4')
assert by_id['paused']['with']['lookup-only'] is True
assert save['with']['key'] == by_id['paused']['with']['key']
assert 'failure()' in save['if'] and 'save_pause' in save['if']
stub = """
date() { echo "$MONTH"; }
curl() {
  echo call >> calls
  printf '%s' "$RESPONSE" > body
  printf '%s' "$STATUS"
}
"""
def simulate(action='world.update', source='hive-world-sync', status=402, hit=False,
             month='2026-12', message='Your account or project has exceeded the quota.'):
    event = {'type':'world.state.changed' if action=='world.update' else 'queen.cycle.continue',
             'correlation_id':'world-111-1','payload':{'world_fingerprint':'a'*64,'source':source}}
    body = {'ok': status==200, 'error':'Neon Data API 402','details':{'message':message},'private':'NEVER_PRINT'}
    with tempfile.TemporaryDirectory() as d:
        env = dict(PATH=os.environ['PATH'], MONTH=month, EVENT_JSON=json.dumps(event),
                   ROUTE=json.dumps({'action':action}), GITHUB_OUTPUT='out', STATUS=str(status),
                   RUNNER_TEMP=d, RESPONSE=json.dumps(body), QUOTA_HIT=str(hit).lower())
        def run(name):
            script=by_id[name]['run'].replace('/tmp/queen-durable-body','body')
            r=subprocess.run(['bash','-c',stub+script],env=env,cwd=d,capture_output=True,text=True)
            assert 'NEVER_PRINT' not in r.stdout+r.stderr
            return r.returncode
        out=Path(d,'out')
        out.touch()
        assert run('quota')==0
        env['QUOTA_MONTH']=out.read_text().strip().removeprefix('month=')
        rc=run('durable')
        assert ('complete=true' in out.read_text()) == (rc==0)
        assert ('save_pause=true' in out.read_text()) == Path(d,'.s1-neon-quota').exists()
        return rc,env['QUOTA_MONTH'],Path(d,'calls').exists(),Path(d,'.s1-neon-quota').exists()

assert simulate()==(30,'2026-12',True,True)
assert simulate(action='queen.cognitive_cycle',hit=True)==(32,'2026-12',False,False)
assert simulate(status=200,month='2027-01')==(0,'2027-01',True,False)
assert simulate(status=503)==(30,'2026-12',True,False)
assert simulate(message='other')==(30,'2026-12',True,False)
assert simulate(source='other',status=200,hit=True)==(0,'',True,False)
assert simulate(action='school.record_verified_experience',status=200,hit=True)==(0,'',True,False)
assert simulate(action='queen.cognitive_cycle')==(30,'2026-12',True,True)
print('8/8 quota scenarios passed. Mocked HTTP, clock and cache hit.')
