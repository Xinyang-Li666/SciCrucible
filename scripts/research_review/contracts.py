"""Structural validation for the v1.0 observation exchange contract."""

import math


def _issue(code, path, details, severity="error", record_id=None, evidence_ids=None):
    return {"code": code, "record_id": record_id, "field_path": path,
            "severity": severity, "evidence_ids": evidence_ids or [], "details": details}


def _object(value, path, required, allowed, issues, record_id=None):
    if not isinstance(value, dict):
        issues.append(_issue("object_required", path, "Expected an object.", record_id=record_id))
        return False
    for key in required:
        if key not in value:
            issues.append(_issue("required_field_missing", f"{path}.{key}", "Required field is missing.", record_id=record_id))
    for key in value.keys() - allowed:
        issues.append(_issue("unknown_field", f"{path}.{key}", "Field is not part of the v1.0 contract.", record_id=record_id))
    return True


def _array(value, path, issues):
    if not isinstance(value, list):
        issues.append(_issue("array_required", path, "Expected an array."))
        return []
    return value


def _id_map(items, key, path, issues):
    result = {}
    for i, item in enumerate(_array(items, path, issues)):
        if not isinstance(item, dict):
            issues.append(_issue("object_required", f"{path}[{i}]", "Expected an object."))
            continue
        value = item.get(key)
        if not isinstance(value, str) or not value.strip():
            issues.append(_issue("invalid_id", f"{path}[{i}].{key}", "ID must be a non-empty string."))
        elif value in result:
            issues.append(_issue("duplicate_id", f"{path}[{i}].{key}", f"Duplicate ID: {value}.", record_id=value))
        else:
            result[value] = item
    return result


def _finite_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _declared_type_ok(value, specification):
    kind = specification.get("type") if isinstance(specification, dict) else specification
    if kind == "number":
        return _finite_number(value)
    if kind == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if kind == "string":
        return isinstance(value, str)
    if kind == "enum":
        return isinstance(value, str) and (not isinstance(specification, dict) or value in specification.get("values", []))
    return False


def _check_qualifiers(qualifiers, path, declared, issues, record_id):
    if not isinstance(qualifiers, dict):
        issues.append(_issue("invalid_container", path, "qualifiers must be an object.", record_id=record_id))
        return
    for key, value in qualifiers.items():
        if key not in declared:
            issues.append(_issue("unknown_domain_field", f"{path}.{key}", "Qualifier key is not declared by the profile.", record_id=record_id))
        elif not _declared_type_ok(value, declared[key]):
            issues.append(_issue("field_type_mismatch", f"{path}.{key}", "Qualifier value does not match its declared profile type.", record_id=record_id))


def _value_shape(value, path, issues):
    shape, payload = value.get("shape"), value.get("payload")
    reason, uncertainty, unit = value.get("missing_reason"), value.get("uncertainty"), value.get("unit")
    allowed_shapes = {"point", "interval", "bound", "categorical", "missing"}
    if shape not in allowed_shapes:
        issues.append(_issue("invalid_enum", f"{path}.shape", "Unknown value shape."))
        return
    if shape == "point" and not _finite_number(payload):
        issues.append(_issue("invalid_number", f"{path}.payload", "Point payload must be a finite number, not a boolean."))
    elif shape == "interval":
        valid = isinstance(payload, dict) and set(payload) == {"lower", "upper", "lower_inclusive", "upper_inclusive"}
        valid = valid and _finite_number(payload["lower"]) and _finite_number(payload["upper"])
        valid = valid and isinstance(payload["lower_inclusive"], bool) and isinstance(payload["upper_inclusive"], bool)
        valid = valid and payload["lower"] <= payload["upper"]
        if not valid:
            issues.append(_issue("invalid_interval", f"{path}.payload", "Interval requires finite ordered bounds and inclusivity booleans."))
    elif shape == "bound":
        valid = isinstance(payload, dict) and set(payload) == {"relation", "number"}
        valid = valid and payload["relation"] in {"lt", "le", "gt", "ge"} and _finite_number(payload["number"])
        if not valid:
            issues.append(_issue("invalid_bound", f"{path}.payload", "Bound requires lt/le/gt/ge and a finite number."))
    elif shape == "categorical":
        if not isinstance(payload, str) or not payload.strip():
            issues.append(_issue("invalid_categorical", f"{path}.payload", "Categorical payload must be non-empty text."))
        if unit is not None:
            issues.append(_issue("categorical_unit_must_be_null", f"{path}.unit", "Categorical values have no unit."))
    elif shape == "missing":
        if payload is not None or reason not in {"not_reported", "extraction_failed", "ambiguous", "not_applicable"} or uncertainty is not None:
            issues.append(_issue("missing_reason_required", path, "Missing values require null payload/uncertainty and a recognized missing_reason."))
    if shape != 'missing' and reason is not None:
        issues.append(_issue("unexpected_missing_reason", f"{path}.missing_reason", "Only missing values carry a missing_reason."))
    if uncertainty is not None:
        required = {"meaning", "symmetric", "unit", "reported_n"}
        if not isinstance(uncertainty, dict) or not required.issubset(uncertainty):
            issues.append(_issue("invalid_uncertainty", f"{path}.uncertainty", "Uncertainty requires meaning, symmetric, unit, and reported_n."))
        elif uncertainty["meaning"] not in {"sd", "se", "ci", "unspecified"}:
            issues.append(_issue("invalid_enum", f"{path}.uncertainty.meaning", "Unknown uncertainty meaning."))
        elif uncertainty["symmetric"] is not None and not _finite_number(uncertainty["symmetric"]):
            issues.append(_issue("invalid_number", f"{path}.uncertainty.symmetric", "Uncertainty must be finite numeric or null."))
        if isinstance(uncertainty,dict):
            allowed={'meaning','symmetric','unit','reported_n','minus','plus','confidence_level'}
            n=uncertainty.get('reported_n');sym=uncertainty.get('symmetric')
            valid=not(set(uncertainty)-allowed) and (n is None or isinstance(n,int) and not isinstance(n,bool) and n>0)
            if sym is None:
                valid=valid and all(_finite_number(uncertainty.get(k)) and uncertainty[k]>=0 for k in ('minus','plus'))
            else:valid=valid and _finite_number(sym) and sym>=0
            if uncertainty.get('meaning')=='ci':
                level=uncertainty.get('confidence_level');valid=valid and _finite_number(level) and 0<level<1
            if not valid:issues.append(_issue('invalid_uncertainty',path+'.uncertainty','Invalid uncertainty magnitude, repeat count, CI level or unknown field.'))


def validate_profile(profile):
    """Validate executable preparation settings, not an arbitrary JSON schema."""
    issues=[]
    allowed={'schema_version','mode','critical_fields','qualifier_fields','high_risk_rules','sample_rate','sample_minimum','sample_seed','bundle_limits','coverage_scope_ids','task_requirements','budget','required_questions'}
    if not _object(profile,'$.profile',{'schema_version','mode','critical_fields','sample_rate','sample_minimum','sample_seed','bundle_limits','task_requirements','budget'},allowed,issues):return issues
    if profile.get('schema_version')!='1.0' or profile.get('mode') not in ('light','standard','strict'):
        issues.append(_issue('invalid_profile','$.profile.mode','Expected schema 1.0 and light/standard/strict.'))
    rate=profile.get('sample_rate')
    if not _finite_number(rate) or not 0<=rate<=1:issues.append(_issue('invalid_profile','$.profile.sample_rate','Expected [0,1].'))
    for field in ('sample_minimum','sample_seed'):
        value=profile.get(field)
        if not isinstance(value,int) or isinstance(value,bool) or field=='sample_minimum' and value<0:issues.append(_issue('invalid_profile','$.profile.'+field,'Expected integer; minimum nonnegative.'))
    for field in ('critical_fields','coverage_scope_ids','required_questions','high_risk_rules'):
        value=profile.get(field,[])
        if not isinstance(value,list) or any(not isinstance(v,str) or not v for v in value):issues.append(_issue('invalid_profile','$.profile.'+field,'Expected nonempty string array.'))
    limits=profile.get('bundle_limits')
    if not isinstance(limits,dict) or set(limits)-{'max_items','max_input_chars'} or any(not isinstance(v,int) or isinstance(v,bool) or v<1 for v in limits.values()):
        issues.append(_issue('invalid_profile','$.profile.bundle_limits','Expected positive item/character limits.'))
    task=profile.get('task_requirements')
    if not isinstance(profile.get('budget'),dict):issues.append(_issue('invalid_profile','$.profile.budget','Expected budget object.'))
    if not isinstance(task,dict) or set(task)-{'condition_fields','measurement_fields','require_model_review'}:
        issues.append(_issue('invalid_profile','$.profile.task_requirements','Unknown task requirement.'))
    elif 'require_model_review' in task and not isinstance(task['require_model_review'],bool):issues.append(_issue('invalid_profile','$.profile.task_requirements','require_model_review must be boolean.'))
    return issues


def validate_observations(payload, profile):
    try:
        return _validate_observations(payload, profile)
    except (TypeError, KeyError, AttributeError, ValueError, OverflowError) as exc:
        return [_issue('malformed_input', '$', 'Invalid container, field type or reference: '+str(exc))]


def _validate_observations(payload, profile):
    """Return structured issues. Empty means structurally valid, not scientifically verified."""
    issues = []
    top = {"schema_version", "samples", "observations", "values", "transformations", "evidence_links"}
    _object(payload, "$", top, top, issues)
    if not isinstance(payload, dict):
        return issues
    if payload.get("schema_version") != "1.0":
        issues.append(_issue("schema_version_unsupported", "$.schema_version", "Expected schema version 1.0."))
    profile = profile if isinstance(profile, dict) else {}
    sample_fields = {"sample_id", "document_id", "label", "qualifiers", "evidence_link_ids"}
    observation_fields = {"observation_id", "source_group_id", "sample_id", "conditions", "event", "measurements"}
    event_fields = {"kind", "stage", "replicate_id", "reported_n", "evidence_link_ids"}
    measurement_fields = {"measurement_id", "quantity_key", "raw_text", "raw_value_id", "normalized_value_id", "value_ids", "qualifiers", "evidence_link_ids"}
    value_fields = {"value_id", "value_kind", "shape", "unit", "payload", "uncertainty", "missing_reason", "input_value_ids", "transformation_id"}
    transformation_fields = {"transformation_id", "rule_id", "rule_version", "input_value_ids", "output_value_id", "parameters", "evidence_ids"}
    link_fields = {"link_id", "subject_id", "predicate", "object_ref", "evidence_ids", "assessment_ids"}
    samples = _id_map(payload.get("samples"), "sample_id", "$.samples", issues)
    observations = _id_map(payload.get("observations"), "observation_id", "$.observations", issues)
    values = _id_map(payload.get("values"), "value_id", "$.values", issues)
    transformations = _id_map(payload.get("transformations"), "transformation_id", "$.transformations", issues)
    links = _id_map(payload.get("evidence_links"), "link_id", "$.evidence_links", issues)
    measurement_ids_seen = set()
    qualifier_fields = profile.get("qualifier_fields", {})
    for i, sample in enumerate(samples.values()):
        p = f"$.samples[{i}]"
        _object(sample, p, sample_fields, sample_fields, issues, sample.get("sample_id"))
        if not isinstance(sample.get('label'),str) or not sample['label'].strip():issues.append(_issue('invalid_text',p+'.label','Sample label must be nonempty text.'))
        if not isinstance(sample.get("document_id"), str) or not sample["document_id"]:
            issues.append(_issue("invalid_id", p + ".document_id", "document_id must be non-empty text.", record_id=sample.get("sample_id")))
        _check_qualifiers(sample.get("qualifiers"), p + ".qualifiers", qualifier_fields, issues, sample.get("sample_id"))
        if not isinstance(sample.get("evidence_link_ids"), list):
            issues.append(_issue("invalid_container", p + ".evidence_link_ids", "Expected an array."))
    for i, obs in enumerate(observations.values()):
        p = f"$.observations[{i}]"
        _object(obs, p, observation_fields, observation_fields, issues, obs.get("observation_id"))
        if not isinstance(obs.get('source_group_id'),str) or not obs['source_group_id'].strip():issues.append(_issue('invalid_id',p+'.source_group_id','Source group must be nonempty text.'))
        if obs.get("sample_id") not in samples:
            issues.append(_issue("unknown_reference", p + ".sample_id", "Unknown sample_id.", record_id=obs.get("observation_id")))
        if not isinstance(obs.get("conditions"), dict) or not isinstance(obs.get("measurements"), list):
            issues.append(_issue("invalid_container", p, "conditions must be a map and measurements an array."))
            continue
        declared_conditions = profile.get("task_requirements", {}).get("condition_fields", {})
        for field, value_id in obs["conditions"].items():
            if field not in declared_conditions:
                issues.append(_issue("unknown_domain_field", p + f".conditions.{field}", "Condition key is not declared by the profile."))
            if value_id not in values:
                issues.append(_issue("unknown_reference", p + f".conditions.{field}", "Condition points to an unknown value."))
            elif field in declared_conditions and values[value_id].get('shape') not in ('missing','interval','bound') and not _declared_type_ok(values[value_id].get("payload"), declared_conditions[field]):
                issues.append(_issue("field_type_mismatch", p + f".conditions.{field}", "Condition value does not match its profile type.", record_id=obs.get("observation_id")))
        ev = obs.get("event")
        _object(ev, p + ".event", event_fields, event_fields, issues, obs.get("observation_id"))
        if isinstance(ev, dict):
            if ev.get("kind") not in {"single", "replicate", "aggregate"}:
                issues.append(_issue("invalid_enum", p + ".event.kind", "Unknown event kind."))
            n = ev.get("reported_n")
            if n is not None and (not isinstance(n, int) or isinstance(n, bool) or n <= 0):
                issues.append(_issue("invalid_reported_n", p + ".event.reported_n", "reported_n must be a positive integer or null."))
            if ev.get("kind") == "aggregate" and n is None:
                issues.append(_issue("aggregate_n_unknown", p + ".event.reported_n", "Aggregate repeat count is unknown; retain null and resolve semantically.", severity="warning"))
        for j, measurement in enumerate(obs["measurements"]):
            mp = f"{p}.measurements[{j}]"
            if not _object(measurement, mp, measurement_fields, measurement_fields, issues, obs.get("observation_id")):
                continue
            mid = measurement.get("measurement_id")
            if not isinstance(mid,str) or not mid.strip():issues.append(_issue('invalid_id',mp+'.measurement_id','Measurement ID must be nonempty text.'))
            if not isinstance(measurement.get('raw_text'),str):issues.append(_issue('invalid_text',mp+'.raw_text','raw_text must preserve source text as a string.'))
            if mid in measurement_ids_seen:
                issues.append(_issue("duplicate_id", mp + ".measurement_id", "Duplicate measurement ID in payload.", record_id=mid))
            measurement_ids_seen.add(mid)
            if measurement.get("quantity_key") not in profile.get("task_requirements", {}).get("measurement_fields", {}):
                issues.append(_issue("unknown_domain_field", mp + ".quantity_key", "Measurement quantity is not declared by the profile.", record_id=mid))
            _check_qualifiers(measurement.get("qualifiers"), mp + ".qualifiers", qualifier_fields, issues, mid)
            for ref in measurement.get("value_ids", []):
                if ref not in values:
                    issues.append(_issue("unknown_reference", mp + ".value_ids", f"Unknown value {ref}.", record_id=mid))
            if measurement.get("raw_value_id") not in measurement.get("value_ids", []):
                issues.append(_issue("value_membership_invalid", mp + ".raw_value_id", "raw value must be listed in value_ids.", record_id=mid))
            nval = measurement.get("normalized_value_id")
            if nval is not None and nval not in measurement.get("value_ids", []):
                issues.append(_issue("value_membership_invalid", mp + ".normalized_value_id", "normalized value must be listed in value_ids.", record_id=mid))
    for i, value in enumerate(values.values()):
        p = f"$.values[{i}]"
        _object(value, p, value_fields, value_fields, issues, value.get("value_id"))
        if value.get("value_kind") not in {"reported", "converted", "derived", "inferred"}:
            issues.append(_issue("invalid_enum", p + ".value_kind", "Unknown value kind."))
        _value_shape(value, p, issues)
        tid=value.get('transformation_id')
        if value.get('value_kind') in ('converted','derived') and tid is None:
            issues.append(_issue('transformation_required',p+'.transformation_id','Converted/derived node requires a registered transformation.'))
        elif tid in transformations:
            trans=transformations[tid]
            if trans.get('output_value_id')!=value.get('value_id') or trans.get('input_value_ids')!=value.get('input_value_ids'):
                issues.append(_issue('transformation_binding_mismatch',p,'Value node and transformation must bind the same ordered inputs and output.'))
        if value.get("transformation_id") is not None and value["transformation_id"] not in transformations:
            issues.append(_issue("unknown_reference", p + ".transformation_id", "Unknown transformation."))
        if not isinstance(value.get("input_value_ids"), list):
            issues.append(_issue("invalid_container", p + ".input_value_ids", "Expected an array."))
        elif any(ref not in values for ref in value["input_value_ids"]):
            issues.append(_issue("unknown_reference", p + ".input_value_ids", "Unknown input value."))
    for i, trans in enumerate(transformations.values()):
        p = f"$.transformations[{i}]"
        _object(trans, p, transformation_fields, transformation_fields, issues, trans.get("transformation_id"))
        if trans.get("output_value_id") not in values:
            issues.append(_issue("unknown_reference", p + ".output_value_id", "Unknown output value."))
        if any(ref not in values for ref in trans.get("input_value_ids", [])):
            issues.append(_issue("unknown_reference", p + ".input_value_ids", "Unknown input value."))
    measurement_ids = {
        measurement.get("measurement_id")
        for obs in observations.values()
        for measurement in obs.get("measurements", [])
        if isinstance(measurement, dict) and isinstance(measurement.get("measurement_id"), str)
    }
    known_objects = set(samples) | set(observations) | set(values) | set(transformations) | measurement_ids | {sample.get("document_id") for sample in samples.values()}
    for i, link in enumerate(links.values()):
        p = f"$.evidence_links[{i}]"
        _object(link, p, link_fields, link_fields, issues, link.get("link_id"))
        if link.get("subject_id") not in known_objects or link.get("object_ref") not in known_objects:
            issues.append(_issue("unknown_reference", p, "EvidenceLink subject_id/object_ref must reference a registered ID."))
        if link.get("predicate") not in {"value_unit", "sample_identity", "condition_assignment", "event_assignment", "measurement_assignment"}:
            issues.append(_issue("invalid_enum", p + ".predicate", "Unknown evidence relation predicate."))
        if link.get("assessment_ids") != []:
            issues.append(_issue("assessment_not_allowed_in_prepare", p + ".assessment_ids", "A-stage contract does not accept semantic review results."))
    for collection, path in ((samples, "samples"), (observations, "observations")):
        for i, obj in enumerate(collection.values()):
            refs = obj.get("evidence_link_ids", []) if path == "samples" else obj.get("event", {}).get("evidence_link_ids", [])
            if any(ref not in links for ref in refs):
                issues.append(_issue("unknown_reference", f"$.{path}[{i}].evidence_link_ids", "Unknown evidence link."))
    return issues
