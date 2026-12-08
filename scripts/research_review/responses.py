"""Strict local import and scoring for isolated pilot responses."""

import hashlib
import json


def validate_review_response(response, request):
    issues = []
    def issue(code, detail):
        issues.append({"code": code, "details": detail})
    if not isinstance(response, dict):
        return [{"code": "response_not_object", "details": "Response must be an object."}]
    allowed = {"request_id", "payload_sha256", "answers"}
    if set(response) - allowed:
        issue("unauthorized_fields", "Response contains fields outside the response contract.")
    if response.get("request_id") != request.get("request_id"):
        issue("request_id_mismatch", "Response belongs to another request.")
    if response.get("payload_sha256") != request.get("payload_sha256"):
        issue("payload_hash_mismatch", "Request payload fingerprint differs.")
    expected = {}
    for question in request.get("questions", []):
        for target in question.get("target_ids", []):
            expected[(question.get("question_id"), target)] = set(question.get("evidence_ids", []))
    answers = response.get("answers")
    if not isinstance(answers, list):
        return issues + [{"code": "answers_not_array", "details": "answers must be an array."}]
    seen = set()
    for answer in answers:
        if not isinstance(answer, dict) or set(answer) != {"question_id", "target_ids", "decision", "evidence_ids", "reason"}:
            issue("answer_schema_invalid", "Each answer must use the fixed answer fields.")
            continue
        if not isinstance(answer.get("question_id"),str) or not answer['question_id'].strip():
            issue('invalid_question_id','Question ID must be non-empty text.'); continue
        if not isinstance(answer.get("decision"),str) or answer.get("decision") not in {"supported", "conflict", "insufficient"}:
            issue("invalid_decision", "Decision is not in the allowed set.")
        if not isinstance(answer.get("reason"), str) or not answer['reason'].strip() or len(answer["reason"]) > 1000:
            issue("invalid_reason", "Reason must be text of at most 1000 characters.")
        if not isinstance(answer.get("evidence_ids"), list) or any(not isinstance(x, str) for x in answer["evidence_ids"]):
            issue("invalid_evidence_ids", "evidence_ids must be a string array.")
            continue
        targets = answer.get("target_ids")
        if not isinstance(targets, list) or not targets or any(not isinstance(t,str) or not t.strip() or len(t)>200 for t in targets):
            issue("invalid_targets", "target_ids must be a non-empty array.")
            continue
        allowed_evidence = set.intersection(*(expected.get((answer.get("question_id"), target), set()) for target in targets))
        if not set(answer["evidence_ids"]).issubset(allowed_evidence) or (answer.get('decision') in ('supported','conflict') and not answer['evidence_ids']):
            issue("evidence_out_of_scope", "Response cites evidence not supplied for this target.")
        for target in targets:
            key = (answer.get("question_id"), target)
            if key not in expected:
                issue("target_out_of_scope", "Answer target/question is not in request scope.")
                continue
            if key in seen:
                issue("duplicate_answer", "Duplicate answer for question and target.")
            seen.add(key)
    missing = set(expected) - seen
    if missing:
        issue("answers_incomplete", f"{len(missing)} required target-question answers are missing.")
    return issues


def import_review_response(response, request, audit):
    issues = validate_review_response(response, request)
    if issues:
        return {"status": "failed", "review_method": "model", "issues": issues, "facts_changed": False}
    return {"status": "completed", "review_method": "model", "request_id": request["request_id"],
            "payload_sha256": request["payload_sha256"], "answers": response["answers"],
            "audit": audit, "facts_changed": False}


def score_pilot(imported, reference, mutation_manifest):
    if imported.get("status") != "completed":
        return {"status": "not_scorable", "scored": None, "token_usage": None, "cost": None}
    if reference.get("reference_hashes_verified") is not True or not reference.get("confirmed_targets"):
        return {"status": "not_scorable", "scored": None, "reason": "confirmed reference unavailable or hash-unverified", "token_usage": None, "cost": None}
    expected = mutation_manifest.get("cases", {})
    answers = imported.get("answers", [])
    metrics = {"status": "scored_fixture_or_run", "cases": {}, "clean": {}, "token_usage": None, "cost": None,
               "whole_paper_completeness_confirmed": False}
    by_target = {}
    for answer in answers:
        for target in answer.get("target_ids", []):
            by_target.setdefault((target,answer.get("question_id")),[]).append(answer)
    clean_map=mutation_manifest.get("clean_target_map",{})
    clean_counts={"supported":0,"false_positive_conflict":0,"abstained":0,"missing":0,"unscored":0}
    for target,reference_id in clean_map.items():
        if reference_id not in reference["confirmed_targets"]:
            clean_counts["unscored"]+=1; continue
        rows=[a for (tid,_),items in by_target.items() if tid==target for a in items]
        if not rows: clean_counts["missing"]+=1
        elif any(a["decision"]=="conflict" for a in rows): clean_counts["false_positive_conflict"]+=1
        elif all(a["decision"]=="insufficient" for a in rows): clean_counts["abstained"]+=1
        else: clean_counts["supported"]+=1
    metrics["clean"]=clean_counts
    for target, truth in expected.items():
        qid=truth.get("question_id")
        rows=by_target.get((target,qid),[])
        decision=rows[0].get("decision") if rows else None
        scorable=bool(truth.get("scorable"))
        if not scorable: outcome="unscored"
        elif decision=="conflict": outcome="needs_semantic_review" if truth.get('issue_type')=='unsupported_condition_claim' else "detected"
        elif decision=="insufficient": outcome="safe_abstention" if truth.get('issue_type')=='unsupported_condition_claim' else "abstained"
        elif decision=="supported": outcome="unsupported_pass" if truth.get("issue_type")=="unsupported_condition_claim" else "missed"
        else: outcome="missing"
        metrics["cases"][target] = {"expected_issue": truth.get("issue_type"),"question_id":qid,
                                    "decision":decision,"outcome":outcome,"scorable":scorable,
                                    "reference_locator":truth.get("reference_locator"),"reason":truth.get("reason")}
    return metrics
