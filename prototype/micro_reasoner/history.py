"""Version comparison at the same explicit timestamp, without changing either version."""
from .domain import ValidationError

def compare(before,after):
    if before.world_id!=after.world_id or before.as_of!=after.as_of:
        raise ValidationError('Compare versions of the same world at the same as_of instant')
    def changes(old,new):
        left={x['id']:x for x in old};right={x['id']:x for x in new}
        return dict(added=[right[k] for k in sorted(right.keys()-left.keys())],removed=[left[k] for k in sorted(left.keys()-right.keys())],modified=[dict(id=k,before=left[k],after=right[k]) for k in sorted(left.keys()&right.keys()) if left[k]!=right[k]])
    return dict(origin='snapshot_comparison',model_called=False,world_id=before.world_id,as_of=before.as_of,from_version=before.version,to_version=after.version,from_hash=before.content_hash,to_hash=after.content_hash,facts=changes([f.json() for f in before.facts],[f.json() for f in after.facts]),rules=changes([r.json() for r in before.rules],[r.json() for r in after.rules]),sources=changes(before.sources,after.sources),scope='active_records_at_as_of; inactive record edits are not shown')
