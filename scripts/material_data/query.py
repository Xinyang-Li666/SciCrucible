"""Bounded exact queries over verified, registered accepted batches only."""
import re
from .store import read_catalog, catalog_hash, _read_batches, digest, canonical
from .literature_adapter import pointer

def _get(record,path):
    try:return True,pointer(record,path)
    except (KeyError,IndexError,TypeError,ValueError,AttributeError):return False,None

def _project(record,columns):
    result={}
    for path in columns:
        found,value=_get(record,path)
        if not found:continue
        parts=[p.replace('~1','/').replace('~0','~') for p in path[1:].split('/')]
        node=result
        for part in parts[:-1]:node=node.setdefault(part,{})
        node[parts[-1]]=value
    return result

def query_dataset(dataset_root,*,record_ids,property_ids,where,columns,limit,max_chars,summary_only):
    if type(limit)!=int or not 1<=limit<=100 or type(max_chars)!=int or not 100<=max_chars<=20000:raise ValueError('Query budget out of range')
    if not isinstance(where,dict) or any(not isinstance(v,list) or any(not isinstance(x,str) or not x for x in v) for v in (record_ids,property_ids,columns)):raise ValueError('Invalid query selectors')
    if not isinstance(summary_only,bool):raise ValueError('Invalid summary-only flag')
    if not summary_only and not (record_ids or property_ids or where):raise ValueError('Record queries require an explicit selector')
    for path in [*where,*columns]:
        if not isinstance(path,str) or not path.startswith('/') or re.search(r'~(?![01])',path):raise ValueError('Only valid JSON pointers supported')
    catalog=read_catalog(dataset_root); before=catalog_hash(dataset_root)
    rows=[];seen={}
    for batch in _read_batches(dataset_root):
        bid=digest(batch)
        for record in batch['accepted']:
            rid=record['record_id']
            if rid in seen:raise ValueError('Duplicate record ID across registered sources: '+rid)
            seen[rid]=bid;rows.append((bid,record))
    after=catalog_hash(dataset_root)
    result=dict(schema_version='scicrucible-material-query/1.0',status='ok',dataset_id=catalog['dataset_id'],catalog_sha256=before,matched_records=0,returned_records=0,truncated=False,truncation_reason=None,records=[],summary={})
    if before!=after:
        result.update(status='conflict',truncated=True,truncation_reason='catalog_changed');return result
    unknown=set(record_ids)-set(seen)
    if unknown:raise ValueError('Unknown record IDs: '+','.join(sorted(unknown)))
    properties={p for _,r in rows for p in r.get('properties',{})}
    if set(property_ids)-properties:raise ValueError('Unknown properties: '+','.join(sorted(set(property_ids)-properties)))
    for path in [*where,*columns]:
        if not any(_get(r,path)[0] for _,r in rows):raise ValueError('Unknown field: '+path)
    matched=[(bid,r) for bid,r in rows if (not record_ids or r['record_id'] in record_ids) and (not property_ids or any(p in r.get('properties',{}) for p in property_ids)) and all(_get(r,p)[0] and _get(r,p)[1]==v for p,v in where.items())]
    result['matched_records']=len(matched)
    result['summary']={'fields':sorted({k for _,r in matched for k in r}),'record_kinds':sorted({r['record_kind'] for _,r in matched}),'properties':sorted({p for _,r in matched for p in r.get('properties',{})})}
    if not matched:result['status']='no_match'
    if summary_only:return result
    used=2
    for bid,r in matched:
        wrapper={'source':dict(dataset_id=catalog['dataset_id'],batch_id=bid,**{k:r[k] for k in ('record_id','source_snapshot_id','source_record_locator','review_state','record_kind')}),'data':_project(r,columns) if columns else r}
        size=len(canonical(wrapper))+(1 if result['records'] else 0)
        reason='limit' if len(result['records'])>=limit else 'max_chars' if used+size>max_chars else None
        if reason:
            result.update(truncated=True,truncation_reason=reason);break
        result['records'].append(wrapper);used+=size
    result['returned_records']=len(result['records'])
    return result

def capabilities():
    return {'schema_version':'scicrucible-material-capabilities/1.0','status':'ok',
            'contracts':{'query':'scicrucible-material-query/1.0','export':'scicrucible-material-export/1.0'},
            'commands':{**{name:{'script':'scripts/material_dataset.py','subcommand':name} for name in ('capabilities','init','template','prepare','stage','commit','query','export')},**{name:{'script':'scripts/evidence_query.py','subcommand':name} for name in ('probe','expand')}},
            'supported_record_kinds':['literature_observation'],
            'source_identity':['dataset_id','batch_id','record_id','source_snapshot_id','source_record_locator','review_state','record_kind']}
