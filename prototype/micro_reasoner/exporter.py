"""Export a reviewed snapshot workbench with materialized symbolic results, no models."""
import json
from pathlib import Path
import shutil
import tempfile
from .store import Store
from .query import QueryEngine
from .history import compare
from .domain import ValidationError
from .web import ASSETS
from .transport import MODELS

def export_workbench(store,world,as_of,destination):
    destination=Path(destination)
    if destination.exists() and any(destination.iterdir()): raise ValidationError('Export destination must be empty')
    versions=store.versions(world)
    if not 1<=len(versions)<=10: raise ValidationError('Portable exports support 1..10 reviewed versions')
    snapshots=[store.load(world,v['version'],as_of) for v in versions]
    packed=[]
    for snapshot in snapshots:
        engine=QueryEngine(snapshot)
        atoms=set(engine.known)|{atom.opposite() for atom in engine.known}
        if len(atoms)>200: raise ValidationError('Portable reviewed export is limited to 200 signed atom classifications per version')
        explanations=[engine.execute(dict(operation='explain',pattern=atom.json())) for atom in sorted(atoms)]
        packed.append(dict(snapshot=dict(world_id=world,version=snapshot.version,as_of=snapshot.as_of,snapshot_hash=snapshot.content_hash,facts=[f.json() for f in snapshot.facts],rules=[r.json() for r in snapshot.rules],sources=list(snapshot.sources),model_called=False),entries=explanations))
    data=dict(meta=dict(world_id=world,as_of=as_of,versions=versions,model_called=False,profiles=MODELS),worlds=packed,comparisons=[compare(a,b) for a in snapshots for b in snapshots],origin='materialized_symbolic_snapshots',notice='Reviewed fictional snapshots. Symbolic closure and proof certificates are materialized by Python; browser queries filter this complete exported scope. No neural model is run.')
    raw=json.dumps(data,ensure_ascii=False,separators=(',',':'))
    if len(raw.encode())>2_000_000: raise ValidationError('Portable export exceeds 2 MB')
    destination.mkdir(parents=True,exist_ok=True)
    for name in ('app.js','style.css','offline.js'):
        shutil.copyfile(ASSETS/name,destination/name)
    page=(ASSETS/'index.html').read_text(encoding='utf-8')
    page=page.replace('href="/"','href="./"').replace('href="/style.css"','href="style.css"').replace('<script src="/app.js"></script>','<script src="demo-data.js"></script><script src="offline.js"></script><script src="app.js"></script>')
    page=page.replace('<main>','<main><div class="panel"><strong>Public demonstration snapshots · no AI model</strong><p class="hint">Symbolic deductions and proof certificates are precomputed by the Python backend for three manually authored fictional snapshots. The browser queries that complete exported scope. The local SQLite backend and source code are available in the repository.</p><a href="https://github.com/srdjan-ethernal/micro-intelligence-research/tree/main/prototype">Source code and local backend ↗</a></div>',1)
    (destination/'index.html').write_text(page,encoding='utf-8')
    (destination/'demo-data.js').write_text('window.MICRO_REASONER_DEMO = '+raw.replace('<','\\u003c')+';\n',encoding='utf-8')
    return dict(exported=True,versions=len(versions),origin=data['origin'],model_called=False)

def export_fixture_demo(destination):
    with tempfile.TemporaryDirectory() as temporary:
        store=Store(Path(temporary)/'reviewed-demo.sqlite')
        for version in (1,2,3):
            path=Path(__file__).resolve().parents[1]/'examples'/f'world-v{version}.json'
            store.import_world(json.loads(path.read_text(encoding='utf-8')))
        return export_workbench(store,'warehouse-demo','2027-01-02T00:00:00Z',destination)

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description='Export manually authored fictional workbench fixtures, no models')
    parser.add_argument('--destination',required=True)
    args=parser.parse_args()
    print(json.dumps(export_fixture_demo(args.destination)))
