"""Small explicit question grammar. No general NLU or model calls."""
import re
import unicodedata
from .domain import ValidationError,identifier

def normalize(value): return unicodedata.normalize('NFC',value).casefold()

def parse_question(text,snapshot,location_predicate='located_in'):
    identifier(location_predicate)
    if not isinstance(text,str) or not text.strip() or len(text)>500: raise ValidationError('Question must contain 1..500 characters')
    text=unicodedata.normalize('NFC',text.strip()).rstrip('?').strip()
    entities={term for f in snapshot.facts for term in f.atom.args}
    entities.update(term for r in snapshot.rules for a in (*r.body,r.head) for term in a.args if not term.startswith('?'))
    def resolve(name):
        matched=sorted(e for e in entities if normalize(e)==normalize(name.strip()))
        if len(matched)!=1: raise ValidationError('Unknown or ambiguous entity: '+name.strip())
        return matched[0]
    match=re.fullmatch(r'(?:where\s+is|gde\s+se\s+nalazi|gdje\s+se\s+nalazi)\s+(.+)',text,re.IGNORECASE)
    if match:
        return dict(operation='find',pattern=dict(pred=location_predicate,args=[resolve(match[1]),'?location'],neg=False))
    match=re.fullmatch(r'is\s+(.+?)\s+located\s+in\s+(.+)',text,re.IGNORECASE)
    if not match: match=re.fullmatch(r'da\s+li\s+se\s+(.+?)\s+nalazi\s+u\s+(.+)',text,re.IGNORECASE)
    if match:
        return dict(operation='explain',pattern=dict(pred=location_predicate,args=[resolve(match[1]),resolve(match[2])],neg=False))
    raise ValidationError('Unsupported question. Use "Where is Neral?", "Gde se nalazi Neral?", or "Is Neral located in Sava?". Structured queries support other predicates.')
