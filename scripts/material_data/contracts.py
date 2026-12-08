"""Fail-closed outer contract for scoped material observations."""
import math

PROPERTY_SEMANTICS = frozenset({"qualifier", "uncertainty", "uncertainty_text", "reading_error"})

FIELDS={'schema_version','record_id','record_kind','source_snapshot_id','source_record_locator',
        'material_identity','properties','review_state','profile_id','profile_version'}

def validate_record(record, profile):
    issues=[]
    def error(code,path,details):
        issues.append({'code':code,'path':path,'severity':'error','details':details})
    if not isinstance(record,dict):
        error('object_required','$','Expected a record object');return issues
    if set(record)!=FIELDS:error('invalid_fields','$','Missing or unknown fields')
    if record.get('schema_version')!='materials-dataset/1.0':error('version','schema_version','Unsupported version')
    for key in ('record_id','source_snapshot_id','profile_id','profile_version'):
        if not isinstance(record.get(key),str) or not record[key].strip():error('invalid_id',key,'Non-empty text required')
    if isinstance(profile,dict):
        for key in ('profile_id','profile_version'):
            if key in profile and record.get(key)!=profile[key]:error('profile_mismatch',key,'Record must bind the declared profile identity and version')
    if record.get('record_kind') not in ('literature_observation','mp_calculation','llm_mc_calculation','project_experiment'):error('kind','record_kind','Unsupported source kind')
    if record.get('review_state') not in ('not_reviewed','partial','completed','source_validated','quarantined'):error('state','review_state','Unknown review state')
    for key in ('source_record_locator','material_identity'):
        if not isinstance(record.get(key),dict) or not record[key]:error('invalid_object',key,'Non-empty object required')
    properties=record.get('properties');allowed=profile.get('allowed_properties',{}) if isinstance(profile,dict) else {}
    if not isinstance(properties,dict) or not properties:
        error('properties','properties','Non-empty object required');return issues
    for name,value in properties.items():
        path='properties.'+str(name)
        if name not in allowed or not isinstance(value,dict):error('property',path,'Property not declared');continue
        required={'shape','raw_value','unit','basis'}
        optional = {'missing_reason'}
        if profile.get('schema_version') == 'materials-profile/1.1':
            declared = profile.get('property_rules', {}).get(name, {}).get('semantic_fields', {})
            optional |= PROPERTY_SEMANTICS.intersection(declared)
        if not required.issubset(value) or set(value)-required-optional:error('invalid_fields',path,'Invalid property fields');continue
        missing_unknown_unit=profile.get('schema_version')=='materials-profile/1.1' and value.get('shape')=='missing' and value.get('unit') is None
        if not missing_unknown_unit and value['unit'] not in allowed[name]:error('unit',path+'.unit','Unit not declared')
        shape=value['shape'];raw=value['raw_value']
        if shape=='missing' and value.get('missing_reason') not in ('not_reported','extraction_failed','ambiguous','not_applicable'):error('missing_reason',path,'Missing value requires an explicit reason')
        if shape!='missing' and value.get('missing_reason') is not None:error('missing_reason',path,'Nonmissing value cannot have a missing reason')
        finite=lambda x:isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x)
        if shape=='point' and not finite(raw):error('number',path,'Point requires a finite number')
        elif shape=='interval' and (not isinstance(raw,dict) or set(raw)!={'lower','upper','lower_inclusive','upper_inclusive'} or not finite(raw.get('lower')) or not finite(raw.get('upper')) or raw['lower']>raw['upper'] or not isinstance(raw['lower_inclusive'],bool) or not isinstance(raw['upper_inclusive'],bool)):error('interval',path,'Invalid interval')
        elif shape=='missing' and raw is not None:error('missing',path,'Missing must remain null')
        elif shape=='tensor':
            if record.get('record_kind') not in ('mp_calculation','llm_mc_calculation') or not isinstance(raw,list) or len(raw)!=6 or any(not isinstance(row,list) or len(row)!=6 or any(not finite(v) for v in row) for row in raw):error('tensor',path,'Computational elastic tensor requires finite 6x6 matrix')
        elif shape not in ('point','interval','missing'):error('shape',path,'Unsupported shape')
    if record.get('record_kind')!='llm_mc_calculation' and isinstance(profile,dict) and profile.get('schema_version')=='materials-profile/1.1':
        from .field_rules import validate_extended_record
        issues.extend(validate_extended_record(record,profile))
    return issues
