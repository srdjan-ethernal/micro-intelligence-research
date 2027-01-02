"""Bounded closure and independent replay of model-proposed proof certificates."""
from dataclasses import dataclass
from .domain import Atom, ValidationError, BudgetExceeded, instantiate, unify, label

@dataclass(frozen=True)
class Support:
    ids: frozenset[str]
    depth: int
    fact_id: str | None = None
    rule_id: str | None = None
    premises: tuple[Atom,...] = ()

def closure(facts,rules,*,max_atoms=5000,max_work=200000):
    known={}
    for f in sorted(facts,key=lambda x:x.id): known.setdefault(f.atom,Support(frozenset([f.id]),0,fact_id=f.id))
    if len(known)>max_atoms: raise BudgetExceeded('Initial facts exceed closure atom limit')
    work=0;changed=True
    while changed:
        changed=False; before=list(sorted(known.items()))
        for rule in sorted(rules,key=lambda r:r.id):
            matches=[({},frozenset([rule.id]),0,())]
            for pattern in rule.body:
                next_matches=[]
                for bindings,ids,depth,premises in matches:
                    for atom,proof in before:
                        work+=1
                        if work>max_work: raise BudgetExceeded('Closure work limit reached; no definitive classification')
                        bound=unify(pattern,atom,bindings)
                        if bound is not None: next_matches.append((bound,ids|proof.ids,max(depth,proof.depth),premises+(atom,)))
                matches=next_matches
            for bindings,ids,depth,premises in matches:
                head=instantiate(rule.head,bindings)
                if head not in known:
                    if len(known)>=max_atoms: raise BudgetExceeded('Closure atom limit reached')
                    known[head]=Support(ids,depth+1,rule_id=rule.id,premises=premises);changed=True
    return known

def classify(known,claim): return label(claim in known,claim.opposite() in known)

def certificate(known,claim,facts,rules,*,max_steps=32):
    """Build a replayable symbolic certificate, explicitly not a model-generated proof."""
    reserved={r.id for r in (*facts,*rules)};steps=[];references={}
    def visit(atom,depth=0):
        if depth>max_steps: raise BudgetExceeded('Proof trace exceeds depth limit')
        if atom in references: return references[atom]
        support=known[atom]
        if support.fact_id:
            references[atom]=support.fact_id;return support.fact_id
        premises=[visit(p,depth+1) for p in support.premises]
        if len(steps)>=max_steps: raise BudgetExceeded('Proof trace exceeds step limit')
        index=len(steps)+1;sid=f'P{index}'
        while sid in reserved: index+=1;sid=f'P{index}'
        reserved.add(sid)
        steps.append(dict(id=sid,rule_id=support.rule_id,premises=premises,claim=atom.json()))
        references[atom]=sid
        return sid
    positive=visit(claim) if claim in known else None
    negative=visit(claim.opposite()) if claim.opposite() in known else None
    result=dict(action='answer',answer=classify(known,claim),proof=steps,positive=positive,negative=negative)
    replay(result,facts,rules,claim,max_steps=max_steps)
    return result

def replay(proposal,facts,rules,claim,*,max_steps=32):
    if proposal.get('answer') not in {'SUPPORTED','REFUTED','UNKNOWN','CONFLICT'}:
        raise ValidationError('Invalid answer status')
    steps=proposal.get('proof',[])
    if not isinstance(steps,list) or len(steps)>max_steps: raise ValidationError('Invalid proof length')
    available={f.id:(f.atom,frozenset([f.id])) for f in facts}
    by_rule={r.id:r for r in rules}
    used=set()
    for step in steps:
        if not isinstance(step,dict) or set(step)!={'id','rule_id','premises','claim'}: raise ValidationError('Invalid proof step')
        sid=step['id'];rid=step['rule_id'];premises=step['premises']
        if not isinstance(sid,str) or not sid or sid in available or sid in by_rule: raise ValidationError('Duplicate proof ID')
        if not isinstance(rid,str) or rid not in by_rule or not isinstance(premises,list): raise ValidationError('Unknown rule or invalid premises')
        rule=by_rule[rid]
        if len(premises)!=len(rule.body): raise ValidationError('Wrong premise count')
        bindings={};support=frozenset([rid])
        for pattern,pid in zip(rule.body,premises):
            if not isinstance(pid,str) or pid not in available: raise ValidationError('Premise unavailable or forward reference')
            atom,ids=available[pid];bindings=unify(pattern,atom,bindings)
            if bindings is None: raise ValidationError('Premises do not match rule')
            support|=ids
        result=Atom.parse(step['claim'])
        if instantiate(rule.head,bindings)!=result: raise ValidationError('Rule does not derive proposed atom')
        available[sid]=(result,support)
    for field,expected,required in [('positive',claim,proposal['answer'] in {'SUPPORTED','CONFLICT'}),('negative',claim.opposite(),proposal['answer'] in {'REFUTED','CONFLICT'})]:
        ref=proposal.get(field)
        if required:
            if not isinstance(ref,str) or ref not in available or available[ref][0]!=expected: raise ValidationError('Missing or incorrect support certificate')
            used.update(available[ref][1])
        elif ref is not None: raise ValidationError('Unexpected proof reference')
    return sorted(used)

def verify(proposal,visible_facts,visible_rules,snapshot,claim):
    # Replay uses only evidence actually shown to the model. It cannot silently repair a proof.
    evidence=replay(proposal,visible_facts,visible_rules,claim)
    # Definitive four-valued status also requires bounded, exhaustive full-snapshot closure.
    # This step is symbolic reasoning, not a capability attributed to the language model.
    known=closure(snapshot.facts,snapshot.rules)
    if classify(known,claim)!=proposal['answer']: raise ValidationError('Full-snapshot consistency/completeness check failed')
    return dict(verified=True,status=proposal['answer'],evidence=evidence,verification='proof_replay_and_bounded_full_snapshot_closure',snapshot_hash=snapshot.content_hash)
