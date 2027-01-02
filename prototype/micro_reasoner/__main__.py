"""CLI. All model network traffic requires an explicit --enable-inference flag."""
import argparse
import json
from pathlib import Path
import sys
from .domain import Atom
from .store import Store
from .transport import MODELS,LocalLlama
from .controller import Controller
from .logic import verify
from .query import QueryEngine
from .language import parse_question
from .history import compare

def read_json(path):
    p=Path(path)
    if p.stat().st_size>2_000_000: raise ValueError('JSON file exceeds 2 MB')
    return json.loads(p.read_text(encoding='utf-8'))

def main(argv=None):
    parser=argparse.ArgumentParser(description='Micro Reasoner v0.2: no model training or automatic downloads')
    subs=parser.add_subparsers(dest='command',required=True)
    subs.add_parser('profiles',help='Show model profiles; no model loading or network calls')
    init=subs.add_parser('import-world',help='Import an immutable version from a reviewed JSON file')
    init.add_argument('--db',required=True);init.add_argument('--file',required=True)
    for name in ('inspect','ask','verify-proof','query','question','compare','versions','serve'):
        sub=subs.add_parser(name)
        sub.add_argument('--db',required=True);sub.add_argument('--world',required=True)
        if name not in ('compare','versions','serve'): sub.add_argument('--version',type=int,required=True)
        if name!='versions': sub.add_argument('--as-of',required=True,help='Timezone-aware timestamp, e.g. 2027-01-02T00:00:00Z')
        if name in ('ask','verify-proof','query'):
            sub.add_argument('--query-file',required=True,help='Ground atom JSON, optionally {query:atom,question:text}')
        if name=='verify-proof': sub.add_argument('--proof-file',required=True,help='A reviewed proof certificate; does not call a model')
        if name=='question': sub.add_argument('--text',required=True,help='Restricted English/Serbian location question; no model calls')
        if name=='compare':
            sub.add_argument('--from-version',required=True,type=int);sub.add_argument('--to-version',required=True,type=int)
        if name=='serve': sub.add_argument('--port',type=int,default=8768)
        if name in ('query','question','compare'): sub.add_argument('--output',help='Optional new JSON report file; an existing file is never overwritten')
        if name=='ask':
            sub.add_argument('--model',required=True,choices=MODELS)
            sub.add_argument('--server-url',default='http://127.0.0.1:8080')
            sub.add_argument('--mode',choices=('neural','hybrid'),default='hybrid')
            sub.add_argument('--enable-inference',action='store_true',help='Explicitly permit requests to an already-running local server')
    args=parser.parse_args(argv)
    try:
        if args.command=='profiles': result=MODELS
        elif args.command=='import-world':
            result=dict(imported=True,snapshot_hash=Store(args.db).import_world(read_json(args.file)))
        elif args.command=='inspect':
            snapshot=Store(args.db).load(args.world,args.version,args.as_of)
            result=dict(world_id=snapshot.world_id,version=snapshot.version,as_of=snapshot.as_of,snapshot_hash=snapshot.content_hash,facts=[f.json() for f in snapshot.facts],rules=[r.json() for r in snapshot.rules],sources=list(snapshot.sources))
        elif args.command=='versions':
            result=dict(world_id=args.world,versions=Store(args.db).versions(args.world),model_called=False)
        elif args.command=='compare':
            store=Store(args.db)
            result=compare(store.load(args.world,args.from_version,args.as_of),store.load(args.world,args.to_version,args.as_of))
        elif args.command in ('query','question'):
            snapshot=Store(args.db).load(args.world,args.version,args.as_of)
            spec=read_json(args.query_file) if args.command=='query' else parse_question(args.text,snapshot)
            result=QueryEngine(snapshot).execute(spec)
        elif args.command=='serve':
            from .web import serve
            serve(args.db,args.world,args.as_of,args.port)
            return 0
        elif args.command=='verify-proof':
            raw=read_json(args.query_file);query=Atom.parse(raw.get('query',raw))
            snapshot=Store(args.db).load(args.world,args.version,args.as_of)
            result=verify(read_json(args.proof_file),snapshot.facts,snapshot.rules,snapshot,query)
            result.update(origin='manually_supplied_certificate',model_called=False)
        else:
            if not args.enable_inference: parser.error('ask is disabled without --enable-inference; no model request was sent')
            raw=read_json(args.query_file)
            query=Atom.parse(raw.get('query',raw));question=raw.get('question','')
            snapshot=Store(args.db).load(args.world,args.version,args.as_of)
            backend=LocalLlama(args.server_url,args.model,enabled=True)
            result=Controller(backend).ask(snapshot,query,mode=args.mode,question=question)
        rendered=json.dumps(result,ensure_ascii=False,indent=2)
        if getattr(args,'output',None):
            destination=Path(args.output);destination.parent.mkdir(parents=True,exist_ok=True)
            with destination.open('x',encoding='utf-8') as output: output.write(rendered+'\n')
        print(rendered);return 0
    except (ValueError,RuntimeError,OSError,KeyError,TypeError) as exc:
        print(json.dumps(dict(error=str(exc)),ensure_ascii=False),file=sys.stderr);return 1

if __name__=='__main__': raise SystemExit(main())
