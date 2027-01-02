"""Immutable, atomically imported SQLite versions and read-only request snapshots."""
from __future__ import annotations
from dataclasses import dataclass
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import json
import sqlite3
from .domain import Atom, Fact, Rule, ValidationError, BudgetExceeded, identifier, digest

SCHEMA='''
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS snapshots(world_id TEXT,version INTEGER,content_hash TEXT NOT NULL,PRIMARY KEY(world_id,version));
CREATE TABLE IF NOT EXISTS sources(world_id TEXT,version INTEGER,id TEXT,title TEXT NOT NULL,text TEXT NOT NULL,PRIMARY KEY(world_id,version,id),FOREIGN KEY(world_id,version) REFERENCES snapshots);
CREATE TABLE IF NOT EXISTS records(world_id TEXT,version INTEGER,id TEXT,kind TEXT CHECK(kind IN ('fact','rule')),pred TEXT,source_id TEXT,payload TEXT NOT NULL,PRIMARY KEY(world_id,version,id),FOREIGN KEY(world_id,version,source_id) REFERENCES sources(world_id,version,id));
CREATE TABLE IF NOT EXISTS terms(world_id TEXT,version INTEGER,record_id TEXT,term TEXT,PRIMARY KEY(world_id,version,record_id,term),FOREIGN KEY(world_id,version,record_id) REFERENCES records(world_id,version,id));
CREATE INDEX IF NOT EXISTS ix_terms ON terms(world_id,version,term);
CREATE INDEX IF NOT EXISTS ix_pred ON records(world_id,version,pred);
'''

def instant(value):
    if not isinstance(value,str): raise ValidationError('An explicit timezone-aware as_of is required')
    try: result=datetime.fromisoformat(value.replace('Z','+00:00'))
    except ValueError as exc: raise ValidationError('Invalid timestamp') from exc
    if result.tzinfo is None: raise ValidationError('Timestamp must include timezone')
    return result.astimezone(timezone.utc)

def interval(record):
    start=instant(record.valid_from) if record.valid_from is not None else None
    end=instant(record.valid_to) if record.valid_to is not None else None
    if start and end and start>=end: raise ValidationError('Empty or reversed validity interval')
    return start,end

def active(record,at):
    start,end=interval(record)
    return (start is None or start<=at) and (end is None or at<end)

@dataclass(frozen=True)
class Snapshot:
    world_id: str
    version: int
    as_of: str
    content_hash: str
    facts: tuple[Fact,...]
    rules: tuple[Rule,...]
    sources: tuple[dict,...]

    def search(self,entities=(),predicates=(),*,max_facts=32,max_rules=8):
        entities=set(entities); predicates=set(predicates)
        def score(f):
            return 4*len(entities.intersection(f.atom.args))+(2 if f.atom.pred in predicates else 0)
        candidates=[f for f in self.facts if (not entities or entities.intersection(f.atom.args)) and (not predicates or f.atom.pred in predicates)]
        facts=tuple(sorted(candidates,key=lambda f:(-score(f),f.id))[:max_facts])
        # Rules are not filtered only by the target predicate: intermediate predicates matter.
        rules=tuple(sorted(self.rules,key=lambda r:(r.head.pred not in predicates,r.id))[:max_rules])
        return facts,rules,len(facts)==len(self.facts) and len(rules)==len(self.rules)

class Store:
    def __init__(self,path): self.path=Path(path)

    def versions(self,world):
        identifier(world)
        with closing(sqlite3.connect(self.path.resolve().as_uri()+'?mode=ro',uri=True)) as db:
            rows=db.execute('SELECT version,content_hash FROM snapshots WHERE world_id=? ORDER BY version',(world,)).fetchall()
        return [dict(version=v,snapshot_hash=h) for v,h in rows]

    def import_world(self,data):
        world=identifier(data.get('world_id'));version=data.get('version')
        if type(version) is not int or version<1: raise ValidationError('Version must be a positive integer')
        sources=data.get('sources',[])
        if not isinstance(sources,list) or len(sources)>1000: raise ValidationError('Invalid source list')
        ids=set()
        for source in sources:
            sid=identifier(source.get('id'))
            if sid in ids or not isinstance(source.get('title'),str) or not isinstance(source.get('text',''),str): raise ValidationError('Invalid or duplicate source')
            ids.add(sid)
        sources=[dict(id=s['id'],title=s['title'],text=s.get('text','')) for s in sources]
        facts=tuple(Fact(identifier(f.get('id')),Atom.parse(f.get('atom')),identifier(f.get('source_id')),f.get('valid_from'),f.get('valid_to')) for f in data.get('facts',[]))
        rules=tuple(Rule.parse(r) for r in data.get('rules',[]))
        if len(facts)>1000 or len(rules)>64: raise BudgetExceeded('v0.1 supports at most 1000 facts and 64 rules per snapshot')
        record_ids=set()
        for rec in (*facts,*rules):
            if rec.id in record_ids or rec.source_id not in ids: raise ValidationError('Duplicate record or missing source')
            record_ids.add(rec.id); interval(rec)
        canonical=dict(world_id=world,version=version,sources=sorted(sources,key=lambda s:s['id']),facts=[f.json() for f in sorted(facts,key=lambda x:x.id)],rules=[r.json() for r in sorted(rules,key=lambda x:x.id)])
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.executescript(SCHEMA)
            try:
                db.execute('INSERT INTO snapshots VALUES(?,?,?)',(world,version,digest(canonical)))
                db.executemany('INSERT INTO sources VALUES(?,?,?,?,?)',[(world,version,s['id'],s['title'],s.get('text','')) for s in sources])
                for kind,records in [('fact',facts),('rule',rules)]:
                    for rec in records:
                        head=rec.atom if kind=='fact' else rec.head
                        db.execute('INSERT INTO records VALUES(?,?,?,?,?,?,?)',(world,version,rec.id,kind,head.pred,rec.source_id,json.dumps(rec.json(),ensure_ascii=False)))
                        terms=head.args if kind=='fact' else ()
                        db.executemany('INSERT INTO terms VALUES(?,?,?,?)',[(world,version,rec.id,t) for t in sorted(set(terms))])
            except sqlite3.IntegrityError as exc:
                raise ValidationError('Version already exists or import violates schema; no records imported') from exc
        return digest(canonical)

    def load(self,world,version,as_of):
        identifier(world); at=instant(as_of)
        if type(version) is not int or version<1: raise ValidationError('Invalid version')
        # mode=ro ensures an ask/inspect operation cannot create or modify the database.
        uri=self.path.resolve().as_uri()+'?mode=ro'
        with closing(sqlite3.connect(uri,uri=True)) as db, db:
            db.execute('BEGIN')
            row=db.execute('SELECT content_hash FROM snapshots WHERE world_id=? AND version=?',(world,version)).fetchone()
            if row is None: raise ValidationError('Snapshot not found')
            rows=db.execute('SELECT kind,payload FROM records WHERE world_id=? AND version=? ORDER BY id',(world,version)).fetchall()
            source_rows=db.execute('SELECT id,title,text FROM sources WHERE world_id=? AND version=? ORDER BY id',(world,version)).fetchall()
        if len(rows)>1064: raise BudgetExceeded('Snapshot exceeds v0.1 bounds')
        facts=[];rules=[];all_facts=[];all_rules=[]
        for kind,payload in rows:
            obj=json.loads(payload)
            rec=Fact(obj['id'],Atom.parse(obj['atom']),obj['source_id'],obj.get('valid_from'),obj.get('valid_to')) if kind=='fact' else Rule.parse(obj)
            (all_facts if kind=='fact' else all_rules).append(rec)
            if active(rec,at): (facts if kind=='fact' else rules).append(rec)
        sources=tuple(dict(id=i,title=t,text=s) for i,t,s in source_rows)
        canonical=dict(world_id=world,version=version,sources=list(sources),facts=[f.json() for f in all_facts],rules=[r.json() for r in all_rules])
        if digest(canonical)!=row[0]: raise ValidationError('Snapshot content hash mismatch; database was modified outside the importer')
        return Snapshot(world,version,at.isoformat(),row[0],tuple(facts),tuple(rules),sources)
