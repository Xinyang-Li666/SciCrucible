"""Deterministic JSON-pointer mapping with complete raw-source retention."""
import copy
import re
from .store import digest
from .contracts import PROPERTY_SEMANTICS, validate_record
from .store import canonical

def pointer(value,path):
    if not isinstance(path,str) or not path.startswith('/'):raise ValueError('Only JSON pointers supported')
    for part in path[1:].split('/'):
        if re.search(r'~(?![01])',part):raise ValueError('Invalid JSON pointer escape')
        part=part.replace('~1','/').replace('~0','~')
        if isinstance(value,list):
            if not re.fullmatch(r'0|[1-9][0-9]*',part):raise ValueError('Invalid JSON array index')
            value=value[int(part)]
        else:value=value[part]
    return value

def adapt_literature(payload,mapping,profile):
    if not isinstance(mapping,dict) or set(mapping)!={'rows','identity','snapshot','properties'}:raise ValueError('Invalid mapping fields')
    rows=pointer(payload,mapping['rows'])
    if not isinstance(rows,list):raise ValueError('Mapped rows must be an array')
    records=[];log=[]
    for index,row in enumerate(rows):
        properties={}
        for name,spec in mapping['properties'].items():
            required = {'value','unit','basis'}
            declared = profile.get('property_rules', {}).get(name, {}).get('semantic_fields', {})
            optional = {'missing_reason'} | PROPERTY_SEMANTICS.intersection(declared)
            if not isinstance(spec,dict) or not required <= set(spec) or set(spec)-required-optional:
                raise ValueError('Invalid property mapping')
            value=pointer(row,spec['value']);unit=pointer(row,spec['unit'])
            properties[name]={'shape':'missing' if value is None else 'interval' if isinstance(value,dict) else 'point',
                              'raw_value':copy.deepcopy(value),'unit':unit,'basis':spec['basis']}
            if value is None:properties[name]['missing_reason']=pointer(row,spec['missing_reason']) if 'missing_reason' in spec else 'ambiguous'
            for key in spec.keys() & PROPERTY_SEMANTICS:
                try:
                    properties[name][key] = copy.deepcopy(pointer(row,spec[key]))
                except KeyError:
                    # Optional source fields are absent from the record unless supplied.
                    continue
            log.append({'source_pointer':mapping['rows']+'/'+str(index)+spec['value'],'property':name,'operation':'copy_unchanged','unit':unit})
        record={'schema_version':'materials-dataset/1.0','record_id':digest({'row':row,'index':index,'source':digest(payload)}),
                'record_kind':'literature_observation','source_snapshot_id':pointer(row,mapping['snapshot']),
                'source_record_locator':{'pointer':mapping['rows']+'/'+str(index)},
                'material_identity':{name:copy.deepcopy(pointer(row,path)) for name,path in mapping['identity'].items()},
                'properties':properties,'review_state':'not_reviewed','profile_id':profile['profile_id'],'profile_version':profile['profile_version']}
        issues=validate_record(record,profile)
        if issues:raise ValueError('Mapped record invalid: '+','.join(i['code'] for i in issues))
        records.append(record)
    return {'records':records,'review_inputs':records,'conversion_log':log,'unmapped_fields':{'raw_source':copy.deepcopy(payload),'policy':'retained in full; not implicitly accepted as structured facts'}}

def adapt_legacy_literature(payload,mapping,profile,snapshot_id):
    if not isinstance(snapshot_id,str) or not snapshot_id:raise ValueError('Explicit parsed snapshot identity required')
    if not isinstance(payload,dict) or not isinstance(payload.get('materials'),list):raise ValueError('Legacy materials array required')
    flattened=[];locators=[]
    for material_index,material in enumerate(payload['materials']):
        if not isinstance(material,dict) or not isinstance(material.get('tests'),list):raise ValueError('Legacy test array required')
        for test_index,test in enumerate(material['tests']):
            flattened.append({'material':copy.deepcopy(material.get('material',{})),'test':copy.deepcopy(test),
                              'doi':material.get('doi'),'snapshot_id':snapshot_id})
            locators.append(f'/materials/{material_index}/tests/{test_index}')
    result=adapt_literature({'records':flattened},mapping,profile)
    for record,locator in zip(result['records'],locators):record['source_record_locator']={'pointer':locator,'legacy_input_sha256':digest(payload)}
    result['unmapped_fields']['original_legacy_source']=copy.deepcopy(payload)
    result['conversion_log'].append({'operation':'flatten_material_tests_without_merging','original_row_pointers':locators})
    return result

def build_review_inputs(records,evidence,profile):
    """Translate reported facts only; use the existing A contract/checkers.

    Identity metadata units are not guessed. Complex descriptors remain explicit
    categorical JSON and the unchanged outer record is retained for review.
    """
    snapshots={s['snapshot_id']:s for s in evidence['parse_snapshots']}
    payload={'schema_version':'1.0','samples':[],'observations':[],'values':[],'transformations':[],'evidence_links':[]}
    conditions={};quantities={}
    def node(vid,raw,shape,unit,missing=None):
        payload['values'].append({'value_id':vid,'value_kind':'reported','shape':shape,'unit':unit,'payload':copy.deepcopy(raw),
                                 'uncertainty':None,'missing_reason':missing,'input_value_ids':[],'transformation_id':None})
    def link(lid,subject,predicate,obj,eids):
        payload['evidence_links'].append({'link_id':lid,'subject_id':subject,'predicate':predicate,'object_ref':obj,'evidence_ids':eids,'assessment_ids':[]})
        return lid
    for record in records:
        if validate_record(record,profile):raise ValueError('Invalid record for review adaptation')
        snapshot=snapshots.get(record['source_snapshot_id'])
        if snapshot is None:raise ValueError('Unknown source snapshot')
        oid=record['record_id'];sid='sample-'+oid
        eids=[e['evidence_id'] for e in evidence['evidence'] if e['source_snapshot_id']==record['source_snapshot_id']]
        def field_eids(path):
            if profile.get('schema_version')=='materials-profile/1.1':
                return record['material_identity']['field_provenance'][path]['evidence_ids']
            return eids
        sample_link=link('sample-link-'+oid,sid,'sample_identity',sid,field_eids('/material_identity/label'))
        payload['samples'].append({'sample_id':sid,'document_id':snapshot['document_id'],'label':str(record['material_identity'].get('label',oid)),
                                   'qualifiers':{},'evidence_link_ids':[sample_link]})
        event_link=link('event-link-'+oid,oid,'event_assignment',oid,eids)
        observation={'observation_id':oid,'source_group_id':record['source_snapshot_id'],'sample_id':sid,'conditions':{},
                     'event':{'kind':'single','stage':None,'replicate_id':None,'reported_n':None,'evidence_link_ids':[event_link]},'measurements':[]}
        for name,raw in record['material_identity'].items():
            if name=='label':continue
            if name=='field_provenance' and profile.get('schema_version')=='materials-profile/1.1':continue
            vid='condition-'+digest([oid,name])
            if raw is None:shape='missing';value=None;declared='string'
            elif isinstance(raw,(int,float)) and not isinstance(raw,bool):shape='point';value=raw;declared='number'
            else:shape='categorical';value=raw if isinstance(raw,str) and raw else canonical(raw);declared='string'
            node(vid,value,shape,None,'ambiguous' if shape=='missing' else None)
            observation['conditions'][name]=vid
            if raw is not None or name not in conditions:conditions[name]=declared
            observation['event']['evidence_link_ids'].append(link('condition-link-'+vid,vid,'condition_assignment',oid,field_eids('/material_identity/'+name.replace('~','~0').replace('/','~1'))))
        for name,prop in record['properties'].items():
            mid='measurement-'+digest([oid,name]);vid='value-'+digest([oid,name])
            node(vid,prop['raw_value'],prop['shape'],prop['unit'],prop.get('missing_reason'))
            property_path='/properties/'+name.replace('~','~0').replace('/','~1')
            lids=[link('unit-'+mid,mid,'value_unit',vid,field_eids(property_path)),link('assignment-'+mid,mid,'measurement_assignment',oid,field_eids(property_path))]
            observation['measurements'].append({'measurement_id':mid,'quantity_key':name,'raw_text':canonical(prop),'raw_value_id':vid,
                                               'normalized_value_id':None,'value_ids':[vid],'qualifiers':{},'evidence_link_ids':lids})
            quantities[name]='number'
        payload['observations'].append(observation)
    review_profile={'schema_version':'1.0','qualifier_fields':{},'critical_fields':[],
                    'task_requirements':{'condition_fields':conditions,'measurement_fields':quantities,'require_model_review':True}}
    return {'observations':payload,'profile':review_profile}
