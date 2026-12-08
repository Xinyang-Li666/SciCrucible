"""Source, parse-snapshot, locator, and quote integrity checks."""

import hashlib
import math
from pathlib import Path
from pathlib import PureWindowsPath


def _issue(code, path, details, severity="error", record_id=None, evidence_ids=None):
    return {"code": code, "record_id": record_id, "field_path": path,
            "severity": severity, "evidence_ids": evidence_ids or [], "details": details}


def _items(payload, key, id_field, fields, issues):
    items = payload.get(key) if isinstance(payload, dict) else None
    if not isinstance(items, list):
        issues.append(_issue("array_required", f"$.{key}", "Expected an array."))
        return []
    out, seen = [], set()
    for i, item in enumerate(items):
        p = f"$.{key}[{i}]"
        if not isinstance(item, dict):
            issues.append(_issue("object_required", p, "Expected an object."))
            continue
        for field in fields:
            if field not in item:
                issues.append(_issue("required_field_missing", p + "." + field, "Required field is missing."))
        for field in item.keys() - fields:
            issues.append(_issue("unknown_field", p + "." + field, "Field is not part of the v1.0 contract."))
        ident = item.get(id_field)
        if ident is None and key == "coverage_scopes":
            out.append(item)
            continue
        if not isinstance(ident, str) or not ident.strip():
            issues.append(_issue("invalid_id", p + "." + id_field, "ID must be non-empty text."))
        elif ident in seen:
            issues.append(_issue("duplicate_id", p + "." + id_field, "Duplicate ID."))
        else:
            seen.add(ident)
        out.append(item)
    return out


def _inside(root, relative):
    if not isinstance(relative, str) or not relative or Path(relative).is_absolute() or PureWindowsPath(relative).is_absolute():
        return None
    candidate = (root / relative).resolve()
    try:
        candidate.relative_to(root.resolve())
    except ValueError:
        return None
    return candidate


def _sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def validate_evidence(payload, source_root):
    try:
        return _validate_evidence(payload,source_root)
    except (TypeError,KeyError,AttributeError,ValueError,OSError) as exc:
        return [_issue('malformed_evidence','$','Invalid evidence container, identifier, locator or file: '+str(exc))]


def _validate_evidence(payload, source_root):
    """Validate source hashes and exact text spans; does not judge semantic support."""
    issues = []
    root = Path(source_root)
    if not isinstance(payload, dict):
        return [_issue("object_required", "$", "Expected an object.")]
    docs = _items(payload, "documents", "document_id", {"document_id", "document_group_id", "source_path", "source_sha256", "role"}, issues)
    snaps = _items(payload, "parse_snapshots", "snapshot_id", {"snapshot_id", "document_id", "text_path", "text_sha256", "parser_name", "parser_version", "parser_options"}, issues)
    evs = _items(payload, "evidence", "evidence_id", {"evidence_id", "source_snapshot_id", "source_group_id", "locator", "quote", "alignment_status", "scope_id"}, issues)
    scopes = _items(payload, "coverage_scopes", "scope_id", {"scope_id", "document_id", "pages", "region_ids", "inventoried_by", "parse_status", "expected_targets", "unresolved_regions", "shared_parser"}, issues)
    doc_by_id = {x.get("document_id"): x for x in docs}
    snap_by_id = {x.get("snapshot_id"): x for x in snaps}
    scope_ids = {x.get("scope_id") for x in scopes}
    texts = {}
    for i, doc in enumerate(docs):
        p = f"$.documents[{i}]"
        if doc.get("role") not in {"main", "supplement", "correction"}:
            issues.append(_issue("invalid_enum", p + ".role", "Unknown document role."))
        path = _inside(root, doc.get("source_path"))
        if path is None:
            issues.append(_issue("path_outside_source_root", p + ".source_path", "Path is absolute, empty, or escapes source_root."))
        elif not path.is_file():
            issues.append(_issue("source_file_missing", p + ".source_path", "Source file does not exist."))
        elif _sha(path) != doc.get("source_sha256"):
            issues.append(_issue("source_hash_mismatch", p + ".source_sha256", "Source file SHA-256 differs."))
    for i, snap in enumerate(snaps):
        p = f"$.parse_snapshots[{i}]"
        if snap.get("document_id") not in doc_by_id:
            issues.append(_issue("unknown_reference", p + ".document_id", "Unknown document."))
        path = _inside(root, snap.get("text_path"))
        if path is None:
            issues.append(_issue("path_outside_source_root", p + ".text_path", "Path is absolute, empty, or escapes source_root."))
        elif not path.is_file():
            issues.append(_issue("parse_text_missing", p + ".text_path", "Parse text does not exist."))
        else:
            actual = _sha(path)
            if actual != snap.get("text_sha256"):
                issues.append(_issue("text_hash_mismatch", p + ".text_sha256", "Parse text SHA-256 differs."))
            else:
                try:
                    texts[snap.get("snapshot_id")] = path.read_text(encoding="utf-8")
                except UnicodeError:
                    issues.append(_issue("parse_text_encoding", p + ".text_path", "Parse text is not valid UTF-8."))
    for i, ev in enumerate(evs):
        p = f"$.evidence[{i}]"
        snap_id = ev.get("source_snapshot_id")
        if snap_id not in snap_by_id:
            issues.append(_issue("unknown_reference", p + ".source_snapshot_id", "Unknown parse snapshot.", record_id=ev.get("evidence_id")))
        if ev.get("scope_id") not in scope_ids:
            issues.append(_issue("unknown_reference", p + ".scope_id", "Unknown coverage scope."))
        if ev.get("alignment_status") not in {"exact", "fuzzy", "unresolved"}:
            issues.append(_issue("invalid_enum", p + ".alignment_status", "Unknown alignment status."))
        loc = ev.get("locator")
        if not isinstance(loc, dict) or loc.get("kind") not in {"text", "pdf"}:
            issues.append(_issue("invalid_locator", p + ".locator", "Locator kind must be text or pdf."))
            continue
        if loc["kind"] == "text":
            if set(loc) != {"kind", "start", "end"}:
                issues.append(_issue("invalid_locator", p + ".locator", "Text locator only accepts kind/start/end."))
            start, end = loc.get("start"), loc.get("end")
            text = texts.get(snap_id)
            if not isinstance(start, int) or isinstance(start, bool) or not isinstance(end, int) or isinstance(end, bool) or start < 0 or end <= start:
                issues.append(_issue("invalid_locator", p + ".locator", "Text offsets use zero-based half-open [start,end)."))
            elif text is not None and end > len(text):
                issues.append(_issue("invalid_locator", p + ".locator", "Text end offset exceeds parse snapshot."))
            elif ev.get("alignment_status") == "exact":
                quote = ev.get("quote")
                if not isinstance(quote, str) or text is None or text[start:end] != quote:
                    issues.append(_issue("quote_mismatch", p + ".quote", "Exact quote does not match the referenced parse text."))
        else:
            if set(loc) != {"kind", "page_no", "bbox", "table_id", "row", "column"}:
                issues.append(_issue("invalid_locator", p + ".locator", "PDF locator requires kind/page_no/bbox/table_id/row/column."))
            page = loc.get("page_no")
            if not isinstance(page, int) or isinstance(page, bool) or page < 1:
                issues.append(_issue("invalid_locator", p + ".locator.page_no", "PDF physical page numbers start at 1."))
            bbox = loc.get("bbox")
            if bbox is not None:
                keys = {"l", "t", "r", "b", "coord_origin", "unit", "page_width", "page_height"}
                valid = isinstance(bbox, dict) and set(bbox) == keys
                if valid:
                    valid = all(isinstance(bbox[k], (int, float)) and not isinstance(bbox[k], bool) and math.isfinite(bbox[k]) for k in ("l", "t", "r", "b", "page_width", "page_height"))
                    valid = valid and bbox["l"] <= bbox["r"] and bbox["t"] <= bbox["b"] and bbox["page_width"] > 0 and bbox["page_height"] > 0
                if not valid:
                    issues.append(_issue("invalid_locator", p + ".locator.bbox", "Invalid bbox; require finite ordered coordinates and page dimensions."))
    for i, scope in enumerate(scopes):
        p = f"$.coverage_scopes[{i}]"
        if scope.get("document_id") not in doc_by_id:
            issues.append(_issue("unknown_reference", p + ".document_id", "Unknown document."))
        if scope.get("parse_status") not in {"complete", "partial", "failed"}:
            issues.append(_issue("invalid_enum", p + ".parse_status", "Unknown parse status."))
        pages = scope.get("pages")
        if not isinstance(pages, list) or any(not isinstance(page, int) or isinstance(page, bool) or page < 1 for page in pages):
            issues.append(_issue("invalid_locator", p + ".pages", "PDF physical pages are positive integers."))
    return issues
