"""Finite signed Horn rules. No functions, existential heads or negation-as-failure."""
from __future__ import annotations
from dataclasses import dataclass
import hashlib
import json
import re

class ValidationError(ValueError): pass
class BudgetExceeded(RuntimeError): pass

def identifier(value):
    if not isinstance(value,str) or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,120}',value):
        raise ValidationError('Invalid identifier')
    return value

@dataclass(frozen=True,order=True)
class Atom:
    pred: str
    args: tuple[str,...]
    neg: bool = False

    @classmethod
    def parse(cls, value, *, pattern=False):
        if not isinstance(value,dict) or set(value)-{'pred','args','neg'}:
            raise ValidationError('Atom requires pred, args, optional neg')
        pred=identifier(value.get('pred'))
        args=value.get('args')
        neg=value.get('neg',False)
        if not isinstance(args,list) or not 1<=len(args)<=4 or type(neg) is not bool:
            raise ValidationError('Atom arity must be 1..4 and neg must be boolean')
        for term in args:
            if not isinstance(term,str) or not term or len(term)>200:
                raise ValidationError('Invalid term')
            if term.startswith('?') and (not pattern or not re.fullmatch(r'\?[A-Za-z][A-Za-z0-9_]*',term)):
                raise ValidationError('Variables allowed only in rule patterns')
        return cls(pred,tuple(args),neg)

    def json(self): return dict(pred=self.pred,args=list(self.args),neg=self.neg)
    def opposite(self): return Atom(self.pred,self.args,not self.neg)

@dataclass(frozen=True)
class Fact:
    id: str
    atom: Atom
    source_id: str
    valid_from: str | None = None
    valid_to: str | None = None

    def json(self):
        return dict(id=self.id,atom=self.atom.json(),source_id=self.source_id,valid_from=self.valid_from,valid_to=self.valid_to)

@dataclass(frozen=True)
class Rule:
    id: str
    body: tuple[Atom,...]
    head: Atom
    source_id: str
    valid_from: str | None = None
    valid_to: str | None = None

    @classmethod
    def parse(cls,value):
        if not isinstance(value,dict): raise ValidationError('Rule must be an object')
        body=value.get('body')
        if not isinstance(body,list) or not 1<=len(body)<=4:
            raise ValidationError('Rule requires 1..4 premises')
        atoms=tuple(Atom.parse(a,pattern=True) for a in body)
        head=Atom.parse(value.get('head'),pattern=True)
        variables=lambda group:{x for a in group for x in a.args if x.startswith('?')}
        if not variables((head,))<=variables(atoms):
            raise ValidationError('Rule head contains unbound variables')
        return cls(identifier(value.get('id')),atoms,head,identifier(value.get('source_id')),value.get('valid_from'),value.get('valid_to'))

    def json(self):
        return dict(id=self.id,body=[a.json() for a in self.body],head=self.head.json(),source_id=self.source_id,valid_from=self.valid_from,valid_to=self.valid_to)

def unify(pattern, atom, bindings):
    if (pattern.pred,pattern.neg,len(pattern.args)) != (atom.pred,atom.neg,len(atom.args)): return None
    result=dict(bindings)
    for p,v in zip(pattern.args,atom.args):
        if p.startswith('?'):
            if p in result and result[p]!=v: return None
            result[p]=v
        elif p!=v: return None
    return result

def instantiate(pattern,bindings):
    return Atom(pattern.pred,tuple(bindings.get(x,x) for x in pattern.args),pattern.neg)

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

def label(positive,negative):
    return 'CONFLICT' if positive and negative else 'SUPPORTED' if positive else 'REFUTED' if negative else 'UNKNOWN'
