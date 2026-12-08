"""Explicit task filtering without cross-method aggregation or imputation."""
from pathlib import Path
import hashlib
from .store import read_records,write,_read_batches,catalog_hash,read_catalog,digest
from .literature_adapter import pointer
from research_review.safety import validate_output_target

def export_dataset(dataset_root,requirements,output_dir,view=None):
    if not isinstance(requirements,dict):raise ValueError('Requirements must map JSON pointers to exact values')
    before=catalog_hash(dataset_root);dataset_id=read_catalog(dataset_root)['dataset_id']
    records=read_records(dataset_root);included=[];excluded=[]
    for record in records:
        reasons=[]
        for path,expected in requirements.items():
            try:actual=pointer(record,path)
            except (KeyError,IndexError,ValueError,TypeError):
                reasons.append(path)
                continue
            if actual!=expected:reasons.append(path)
        if reasons:excluded.append({'record_id':record['record_id'],'reason':'task_requirements_not_met','fields':reasons})
        else:included.append(record)
    if view is not None:
        from .field_rules import project_view
        profiles={}
        for batch in _read_batches(dataset_root):
            for r in batch['accepted']:profiles[r['record_id']]=batch['profile']
        included=[project_view(r,profiles[r['record_id']],view) for r in included]
    if catalog_hash(dataset_root)!=before:raise ValueError('Catalog changed during export')
    out=validate_output_target(output_dir,Path(__file__).resolve().parents[2],[dataset_root]);out.mkdir(parents=True)
    write(out/'records.json',included);write(out/'excluded.json',excluded)
    summary={'included':len(included),'excluded':len(excluded),'task_requirements':requirements,'physical_accuracy_verified':False}
    if view is not None:summary.update(view=view,projection_only=True,not_ingestion_records=True)
    summary.update(schema_version='scicrucible-material-export/1.0',dataset_id=dataset_id,catalog_sha256=before,requirements_sha256=digest(requirements),view=view,output_files={name:hashlib.sha256((out/name).read_bytes()).hexdigest() for name in ('records.json','excluded.json')})
    write(out/'manifest.json',summary)
    return summary
