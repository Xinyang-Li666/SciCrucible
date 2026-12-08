"""Immutable batch publication with optimistic catalog concurrency."""
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

ROOT=Path(__file__).resolve().parents[2]

def canonical(data):return json.dumps(data,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def digest(data):return hashlib.sha256(canonical(data).encode('utf-8')).hexdigest()
def load(path):return json.loads(Path(path).read_text(encoding='utf-8'),parse_constant=lambda x:(_ for _ in ()).throw(ValueError('Nonfinite JSON')))
def write(path,data):Path(path).write_text(canonical(data)+'\n',encoding='utf-8')
def _sidecar_data(batch):
    result={'observations.jsonl':''.join(canonical(r)+'\n' for r in batch['accepted'] if r['record_kind'] in ('literature_observation','project_experiment')),
            'calculations.jsonl':''.join(canonical(r)+'\n' for r in batch['accepted'] if r['record_kind'] in ('mp_calculation','llm_mc_calculation')),
            'relations.jsonl':''.join(canonical(r)+'\n' for r in batch.get('relations',[])),
            'receipt.json':canonical({'batch_sha256':digest(batch),'status':'immutable_batch_copy'})+'\n',
            'provenance.json':canonical(batch.get('snapshot',batch.get('evidence',{})))+'\n'}
    if batch.get('source_kind') in ('graded_collection','graded_collection_selection'):result['quality.json']=canonical(batch['quality'])+'\n'
    return result

def _batch_files(batch):
    result={name:text.encode('utf-8') for name,text in _sidecar_data(batch).items()}
    if batch.get('source_kind') in ('llm_mc_calculation','project_experiment'):
        from .sources.llm_mc_adapter import bundle_files
        for name,data in bundle_files(batch['source_bundle']).items():
            target='source/'+name
            if target in result: raise ValueError('Source filename collision')
            result[target]=data
    return result

def _destination(path):
    requested=Path(os.path.abspath(path));path=requested.resolve()
    project=ROOT.resolve();formal=project/'database/datasets'
    temporary=Path(tempfile.gettempdir()).resolve()
    if requested==project or project in requested.parents:
        if requested.parent!=formal or path.parent!=formal or formal.resolve()!=formal:raise ValueError('Project datasets must stay in database/datasets without link redirection')
    elif path==project or project in path.parents:
        raise ValueError('Dataset aliases into protected project paths are not allowed')
    if not (path.parent==formal.resolve() or temporary in path.parents):raise ValueError('Use a registered dataset root or temporary test dataset')
    if path.suffix or path in (temporary,formal.resolve()):raise ValueError('Dataset must be a new named directory')
    return path

def initialize(root,dataset_id,profile_version):
    root=_destination(root)
    if not isinstance(dataset_id,str) or not re.fullmatch(r'[a-zA-Z0-9_-]+',dataset_id):raise ValueError('Invalid dataset ID')
    if not isinstance(profile_version,str) or not profile_version.strip():raise ValueError('Explicit profile version required')
    root.mkdir(parents=True,exist_ok=False)
    (root/'batches').mkdir()
    write(root/'manifest.json',{'schema_version':'materials-dataset/1.0','dataset_id':dataset_id,'profile_version':profile_version,'batches':[]})
    return {'catalog_sha256':catalog_hash(root)}

def _safe_child(root,relative):
    root=Path(root).resolve();candidate=root/relative;resolved=candidate.resolve()
    if root not in resolved.parents:raise ValueError('Dataset path escapes registered root')
    return candidate

def read_catalog(root):
    root=_destination(root);catalog=load(_safe_child(root,'manifest.json'))
    if not isinstance(catalog,dict) or not ({'schema_version','dataset_id','profile_version','batches'}<=set(catalog)) or catalog['schema_version']!='materials-dataset/1.0':raise ValueError('Dataset is not registered with a supported manifest')
    if set(catalog)-{'schema_version','dataset_id','profile_version','batches','retired'}:raise ValueError('Unsupported manifest keys')
    if not isinstance(catalog['dataset_id'],str) or not re.fullmatch(r'[a-zA-Z0-9_-]+',catalog['dataset_id']):raise ValueError('Invalid registered dataset identity')
    if not isinstance(catalog['profile_version'],str) or not catalog['profile_version'].strip():raise ValueError('Invalid registered profile version')
    if not isinstance(catalog['batches'],list) or not _safe_child(root,'batches').is_dir():raise ValueError('Registered batch directory required')
    retired=catalog.get('retired',[])
    if not isinstance(retired,list) or len(set(retired))!=len(retired) or not all(isinstance(x,str) and re.fullmatch(r'[0-9a-f]{64}',x) for x in retired):raise ValueError('Invalid retired batch ids')
    seen=set()
    for entry in catalog['batches']:
        if not isinstance(entry,dict) or set(entry)!={'batch_id','sha256'} or not isinstance(entry['batch_id'],str) or not re.fullmatch(r'[0-9a-f]{64}',entry['batch_id']) or entry['sha256']!=entry['batch_id'] or entry['batch_id'] in seen or entry['batch_id'] in set(retired):raise ValueError('Invalid registered batch identity')
        seen.add(entry['batch_id'])
    return catalog

def catalog_hash(root):return digest(read_catalog(root))

def commit_batch(batch_dir,dataset_root,expected_catalog_sha256):
    candidate=load(Path(batch_dir)/'batch.json') if (Path(batch_dir)/'batch.json').is_file() else {}
    if candidate.get('source_kind') is not None:raise ValueError('Source adapter not included in public candidate: '+str(candidate.get('source_kind')))
    if candidate.get('source_kind')=='llm_mc_calculation':
        from .sources.llm_mc_adapter import validate_test_target
        validate_test_target(candidate,dataset_root)
    if candidate.get("source_kind")=="project_experiment":
        from .sources.experiment_adapter import validate_test_target
        validate_test_target(candidate,dataset_root)
    root=_destination(dataset_root)
    read_catalog(root)
    descriptor=os.open(root/'.lock',os.O_CREAT|os.O_EXCL|os.O_WRONLY)
    try:
        os.close(descriptor)
        from .gate import verify_staged_batch
        batch=verify_staged_batch(Path(batch_dir))
        if batch.get('source_kind')=='explicit_relation':
            from .relations import verify_relation_batch
            verify_relation_batch(batch,root)
        batch_id=digest(batch)
        catalog=read_catalog(root)
        if any(r['profile_version']!=catalog['profile_version'] for r in batch['accepted']):raise ValueError('Dataset profile version differs from batch')
        if batch.get('source_kind') not in ('llm_mc_calculation','project_experiment') and catalog_hash(root)!=expected_catalog_sha256: raise ValueError('Catalog changed')
        if any(b['batch_id']==batch_id for b in catalog['batches']):
            # Reconcile an already stored response before applying stale catalog checks.
            for name,data in _batch_files(batch).items():
                if _safe_child(root,'batches/'+batch_id+'/'+name).read_bytes()!=data: raise ValueError('Corrupt committed batch')
            return {'status':'already_committed','batch_id':batch_id,'catalog_sha256':catalog_hash(root)}
        if catalog_hash(root)!=expected_catalog_sha256:raise ValueError('Catalog changed')
        if batch.get("source_kind")=="project_experiment":
            from .sources.experiment_adapter import verify_experiment_batch
            verify_experiment_batch(batch,dataset_root=root)
            for previous in _read_batches(root):
                if previous.get("source_kind")=="project_experiment" and set(batch["lineage_keys"]).intersection(previous["lineage_keys"]):raise ValueError("Experiment identity already registered")
        if batch.get('source_kind')=='llm_mc_calculation':
            from .sources.llm_mc_adapter import verify_calculation_batch
            verify_calculation_batch(batch,dataset_root=root)
            keys=set(batch['lineage_keys'])
            for previous in _read_batches(root):
                if previous.get('source_kind')=='llm_mc_calculation' and keys.intersection(previous['lineage_keys']):
                    raise ValueError('Calculation lineage already registered; reconcile previous receipt')
        if batch.get('source_kind')=='graded_collection':
            from material_collection.admission import verify_collection_target
            verify_collection_target(batch,root)
        if batch.get('source_kind')=='program_ia_peak_table':
            from material_collection.program_ia_table import verify_batch
            verify_batch(batch,root)
        if batch.get('source_kind')=='program_a5c_aging_text':
            from material_collection.program_a5c_aging_text import verify_batch
            verify_batch(batch,root)
        if batch.get('source_kind')=='program_rule_engine':
            from material_collection.program_rule_engine import verify_batch
            verify_batch(batch,root)
        if batch.get('source_kind')=='graded_collection_selection':
            from material_collection.selection import verify_target
            verify_target(batch,root)
        if batch.get('source_kind')=='certified_selection':
            from .certified_selection import verify_selection_target
            verify_selection_target(batch,root)
        destination=_safe_child(root,'batches/'+batch_id)
        if not destination.exists():
            temporary=Path(tempfile.mkdtemp(prefix='.publishing-',dir=root/'batches'))
            write(temporary/'batch.json',batch)
            for name,data in _batch_files(batch).items():
                path=temporary/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
            temporary.rename(destination)
        elif load(destination/'batch.json')!=batch:raise ValueError('Batch content conflict')
        for name,data in _batch_files(batch).items():
            if _safe_child(root,'batches/'+batch_id+'/'+name).read_bytes()!=data:raise ValueError('Incomplete or changed batch sidecar')
        catalog['batches'].append({'batch_id':batch_id,'sha256':digest(batch)})
        write(_safe_child(root,'manifest.pending.json'),catalog)
        os.replace(root/'manifest.pending.json',root/'manifest.json')
        return {'status':'committed','batch_id':batch_id,'catalog_sha256':catalog_hash(root)}
    finally:(root/'.lock').unlink()

def _read_batches(root):
    root=_destination(root);catalog=read_catalog(root)
    retired=set(catalog.get('retired',[]))
    for entry in catalog['batches']:
        bid=entry['batch_id']
        if bid in retired:continue
        if not re.fullmatch(r'[0-9a-f]{64}',bid):raise ValueError('Invalid batch path')
        batch=load(_safe_child(root,'batches/'+bid+'/batch.json'))
        if batch.get('source_kind') is not None:raise ValueError('Source adapter not included in public candidate: '+str(batch.get('source_kind')))
        if digest(batch)!=entry['sha256']:raise ValueError('Corrupt registered batch')
        for name,data in _batch_files(batch).items():
            if _safe_child(root,'batches/'+bid+'/'+name).read_bytes()!=data:raise ValueError('Corrupt batch collection')
        if batch.get('source_kind')=='llm_mc_calculation':
            from .sources.llm_mc_adapter import verify_calculation_batch
            verify_calculation_batch(batch)
        if batch.get("source_kind")=="project_experiment":
            from .sources.experiment_adapter import verify_experiment_batch
            verify_experiment_batch(batch)
        yield batch

def supersede_batch(old_batch_id,new_batch_dir,dataset_root,expected_catalog_sha256,reason='template supersede'):
    """Commit the replacement batch, then retire the old batch id (kept on disk, no longer exported).

    Requires the caller to hold user authorization for the catalog surgery; the old batch
    directory is preserved as immutable history. Raises when the old id is absent, already
    retired, or the catalog moved under this call."""
    candidate=load(Path(new_batch_dir)/"batch.json")
    if candidate.get("source_kind")=="project_experiment":
        raise ValueError("Experiment supersede is not implemented; use target-confirmed commit")
    root=_destination(dataset_root)
    read_catalog(root)
    if not isinstance(old_batch_id,str) or not re.fullmatch(r'[0-9a-f]{64}',old_batch_id):raise ValueError('Invalid old batch id')
    if not isinstance(reason,str) or not reason.strip():raise ValueError('Supersede reason required')
    descriptor=os.open(root/'.lock',os.O_CREAT|os.O_EXCL|os.O_WRONLY)
    try:
        os.close(descriptor)
        if catalog_hash(root)!=expected_catalog_sha256:raise ValueError('Catalog changed')
        from .gate import verify_staged_batch
        batch=verify_staged_batch(Path(new_batch_dir))
        new_id=digest(batch)
        catalog=read_catalog(root)
        if old_batch_id not in {b['batch_id'] for b in catalog['batches']}:
            raise ValueError('Old batch not registered')
        if old_batch_id in set(catalog.get('retired',[])):
            raise ValueError('Old batch already retired')
        if any(b['batch_id']==new_id for b in catalog['batches']):raise ValueError('Replacement batch already committed')
        if any(r['profile_version']!=catalog['profile_version'] for r in batch['accepted']):raise ValueError('Dataset profile version differs from batch')
        if batch.get('source_kind')=='program_rule_engine':
            from material_collection.program_rule_engine import verify_batch
            verify_batch(batch,root)
        destination=_safe_child(root,'batches/'+new_id)
        if not destination.exists():
            temporary=Path(tempfile.mkdtemp(prefix='.publishing-',dir=root/'batches'))
            write(temporary/'batch.json',batch)
            for name,data in _batch_files(batch).items():
                path=temporary/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
            temporary.rename(destination)
        elif load(destination/'batch.json')!=batch:raise ValueError('Batch content conflict')
        for name,data in _batch_files(batch).items():
            if _safe_child(root,'batches/'+new_id+'/'+name).read_bytes()!=data:raise ValueError('Incomplete or changed batch sidecar')
        catalog['batches']=[b for b in catalog['batches'] if b['batch_id']!=old_batch_id]
        catalog['batches'].append({'batch_id':new_id,'sha256':digest(batch)})
        catalog['retired']=sorted(set(catalog.get('retired',[]))|{old_batch_id})
        (root/'batches'/old_batch_id/'superseded.json').write_text(canonical({'superseded_by':new_id,'reason':reason})+'\n',encoding='utf-8')
        write(_safe_child(root,'manifest.pending.json'),catalog)
        os.replace(root/'manifest.pending.json',root/'manifest.json')
        return {'status':'superseded','old_batch_id':old_batch_id,'new_batch_id':new_id,'catalog_sha256':catalog_hash(root)}
    finally:(root/'.lock').unlink()

def read_records(root):
    return [record for batch in _read_batches(root) for record in batch['accepted']]

def read_relations(root):
    return [relation for batch in _read_batches(root) for relation in batch.get('relations',[])]
