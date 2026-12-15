#!/usr/bin/env python3
"""FV packet schema and bounded cross-file structural validator; never edits packets."""
from __future__ import annotations
import argparse, hashlib, json, math, re, sys
from pathlib import Path, PurePosixPath
from typing import Any
from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "SPECIFICATION"
SCHEMAS = {
    "OI.json": "FV_OI_Schema.json", "MSRM.json": "FV_MSRM_Schema.json",
    "TD.json": "FV_TD_Schema.json", "TIR.json": "FV_TIR_Schema.json",
    "dispute.json": "FV_Dispute_Schema.json",
    "snapshot/manifest.json": "FV_Snapshot_Manifest_Schema.json",
    "packet_provenance.json": "FV_Packet_Provenance_Schema.json",
    "viewpoint.json": "FV_Viewpoint_Schema.json",
}
TIME_CODE = re.compile(r"^\d{1,2}:\d{2}(?::\d{2})?(?:\.\d+)?$")

def load_validators():
    result = {}
    for name, schema_name in SCHEMAS.items():
        schema = json.loads((SPEC / schema_name).read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        result[name] = Draft202012Validator(schema, format_checker=FormatChecker())
    return result

def parse_time(value: Any) -> float | None:
    if isinstance(value, bool): return None
    if isinstance(value, (int, float)):
        result = float(value)
        return result if math.isfinite(result) else None
    if not isinstance(value, str) or not TIME_CODE.fullmatch(value): return None
    parts = [float(part) for part in value.split(":")]
    if len(parts) == 2:
        if parts[1] >= 60: return None
        result = parts[0] * 60 + parts[1]
    else:
        if parts[1] >= 60 or parts[2] >= 60: return None
        result = parts[0] * 3600 + parts[1] * 60 + parts[2]
    return result if math.isfinite(result) else None

def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON object key: " + key)
        result[key] = value
    return result

def _reject_constant(value):
    raise ValueError("non-standard JSON numeric constant: " + value)

def _as_list(value):
    return value if isinstance(value, list) else []

def _load(packet):
    docs, files = {}, []
    for name, validator in load_validators().items():
        path = packet / name
        if not path.exists():
            files.append({"file": name, "result": "absent", "errors": [], "error_count": 0})
            continue
        try: data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_object, parse_constant=_reject_constant)
        except (ValueError, UnicodeDecodeError, OSError) as exc:
            files.append({"file": name, "result": "FAIL", "errors": [f"cannot read valid UTF-8 JSON: {exc}"], "error_count": 1})
            continue
        docs[name] = data
        errs = sorted(validator.iter_errors(data), key=lambda e: (list(map(str, e.absolute_path)), e.message))
        messages = [f"{'/'.join(map(str, e.absolute_path)) or '(root)'}: {e.message}" for e in errs[:30]]
        files.append({"file": name, "result": "PASS" if not errs else "FAIL", "errors": messages, "error_count": len(errs)})
    return docs, files

def _bounds(interval):
    for sk, ek, kind in (("start_s", "end_s", "seconds"), ("start", "end", "seconds"), ("start_frame", "end_frame", "frames")):
        if sk in interval and ek in interval:
            if kind == "seconds": a, b = parse_time(interval[sk]), parse_time(interval[ek])
            else:
                a, b = interval[sk], interval[ek]
                if any(isinstance(x, bool) or not isinstance(x, int) for x in (a, b)): return None
            return (kind, float(a), float(b)) if a is not None and b is not None else None
    return None

def _json_pointer_exists(root: Any, pointer: str) -> bool:
    """Resolve a JSON Pointer relative to an entity; existence only, not value semantics."""
    if not isinstance(pointer, str) or not pointer.startswith("/"):
        return False
    current = root
    for raw in pointer[1:].split("/"):
        if re.search(r"~(?![01])", raw):
            return False
        token = raw.replace("~1", "/").replace("~0", "~")
        if isinstance(current, dict) and token in current:
            current = current[token]
        elif isinstance(current, list) and token.isdigit():
            index = int(token)
            if index >= len(current): return False
            current = current[index]
        else:
            return False
    return True


def check_packet(packet: Path, validators=None, require_td=False):
    packet = Path(packet)
    docs, files = _load(packet)
    errors = [f"{f['file']}: {msg}" for f in files for msg in f["errors"]]
    warnings = []
    for required in ("OI.json", "MSRM.json"):
        if required not in docs:
            errors.append(f"required core packet file is missing: {required}")

    # Packet identity must agree wherever a file declares it.
    pids = {n: d["packet_id"] for n, d in docs.items() if isinstance(d, dict) and isinstance(d.get("packet_id"), str)}
    if len(set(pids.values())) > 1:
        errors.append("packet_id differs across packet files: " + ", ".join(f"{k}={v}" for k, v in sorted(pids.items())))

    # Inventory IDs are unique; cross-file references must resolve to OI.
    oi = docs.get("OI.json")
    object_ids = {e.get("canonical_id") for e in oi.get("entities", []) if isinstance(e, dict) and isinstance(e.get("canonical_id"), str)} if isinstance(oi, dict) and isinstance(oi.get("entities"), list) else set()
    object_ids.discard(None)
    inventory_lock = oi.get("inventory_lock") if isinstance(oi, dict) else None
    if inventory_lock is True:
        inventory_state = "LOCKED"
    elif inventory_lock is False or isinstance(inventory_lock, str):
        inventory_state = "UNLOCKED"
    elif isinstance(oi, dict) and "inventory_lock" in oi:
        inventory_state = "INVALID"
    else:
        inventory_state = "UNDECLARED"
    evidence_reference_count = 0
    evidence_reference_unverifiable_count = 0
    evidence_reference_errors = []
    if isinstance(oi, dict) and isinstance(oi.get("entities"), list):
        ids = [e.get("canonical_id") for e in oi["entities"] if isinstance(e, dict) and isinstance(e.get("canonical_id"), str)]
        dupes = sorted({x for x in ids if ids.count(x) > 1})
        if dupes: errors.append("OI canonical_id values are not unique: " + ", ".join(dupes))

    def ref_check(value, where):
        if isinstance(value, str) and (value.startswith("OBJ-") or re.match(r"^PKT-.+-OBJ-", value)) and value not in object_ids:
            errors.append(f"{where} references undeclared OI identity {value}")

    msrm = docs.get("MSRM.json")
    scene_ids = set()
    if isinstance(msrm, dict):
        for si, scene in enumerate(_as_list(msrm.get("scenes"))):
            if not isinstance(scene, dict): continue
            if isinstance(scene.get("scene_id"), str): scene_ids.add(scene["scene_id"])
            for ei, entity in enumerate(_as_list(scene.get("entities"))):
                if isinstance(entity, dict): ref_check(entity.get("id"), f"MSRM.scenes[{si}].entities[{ei}]")
            for ri, rel in enumerate(_as_list(scene.get("relationships"))):
                if isinstance(rel, dict):
                    ref_check(rel.get("subject"), f"MSRM.scenes[{si}].relationships[{ri}].subject")
                    ref_check(rel.get("object"), f"MSRM.scenes[{si}].relationships[{ri}].object")

    td = docs.get("TD.json")
    td_source = td.get("source") if isinstance(td, dict) and isinstance(td.get("source"), dict) else {}
    source_frame_count = td_source.get("frame_count")
    source_duration = td_source.get("duration_s")
    source_id = td_source.get("source_id")
    source_dimensions = td_source.get("dimensions")
    dimension_match = re.fullmatch(r"\s*(\d+)\s*[xX]\s*(\d+)\s*", source_dimensions) if isinstance(source_dimensions, str) else None
    source_width, source_height = (int(dimension_match.group(1)), int(dimension_match.group(2))) if dimension_match else (None, None)
    observation_record_count = 0
    observation_record_legacy_count = 0
    observation_record_errors = []
    observation_snapshot_refs = []
    observation_candidate_refs = []
    seen_observation_ids = set()
    observation_candidate_by_id = {}
    temporal_change_records = []
    if isinstance(td, dict) and isinstance(td.get("timeline"), list):
        previous = {}
        for i, interval in enumerate(td["timeline"]):
            if not isinstance(interval, dict): continue
            bounds = _bounds(interval)
            if bounds is None:
                errors.append(f"TD.timeline[{i}] has no parseable paired time or frame bounds")
            else:
                kind, start, end = bounds
                if start < 0 or end <= start: errors.append(f"TD.timeline[{i}] has invalid {kind} range ({start}, {end}); end must exceed start")
                if kind in previous and start < previous[kind][0]:
                    errors.append(f"TD.timeline[{i}] overlaps or is out of order relative to interval {previous[kind][1]} in {kind}")
                previous[kind] = (end, i)
            if isinstance(interval.get("scene_id"), str) and scene_ids and interval["scene_id"] not in scene_ids:
                errors.append(f"TD.timeline[{i}].scene_id references unknown MSRM scene {interval['scene_id']}")
            observation_id = interval.get("observation_id")
            if isinstance(observation_id, str):
                if observation_id in seen_observation_ids:
                    message = f"TD.timeline[{i}] repeats observation_id {observation_id}"
                    errors.append(message)
                    observation_record_errors.append(message)
                seen_observation_ids.add(observation_id)
                observation = interval.get("observation")
                if not isinstance(observation, dict):
                    observation_record_legacy_count += 1
                else:
                    observation_record_count += 1
                    obs_where = f"TD.timeline[{i}].observation"
                    candidate_ref = observation.get("candidate_id")
                    if isinstance(candidate_ref, str):
                        observation_candidate_by_id[observation_id] = candidate_ref
                    if observation.get("source_id") != source_id:
                        message = f"{obs_where}.source_id does not match TD.source.source_id"
                        errors.append(message)
                        observation_record_errors.append(message)
                    region = observation.get("region")
                    if isinstance(region, dict) and all(k in region for k in ("x", "y", "width", "height")):
                        x, y, width, height = (region.get(k) for k in ("x", "y", "width", "height"))
                        values_ok = all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in (x, y, width, height))
                        if values_ok:
                            if region.get("coordinate_space") == "normalized":
                                max_x = max_y = 1.0
                            else:
                                max_x, max_y = source_width, source_height
                            if max_x is None or max_y is None:
                                message = f"{obs_where}.region cannot be bounded because TD.source.dimensions is missing or malformed"
                                warnings.append(message)
                            elif x + width > max_x or y + height > max_y:
                                message = f"{obs_where}.region bounding box exceeds {region.get('coordinate_space')} source bounds"
                                errors.append(message)
                                observation_record_errors.append(message)
                    candidate_ref = observation.get("candidate_id")
                    if isinstance(candidate_ref, str):
                        observation_candidate_refs.append((candidate_ref, f"{obs_where}.candidate_id"))
                    for snapshot_ref in _as_list(observation.get("snapshot_refs")):
                        if isinstance(snapshot_ref, str):
                            observation_snapshot_refs.append((snapshot_ref, f"{obs_where}.snapshot_refs"))
            for field in ("visible", "off_screen", "occluded"):
                for value in _as_list(interval.get(field)): ref_check(value, f"TD.timeline[{i}].{field}")
            state = interval.get("state")
            if isinstance(state, dict):
                for value in state:
                    if value != "scene": ref_check(value, f"TD.timeline[{i}].state")
            for ci, change in enumerate(_as_list(interval.get("changes"))):
                if isinstance(change, dict):
                    where = f"TD.timeline[{i}].changes[{ci}]"
                    ref_check(change.get("id", change.get("entity_id")), where)
                    temporal_change_records.append((change, where))
            if "start_frame" in interval and "end_frame" in interval:
                first, last = interval["start_frame"], interval["end_frame"]
                if isinstance(first, int) and not isinstance(first, bool) and isinstance(last, int) and not isinstance(last, bool):
                    for frame in _as_list(interval.get("evidence_frames")):
                        if isinstance(frame, int) and not isinstance(frame, bool):
                            if not first <= frame <= last:
                                message = f"TD.timeline[{i}].evidence_frames contains frame {frame} outside [{first}, {last}]"
                                errors.append(message)
                                evidence_reference_errors.append(message)
                            if isinstance(source_frame_count, int) and not isinstance(source_frame_count, bool) and not 0 <= frame < source_frame_count:
                                message = f"TD.timeline[{i}].evidence_frames contains frame {frame} outside source frame range [0, {source_frame_count - 1}]"
                                errors.append(message)
                                evidence_reference_errors.append(message)
                            evidence_reference_count += 1
        for ci, change in enumerate(_as_list(td.get("changes"))):
            if isinstance(change, dict):
                where = f"TD.changes[{ci}]"
                ref_check(change.get("id", change.get("entity_id")), where)
                temporal_change_records.append((change, where))

    # Manifest paths must stay inside the packet; files and declared hashes must resolve.
    manifest = docs.get("snapshot/manifest.json")
    if isinstance(manifest, dict) and isinstance(manifest.get("snapshots"), list):
        seen_ids, seen_paths = set(), set()
        for i, record in enumerate(_as_list(manifest.get("snapshots"))):
            if not isinstance(record, dict): continue
            sid, rel = record.get("snapshot_id"), record.get("path", record.get("file"))
            if isinstance(sid, str) and sid in seen_ids: errors.append(f"snapshot manifest repeats snapshot_id {sid}")
            if isinstance(sid, str): seen_ids.add(sid)
            if not isinstance(rel, str): continue
            if rel in seen_paths:
                message = f"snapshot manifest repeats path {rel}"
                errors.append(message)
                evidence_reference_errors.append(message)
            seen_paths.add(rel)
            posix = PurePosixPath(rel)
            if posix.is_absolute() or ".." in posix.parts:
                message = f"snapshot manifest path is unsafe: {rel}"
                errors.append(message)
                evidence_reference_errors.append(message)
                continue
            target = packet.joinpath(*posix.parts)
            try: target.resolve().relative_to(packet.resolve())
            except (OSError, ValueError):
                message = f"snapshot manifest path escapes packet directory: {rel}"
                errors.append(message)
                evidence_reference_errors.append(message)
                continue
            if not target.is_file():
                message = f"snapshot manifest entry {i} references missing file: {rel}"
                errors.append(message)
                evidence_reference_errors.append(message)
                continue
            expected = record.get("sha256")
            if isinstance(expected, str):
                evidence_reference_count += 1
                actual = hashlib.sha256(target.read_bytes()).hexdigest()
                if actual.lower() != expected.lower():
                    message = f"snapshot manifest hash mismatch for {rel}: expected {expected}, got {actual}"
                    errors.append(message)
                    evidence_reference_errors.append(message)
            source_frame = record.get("source_frame_index")
            if isinstance(source_frame, int) and not isinstance(source_frame, bool):
                if isinstance(source_frame_count, int) and not isinstance(source_frame_count, bool):
                    evidence_reference_count += 1
                    if not 0 <= source_frame < source_frame_count:
                        message = f"snapshot manifest entry {i} source_frame_index {source_frame} is outside source frame range [0, {source_frame_count - 1}]"
                        errors.append(message)
                        evidence_reference_errors.append(message)
                else:
                    evidence_reference_unverifiable_count += 1
            source_time = record.get("source_time_s")
            if isinstance(source_time, (int, float)) and not isinstance(source_time, bool):
                if isinstance(source_duration, (int, float)) and not isinstance(source_duration, bool):
                    evidence_reference_count += 1
                    if not 0 <= source_time <= source_duration:
                        message = f"snapshot manifest entry {i} source_time_s {source_time} is outside source duration [0, {source_duration}]"
                        errors.append(message)
                        evidence_reference_errors.append(message)
                else:
                    evidence_reference_unverifiable_count += 1
            for related_id in _as_list(record.get("related_ids")):
                if isinstance(related_id, str) and (related_id in object_ids or related_id.startswith("OBJ-") or re.match(r"^PKT-.+-OBJ-", related_id)):
                    evidence_reference_count += 1
                    if related_id not in object_ids:
                        message = f"snapshot manifest entry {i} related_ids references undeclared OI identity {related_id}"
                        errors.append(message)
                        evidence_reference_errors.append(message)

    # OI assertion evidence is an explicit, additive map from a claim path to
    # preserved TD observations and/or snapshot records. This checks links only.
    observation_ids = {
        interval.get("observation_id")
        for interval in _as_list(td.get("timeline") if isinstance(td, dict) else None)
        if isinstance(interval, dict) and isinstance(interval.get("observation_id"), str)
    }
    snapshot_ids = {
        record.get("snapshot_id")
        for record in _as_list(manifest.get("snapshots") if isinstance(manifest, dict) else None)
        if isinstance(record, dict) and isinstance(record.get("snapshot_id"), str)
    }
    temporal_change_errors = []
    temporal_change_reference_count = 0
    for change, where in temporal_change_records:
        structured = any(key in change for key in ("property_path", "before", "after", "observation_refs"))
        if not structured:
            continue
        if "property_path" in change:
            if not isinstance(change.get("property_path"), str) or not change["property_path"].startswith("/"):
                message = f"{where}.property_path must be an entity-relative JSON Pointer"
                errors.append(message); temporal_change_errors.append(message)
            if "before" not in change or "after" not in change:
                message = f"{where} structured property change requires both before and after values"
                errors.append(message); temporal_change_errors.append(message)
        refs = _as_list(change.get("observation_refs"))
        if not refs:
            message = f"{where} structured temporal change requires observation_refs"
            errors.append(message); temporal_change_errors.append(message)
        for ref in refs:
            temporal_change_reference_count += 1
            if not isinstance(ref, str) or ref not in observation_ids:
                message = f"{where}.observation_refs references unknown TD observation_id {ref}"
                errors.append(message); temporal_change_errors.append(message)
    for snapshot_ref, where in observation_snapshot_refs:
        if snapshot_ref not in snapshot_ids:
            message = f"{where} references unknown snapshot_id {snapshot_ref}"
            errors.append(message)
            observation_record_errors.append(message)

    observation_record_integrity = (
        "FAIL" if observation_record_errors else
        "PARTIAL" if observation_record_count and observation_record_legacy_count else
        "CHECKED" if observation_record_count else
        "NOT_ASSESSABLE"
    )
    if observation_record_legacy_count:
        warnings.append(f"{observation_record_legacy_count} TD observation interval(s) use the legacy unstructured form")
    if observation_record_integrity == "NOT_ASSESSABLE":
        warnings.append("No structured TD observation records were available for field-level checks")

    assertion_evidence_count = 0
    assertion_evidence_record_count = 0
    assertion_evidence_errors = []
    if isinstance(oi, dict):
        for ei, entity in enumerate(_as_list(oi.get("entities"))):
            if not isinstance(entity, dict): continue
            for ai, assertion in enumerate(_as_list(entity.get("assertion_evidence"))):
                if not isinstance(assertion, dict): continue
                where = f"OI.entities[{ei}].assertion_evidence[{ai}]"
                assertion_evidence_record_count += 1
                pointer = assertion.get("assertion_path")
                if isinstance(pointer, str) and not _json_pointer_exists(entity, pointer):
                    message = f"{where}.assertion_path does not resolve within its entity: {pointer}"
                    errors.append(message)
                    assertion_evidence_errors.append(message)
                kind = assertion.get("evidence_kind")
                observation_refs = _as_list(assertion.get("observation_refs"))
                snapshot_refs = _as_list(assertion.get("snapshot_refs"))
                if kind in ("direct", "inference") and not observation_refs and not snapshot_refs:
                    message = f"{where} is {kind} but has no observation_refs or snapshot_refs"
                    errors.append(message)
                    assertion_evidence_errors.append(message)
                if kind == "instruction" and (observation_refs or snapshot_refs):
                    message = f"{where} is instruction-derived and must not cite source evidence as its basis"
                    errors.append(message)
                    assertion_evidence_errors.append(message)
                for ref in observation_refs:
                    assertion_evidence_count += 1
                    if ref not in observation_ids:
                        message = f"{where} references unknown TD observation_id {ref}"
                        errors.append(message)
                        assertion_evidence_errors.append(message)
                for ref in snapshot_refs:
                    assertion_evidence_count += 1
                    if ref not in snapshot_ids:
                        message = f"{where} references unknown snapshot_id {ref}"
                        errors.append(message)
                        assertion_evidence_errors.append(message)

    # Candidate lineage is optional and additive. TIR owns candidate records;
    # TD observations and OI entities may link to those records/identities.
    tir = docs.get("TIR.json")
    candidate_ids = set()
    candidate_lineage_errors = []
    candidate_lineage_reference_count = 0
    candidate_lineage_unverifiable_count = 0
    if isinstance(tir, dict) and isinstance(tir.get("candidates"), list):
        for ci, candidate in enumerate(tir["candidates"]):
            if not isinstance(candidate, dict): continue
            candidate_id = candidate.get("candidate_id")
            if isinstance(candidate_id, str):
                if candidate_id in candidate_ids:
                    message = f"TIR.candidates[{ci}] repeats candidate_id {candidate_id}"
                    errors.append(message)
                    candidate_lineage_errors.append(message)
                candidate_ids.add(candidate_id)
    for candidate_ref, where in observation_candidate_refs:
        if isinstance(tir, dict):
            candidate_lineage_reference_count += 1
            if candidate_ref not in candidate_ids:
                message = f"{where} references unknown TIR candidate_id {candidate_ref}"
                errors.append(message)
                candidate_lineage_errors.append(message)
        else:
            candidate_lineage_unverifiable_count += 1
    if isinstance(tir, dict):
        for ci, candidate in enumerate(_as_list(tir.get("candidates"))):
            if not isinstance(candidate, dict): continue
            resolved_id = candidate.get("resolved_entity_id")
            resolution_status = candidate.get("resolution_status")
            if resolution_status == "resolved" and not isinstance(resolved_id, str):
                message = f"TIR.candidates[{ci}] has resolution_status resolved without resolved_entity_id"
                errors.append(message)
                candidate_lineage_errors.append(message)
            if resolution_status in ("unresolved", "rejected", "non_entity", "deferred") and resolved_id is not None:
                message = f"TIR.candidates[{ci}] has {resolution_status} resolution_status but also declares resolved_entity_id"
                errors.append(message)
                candidate_lineage_errors.append(message)
            if isinstance(resolved_id, str):
                candidate_lineage_reference_count += 1
                if resolved_id not in object_ids:
                    message = f"TIR.candidates[{ci}].resolved_entity_id references unknown OI canonical_id {resolved_id}"
                    errors.append(message)
                    candidate_lineage_errors.append(message)
    if isinstance(oi, dict):
        for ei, entity in enumerate(_as_list(oi.get("entities"))):
            if not isinstance(entity, dict): continue
            entity_id = entity.get("canonical_id")
            for candidate_ref in _as_list(entity.get("candidate_refs")):
                if not isinstance(candidate_ref, str): continue
                if isinstance(tir, dict):
                    candidate_lineage_reference_count += 1
                    if candidate_ref not in candidate_ids:
                        message = f"OI.entities[{ei}].candidate_refs references unknown TIR candidate_id {candidate_ref}"
                        errors.append(message)
                        candidate_lineage_errors.append(message)
                    else:
                        linked = next((c for c in _as_list(tir.get("candidates")) if isinstance(c, dict) and c.get("candidate_id") == candidate_ref), None)
                        if isinstance(linked, dict) and linked.get("resolved_entity_id") not in (None, entity_id):
                            message = f"OI.entities[{ei}].candidate_refs entry {candidate_ref} conflicts with TIR resolved_entity_id {linked.get('resolved_entity_id')}"
                            errors.append(message)
                            candidate_lineage_errors.append(message)
                        if isinstance(linked, dict) and linked.get("resolution_status") not in (None, "resolved"):
                            message = f"OI.entities[{ei}].candidate_refs entry {candidate_ref} conflicts with TIR resolution_status {linked.get('resolution_status')}"
                            errors.append(message)
                            candidate_lineage_errors.append(message)
                else:
                    candidate_lineage_unverifiable_count += 1
    candidate_lineage_integrity = (
        "FAIL" if candidate_lineage_errors else
        "PARTIAL" if candidate_lineage_unverifiable_count else
        "CHECKED" if candidate_lineage_reference_count else
        "NOT_ASSESSABLE"
    )
    if candidate_lineage_integrity == "NOT_ASSESSABLE":
        warnings.append("No resolvable TIR candidate-to-observation/OI lineage links were available")
    if candidate_lineage_unverifiable_count:
        warnings.append(f"{candidate_lineage_unverifiable_count} candidate lineage reference(s) could not be checked because TIR.json was absent")

    # Structured candidate correspondence: validate references and only enforce
    # identity consistency for explicitly confirmed hypotheses.
    correspondence_errors = []
    correspondence_structured_count = 0
    correspondence_legacy_count = 0
    correspondence_reference_count = 0
    correspondence_records = _as_list(tir.get("correspondence_investigations") if isinstance(tir, dict) else None)
    correspondence_ids = set()
    hypothesis_ids = set()
    candidate_records = {
        c.get("candidate_id"): c for c in _as_list(tir.get("candidates") if isinstance(tir, dict) else None)
        if isinstance(c, dict) and isinstance(c.get("candidate_id"), str)
    }
    confirmed_same_pairs = []
    confirmed_distinct_pairs = []
    for ci, investigation in enumerate(correspondence_records):
        if not isinstance(investigation, dict):
            continue
        hypotheses = _as_list(investigation.get("hypotheses"))
        corr_id = investigation.get("correspondence_id")
        if not isinstance(corr_id, str) or not hypotheses:
            correspondence_legacy_count += 1
            continue
        correspondence_structured_count += 1
        where = f"TIR.correspondence_investigations[{ci}]"
        if corr_id in correspondence_ids:
            message = f"{where} repeats correspondence_id {corr_id}"
            errors.append(message); correspondence_errors.append(message)
        correspondence_ids.add(corr_id)
        investigation_candidates = _as_list(investigation.get("candidate_refs"))
        if len(investigation_candidates) < 2 or len([x for x in investigation_candidates if isinstance(x, str)]) != len(investigation_candidates) or len(set(x for x in investigation_candidates if isinstance(x, str))) != len(investigation_candidates):
            message = f"{where}.candidate_refs must contain at least two unique candidate IDs"
            errors.append(message); correspondence_errors.append(message)
        for candidate_ref in investigation_candidates:
            correspondence_reference_count += 1
            if not isinstance(candidate_ref, str) or candidate_ref not in candidate_ids:
                message = f"{where}.candidate_refs references unknown TIR candidate_id {candidate_ref}"
                errors.append(message); correspondence_errors.append(message)
        compared_observations = _as_list(investigation.get("compared_observation_refs"))
        if "compared_observation_refs" in investigation:
            if len(compared_observations) < 2 or len(set(x for x in compared_observations if isinstance(x, str))) != len(compared_observations):
                message = f"{where}.compared_observation_refs must contain at least two unique observation IDs"
                errors.append(message); correspondence_errors.append(message)
            for observation_ref in compared_observations:
                correspondence_reference_count += 1
                if not isinstance(observation_ref, str) or observation_ref not in observation_ids:
                    message = f"{where}.compared_observation_refs references unknown TD observation_id {observation_ref}"
                    errors.append(message); correspondence_errors.append(message)
                elif observation_ref in observation_candidate_by_id and observation_candidate_by_id[observation_ref] not in investigation_candidates:
                    message = f"{where}.compared_observation_refs includes observation {observation_ref} whose candidate is outside candidate_refs"
                    errors.append(message); correspondence_errors.append(message)
        for hi, hypothesis in enumerate(hypotheses):
            if not isinstance(hypothesis, dict):
                continue
            hwhere = f"{where}.hypotheses[{hi}]"
            hid = hypothesis.get("hypothesis_id")
            if isinstance(hid, str):
                if hid in hypothesis_ids:
                    message = f"{hwhere} repeats hypothesis_id {hid}"
                    errors.append(message); correspondence_errors.append(message)
                hypothesis_ids.add(hid)
            refs = _as_list(hypothesis.get("candidate_refs"))
            if len(refs) < 2 or len([x for x in refs if isinstance(x, str)]) != len(refs) or len(set(x for x in refs if isinstance(x, str))) != len(refs):
                message = f"{hwhere}.candidate_refs must contain at least two unique candidate IDs"
                errors.append(message); correspondence_errors.append(message)
            for candidate_ref in refs:
                correspondence_reference_count += 1
                if not isinstance(candidate_ref, str) or candidate_ref not in candidate_ids:
                    message = f"{hwhere}.candidate_refs references unknown TIR candidate_id {candidate_ref}"
                    errors.append(message); correspondence_errors.append(message)
                elif candidate_ref not in investigation_candidates:
                    message = f"{hwhere}.candidate_refs candidate {candidate_ref} is outside its investigation candidate_refs"
                    errors.append(message); correspondence_errors.append(message)
            compared = _as_list(hypothesis.get("compared_observation_refs"))
            if "compared_observation_refs" in hypothesis:
                if len(compared) < 2 or len(set(x for x in compared if isinstance(x, str))) != len(compared):
                    message = f"{hwhere}.compared_observation_refs must contain at least two unique observation IDs"
                    errors.append(message); correspondence_errors.append(message)
                for observation_ref in compared:
                    correspondence_reference_count += 1
                    if not isinstance(observation_ref, str) or observation_ref not in observation_ids:
                        message = f"{hwhere}.compared_observation_refs references unknown TD observation_id {observation_ref}"
                        errors.append(message); correspondence_errors.append(message)
                    elif observation_ref in observation_candidate_by_id and observation_candidate_by_id[observation_ref] not in refs:
                        message = f"{hwhere}.compared_observation_refs includes observation {observation_ref} whose candidate is outside hypothesis candidate_refs"
                        errors.append(message); correspondence_errors.append(message)
            for field in ("observation_refs", "snapshot_refs"):
                valid_ids = observation_ids if field == "observation_refs" else snapshot_ids
                for evidence_ref in _as_list(hypothesis.get(field)):
                    correspondence_reference_count += 1
                    if not isinstance(evidence_ref, str) or evidence_ref not in valid_ids:
                        message = f"{hwhere}.{field} references unknown {('observation_id' if field == 'observation_refs' else 'snapshot_id')} {evidence_ref}"
                        errors.append(message); correspondence_errors.append(message)
            for ei, component in enumerate(_as_list(hypothesis.get("component_evidence"))):
                if not isinstance(component, dict):
                    continue
                cwhere = f"{hwhere}.component_evidence[{ei}]"
                for field in ("observation_refs", "snapshot_refs"):
                    valid_ids = observation_ids if field == "observation_refs" else snapshot_ids
                    for evidence_ref in _as_list(component.get(field)):
                        correspondence_reference_count += 1
                        if not isinstance(evidence_ref, str) or evidence_ref not in valid_ids:
                            message = f"{cwhere}.{field} references unknown {('observation_id' if field == 'observation_refs' else 'snapshot_id')} {evidence_ref}"
                            errors.append(message); correspondence_errors.append(message)
            if hypothesis.get("status") == "confirmed":
                relation = hypothesis.get("relation")
                if relation in ("same_instance", "distinct_instances") and len(refs) >= 2 and all(isinstance(x, str) for x in refs):
                    pairs = [(refs[i], refs[j]) for i in range(len(refs)) for j in range(i + 1, len(refs))]
                    target = confirmed_same_pairs if relation == "same_instance" else confirmed_distinct_pairs
                    target.extend((tuple(sorted(pair)), hwhere) for pair in pairs)
    for pair, same_where in confirmed_same_pairs:
        for distinct_pair, distinct_where in confirmed_distinct_pairs:
            if pair == distinct_pair:
                message = f"{same_where} and {distinct_where} make contradictory confirmed correspondence claims for {pair}"
                errors.append(message); correspondence_errors.append(message)
    # Union confirmed same-instance pairs to detect transitive contradictions.
    parent = {candidate_id: candidate_id for candidate_id in candidate_ids}
    def candidate_root(value):
        while value in parent and parent[value] != value:
            parent[value] = parent[parent[value]]
            value = parent[value]
        return value
    for pair, _ in confirmed_same_pairs:
        a, b = pair
        ra, rb = candidate_root(a), candidate_root(b)
        if ra != rb:
            parent[rb] = ra
    for pair, where in confirmed_distinct_pairs:
        if candidate_root(pair[0]) == candidate_root(pair[1]):
            message = f"{where} contradicts a transitive confirmed same_instance correspondence"
            errors.append(message); correspondence_errors.append(message)
    for pair, where in confirmed_same_pairs:
        resolved = {candidate_records.get(ref, {}).get("resolved_entity_id") for ref in pair}
        resolved.discard(None)
        if len(resolved) > 1:
            message = f"{where} confirms same_instance for candidates already resolved to different OI identities"
            errors.append(message); correspondence_errors.append(message)
    for pair, where in confirmed_distinct_pairs:
        a, b = (candidate_records.get(ref, {}).get("resolved_entity_id") for ref in pair)
        if isinstance(a, str) and a == b:
            message = f"{where} confirms distinct_instances for candidates resolved to the same OI identity"
            errors.append(message); correspondence_errors.append(message)
    correspondence_integrity = (
        "FAIL" if correspondence_errors else
        "PARTIAL" if correspondence_legacy_count else
        "CHECKED" if correspondence_structured_count else
        "NOT_ASSESSABLE"
    )
    if correspondence_legacy_count:
        warnings.append(f"{correspondence_legacy_count} TIR correspondence investigation(s) remain in legacy free-form form")
    if correspondence_integrity == "NOT_ASSESSABLE":
        warnings.append("No structured TIR correspondence hypotheses were available for reference and consistency checks")

    # Cross-packet identity continuity. TIR declares source packet inventories;
    # OI source_entity_refs maps preserved source identities into this merged packet.
    cross_packet_errors = []
    cross_packet_structured_count = 0
    cross_packet_source_count = 0
    source_packet_records = _as_list(tir.get("source_packets") if isinstance(tir, dict) else None)
    source_packet_entities = {}
    source_packet_ids = set()
    current_packet_id = next(iter(pids.values()), None)
    for si, source in enumerate(source_packet_records):
        if not isinstance(source, dict):
            continue
        spid = source.get("packet_id")
        if not isinstance(spid, str):
            message = f"TIR.source_packets[{si}] has no valid packet_id"
            errors.append(message); cross_packet_errors.append(message)
            continue
        cross_packet_source_count += 1
        if spid == current_packet_id:
            message = f"TIR.source_packets[{si}] references the merged packet itself"
            errors.append(message); cross_packet_errors.append(message)
        if spid in source_packet_ids:
            message = f"TIR.source_packets repeats packet_id {spid}"
            errors.append(message); cross_packet_errors.append(message)
        source_packet_ids.add(spid)
        entity_ids = _as_list(source.get("entity_ids"))
        if len([x for x in entity_ids if isinstance(x, str)]) != len(entity_ids) or len(set(x for x in entity_ids if isinstance(x, str))) != len(entity_ids):
            message = f"TIR.source_packets[{si}].entity_ids must contain unique string canonical IDs"
            errors.append(message); cross_packet_errors.append(message)
        source_packet_entities[spid] = set(x for x in entity_ids if isinstance(x, str))
    def source_ref_key(ref):
        if not isinstance(ref, dict) or not isinstance(ref.get("packet_id"), str) or not isinstance(ref.get("canonical_id"), str):
            return None
        return (ref["packet_id"], ref["canonical_id"])
    def check_source_ref(ref, where):
        key = source_ref_key(ref)
        if key is None:
            message = f"{where} must contain string packet_id and canonical_id"
        elif key[0] not in source_packet_entities:
            message = f"{where} references undeclared source packet {key[0]}"
        elif key[1] not in source_packet_entities[key[0]]:
            message = f"{where} references undeclared source entity {key[1]} in packet {key[0]}"
        else:
            return key
        errors.append(message); cross_packet_errors.append(message)
        return None
    cross_same_pairs = []
    cross_distinct_pairs = []
    cross_hypothesis_ids = set()
    cross_correspondence_ids = set()
    for ci, investigation in enumerate(_as_list(tir.get("cross_packet_correspondence") if isinstance(tir, dict) else None)):
        if not isinstance(investigation, dict):
            continue
        cross_packet_structured_count += 1
        where = f"TIR.cross_packet_correspondence[{ci}]"
        cid = investigation.get("correspondence_id")
        if isinstance(cid, str):
            if cid in cross_correspondence_ids:
                message = f"{where} repeats correspondence_id {cid}"
                errors.append(message); cross_packet_errors.append(message)
            cross_correspondence_ids.add(cid)
        declared = [check_source_ref(ref, f"{where}.source_entity_refs[{ri}]") for ri, ref in enumerate(_as_list(investigation.get("source_entity_refs")))]
        declared = [key for key in declared if key is not None]
        if len(declared) < 2 or len(set(declared)) != len(declared):
            message = f"{where}.source_entity_refs must contain at least two unique declared source entities"
            errors.append(message); cross_packet_errors.append(message)
        for hi, hypothesis in enumerate(_as_list(investigation.get("hypotheses"))):
            if not isinstance(hypothesis, dict):
                continue
            hwhere = f"{where}.hypotheses[{hi}]"
            hid = hypothesis.get("hypothesis_id")
            if isinstance(hid, str):
                if hid in cross_hypothesis_ids:
                    message = f"{hwhere} repeats hypothesis_id {hid}"
                    errors.append(message); cross_packet_errors.append(message)
                cross_hypothesis_ids.add(hid)
            refs = [check_source_ref(ref, f"{hwhere}.source_entity_refs[{ri}]") for ri, ref in enumerate(_as_list(hypothesis.get("source_entity_refs")))]
            refs = [key for key in refs if key is not None]
            if len(refs) < 2 or len(set(refs)) != len(refs):
                message = f"{hwhere}.source_entity_refs must contain at least two unique declared source entities"
                errors.append(message); cross_packet_errors.append(message)
            if any(ref not in declared for ref in refs):
                message = f"{hwhere}.source_entity_refs contains an entity outside its investigation"
                errors.append(message); cross_packet_errors.append(message)
            if hypothesis.get("status") == "confirmed" and hypothesis.get("relation") in ("same_instance", "distinct_instances") and len(refs) >= 2:
                pairs = [(refs[i], refs[j]) for i in range(len(refs)) for j in range(i+1, len(refs))]
                target = cross_same_pairs if hypothesis["relation"] == "same_instance" else cross_distinct_pairs
                target.extend((tuple(sorted(pair)), hwhere) for pair in pairs)
    for pair, same_where in cross_same_pairs:
        for distinct_pair, distinct_where in cross_distinct_pairs:
            if pair == distinct_pair:
                message = f"{same_where} and {distinct_where} make contradictory confirmed cross-packet identity claims for {pair}"
                errors.append(message); cross_packet_errors.append(message)
    parent = { (pid, eid):(pid, eid) for pid, ids in source_packet_entities.items() for eid in ids }
    def cross_root(value):
        while value in parent and parent[value] != value:
            parent[value] = parent[parent[value]]
            value = parent[value]
        return value
    for pair, _ in cross_same_pairs:
        a, b = pair
        ra, rb = cross_root(a), cross_root(b)
        if ra != rb:
            parent[rb] = ra
    for pair, where in cross_distinct_pairs:
        if cross_root(pair[0]) == cross_root(pair[1]):
            message = f"{where} contradicts a transitive confirmed same_instance cross-packet chain"
            errors.append(message); cross_packet_errors.append(message)
    source_entity_mappings = {}
    for ei, entity in enumerate(_as_list(oi.get("entities") if isinstance(oi, dict) else None)):
        if not isinstance(entity, dict):
            continue
        target_id = entity.get("canonical_id")
        for ri, ref in enumerate(_as_list(entity.get("source_entity_refs"))):
            key = check_source_ref(ref, f"OI.entities[{ei}].source_entity_refs[{ri}]")
            if key is None:
                continue
            if key in source_entity_mappings and source_entity_mappings[key] != target_id:
                message = f"OI source entity {key} maps to multiple merged OI identities"
                errors.append(message); cross_packet_errors.append(message)
            source_entity_mappings[key] = target_id
    # Every source entity in one confirmed same-instance component must map
    # to at most one merged OI identity, including transitive chains.
    component_targets = {}
    for source_ref, target_id in source_entity_mappings.items():
        root = cross_root(source_ref)
        if root in component_targets and component_targets[root][0] != target_id:
            previous_target, previous_ref = component_targets[root]
            message = (
                f"confirmed same_instance source entities {previous_ref} and "
                f"{source_ref} map to different merged OI identities "
                f"({previous_target} and {target_id})"
            )
            errors.append(message); cross_packet_errors.append(message)
        else:
            component_targets[root] = (target_id, source_ref)
    for pair, where in cross_distinct_pairs:
        a, b = (source_entity_mappings.get(ref) for ref in pair)
        if a is not None and a == b:
            message = f"{where} confirms distinct_instances but source entities map to the same merged OI identity"
            errors.append(message); cross_packet_errors.append(message)
    for ei, entity in enumerate(_as_list(oi.get("entities") if isinstance(oi, dict) else None)):
        refs = [source_ref_key(ref) for ref in _as_list(entity.get("source_entity_refs") if isinstance(entity, dict) else None)]
        refs = [ref for ref in refs if ref is not None]
        if len(refs) > 1:
            for i in range(len(refs)):
                for j in range(i+1, len(refs)):
                    pair = tuple(sorted((refs[i], refs[j])))
                    if cross_root(pair[0]) != cross_root(pair[1]):
                        message = f"OI.entities[{ei}] combines source entities {pair} without a confirmed same_instance chain"
                        errors.append(message); cross_packet_errors.append(message)
    cross_packet_integrity = (
        "FAIL" if cross_packet_errors else
        "CHECKED" if cross_packet_structured_count or cross_packet_source_count else
        "NOT_ASSESSABLE"
    )
    if cross_packet_integrity == "NOT_ASSESSABLE":
        warnings.append("No cross-packet source manifest or correspondence records were available")

    provenance = docs.get("packet_provenance.json")
    is_video = isinstance(provenance, dict) and isinstance(provenance.get("media"), dict) and provenance["media"].get("media_type") == "video"
    if (require_td or is_video) and "TD.json" not in docs:
        errors.append("TD.json is required for a video reconstruction target (spec 8.3)")

    dispute = docs.get("dispute.json")
    if isinstance(dispute, dict) and dispute.get("status") in ("none", "resolved"):
        dispute_gate = "ELIGIBLE"
    elif isinstance(dispute, dict) and dispute.get("status") == "open":
        dispute_gate = "BLOCKED"
        warnings.append("dispute.json status is open; compilation/rendering is blocked")
    else:
        dispute_gate = "UNRESOLVED"
        warnings.append("dispute.json is absent or invalid; compilation readiness cannot be established")

    cross_reference_broken = any("undeclared OI identity" in e for e in errors)
    if inventory_state == "LOCKED" and cross_reference_broken:
        inventory_closure = "BROKEN"
    else:
        inventory_closure = inventory_state
    if inventory_state == "UNLOCKED":
        warnings.append("OI inventory_lock is false or explains that the inventory is not final; compilation is blocked")
    elif inventory_state in ("UNDECLARED", "INVALID"):
        warnings.append("OI inventory closure is not explicitly established; compilation readiness is unresolved")
    assertion_evidence_integrity = "FAIL" if assertion_evidence_errors else ("CHECKED" if assertion_evidence_record_count else "NOT_ASSESSABLE")
    if assertion_evidence_integrity == "NOT_ASSESSABLE":
        warnings.append("No OI assertion_evidence records were available; per-assertion traceability remains not assessable")

    evidence_reference_integrity = (
        "FAIL" if evidence_reference_errors else
        "PARTIAL" if evidence_reference_count and evidence_reference_unverifiable_count else
        "CHECKED" if evidence_reference_count else
        "NOT_ASSESSABLE"
    )
    if evidence_reference_unverifiable_count:
        warnings.append(f"{evidence_reference_unverifiable_count} evidence reference(s) could not be bounded because source duration/frame-count metadata was unavailable")
    if evidence_reference_integrity == "NOT_ASSESSABLE":
        warnings.append("No explicit source-frame or snapshot-to-identity references were available for evidence-reference integrity checks")
    if assertion_evidence_record_count:
        warnings.append("Assertion evidence links are structurally checked only; semantic support by the cited source has not been established")

    if errors or dispute_gate == "BLOCKED" or inventory_closure in ("UNLOCKED", "BROKEN"):
        gate = "BLOCKED"
    elif dispute_gate == "UNRESOLVED" or inventory_closure in ("UNDECLARED", "INVALID"):
        gate = "UNRESOLVED"
    else:
        gate = "ELIGIBLE"
    checks = {
        "core_packet_files": "FAIL" if any("required core packet file is missing" in e for e in errors) else "PASS",
        "packet_identity": "FAIL" if any("packet_id differs" in e for e in errors) else "PASS",
        "inventory_identity": "FAIL" if any("OI canonical_id" in e for e in errors) else "PASS",
        "cross_file_references": "FAIL" if any("undeclared OI identity" in e or "unknown MSRM scene" in e for e in errors) else "PASS",
        "cross_packet_identity": cross_packet_integrity,
        "temporal_structure": "FAIL" if any("TD.timeline" in e and ("range" in e or "overlaps" in e or "evidence_frames" in e) for e in errors) else "PASS",
        "snapshot_evidence": "FAIL" if any("snapshot" in e for e in errors) else "PASS",
        "inventory_closure": inventory_closure,
        "evidence_reference_integrity": evidence_reference_integrity,
        "assertion_evidence_integrity": assertion_evidence_integrity,
        "observation_record_integrity": observation_record_integrity,
        "candidate_lineage_integrity": candidate_lineage_integrity,
        "correspondence_integrity": correspondence_integrity,
        "cross_packet_identity_integrity": cross_packet_integrity,
        "compilation_gate": gate,
    }
    checks["temporal_change_integrity"] = "FAIL" if temporal_change_errors else ("CHECKED" if temporal_change_reference_count else "NOT_ASSESSABLE")
    return {"packet": str(packet), "result": "PASS" if not errors else "FAIL", "files": files,
            "scope": "Structural validation only; a schema or structural failure does not establish FV semantic invalidity and is not an independent visual audit.",
            "inventory_closure": inventory_closure,
            "assertion_evidence_integrity": assertion_evidence_integrity,
            "observation_record_integrity": observation_record_integrity,
            "candidate_lineage_integrity": candidate_lineage_integrity,
            "correspondence_integrity": correspondence_integrity,
            "temporal_change_integrity": checks["temporal_change_integrity"],
            "cross_packet_identity_integrity": cross_packet_integrity,
            "evidence_reference_integrity": {"status": evidence_reference_integrity, "checked_reference_count": evidence_reference_count, "unverifiable_reference_count": evidence_reference_unverifiable_count,
                "per_assertion_traceability": assertion_evidence_integrity, "assertion_reference_count": assertion_evidence_count, "assertion_record_count": assertion_evidence_record_count, "limitation": "Reference integrity only; the validator does not assess whether cited source evidence semantically supports the assertion."},
            "checks": checks, "errors": errors, "warnings": warnings, "compilation_gate": gate}

def write_report(reports, destination: Path, packets: list[Path]) -> Path:
    """Write a JSON validation artifact without placing it inside an input packet."""
    target = destination.expanduser().resolve()
    for packet in packets:
        packet_root = packet.expanduser().resolve()
        try:
            target.relative_to(packet_root)
        except ValueError:
            continue
        raise ValueError(f"report destination must be outside the packet directory: {packet_root}")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(reports, indent=2) + "\n", encoding="utf-8")
    return target


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("packets", nargs="+", type=Path)
    ap.add_argument("--video", action="store_true", help="require TD.json for video reconstruction targets")
    ap.add_argument("--json", action="store_true", help="print a JSON report")
    ap.add_argument("--report", type=Path, help="write the JSON validation report to this path (outside all packet directories)")
    args = ap.parse_args(argv)
    reports = [check_packet(p, require_td=args.video) for p in args.packets]
    if args.report:
        try:
            write_report(reports, args.report, args.packets)
        except (OSError, ValueError) as exc:
            ap.error(f"cannot write validation report: {exc}")
    if args.json: print(json.dumps(reports, indent=2))
    else:
        for report in reports:
            print(f"{report['result']}  {report['packet']}  compilation_gate={report['compilation_gate']}")
            for item in report["files"]:
                suffix = f" ({item['error_count']} errors)" if item["result"] == "FAIL" else ""
                print(f"  {item['result']:6} {item['file']}{suffix}")
            for message in report["errors"]: print(f"  ERROR: {message}")
            for message in report["warnings"]: print(f"  WARNING: {message}")
    return 0 if all(r["result"] == "PASS" for r in reports) else 1

if __name__ == "__main__":
    sys.exit(main())
