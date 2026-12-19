"""Same-source check: the rules page, the checker and the feedback all come from one graph.yaml.
No model requests. Usage: python3 -I test_same_source.py SNAPSHOT_DIR   (a directory that contains server/)"""
from pathlib import Path
import hashlib,json,re,subprocess,sys,tempfile
HERE=Path(__file__).resolve().parent
GRAPH=HERE.parent/'graph-v7'/'graph.yaml'
snapshot=sys.argv[1] if len(sys.argv)>1 else sys.exit(__doc__)
node=lambda *a,**k:subprocess.run(['node',*a],cwd=HERE,check=True,capture_output=True,text=True,timeout=110,**k).stdout
graph=json.loads(node('--input-type=module','-e',"import {graph} from './graph.mjs'; process.stdout.write(JSON.stringify(graph));"))
sha=hashlib.sha256(GRAPH.read_bytes()).hexdigest()
rules={r['id'] for r in graph['rules']}
conventions={c['id'] for c in graph.get('conventions',[])}
failures=[]
def check(name,ok):
 print(('PASS ' if ok else 'FAIL ')+name)
 if not ok:failures.append(name)

page=node('render.mjs')
listed=lambda section:set(re.findall(r'^- \*\*([a-z_]+)\*\*:',page.split(f'## {section}')[1].split('\n## ')[0],re.M))
check('page names the graph hash',f'Graph source SHA256: {sha}' in page)
check('page rules equal graph rules',listed('Rules')==rules)
check('page conventions equal graph conventions',listed('Conventions')==conventions)
check('page statements are the graph statements',all(x['statement'] in page for x in graph['rules']+graph.get('conventions',[])))
check('page carries no chain bookkeeping',not re.search(r'chain start|valid_for|#\d{4}',page))

with tempfile.TemporaryDirectory() as tmp:
 report=Path(tmp)/'report.json'
 node('analyze.mjs',snapshot,snapshot,str(report))
 data=json.loads(report.read_text())
 check('checker read the same graph',data['graphSha256']==sha)
 check('checker rules equal graph rules',set(data['rules'])==rules)
 check('checker conventions equal graph conventions',set(data['conventions'])==conventions)
 fake=Path(tmp)/'fake.json'
 rows=[{'rule':r,'source':'src/x.ts','line':1,'target':'src/y.ts'} for r in sorted(rules|conventions|{'not_a_rule'})]
 fake.write_text(json.dumps({'findings':rows}))
 out=node('feedback.mjs',str(fake))
 check('feedback names only graph rules',{l.split('\t')[0] for l in out.splitlines()}==rules)
sys.exit(1 if failures else 0)
