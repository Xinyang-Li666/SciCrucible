"""Deterministic program checks; no semantic support is inferred."""

import math


def _issue(code, path, details, severity="error", record_id=None, evidence_ids=None):
    return {"code": code, "record_id": record_id, "field_path": path,
            "severity": severity, "evidence_ids": evidence_ids or [], "details": details}


def run_checks(observation_payload, evidence_payload, profile):
    issues = []
    values = {x.get("value_id"): x for x in observation_payload.get("values", []) if isinstance(x, dict)}
    for obs in observation_payload.get('observations',[]):
        for path in profile.get('critical_fields',[]):
            if path.startswith('conditions.'):
                key=path.split('.',1)[1]; vid=obs.get('conditions',{}).get(key)
                absent=vid is None or values.get(vid,{}).get('shape')=='missing'
            elif path.startswith('measurements.'):
                key=path.split('.',1)[1]
                measurements=[m for m in obs.get('measurements',[]) if m.get('quantity_key')==key]
                absent=not measurements or any(values.get(m.get('raw_value_id'),{}).get('shape')=='missing' for m in measurements)
            else:
                continue
            if absent:
                issues.append(_issue('critical_missing',path,'Task-critical field is absent/missing; record must be excluded for this task.',severity='warning',record_id=obs.get('observation_id')))
    links = observation_payload.get("evidence_links", [])
    samples={s['sample_id']:s for s in observation_payload.get('samples',[])}
    link_map={l['link_id']:l for l in links}
    seen_measurements={}
    for obs in observation_payload.get('observations',[]):
        for m in obs.get('measurements',[]):
            refs=set(m.get('evidence_link_ids',[]))|set(obs.get('event',{}).get('evidence_link_ids',[]))|set(samples.get(obs['sample_id'],{}).get('evidence_link_ids',[]))
            predicates={link_map[r].get('predicate') for r in refs if r in link_map and link_map[r].get('evidence_ids')}
            for missing in {'value_unit','sample_identity','condition_assignment','event_assignment','measurement_assignment'}-predicates:
                issues.append(_issue('required_relation_missing','measurements.'+m['quantity_key']+'.'+missing,
                                     'Required relation lacks cited evidence; semantic support remains unassessed.',
                                     severity='warning',record_id=obs['observation_id']))
            raw=values.get(m.get('raw_value_id'),{})
            reported=[values[v] for v in m.get('value_ids',[]) if v in values and values[v].get('value_kind')=='reported']
            if len({(v.get('unit'),repr(v.get('payload'))) for v in reported})>1:
                code='critical_conflict' if 'measurements.'+m['quantity_key'] in profile.get('critical_fields',[]) else 'source_conflict'
                issues.append(_issue(code,'measurements.'+m['quantity_key'],'Conflicting reported values retained; no majority resolution.',severity='warning',record_id=obs['observation_id']))
            key=(m.get('quantity_key'),raw.get('unit'),repr(raw.get('payload')))
            if key in seen_measurements:
                issues.append(_issue('possible_duplicate','measurements.'+m['quantity_key'],
                                     'Same quantity/value/unit; duplicate_of candidate '+seen_measurements[key]+'. Do not merge independent observations.',
                                     severity='warning',record_id=obs['observation_id']))
            else:seen_measurements[key]=obs['observation_id']
    valid_evidence_ids = {item.get("evidence_id") for item in evidence_payload.get("evidence", []) if isinstance(item, dict)}
    for i, link in enumerate(links):
        if isinstance(link, dict):
            issues.append(_issue("semantic_link_unassessed", f"$.evidence_links[{i}]",
                                 "A-stage does not import semantic review results; source location integrity never establishes relation support.",
                                 severity="warning", record_id=link.get("link_id"), evidence_ids=link.get("evidence_ids", [])))
            if any(evidence_id not in valid_evidence_ids for evidence_id in link.get("evidence_ids", [])):
                issues.append(_issue("unknown_evidence_reference", f"$.evidence_links[{i}].evidence_ids",
                                     "EvidenceLink references an evidence ID absent from the evidence payload.",
                                     record_id=link.get("link_id"), evidence_ids=link.get("evidence_ids", [])))
    graph = {key: list(value.get("input_value_ids", [])) for key, value in values.items()}
    visiting, visited = set(), set()
    def visit(node):
        if node in visiting:
            return True
        if node in visited or node not in graph:
            return False
        visiting.add(node)
        cyclic = any(visit(child) for child in graph[node])
        visiting.remove(node)
        visited.add(node)
        return cyclic
    if any(visit(node) for node in graph):
        issues.append(_issue("transformation_cycle", "$.values", "Value transformation graph contains a cycle."))
    conversions = {"um_s_to_mm_s": ("um/s", "mm/s", 0.001), "um/s_to_mm/s": ("um/s", "mm/s", 0.001),
                   "um_s_to_mm_s_v1": ("um/s", "mm/s", 0.001), "μm/s_to_mm/s": ("μm/s", "mm/s", 0.001),
                   "mm_min_to_mm_s": ("mm/min", "mm/s", 1.0 / 60.0), "mm/min_to_mm/s": ("mm/min", "mm/s", 1.0 / 60.0),
                   "g_s_to_mg_s": ("g/s", "mg/s", 1000.0), "g/s_to_mg/s": ("g/s", "mg/s", 1000.0)}
    for i, trans in enumerate(observation_payload.get("transformations", [])):
        if not isinstance(trans, dict):
            continue
        path = f"$.transformations[{i}]"
        if trans.get('rule_version') not in ('1','1.0'):
            issues.append(_issue('conversion_not_supported',path+'.rule_version','Unsupported rule version; do not execute transformation.',severity='warning'))
            continue
        rule = trans.get("rule_id")
        inputs = [values.get(ref) for ref in trans.get("input_value_ids", [])]
        output = values.get(trans.get("output_value_id"))
        if rule in conversions:
            source_unit, target_unit, factor = conversions[rule]
            expected = (source_unit, target_unit, factor)
        elif rule in {"difference_per_time", "difference_per_time_v1"}:
            if len(inputs) != 3 or any(item is None or item.get("shape") != "point" or not isinstance(item.get("payload"), (int, float)) or isinstance(item.get("payload"), bool) for item in inputs):
                issues.append(_issue("conversion_inputs_invalid", path, "difference_per_time requires ordered finite point inputs before, after, duration."))
                continue
            before, after, duration = [item["payload"] for item in inputs]
            if not all(math.isfinite(x) for x in (before, after, duration)) or duration <= 0:
                issues.append(_issue("conversion_inputs_invalid", path, "Duration must be finite and positive; inputs must be finite."))
                continue
            before_unit, after_unit, duration_unit = [item.get("unit") for item in inputs]
            seconds = {"s": 1.0, "min": 60.0, "h": 3600.0}
            if not isinstance(before_unit,str) or not before_unit or before_unit != after_unit or duration_unit not in seconds:
                issues.append(_issue("conversion_unit_mismatch", path, "Before/after units must match and duration must use s, min, or h."))
                continue
            expected_unit = before_unit + "/s"
            expected_value = (before - after) / (duration * seconds[duration_unit])
            if output is not None and (output.get("shape") != "point" or output.get("unit") != expected_unit or output.get("payload") != expected_value):
                issues.append(_issue("derived_value_mismatch", path + ".output_value_id", "Derived value differs from (before-after)/duration."))
            continue
        elif rule in {"area_normalization", "mass_rate_to_flux"}:
            params=trans.get('parameters',{})
            area=params.get('area_cm2'); area_refs=params.get('area_evidence_ids',[])
            if not isinstance(area,(int,float)) or isinstance(area,bool) or not math.isfinite(area) or area<=0 or params.get('area_definition')!='tested_exposed_area' or not area_refs or not all(e in valid_evidence_ids for e in area_refs):
                issues.append(_issue('conversion_not_supported',path,'Require explicit positive tested_exposed_area in cm2 and registered area evidence; dimensions alone are insufficient.',severity='warning'))
                continue
            expected=('mg/s','mg/cm²/s',1/area)
        else:
            issues.append(_issue("conversion_not_supported", path, "Unknown conversion rule; raw value is retained and no conversion is inferred.", severity="warning"))
            continue
        if len(inputs) != 1 or inputs[0] is None or output is None:
            issues.append(_issue("conversion_inputs_invalid", path, "Linear conversion requires one input and one registered output."))
            continue
        source, target, factor = expected
        raw, norm = inputs[0], output
        if raw.get("shape") != "point" or norm.get("shape") != "point" or raw.get("unit") != source or norm.get("unit") != target:
            issues.append(_issue("conversion_unit_mismatch", path, "Conversion units do not match the whitelist rule."))
            continue
        if not isinstance(raw.get("payload"), (int, float)) or isinstance(raw.get("payload"), bool) or not math.isfinite(raw["payload"]):
            issues.append(_issue("conversion_inputs_invalid", path, "Conversion input must be a finite point."))
        elif norm.get("payload") != raw["payload"] * factor:
            issues.append(_issue("derived_value_mismatch", path + ".output_value_id", "Converted value does not match the fixed factor."))
    return issues
