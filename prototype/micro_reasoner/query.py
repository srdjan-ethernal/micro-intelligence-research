"""Symbolic FIND/FILTER/COUNT/explanation over one complete bounded snapshot."""
from .domain import Atom,ValidationError,unify,instantiate
from .logic import closure,classify,certificate

STATUSES={'SUPPORTED','REFUTED','CONFLICT'}

class QueryEngine:
    def __init__(self,snapshot):
        self.snapshot=snapshot
        self.known=closure(snapshot.facts,snapshot.rules)

    def metadata(self):
        s=self.snapshot
        return dict(world_id=s.world_id,version=s.version,as_of=s.as_of,snapshot_hash=s.content_hash,origin='symbolic_execution',model_called=False,scope_complete=True)

    @staticmethod
    def variables(pattern): return {v for v in pattern.args if v.startswith('?')}

    def _rows(self,pattern,filters,statuses):
        variables=self.variables(pattern)
        if not isinstance(filters,dict) or not set(filters)<=variables: raise ValidationError('Filters must refer to variables in the pattern')
        if not isinstance(statuses,list) or not statuses or any(not isinstance(s,str) or s not in STATUSES for s in statuses):
            raise ValidationError('Statuses must be a nonempty list of SUPPORTED, REFUTED or CONFLICT')
        for conditions in filters.values():
            if not isinstance(conditions,dict) or not conditions or set(conditions)-{'eq','ne'} or any(not isinstance(v,str) for v in conditions.values()):
                raise ValidationError('Filters support string eq/ne only')
        candidates=set()
        for atom in self.known:
            aligned=atom if atom.neg==pattern.neg else atom.opposite()
            if unify(pattern,aligned,{}) is not None: candidates.add(aligned)
        rows=[]
        for atom in sorted(candidates):
            bindings=unify(pattern,atom,{})
            if any(('eq' in c and bindings[v]!=c['eq']) or ('ne' in c and bindings[v]==c['ne']) for v,c in filters.items()): continue
            status=classify(self.known,atom)
            if status not in statuses: continue
            supports=[self.known[a] for a in (atom,atom.opposite()) if a in self.known]
            rows.append(dict(bindings=bindings,claim=atom.json(),status=status,evidence=sorted(set().union(*(s.ids for s in supports))),depth=max(s.depth for s in supports)))
        return rows

    def execute(self,spec):
        if not isinstance(spec,dict): raise ValidationError('Query must be an object')
        operation=spec.get('operation')
        allowed={'operation','pattern','filters','statuses','limit','distinct'}
        if set(spec)-allowed: raise ValidationError('Unexpected query fields')
        pattern=Atom.parse(spec.get('pattern'),pattern=operation!='explain')
        if operation=='explain':
            if set(spec)-{'operation','pattern'}: raise ValidationError('Explain accepts only a ground pattern')
            proposal=certificate(self.known,pattern,self.snapshot.facts,self.snapshot.rules)
            ids=set()
            for atom in (pattern,pattern.opposite()):
                if atom in self.known: ids.update(self.known[atom].ids)
            records=[f.json() for f in self.snapshot.facts if f.id in ids]+[r.json() for r in self.snapshot.rules if r.id in ids]
            source_ids={r['source_id'] for r in records}
            depth=max((self.known[a].depth for a in (pattern,pattern.opposite()) if a in self.known),default=0)
            return dict(self.metadata(),operation=operation,query=pattern.json(),status=proposal['answer'],verified=True,depth=depth,certificate=proposal,records=records,sources=[s for s in self.snapshot.sources if s['id'] in source_ids])
        if operation not in {'find','count'}: raise ValidationError('Operation must be find, count or explain')
        default=['SUPPORTED'] if operation=='count' else ['SUPPORTED','CONFLICT']
        statuses=spec.get('statuses',default)
        rows=self._rows(pattern,spec.get('filters',{}),statuses)
        base=dict(self.metadata(),operation=operation,pattern=pattern.json(),statuses=statuses,total_matches=len(rows))
        if operation=='count':
            if 'limit' in spec: raise ValidationError('COUNT does not accept a row limit; it counts the complete snapshot scope')
            distinct=spec.get('distinct')
            if distinct is not None:
                if not isinstance(distinct,list) or not distinct or any(not isinstance(v,str) or v not in self.variables(pattern) for v in distinct) or len(set(distinct))!=len(distinct):
                    raise ValidationError('Distinct must list unique variables in the pattern')
                count=len({tuple(row['bindings'][v] for v in distinct) for row in rows})
            else: count=len(rows)
            return dict(base,count=count,distinct=distinct,conflict_policy='excluded_by_default_unless_explicitly_requested')
        if 'distinct' in spec: raise ValidationError('Distinct is available for COUNT only')
        limit=spec.get('limit',100)
        if type(limit) is not int or not 1<=limit<=100: raise ValidationError('FIND limit must be 1..100')
        return dict(base,rows=rows[:limit],truncated=len(rows)>limit)
