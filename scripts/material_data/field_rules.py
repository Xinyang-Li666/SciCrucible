"""Opt-in profile 1.1 typed fields and per-field provenance (no inference).

Record 1.0 and profile 1.0 meanings are unchanged. Extended metadata lives in
material_identity and numeric properties retain their established shape.
"""
import copy
import math
import re
from .contracts import PROPERTY_SEMANTICS
from .literature_adapter import pointer

AVAILABILITY = {'pre_design', 'as_made', 'post_test'}
MISSING = {'not_reported', 'extraction_failed', 'ambiguous', 'not_applicable'}


def extended(profile):
    return profile.get('schema_version') == 'materials-profile/1.1'


def property_pointer(name):
    return '/properties/' + name.replace('~', '~0').replace('/', '~1')


def _finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _validate_rule(rule):
    if not isinstance(rule, dict) or set(rule) - {'type', 'availability', 'nullable', 'values', 'units', 'bases', 'fields', 'items', 'minimum', 'maximum'}:
        raise ValueError('Invalid typed field declaration')
    kind = rule.get('type')
    if kind not in {'text', 'enum', 'number', 'quantity', 'object', 'array'}:
        raise ValueError('Unknown typed field type')
    if 'availability' in rule and rule['availability'] not in AVAILABILITY:
        raise ValueError('Unknown field availability')
    if 'nullable' in rule and type(rule['nullable']) is not bool:
        raise ValueError('nullable must be boolean')
    for key in ('minimum', 'maximum'):
        if key in rule and not _finite(rule[key]): raise ValueError('Finite field bound required')
    if kind == 'object':
        if not isinstance(rule.get('fields'), dict) or not rule['fields']: raise ValueError('Object fields required')
        for name, sub in rule['fields'].items():
            if not isinstance(name, str) or not name: raise ValueError('Field name required')
            _validate_rule(sub)
    if kind == 'array': _validate_rule(rule.get('items'))
    for key in ('values', 'units', 'bases'):
        if key in rule and (not isinstance(rule[key], list) or not rule[key] or any(not isinstance(v, str) or not v for v in rule[key])):
            raise ValueError('Explicit text choices required')
    if kind == 'quantity' and not {'units', 'bases'}.issubset(rule): raise ValueError('Quantity units and bases required')
    if kind == 'enum' and 'values' not in rule: raise ValueError('Enum choices required')


def validate_extension_profile(profile):
    rules = profile['field_rules']
    if not isinstance(rules, dict) or not rules: raise ValueError('Typed identity fields required')
    for path, rule in rules.items():
        if not isinstance(path, str) or not path.startswith('/material_identity/') or len(path.split('/')) != 3 or path.endswith('/field_provenance'):
            raise ValueError('Field rules declare complete top-level identity fields')
        _validate_rule(rule)
        if 'availability' not in rule: raise ValueError('Field availability required')
    props = profile['property_rules']
    if not isinstance(props, dict) or set(props) != set(profile['allowed_properties']): raise ValueError('Each property requires explicit metadata rules')
    for rule in props.values():
        required = {'bases', 'availability', 'required_context'}
        if not isinstance(rule, dict) or not required <= set(rule) or set(rule) - required - {'semantic_fields'}:
            raise ValueError('Invalid property metadata rule')
        if 'semantic_fields' in rule:
            semantics = rule['semantic_fields']
            if not isinstance(semantics, dict) or not semantics or set(semantics) - PROPERTY_SEMANTICS:
                raise ValueError('Invalid property semantic fields')
            kinds = {'qualifier': 'enum', 'uncertainty': 'number', 'uncertainty_text': 'text', 'reading_error': 'number'}
            for name, declaration in semantics.items():
                _validate_rule(declaration)
                if declaration['type'] != kinds[name]:
                    raise ValueError('Invalid property semantic field type')
        if not isinstance(rule['bases'], list) or not rule['bases'] or any(not isinstance(b, str) or not b for b in rule['bases']): raise ValueError('Property bases required')
        if rule['availability'] not in AVAILABILITY: raise ValueError('Unknown property availability')
        if not isinstance(rule['required_context'], list) or any(not isinstance(p, str) or not p.startswith('/material_identity/') for p in rule['required_context']): raise ValueError('Context pointers required')
    publication = profile['publication']
    if not isinstance(publication, dict) or set(publication) != {'minimum_review_mode', 'require_coverage', 'required_any_properties', 'excluded_when'}:
        raise ValueError('Explicit publication requirements required')
    if publication['minimum_review_mode'] not in ('light', 'standard', 'strict') or type(publication['require_coverage']) is not bool:
        raise ValueError('Invalid publication review requirements')
    if not isinstance(publication['required_any_properties'], list) or not publication['required_any_properties'] or any(n not in props for n in publication['required_any_properties']): raise ValueError('Target property alternatives required')
    if not isinstance(publication['excluded_when'], dict) or any(not isinstance(p, str) or not p.startswith('/material_identity/') or not isinstance(vals, list) for p, vals in publication['excluded_when'].items()): raise ValueError('Explicit exclusion conditions required')
    if not isinstance(profile['views'], dict) or not profile['views']: raise ValueError('Views required')
    for name, values in profile['views'].items():
        if not isinstance(name, str) or not name or not isinstance(values, list) or not values or any(v not in AVAILABILITY for v in values): raise ValueError('Invalid view declaration')


def _type_ok(value, rule):
    # Missing remains missing. Eligibility, not guessing, handles required values.
    if value is None: return rule.get('nullable', True)
    kind = rule['type']
    if kind == 'text': return isinstance(value, str) and bool(value.strip())
    if kind == 'enum': return isinstance(value, str) and value in rule['values']
    if kind == 'number':
        return _finite(value) and ('minimum' not in rule or value >= rule['minimum']) and ('maximum' not in rule or value <= rule['maximum'])
    if kind == 'object':
        return isinstance(value, dict) and set(value) == set(rule['fields']) and all(_type_ok(value[k], sub) for k, sub in rule['fields'].items())
    if kind == 'array': return isinstance(value, list) and all(_type_ok(v, rule['items']) for v in value)
    if kind == 'quantity':
        if not isinstance(value, dict) or set(value) != {'value', 'unit', 'basis'}: return False
        if value['value'] is None: return value['unit'] is None or value['unit'] in rule['units']
        return (value['unit'] in rule['units'] and value['basis'] in rule['bases'] and
                _type_ok(value['value'], {k: v for k, v in rule.items() if k in ('minimum', 'maximum')} | {'type': 'number'}))
    return False


def _valid_figure_binding(value, path):
    required = {'figure_id', 'receipt_sha256', 'image_sha256', 'page', 'region'}
    if not isinstance(value, dict) or not required <= set(value):
        return False
    allowed = required | ({'temperature_reading_error'} if path in (
        '/material_identity/temperature_K', '/material_identity/temperature_text',
        '/material_identity/temperature_as_reported') else set())
    if set(value) - allowed or not isinstance(value['figure_id'], str) or not value['figure_id'].strip():
        return False
    if any(not isinstance(value[k], str) or not re.fullmatch(r'[0-9a-f]{64}', value[k])
           for k in ('receipt_sha256', 'image_sha256')):
        return False
    region = value['region']
    if (type(value['page']) is not int or value['page'] < 1 or not isinstance(region, list)
            or len(region) != 4 or not all(_finite(x) for x in region)
            or not (0 <= region[0] < region[2] and 0 <= region[1] < region[3])):
        return False
    uncertainty = value.get('temperature_reading_error')
    return uncertainty is None or (_finite(uncertainty) and uncertainty >= 0)


def validate_extended_record(record, profile):
    if not extended(profile): return []
    issues = []
    def error(code, path, detail): issues.append({'code': code, 'path': path, 'severity': 'error', 'details': detail})
    identity = record.get('material_identity', {})
    if not isinstance(identity, dict): return issues
    rules = profile['field_rules']
    expected_names = {p.rsplit('/', 1)[1].replace('~1', '/').replace('~0', '~') for p in rules}
    if set(identity) != expected_names | {'field_provenance'}: error('undeclared_identity_field', '/material_identity', 'Use explicit null for missing declared fields; unknown fields stay in raw input')
    for path, rule in rules.items():
        try: value = pointer(record, path)
        except (KeyError, TypeError, ValueError): continue
        if not _type_ok(value, rule): error('typed_field', path, 'Value/type/unit/basis does not match explicit rule')
    # A reported lower bound is a different fact from an exact replicate count.
    if '/material_identity/hardness_replicates_min' in rules:
        lower = identity.get('hardness_replicates_min')
        exact = identity.get('hardness_replicates')
        qualifier = identity.get('hardness_replicates_qualifier')
        if lower is not None and (type(lower) is not int or lower < 1):
            error('replicate_lower_bound', '/material_identity/hardness_replicates_min', 'Lower bound must be a positive integer')
        if lower is not None and exact is not None:
            error('replicate_count_conflict', '/material_identity/hardness_replicates', 'Exact count and lower bound are mutually exclusive')
        if (lower is None) != (qualifier is None) or qualifier not in (None, 'at_least'):
            error('replicate_qualifier', '/material_identity/hardness_replicates_qualifier', 'Lower bound requires at_least qualifier')
    if '/material_identity/hardness_replicates_value' in rules:
        count = identity.get('hardness_replicates_value')
        qualifier = identity.get('hardness_replicates_qualifier')
        nullable = bool(rules.get('/material_identity/hardness_replicates_value', {}).get('nullable'))
        if count is None and qualifier is None and nullable:
            pass  # explicitly unreported count pair (relaxed profiles only)
        else:
            if type(count) is not int or count < 1:
                error('replicate_value', '/material_identity/hardness_replicates_value', 'Replicate value must be a positive integer')
            if qualifier not in ('exact', 'at_least'):
                error('replicate_qualifier', '/material_identity/hardness_replicates_qualifier', 'Replicate qualifier must be exact or at_least')
    if '/material_identity/replicates_qualifier' in rules:
        event = identity.get('event')
        count = event.get('reported_n') if isinstance(event, dict) else None
        qualifier = identity.get('replicates_qualifier')
        if count is not None or qualifier is not None:
            if type(count) is not int or count < 1:
                error('replicate_value', '/material_identity/event/reported_n', 'Replicate count requires a positive integer')
            if qualifier not in ('exact', 'at_least'):
                error('replicate_qualifier', '/material_identity/replicates_qualifier', 'Replicate qualifier must be exact or at_least')
    if '/material_identity/natural_aging_time_days' in rules:
        days = identity.get('natural_aging_time_days')
        if days is not None and (not _finite(days) or days <= 0):
            error('natural_aging_duration', '/material_identity/natural_aging_time_days', 'Natural aging time must be positive and finite')
    for name, prop in record.get('properties', {}).items():
        if name not in profile['property_rules'] or not isinstance(prop, dict):
            continue
        rule = profile['property_rules'][name]
        if prop.get('shape') != 'missing' and prop.get('basis') not in rule['bases']:
            error('property_basis', property_pointer(name), 'Property basis is not declared')
        for key, declaration in rule.get('semantic_fields', {}).items():
            if key in prop and not _type_ok(prop[key], declaration):
                error('property_semantics', property_pointer(name)+'/'+key, 'Property semantic value does not match explicit rule')
    provenance = identity.get('field_provenance')
    targets = set(rules) | {property_pointer(name) for name in record.get('properties', {})}
    if not isinstance(provenance, dict) or set(provenance) != targets:
        error('field_provenance_required', '/material_identity/field_provenance', 'Each structured field/property needs its own binding')
        return issues
    for path, binding in provenance.items():
        if not isinstance(binding, dict) or set(binding) - {'evidence_ids', 'origin', 'missing_reason', 'figure_binding'} or not {'evidence_ids', 'origin'}.issubset(binding):
            error('field_provenance', path, 'Invalid binding fields'); continue
        figure_origins = ('read_from_figure', 'read_from_figure_cv')
        if binding['origin'] not in ('reported', 'missing', *figure_origins):
            error('field_origin', path, 'Only raw reported/figure facts here; derived/predicted facts use the separate transformation/research layer')
        if ('figure_binding' in binding or binding['origin'] == 'read_from_figure_cv') and (
                binding['origin'] not in figure_origins or not _valid_figure_binding(binding.get('figure_binding'), path)):
            error('figure_binding', path, 'Figure binding requires valid hashes, region and figure provenance')
        eids = binding['evidence_ids']
        if not isinstance(eids, list) or any(not isinstance(e, str) or not e for e in eids) or len(eids) != len(set(eids)):
            error('field_evidence', path, 'Evidence IDs must be unique nonempty strings')
        try: value = pointer(record, path)
        except (KeyError, TypeError, ValueError): value = None
        missing = value is None or isinstance(value, dict) and value.get('shape') == 'missing'
        if isinstance(value, dict) and path.startswith('/properties/') and value.get('reading_error') is not None:
            if (binding['origin'] not in figure_origins or missing
                    or not _finite(value['reading_error']) or value['reading_error'] < 0):
                error('reading_error', path, 'Reading error belongs to a populated figure observation')
        if missing:
            if binding['origin'] != 'missing' or binding.get('missing_reason') not in MISSING:
                error('field_missing_reason', path, 'A missing field requires explicit missing origin and reason')
        elif binding['origin'] == 'missing' or not eids:
            error('field_evidence', path, 'A populated field requires evidence and nonmissing origin')
        elif binding.get('missing_reason') is not None:
            error('field_missing_reason', path, 'Populated fact cannot carry a missing reason')
    return issues


def validate_field_bindings(record, profile, evidence):
    issues = validate_extended_record(record, profile)
    if not extended(profile) or issues: return issues
    eids = {e['evidence_id']: e for e in evidence['evidence']}
    for path, binding in record['material_identity']['field_provenance'].items():
        for eid in binding['evidence_ids']:
            if eid not in eids or eids[eid]['source_snapshot_id'] != record['source_snapshot_id']:
                issues.append({'code': 'field_evidence_snapshot', 'path': path, 'severity': 'error', 'details': 'Field evidence must belong to its own frozen snapshot'})
    return issues


def missing_for_publication(record, profile):
    if not extended(profile): return []
    reasons = []
    for name, prop in record['properties'].items():
        if prop['shape'] == 'missing': continue
        for path in profile['property_rules'][name]['required_context']:
            try: value = pointer(record, path)
            except (KeyError, TypeError, ValueError): value = None
            if value is None or isinstance(value, dict) and value.get('value', 1) is None: reasons.append(path)
    if not any(record['properties'].get(n, {}).get('shape') in ('point', 'interval') for n in profile['publication']['required_any_properties']):
        reasons.append('required_target_not_reported')
    for path, values in profile['publication']['excluded_when'].items():
        try: actual = pointer(record, path)
        except (KeyError, TypeError, ValueError): continue
        if actual in values: reasons.append('excluded_condition:' + path)
    return reasons


def project_view(record, profile, name):
    if not extended(profile) or name not in profile['views']: raise ValueError('Unknown typed dataset view')
    allowed = set(profile['views'][name]); result = copy.deepcopy(record)
    keep = {p for p, rule in profile['field_rules'].items() if rule['availability'] in allowed}
    def project(value, rule):
        if value is None: return None
        if rule['type'] == 'object':
            return {k: project(value[k], sub) for k, sub in rule['fields'].items()
                    if sub.get('availability') is None or sub['availability'] in allowed}
        if rule['type'] == 'array': return [project(v, rule['items']) for v in value]
        return copy.deepcopy(value)
    result['material_identity'] = {p.rsplit('/', 1)[1].replace('~1', '/').replace('~0', '~'): project(pointer(record, p), profile['field_rules'][p]) for p in keep}
    result['properties'] = {k: copy.deepcopy(v) for k, v in record['properties'].items() if profile['property_rules'][k]['availability'] in allowed}
    keep |= {property_pointer(k) for k in result['properties']}
    result['material_identity']['field_provenance'] = {p: copy.deepcopy(v) for p, v in record['material_identity']['field_provenance'].items() if p in keep}
    return result


def input_template(profile, snapshot_id):
    """Empty extraction form; no claim that the source omitted a field."""
    if not extended(profile): raise ValueError('Typed template requires explicit profile 1.1')
    if not isinstance(snapshot_id, str) or not snapshot_id.strip(): raise ValueError('Explicit snapshot ID required')
    identity = {p.rsplit('/', 1)[1].replace('~1', '/').replace('~0', '~'): None for p in profile['field_rules']}
    paths = list(profile['field_rules']) + [property_pointer(n) for n in profile['allowed_properties']]
    identity['field_provenance'] = {p: {'origin': 'missing', 'missing_reason': 'ambiguous', 'evidence_ids': []} for p in paths}
    return {'records': [{'snapshot_id': snapshot_id, 'identity': identity,
                         'properties': {n: {'value': None, 'unit': None, 'missing_reason': 'ambiguous'} for n in profile['allowed_properties']}}]}
