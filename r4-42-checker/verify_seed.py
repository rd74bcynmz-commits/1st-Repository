from pathlib import Path
import hashlib,json
p=Path(__file__).resolve().parent
dig=lambda x:hashlib.sha256(x).hexdigest()
m=json.loads((p/'SHA256.json').read_bytes())
assert set(m)=={'README.md','fixture.bin','cases.json','verify_seed.py'}
for name,expected in m.items():
    q=p/name
    assert q.is_file() and not q.is_symlink() and dig(q.read_bytes())==expected,name
cases=json.loads((p/'cases.json').read_bytes())
assert [c['name'] for c in cases]==['consistent_synthetic','wrong_job','changed_artifact','no_reopen','plan_only','fake_native_claim']
assert sum(c['expected']=='synthetic_consistent' for c in cases)==1
assert cases[0]['receipt']['before_sha256']==dig((p/'fixture.bin').read_bytes())
assert cases[0]['receipt']['after_sha256']==cases[0]['receipt']['before_sha256']
print('PASS: four exact seed files, six synthetic cases; no Office run or acceptance evidence.')