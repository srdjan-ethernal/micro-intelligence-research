"""Read-only loopback workbench. This module has no model-transport integration."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
from pathlib import Path
from .domain import ValidationError
from .history import compare
from .language import parse_question
from .query import QueryEngine
from .store import Store
from .transport import MODELS

ASSETS=Path(__file__).parent/'ui'

def make_server(db,world,as_of,port=8768):
    store=Store(db)
    versions=store.versions(world)
    if not versions: raise ValidationError('No versions found for this world')
    # Validate the fixed time and initial snapshot before binding the listener.
    store.load(world,versions[-1]['version'],as_of)
    if type(port) is not int or not 0<=port<=65535: raise ValidationError('Invalid port')

    class Handler(BaseHTTPRequestHandler):
        server_version='MicroReasonerWorkbench/0.2'

        def log_message(self,*args): pass

        def permitted(self,post=False):
            actual=self.server.server_address[1]
            hosts={f'127.0.0.1:{actual}',f'localhost:{actual}'}
            if self.headers.get('Host') not in hosts: return False
            origin=self.headers.get('Origin')
            if origin is not None and origin not in {f'http://{h}' for h in hosts}: return False
            return not post or self.headers.get('Content-Type','').split(';')[0].strip().lower()=='application/json'

        def send(self,status,content,content_type='application/json; charset=utf-8'):
            raw=json.dumps(content,ensure_ascii=False).encode() if isinstance(content,dict) else content
            if len(raw)>2_000_000:
                status=413;raw=b'{"error":"Response exceeds workbench size limit"}';content_type='application/json'
            self.send_response(status)
            self.send_header('Content-Type',content_type);self.send_header('Content-Length',str(len(raw)))
            self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
            self.end_headers();self.wfile.write(raw)

        def do_GET(self):
            if not self.permitted(): return self.send(403,dict(error='Loopback host/origin required'))
            files={'/':('index.html','text/html; charset=utf-8'),'/app.js':('app.js','application/javascript; charset=utf-8'),'/style.css':('style.css','text/css; charset=utf-8')}
            if self.path in files:
                name,mime=files[self.path];return self.send(200,(ASSETS/name).read_bytes(),mime)
            if self.path=='/api/meta':
                return self.send(200,dict(world_id=world,as_of=as_of,versions=store.versions(world),model_called=False,profiles=MODELS))
            return self.send(404,dict(error='Route not found'))

        def do_POST(self):
            if not self.permitted(post=True): return self.send(403,dict(error='Same-origin application/json requests required'))
            if self.path not in {'/api/query','/api/compare','/api/snapshot'}: return self.send(404,dict(error='Route not found'))
            try:
                length=int(self.headers.get('Content-Length','0'))
                if not 0<length<=65536: return self.send(413,dict(error='Request must contain 1..65536 bytes'))
                data=json.loads(self.rfile.read(length))
                if not isinstance(data,dict): raise ValidationError('Request must be an object')
                def load(key):
                    version=data.get(key)
                    if type(version) is not int: raise ValidationError('Version must be an integer')
                    return store.load(world,version,as_of)
                if self.path=='/api/compare': result=compare(load('before'),load('after'))
                else:
                    snapshot=load('version')
                    if self.path=='/api/snapshot':
                        result=dict(world_id=world,version=snapshot.version,as_of=snapshot.as_of,snapshot_hash=snapshot.content_hash,facts=[f.json() for f in snapshot.facts],rules=[r.json() for r in snapshot.rules],sources=[dict(id=s['id'],title=s['title']) for s in snapshot.sources],model_called=False)
                    else:
                        spec=parse_question(data['question'],snapshot) if 'question' in data else data.get('spec')
                        result=QueryEngine(snapshot).execute(spec)
                return self.send(200,result)
            except (ValueError,RuntimeError,OSError,KeyError,TypeError) as exc:
                return self.send(400,dict(error=str(exc),model_called=False))

    return ThreadingHTTPServer(('127.0.0.1',port),Handler)

def serve(db,world,as_of,port=8768):
    with make_server(db,world,as_of,port) as server:
        print(f'Read-only symbolic workbench: http://127.0.0.1:{server.server_address[1]}/ (no model calls)',flush=True)
        try: server.serve_forever()
        except KeyboardInterrupt: pass
