import binascii
from collections import deque
import hashlib
import json
import struct
import tempfile
import unittest
import zlib
from pathlib import Path
from TOOLS.fv_validate_packet_schemas import check_packet, load_validators, parse_time, main

ROOT = Path(__file__).resolve().parents[1]
DUCKLING = ROOT / "examples" / "videos" / "Duckling_preening_81313"

class SchemaTests(unittest.TestCase):
    def test_schemas_are_valid(self):
        self.assertEqual(len(load_validators()), 8)

    def test_timecode_parsing(self):
        self.assertEqual(parse_time("00:12.4"), 12.4)
        self.assertEqual(parse_time("01:02:03.5"), 3723.5)
        self.assertIsNone(parse_time("bad"))
        self.assertIsNone(parse_time(True))

    def test_duckling_packet_passes_structural_checks(self):
        report = check_packet(DUCKLING, require_td=True)
        self.assertEqual(report["result"], "PASS", report["errors"])
        self.assertEqual(report["compilation_gate"], "ELIGIBLE")

class CrossFileTests(unittest.TestCase):
    def make_packet(self, root):
        (root / "snapshot" / "objs").mkdir(parents=True)
        (root / "OI.json").write_text(json.dumps({"packet_id":"PKT-test","entities":[
            {"canonical_id":"PKT-test-OBJ-a1","properties":{},"uncertainty":[]}
        ]}), encoding="utf-8")
        (root / "MSRM.json").write_text(json.dumps({"packet_id":"PKT-test","scenes":[
            {"scene_id":"SCN-test","entities":[{"id":"PKT-test-OBJ-a1","position":"center"}]}
        ]}), encoding="utf-8")
        (root / "TD.json").write_text(json.dumps({"packet_id":"PKT-test","timeline":[
            {"scene_id":"SCN-test","start_s":0,"end_s":1,"start_frame":0,"end_frame":24,
             "visible":["PKT-test-OBJ-a1"],"evidence_frames":[0,12,24]}
        ]}), encoding="utf-8")
        (root / "dispute.json").write_text('{"status":"none"}', encoding="utf-8")

    def test_packet_id_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_packet(root)
            d=json.loads((root/"TD.json").read_text()); d["packet_id"]="PKT-other"
            (root/"TD.json").write_text(json.dumps(d))
            self.assertTrue(any("packet_id differs" in e for e in check_packet(root)["errors"]))

    def test_missing_identity_reference(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_packet(root)
            d=json.loads((root/"TD.json").read_text()); d["timeline"][0]["visible"]=["PKT-test-OBJ-unknown"]
            (root/"TD.json").write_text(json.dumps(d))
            self.assertTrue(any("undeclared OI identity" in e for e in check_packet(root)["errors"]))

    def test_temporal_overlap_and_frame_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_packet(root)
            d=json.loads((root/"TD.json").read_text())
            d["timeline"][0]["evidence_frames"]=[25]
            d["timeline"].append({"start_s":0.5,"end_s":1.5,"visible":["PKT-test-OBJ-a1"]})
            (root/"TD.json").write_text(json.dumps(d))
            errors=check_packet(root)["errors"]
            self.assertTrue(any("outside [0, 24]" in e for e in errors))
            self.assertTrue(any("overlaps or is out of order" in e for e in errors))

    def test_video_provenance_requires_td(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"packet_provenance.json").write_text(json.dumps({
                "schema_version":"1.0","packet_id":"PKT-test","media":{"media_type":"video"}
            }))
            self.assertTrue(any("TD.json is required" in e for e in check_packet(root)["errors"]))

    def test_explicitly_unlocked_inventory_blocks_compilation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_packet(root)
            oi=json.loads((root/"OI.json").read_text())
            oi["inventory_lock"]=False
            (root/"OI.json").write_text(json.dumps(oi))
            report=check_packet(root)
            self.assertEqual(report["inventory_closure"], "UNLOCKED")
            self.assertEqual(report["compilation_gate"], "BLOCKED")

    def test_missing_inventory_lock_leaves_compilation_unresolved(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_packet(root)
            report=check_packet(root)
            self.assertEqual(report["inventory_closure"], "UNDECLARED")
            self.assertEqual(report["compilation_gate"], "UNRESOLVED")

    def test_locked_inventory_with_broken_reference_is_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_packet(root)
            oi=json.loads((root/"OI.json").read_text())
            oi["inventory_lock"]=True
            (root/"OI.json").write_text(json.dumps(oi))
            td=json.loads((root/"TD.json").read_text())
            td["timeline"][0]["visible"]=["PKT-test-OBJ-missing"]
            (root/"TD.json").write_text(json.dumps(td))
            report=check_packet(root)
            self.assertEqual(report["inventory_closure"], "BROKEN")
            self.assertEqual(report["compilation_gate"], "BLOCKED")

    def test_evidence_reference_integrity_checks_snapshot_links_and_source_bounds(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_packet(root)
            td=json.loads((root/"TD.json").read_text())
            td["source"]={"source_id":"SRC-test","frame_count":25,"duration_s":1.0}
            (root/"TD.json").write_text(json.dumps(td))
            asset=root/"snapshot"/"objs"/"evidence.jpg"
            asset.write_bytes(b"source evidence")
            (root/"snapshot"/"manifest.json").write_text(json.dumps({
                "snapshots":[{
                    "snapshot_id":"SNAP-test","path":"snapshot/objs/evidence.jpg",
                    "source_frame_index":25,"source_time_s":2.0,
                    "related_ids":["PKT-test-OBJ-missing"]
                }]
            }))
            report=check_packet(root)
            self.assertEqual(report["evidence_reference_integrity"]["status"], "FAIL")
            self.assertTrue(any("outside source frame range" in e for e in report["errors"]))
            self.assertTrue(any("outside source duration" in e for e in report["errors"]))
            self.assertTrue(any("related_ids references undeclared OI identity" in e for e in report["errors"]))

    def test_per_assertion_traceability_is_not_overclaimed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_packet(root)
            report=check_packet(root)
            self.assertEqual(report["evidence_reference_integrity"]["per_assertion_traceability"], "NOT_ASSESSABLE")

    def test_duckling_legacy_observations_remain_accepted(self):
        report = check_packet(DUCKLING, require_td=True)
        self.assertEqual(report["result"], "PASS", report["errors"])
        self.assertEqual(report["observation_record_integrity"], "NOT_ASSESSABLE")

    def test_structured_observation_record_checks_source_and_region(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_packet(root)
            td=json.loads((root/"TD.json").read_text())
            td["source"]={"source_id":"SRC-test","frame_count":25,"duration_s":1,
                          "dimensions":"1920x1080"}
            td["timeline"][0]["observation_id"]="OBS-test"
            td["timeline"][0]["observation"]={
                "source_id":"SRC-test",
                "region":{"description":"central object","coordinate_space":"pixels",
                          "x":100,"y":120,"width":300,"height":200},
                "visual_description":"elongated bounded form",
                "candidate_id":"CAND-test",
                "interpretation":"possible branch",
                "confidence":"medium",
                "alternatives":["shadow"],
                "packet_disposition":"unresolved",
                "snapshot_refs":["SNAP-test"]
            }
            (root/"TD.json").write_text(json.dumps(td))
            asset=root/"snapshot"/"objs"/"observation.jpg"
            asset.write_bytes(b"observation")
            (root/"snapshot"/"manifest.json").write_text(json.dumps({
                "snapshots":[{"snapshot_id":"SNAP-test","path":"snapshot/objs/observation.jpg"}]
            }))
            report=check_packet(root)
            self.assertEqual(report["observation_record_integrity"], "CHECKED")
            self.assertEqual(report["result"], "PASS", report["errors"])

    def test_structured_observation_rejects_wrong_source_and_out_of_bounds_region(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_packet(root)
            td=json.loads((root/"TD.json").read_text())
            td["source"]={"source_id":"SRC-actual","frame_count":25,"duration_s":1,
                          "dimensions":"1920x1080"}
            td["timeline"][0]["observation_id"]="OBS-test"
            td["timeline"][0]["observation"]={
                "source_id":"SRC-other",
                "region":{"description":"outside frame","coordinate_space":"pixels",
                          "x":1900,"y":100,"width":100,"height":100},
                "visual_description":"uncertain form"
            }
            (root/"TD.json").write_text(json.dumps(td))
            report=check_packet(root)
            self.assertEqual(report["observation_record_integrity"], "FAIL")
            self.assertTrue(any("source_id does not match" in e for e in report["errors"]))
            self.assertTrue(any("bounding box exceeds" in e for e in report["errors"]))

    def _add_correspondence_fixture(self, root):
        tir={"candidates":[
            {"candidate_id":"CAND-a","status":"observed"},
            {"candidate_id":"CAND-b","status":"observed"},
            {"candidate_id":"CAND-c","status":"observed"}
        ],"correspondence_investigations":[{
            "correspondence_id":"CORR-test","candidate_refs":["CAND-a","CAND-b"],
            "status":"open","hypotheses":[{
                "hypothesis_id":"HYP-test","candidate_refs":["CAND-a","CAND-b"],
                "relation":"same_instance","status":"unresolved",
                "component_evidence":[{"description":"matching marking","quality":"high"}],
                "searched_for":["continuity between views"],"observed":"partially occluded"
            }]
        }]}
        (root/"TIR.json").write_text(json.dumps(tir), encoding="utf-8")
        return tir

    def test_structured_correspondence_preserves_unresolved_hypothesis(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_packet(root)
            self._add_correspondence_fixture(root)
            report=check_packet(root)
            self.assertEqual(report["correspondence_integrity"], "CHECKED")
            self.assertEqual(report["result"], "PASS", report["errors"])

    def test_correspondence_rejects_dangling_candidate_and_evidence_refs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_packet(root)
            tir=self._add_correspondence_fixture(root)
            hypothesis=tir["correspondence_investigations"][0]["hypotheses"][0]
            hypothesis["candidate_refs"]=["CAND-a","CAND-missing"]
            hypothesis["observation_refs"]=["OBS-missing"]
            (root/"TIR.json").write_text(json.dumps(tir), encoding="utf-8")
            report=check_packet(root)
            self.assertEqual(report["correspondence_integrity"], "FAIL")
            self.assertTrue(any("unknown TIR candidate_id" in e for e in report["errors"]))
            self.assertTrue(any("unknown observation_id" in e for e in report["errors"]))

    def test_correspondence_rejects_direct_and_transitive_contradictions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_packet(root)
            tir=self._add_correspondence_fixture(root)
            tir["correspondence_investigations"][0]["hypotheses"][0]["status"]="confirmed"
            tir["correspondence_investigations"].append({
                "correspondence_id":"CORR-second","candidate_refs":["CAND-a","CAND-b"],
                "hypotheses":[{"hypothesis_id":"HYP-second","candidate_refs":["CAND-a","CAND-b"],
                    "relation":"distinct_instances","status":"confirmed"}]
            })
            (root/"TIR.json").write_text(json.dumps(tir), encoding="utf-8")
            report=check_packet(root)
            self.assertEqual(report["correspondence_integrity"], "FAIL")
            self.assertTrue(any("contradictory confirmed correspondence" in e for e in report["errors"]))

    def test_confirmed_same_instance_cannot_conflict_with_resolved_oi_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_packet(root)
            tir=self._add_correspondence_fixture(root)
            oi=json.loads((root/"OI.json").read_text())
            oi["entities"].append({"canonical_id":"PKT-test-OBJ-b2","properties":{},"uncertainty":[]})
            (root/"OI.json").write_text(json.dumps(oi), encoding="utf-8")
            tir["candidates"][0]["resolved_entity_id"]="PKT-test-OBJ-a1"
            tir["candidates"][1]["resolved_entity_id"]="PKT-test-OBJ-b2"
            tir["candidates"][0]["resolution_status"]="resolved"
            tir["candidates"][1]["resolution_status"]="resolved"
            tir["correspondence_investigations"][0]["hypotheses"][0]["status"]="confirmed"
            (root/"TIR.json").write_text(json.dumps(tir), encoding="utf-8")
            report=check_packet(root)
            self.assertEqual(report["correspondence_integrity"], "FAIL")
            self.assertTrue(any("different OI identities" in e for e in report["errors"]))

    def test_transitive_same_instance_chain_cannot_conflict_with_distinct_claim(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_packet(root)
            tir=self._add_correspondence_fixture(root)
            tir["correspondence_investigations"][0]["hypotheses"][0]["status"]="confirmed"
            tir["correspondence_investigations"].extend([
                {"correspondence_id":"CORR-bc","candidate_refs":["CAND-b","CAND-c"],
                 "hypotheses":[{"hypothesis_id":"HYP-bc","candidate_refs":["CAND-b","CAND-c"],
                    "relation":"same_instance","status":"confirmed"}]},
                {"correspondence_id":"CORR-ac","candidate_refs":["CAND-a","CAND-c"],
                 "hypotheses":[{"hypothesis_id":"HYP-ac","candidate_refs":["CAND-a","CAND-c"],
                    "relation":"distinct_instances","status":"confirmed"}]}
            ])
            (root/"TIR.json").write_text(json.dumps(tir), encoding="utf-8")
            report=check_packet(root)
            self.assertEqual(report["correspondence_integrity"], "FAIL")
            self.assertTrue(any("transitive confirmed same_instance" in e for e in report["errors"]))

    def _add_cross_packet_fixture(self, root):
        tir={
            "source_packets":[
                {"packet_id":"PKT-source-a","media_id":"media:a","entity_ids":["PKT-source-a-OBJ-a"]},
                {"packet_id":"PKT-source-b","media_id":"media:b","entity_ids":["PKT-source-b-OBJ-b"]}
            ],
            "cross_packet_correspondence":[{
                "correspondence_id":"CORR-cross",
                "source_entity_refs":[
                    {"packet_id":"PKT-source-a","canonical_id":"PKT-source-a-OBJ-a"},
                    {"packet_id":"PKT-source-b","canonical_id":"PKT-source-b-OBJ-b"}
                ],
                "investigation_status":"concluded",
                "hypotheses":[{
                    "hypothesis_id":"HYP-cross",
                    "source_entity_refs":[
                        {"packet_id":"PKT-source-a","canonical_id":"PKT-source-a-OBJ-a"},
                        {"packet_id":"PKT-source-b","canonical_id":"PKT-source-b-OBJ-b"}
                    ],
                    "relation":"same_instance","status":"confirmed",
                    "component_evidence":[{"description":"distinctive stable marking","quality":"high"}],
                    "searched_for":["continuity across views"],"observed":"matching structure"
                }]
            }]
        }
        (root/"TIR.json").write_text(json.dumps(tir),encoding="utf-8")
        oi=json.loads((root/"OI.json").read_text())
        oi["entities"][0]["source_entity_refs"]=[
            {"packet_id":"PKT-source-a","canonical_id":"PKT-source-a-OBJ-a"},
            {"packet_id":"PKT-source-b","canonical_id":"PKT-source-b-OBJ-b"}
        ]
        (root/"OI.json").write_text(json.dumps(oi),encoding="utf-8")
        return tir

    def test_cross_packet_same_instance_lineage_is_valid(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_packet(root); self._add_cross_packet_fixture(root)
            report=check_packet(root)
            self.assertEqual(report["cross_packet_identity_integrity"],"CHECKED")
            self.assertEqual(report["result"],"PASS",report["errors"])

    def test_cross_packet_rejects_undeclared_source_entity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_packet(root)
            tir=self._add_cross_packet_fixture(root)
            tir["cross_packet_correspondence"][0]["hypotheses"][0]["source_entity_refs"][1]["canonical_id"]="PKT-source-b-OBJ-missing"
            (root/"TIR.json").write_text(json.dumps(tir),encoding="utf-8")
            report=check_packet(root)
            self.assertEqual(report["cross_packet_identity_integrity"],"FAIL")
            self.assertTrue(any("undeclared source entity" in e for e in report["errors"]))

    def test_cross_packet_distinct_instances_cannot_share_merged_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_packet(root)
            tir=self._add_cross_packet_fixture(root)
            h=tir["cross_packet_correspondence"][0]["hypotheses"][0]
            h["relation"]="distinct_instances"
            (root/"TIR.json").write_text(json.dumps(tir),encoding="utf-8")
            report=check_packet(root)
            self.assertEqual(report["cross_packet_identity_integrity"],"FAIL")
            self.assertTrue(any("same merged OI identity" in e for e in report["errors"]))

    def test_cross_packet_oi_merge_requires_confirmed_correspondence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_packet(root)
            tir=self._add_cross_packet_fixture(root)
            tir["cross_packet_correspondence"][0]["hypotheses"][0]["status"]="unresolved"
            (root/"TIR.json").write_text(json.dumps(tir),encoding="utf-8")
            report=check_packet(root)
            self.assertEqual(report["cross_packet_identity_integrity"],"FAIL")
            self.assertTrue(any("without a confirmed same_instance" in e for e in report["errors"]))

    def test_cross_packet_source_entity_cannot_map_to_two_merged_entities(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_packet(root)
            self._add_cross_packet_fixture(root)
            oi=json.loads((root/"OI.json").read_text())
            oi["entities"].append({"canonical_id":"PKT-test-OBJ-a2","properties":{},"uncertainty":[],
                "source_entity_refs":[{"packet_id":"PKT-source-a","canonical_id":"PKT-source-a-OBJ-a"}]})
            (root/"OI.json").write_text(json.dumps(oi),encoding="utf-8")
            report=check_packet(root)
            self.assertEqual(report["cross_packet_identity_integrity"],"FAIL")
            self.assertTrue(any("maps to multiple merged OI identities" in e for e in report["errors"]))

    def _add_transitive_cross_packet_fixture(self, root):
        tir = {
            "source_packets": [
                {"packet_id": f"PKT-source-{suffix}", "entity_ids": [f"PKT-source-{suffix}-OBJ-{suffix}"]}
                for suffix in ("a", "b", "c")
            ],
            "cross_packet_correspondence": []
        }
        source_refs = [
            {"packet_id": f"PKT-source-{suffix}", "canonical_id": f"PKT-source-{suffix}-OBJ-{suffix}"}
            for suffix in ("a", "b", "c")
        ]
        for index, pair in enumerate(((0, 1), (1, 2))):
            tir["cross_packet_correspondence"].append({
                "correspondence_id": f"CORR-chain-{index}",
                "source_entity_refs": [source_refs[pair[0]], source_refs[pair[1]]],
                "investigation_status": "concluded",
                "hypotheses": [{
                    "hypothesis_id": f"HYP-chain-{index}",
                    "source_entity_refs": [source_refs[pair[0]], source_refs[pair[1]]],
                    "relation": "same_instance",
                    "status": "confirmed"
                }]
            })
        (root / "TIR.json").write_text(json.dumps(tir), encoding="utf-8")
        oi = json.loads((root / "OI.json").read_text())
        oi["entities"][0]["source_entity_refs"] = [source_refs[0], source_refs[2]]
        (root / "OI.json").write_text(json.dumps(oi), encoding="utf-8")
        return tir

    def test_cross_packet_oi_merge_accepts_transitive_same_instance_chain(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); self.make_packet(root)
            self._add_transitive_cross_packet_fixture(root)
            report = check_packet(root)
            self.assertEqual(report["cross_packet_identity_integrity"], "CHECKED", report["errors"])
            self.assertEqual(report["result"], "PASS", report["errors"])

    def test_transitive_same_instance_sources_cannot_split_across_oi_entities(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); self.make_packet(root)
            self._add_transitive_cross_packet_fixture(root)
            oi = json.loads((root / "OI.json").read_text())
            oi["entities"].append({
                "canonical_id": "PKT-test-OBJ-a2", "properties": {}, "uncertainty": [],
                "source_entity_refs": [
                    {"packet_id": "PKT-source-c", "canonical_id": "PKT-source-c-OBJ-c"}
                ]
            })
            (root / "OI.json").write_text(json.dumps(oi), encoding="utf-8")
            report = check_packet(root)
            self.assertEqual(report["cross_packet_identity_integrity"], "FAIL")
            self.assertTrue(any("different merged OI identities" in error for error in report["errors"]))

    def test_legacy_correspondence_notes_remain_accepted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_packet(root)
            (root/"TIR.json").write_text(json.dumps({"correspondence_investigations":[
                {"question":"Are these the same?","status":"unresolved","evidence":"limited"}
            ]}), encoding="utf-8")
            report=check_packet(root)
            self.assertEqual(report["correspondence_integrity"], "PARTIAL")
            self.assertEqual(report["result"], "PASS", report["errors"])

    def test_candidate_lineage_links_observation_to_oi_entity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_packet(root)
            candidate_id="CAND-test"
            entity_id="PKT-test-OBJ-a1"
            tir={"packet_id":"PKT-test","candidates":[
                {"candidate_id":candidate_id,"status":"confirmed","resolved_entity_id":entity_id}
            ]}
            (root/"TIR.json").write_text(json.dumps(tir))
            oi=json.loads((root/"OI.json").read_text())
            oi["entities"][0]["candidate_refs"]=[candidate_id]
            (root/"OI.json").write_text(json.dumps(oi))
            td=json.loads((root/"TD.json").read_text())
            td["timeline"][0]["observation_id"]="OBS-test"
            td["timeline"][0]["observation"]={
                "source_id":"SRC-test","region":{"description":"central form"},
                "visual_description":"bounded form","candidate_id":candidate_id
            }
            td["source"]={"source_id":"SRC-test"}
            (root/"TD.json").write_text(json.dumps(td))
            report=check_packet(root)
            self.assertEqual(report["candidate_lineage_integrity"], "CHECKED")
            self.assertEqual(report["result"], "PASS", report["errors"])

    def test_candidate_lineage_rejects_dangling_candidate_and_entity_refs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_packet(root)
            (root/"TIR.json").write_text(json.dumps({"candidates":[
                {"candidate_id":"CAND-test","status":"unresolved","resolved_entity_id":"PKT-test-OBJ-missing"}
            ]}))
            td=json.loads((root/"TD.json").read_text())
            td["timeline"][0]["observation_id"]="OBS-test"
            td["timeline"][0]["observation"]={
                "source_id":"SRC-test","region":{"description":"region"},
                "visual_description":"form","candidate_id":"CAND-missing"
            }
            td["source"]={"source_id":"SRC-test"}
            (root/"TD.json").write_text(json.dumps(td))
            report=check_packet(root)
            self.assertEqual(report["candidate_lineage_integrity"], "FAIL")
            self.assertTrue(any("unknown TIR candidate_id" in e for e in report["errors"]))
            self.assertTrue(any("unknown OI canonical_id" in e for e in report["errors"]))

    def test_rejected_candidate_cannot_resolve_to_oi_entity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_packet(root)
            (root/"TIR.json").write_text(json.dumps({"candidates":[
                {"candidate_id":"CAND-test","status":"rejected","resolution_status":"rejected",
                 "resolved_entity_id":"PKT-test-OBJ-a1"}
            ]}))
            report=check_packet(root)
            self.assertEqual(report["candidate_lineage_integrity"], "FAIL")
            self.assertTrue(any("rejected resolution_status" in e for e in report["errors"]))

    def test_candidate_lineage_rejects_conflicting_reverse_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_packet(root)
            (root/"TIR.json").write_text(json.dumps({"candidates":[
                {"candidate_id":"CAND-test","status":"confirmed","resolved_entity_id":"PKT-test-OBJ-other"}
            ]}))
            oi=json.loads((root/"OI.json").read_text())
            oi["entities"][0]["candidate_refs"]=["CAND-test"]
            (root/"OI.json").write_text(json.dumps(oi))
            report=check_packet(root)
            self.assertEqual(report["candidate_lineage_integrity"], "FAIL")
            self.assertTrue(any("conflicts with TIR resolved_entity_id" in e for e in report["errors"]))

    def test_candidate_lineage_without_tir_remains_assessable_as_partial(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_packet(root)
            td=json.loads((root/"TD.json").read_text())
            td["timeline"][0]["observation_id"]="OBS-test"
            td["timeline"][0]["observation"]={
                "source_id":"SRC-test","region":{"description":"region"},
                "visual_description":"form","candidate_id":"CAND-legacy"
            }
            td["source"]={"source_id":"SRC-test"}
            (root/"TD.json").write_text(json.dumps(td))
            report=check_packet(root)
            self.assertEqual(report["candidate_lineage_integrity"], "PARTIAL")
            self.assertEqual(report["result"], "PASS", report["errors"])

    def test_assertion_evidence_resolves_observation_and_snapshot_references(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_packet(root)
            oi=json.loads((root/"OI.json").read_text())
            oi["entities"][0]["properties"]["appearance"]="blue chair"
            oi["entities"][0]["assertion_evidence"]=[{
                "assertion_path":"/properties/appearance",
                "evidence_kind":"direct",
                "observation_refs":["OBS-test"],
                "snapshot_refs":["SNAP-test"]
            }]
            (root/"OI.json").write_text(json.dumps(oi))
            td=json.loads((root/"TD.json").read_text())
            td["timeline"][0]["observation_id"]="OBS-test"
            (root/"TD.json").write_text(json.dumps(td))
            asset=root/"snapshot"/"objs"/"evidence.jpg"
            asset.write_bytes(b"evidence")
            (root/"snapshot"/"manifest.json").write_text(json.dumps({
                "snapshots":[{"snapshot_id":"SNAP-test","path":"snapshot/objs/evidence.jpg"}]
            }))
            report=check_packet(root)
            self.assertEqual(report["assertion_evidence_integrity"], "CHECKED")
            self.assertEqual(report["evidence_reference_integrity"]["assertion_reference_count"], 2)

    def test_assertion_evidence_rejects_dangling_refs_and_missing_claim_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_packet(root)
            oi=json.loads((root/"OI.json").read_text())
            oi["entities"][0]["assertion_evidence"]=[{
                "assertion_path":"/properties/not_present",
                "evidence_kind":"direct",
                "observation_refs":["OBS-missing"]
            }]
            (root/"OI.json").write_text(json.dumps(oi))
            report=check_packet(root)
            self.assertEqual(report["assertion_evidence_integrity"], "FAIL")
            self.assertTrue(any("does not resolve within its entity" in e for e in report["errors"]))
            self.assertTrue(any("unknown TD observation_id" in e for e in report["errors"]))

    def test_open_dispute_blocks_without_mutation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_packet(root)
            original='{"status":"open","disputes":[{"dispute_id":"DSP-test","issue":"unclear","resolution_status":"unresolved"}]}'
            (root/"dispute.json").write_text(original, encoding="utf-8")
            report=check_packet(root)
            self.assertEqual(report["compilation_gate"],"BLOCKED")
            self.assertEqual((root/"dispute.json").read_text(encoding="utf-8"),original)


    def test_duplicate_inventory_ids_are_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_packet(root)
            d=json.loads((root/"OI.json").read_text())
            d["entities"].append(dict(d["entities"][0]))
            (root/"OI.json").write_text(json.dumps(d))
            self.assertTrue(any("not unique" in e for e in check_packet(root)["errors"]))

    def test_snapshot_hash_mismatch_is_reported(self):
        import hashlib
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_packet(root)
            asset=root/"snapshot"/"objs"/"evidence.jpg"
            asset.write_bytes(b"actual bytes")
            (root/"snapshot"/"manifest.json").write_text(json.dumps({
                "snapshots":[{"snapshot_id":"SNAP-a","path":"snapshot/objs/evidence.jpg","sha256":hashlib.sha256(b"expected bytes").hexdigest()}]
            }))
            self.assertTrue(any("hash mismatch" in e for e in check_packet(root)["errors"]))


    def test_invalid_timecodes_are_rejected(self):
        from TOOLS.fv_validate_packet_schemas import parse_time
        self.assertIsNone(parse_time("00:60"))
        self.assertIsNone(parse_time("01:60:00"))
        self.assertIsNone(parse_time(float("nan")))
        self.assertIsNone(parse_time(float("inf")))

    def test_duplicate_json_keys_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"OI.json").write_text('{"entities":[],"entities":[]}', encoding="utf-8")
            report=check_packet(root)
            self.assertTrue(any("duplicate JSON object key" in e for e in report["errors"]))

    def test_malformed_frame_types_do_not_crash_validator(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_packet(root)
            d=json.loads((root/"TD.json").read_text())
            d["timeline"][0]["start_frame"]="zero"
            d["timeline"][0]["evidence_frames"]=None
            d["timeline"][0]["visible"]=None
            (root/"TD.json").write_text(json.dumps(d))
            report=check_packet(root)
            self.assertEqual(report["result"], "FAIL")
            self.assertTrue(any("TD.json:" in e for e in report["errors"]))


    def test_unhashable_invalid_identifier_types_do_not_crash(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_packet(root)
            oi=json.loads((root/"OI.json").read_text())
            oi["entities"][0]["canonical_id"]=["not","an","id"]
            (root/"OI.json").write_text(json.dumps(oi))
            td=json.loads((root/"TD.json").read_text())
            td["timeline"][0]["scene_id"]=["not","a","scene"]
            (root/"TD.json").write_text(json.dumps(td))
            manifest=root/"snapshot"/"manifest.json"
            manifest.write_text(json.dumps({"snapshots":[{"snapshot_id":["bad"],"path":"snapshot/objs/missing.jpg"}]}))
            report=check_packet(root)
            self.assertEqual(report["result"], "FAIL")
            self.assertTrue(any("OI.json:" in e for e in report["errors"]))

    def test_snapshot_missing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_packet(root)
            (root/"snapshot"/"manifest.json").write_text(json.dumps({
                "snapshots":[{"snapshot_id":"SNAP-a","path":"snapshot/objs/missing.jpg"}]
            }))
            self.assertTrue(any("missing file" in e for e in check_packet(root)["errors"]))

    def test_cli_writes_json_validation_report_outside_packet(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "packet"
            root.mkdir()
            self.make_packet(root)
            destination = Path(tmp) / "reports" / "validation_report.json"
            result = main(["--report", str(destination), str(root)])
            self.assertEqual(result, 0)
            artifact = json.loads(destination.read_text(encoding="utf-8"))
            self.assertEqual(len(artifact), 1)
            self.assertEqual(artifact[0]["result"], "PASS")
            self.assertEqual(artifact[0]["packet"], str(root))

    def test_cli_rejects_report_inside_packet(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.make_packet(root)
            destination = root / "validation_report.json"
            with self.assertRaises(SystemExit) as raised:
                main(["--report", str(destination), str(root)])
            self.assertEqual(raised.exception.code, 2)
            self.assertFalse(destination.exists())


    def test_structured_temporal_property_change_links_before_after_to_observation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_packet(root)
            entity_id="PKT-test-OBJ-a1"
            (root/"TIR.json").write_text(json.dumps({"candidates":[
                {"candidate_id":"CAND-one","status":"tracked"}
            ]}),encoding="utf-8")
            td=json.loads((root/"TD.json").read_text())
            td["source"]={"source_id":"SRC-test"}
            td["timeline"][0]["observation_id"]="OBS-one"
            td["timeline"][0]["observation"]={
                "source_id":"SRC-test","region":{"description":"same object"},
                "visual_description":"object with blue surface","candidate_id":"CAND-one"
            }
            td["changes"]=[{
                "id":entity_id,"change":"surface colour changed",
                "property_path":"/properties/colour","before":"red","after":"blue",
                "observation_refs":["OBS-one"]
            }]
            (root/"TD.json").write_text(json.dumps(td),encoding="utf-8")
            report=check_packet(root)
            self.assertEqual(report["temporal_change_integrity"],"CHECKED")
            self.assertEqual(report["result"],"PASS",report["errors"])

    def test_structured_temporal_change_rejects_dangling_observation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_packet(root)
            td=json.loads((root/"TD.json").read_text())
            td["changes"]=[{
                "id":"PKT-test-OBJ-a1","property_path":"/properties/colour",
                "before":"red","after":"blue","observation_refs":["OBS-missing"]
            }]
            (root/"TD.json").write_text(json.dumps(td),encoding="utf-8")
            report=check_packet(root)
            self.assertEqual(report["temporal_change_integrity"],"FAIL")
            self.assertTrue(any("unknown TD observation_id OBS-missing" in e for e in report["errors"]))

    def test_temporal_correspondence_links_candidates_to_compared_observations(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_packet(root)
            entity_id="PKT-test-OBJ-a1"
            td=json.loads((root/"TD.json").read_text())
            td["source"]={"source_id":"SRC-test"}
            td["timeline"][0]["observation_id"]="OBS-a"
            td["timeline"][0]["observation"]={
                "source_id":"SRC-test","region":{"description":"first view"},
                "visual_description":"red object","candidate_id":"CAND-a"
            }
            second=dict(td["timeline"][0])
            second.update({"start_s":1,"end_s":2,"start_frame":24,"end_frame":48,"evidence_frames":[24,36,48],
                "observation_id":"OBS-b","observation":{
                    "source_id":"SRC-test","region":{"description":"later view"},
                    "visual_description":"same object now blue","candidate_id":"CAND-b"
                }})
            td["timeline"].append(second)
            (root/"TD.json").write_text(json.dumps(td),encoding="utf-8")
            (root/"TIR.json").write_text(json.dumps({
                "candidates":[
                    {"candidate_id":"CAND-a","status":"tracked","resolution_status":"resolved","resolved_entity_id":entity_id},
                    {"candidate_id":"CAND-b","status":"tracked","resolution_status":"resolved","resolved_entity_id":entity_id}
                ],
                "correspondence_investigations":[{
                    "correspondence_id":"CORR-temporal","candidate_refs":["CAND-a","CAND-b"],
                    "compared_observation_refs":["OBS-a","OBS-b"],
                    "hypotheses":[{
                        "hypothesis_id":"HYP-temporal","candidate_refs":["CAND-a","CAND-b"],
                        "compared_observation_refs":["OBS-a","OBS-b"],
                        "relation":"same_instance","status":"confirmed",
                        "continuity_cues":["shape","spatial_relationship","temporal_order"],
                        "observation_refs":["OBS-a","OBS-b"]
                    }]
                }]
            }),encoding="utf-8")
            report=check_packet(root)
            self.assertEqual(report["correspondence_integrity"],"CHECKED")
            self.assertEqual(report["result"],"PASS",report["errors"])

    def test_temporal_correspondence_rejects_observation_candidate_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_packet(root)
            td=json.loads((root/"TD.json").read_text())
            td["source"]={"source_id":"SRC-test"}
            td["timeline"][0]["observation_id"]="OBS-a"
            td["timeline"][0]["observation"]={
                "source_id":"SRC-test","region":{"description":"first view"},
                "visual_description":"object","candidate_id":"CAND-outside"
            }
            (root/"TD.json").write_text(json.dumps(td),encoding="utf-8")
            (root/"TIR.json").write_text(json.dumps({
                "candidates":[{"candidate_id":"CAND-a","status":"tracked"},{"candidate_id":"CAND-b","status":"tracked"}],
                "correspondence_investigations":[{
                    "correspondence_id":"CORR-temporal","candidate_refs":["CAND-a","CAND-b"],
                    "compared_observation_refs":["OBS-a","OBS-missing"],
                    "hypotheses":[{
                        "hypothesis_id":"HYP-temporal","candidate_refs":["CAND-a","CAND-b"],
                        "compared_observation_refs":["OBS-a","OBS-missing"],
                        "relation":"same_instance","status":"proposed"
                    }]
                }]
            }),encoding="utf-8")
            report=check_packet(root)
            self.assertEqual(report["correspondence_integrity"],"FAIL")
            self.assertTrue(any("whose candidate is outside" in e for e in report["errors"]))


    def test_occlusion_reappearance_preserves_same_instance_across_property_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_packet(root)
            entity_id="PKT-test-OBJ-a1"
            td=json.loads((root/"TD.json").read_text())
            td["source"]={"source_id":"SRC-test"}
            td["timeline"][0].update({
                "start_s":0,"end_s":1,"start_frame":0,"end_frame":24,
                "evidence_frames":[0,12,24],"observation_id":"OBS-before-occlusion",
                "observation":{
                    "source_id":"SRC-test","region":{"description":"left side of frame"},
                    "visual_description":"small red sphere with a distinctive white notch",
                    "candidate_id":"CAND-before"
                }
            })
            after=dict(td["timeline"][0])
            after.update({
                "start_s":3,"end_s":4,"start_frame":72,"end_frame":96,
                "evidence_frames":[72,84,96],"observation_id":"OBS-after-occlusion",
                "observation":{
                    "source_id":"SRC-test","region":{"description":"right side of frame"},
                    "visual_description":"same small sphere reappears blue, retaining the distinctive white notch after passing behind an opaque foreground object",
                    "candidate_id":"CAND-after"
                }
            })
            td["timeline"]=[td["timeline"][0],after]
            (root/"TD.json").write_text(json.dumps(td),encoding="utf-8")
            (root/"TIR.json").write_text(json.dumps({
                "candidates":[
                    {"candidate_id":"CAND-before","status":"tracked","resolution_status":"resolved","resolved_entity_id":entity_id},
                    {"candidate_id":"CAND-after","status":"tracked","resolution_status":"resolved","resolved_entity_id":entity_id}
                ],
                "correspondence_investigations":[{
                    "correspondence_id":"CORR-occlusion","candidate_refs":["CAND-before","CAND-after"],
                    "compared_observation_refs":["OBS-before-occlusion","OBS-after-occlusion"],
                    "hypotheses":[{
                        "hypothesis_id":"HYP-occlusion","candidate_refs":["CAND-before","CAND-after"],
                        "compared_observation_refs":["OBS-before-occlusion","OBS-after-occlusion"],
                        "relation":"same_instance","status":"confirmed",
                        "continuity_cues":["occlusion_reappearance","shape","distinctive_marking","temporal_order"],
                        "observation_refs":["OBS-before-occlusion","OBS-after-occlusion"],
                        "rationale":"The distinctive notch persists across occlusion; colour change is a state change, not a new identity."
                    }]
                }]
            }),encoding="utf-8")
            report=check_packet(root)
            self.assertEqual(report["correspondence_integrity"],"CHECKED")
            self.assertEqual(report["result"],"PASS",report["errors"])

    def test_similar_objects_co_present_remain_distinct_instances(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_packet(root)
            td=json.loads((root/"TD.json").read_text())
            oi=json.loads((root/"OI.json").read_text())
            oi["entities"].append({"canonical_id":"PKT-test-OBJ-b2","properties":{},"uncertainty":[]})
            (root/"OI.json").write_text(json.dumps(oi),encoding="utf-8")
            td["source"]={"source_id":"SRC-test"}
            td["timeline"][0].update({
                "start_s":0,"end_s":1,"start_frame":0,"end_frame":24,
                "evidence_frames":[0,12,24],"observation_id":"OBS-first",
                "observation":{
                    "source_id":"SRC-test","region":{"description":"left side of frame"},
                    "visual_description":"small red sphere with a white notch",
                    "candidate_id":"CAND-first"
                }
            })
            second=dict(td["timeline"][0])
            second.update({
                "start_s":1,"end_s":2,"start_frame":24,"end_frame":48,
                "evidence_frames":[24,36,48],"observation_id":"OBS-co-present",
                "observation":{
                    "source_id":"SRC-test","region":{"description":"both objects visible in the same frame"},
                    "visual_description":"the first red sphere remains visible on the left while a second visually similar red sphere with its own white notch is simultaneously visible on the right",
                    "candidate_id":"CAND-second"
                }
            })
            td["timeline"]=[td["timeline"][0],second]
            (root/"TD.json").write_text(json.dumps(td),encoding="utf-8")
            (root/"TIR.json").write_text(json.dumps({
                "candidates":[
                    {"candidate_id":"CAND-first","status":"tracked","resolution_status":"resolved","resolved_entity_id":"PKT-test-OBJ-a1"},
                    {"candidate_id":"CAND-second","status":"tracked","resolution_status":"resolved","resolved_entity_id":"PKT-test-OBJ-b2"}
                ],
                "correspondence_investigations":[{
                    "correspondence_id":"CORR-lookalikes","candidate_refs":["CAND-first","CAND-second"],
                    "compared_observation_refs":["OBS-first","OBS-co-present"],
                    "hypotheses":[{
                        "hypothesis_id":"HYP-lookalikes","candidate_refs":["CAND-first","CAND-second"],
                        "compared_observation_refs":["OBS-first","OBS-co-present"],
                        "relation":"distinct_instances","status":"confirmed",
                        "continuity_cues":["spatial_relationship","distinctive_marking","temporal_order"],
                        "observation_refs":["OBS-first","OBS-co-present"],
                        "rationale":"Both visually similar spheres are simultaneously visible at separate positions."
                    }]
                }]
            }),encoding="utf-8")
            report=check_packet(root)
            self.assertEqual(report["correspondence_integrity"],"CHECKED")
            self.assertEqual(report["result"],"PASS",report["errors"])

    def test_co_present_distinct_candidates_cannot_be_collapsed_to_one_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_packet(root)
            td=json.loads((root/"TD.json").read_text())
            td["source"]={"source_id":"SRC-test"}
            td["timeline"][0].update({
                "start_s":0,"end_s":1,"start_frame":0,"end_frame":24,
                "evidence_frames":[0,12,24],"observation_id":"OBS-first",
                "observation":{
                    "source_id":"SRC-test","region":{"description":"left object"},
                    "visual_description":"red sphere","candidate_id":"CAND-first"
                }
            })
            second=dict(td["timeline"][0])
            second.update({
                "start_s":1,"end_s":2,"start_frame":24,"end_frame":48,
                "evidence_frames":[24,36,48],"observation_id":"OBS-both",
                "observation":{
                    "source_id":"SRC-test","region":{"description":"both objects visible"},
                    "visual_description":"first red sphere remains visible while second red sphere is beside it",
                    "candidate_id":"CAND-second"
                }
            })
            td["timeline"]=[td["timeline"][0],second]
            (root/"TD.json").write_text(json.dumps(td),encoding="utf-8")
            (root/"TIR.json").write_text(json.dumps({
                "candidates":[
                    {"candidate_id":"CAND-first","status":"tracked","resolution_status":"resolved","resolved_entity_id":"PKT-test-OBJ-a1"},
                    {"candidate_id":"CAND-second","status":"tracked","resolution_status":"resolved","resolved_entity_id":"PKT-test-OBJ-a1"}
                ],
                "correspondence_investigations":[{
                    "correspondence_id":"CORR-lookalikes","candidate_refs":["CAND-first","CAND-second"],
                    "compared_observation_refs":["OBS-first","OBS-both"],
                    "hypotheses":[{
                        "hypothesis_id":"HYP-lookalikes","candidate_refs":["CAND-first","CAND-second"],
                        "compared_observation_refs":["OBS-first","OBS-both"],
                        "relation":"distinct_instances","status":"confirmed",
                        "continuity_cues":["spatial_relationship","temporal_order"],
                        "observation_refs":["OBS-first","OBS-both"]
                    }]
                }]
            }),encoding="utf-8")
            report=check_packet(root)
            self.assertEqual(report["correspondence_integrity"],"FAIL")
            self.assertTrue(any("distinct_instances" in e for e in report["errors"]))


class EndToEndTemporalPacketTests(unittest.TestCase):
    """Exercise a complete, source-backed temporal packet through the CLI."""

    @staticmethod
    def _png(width, height, pixels):
        def chunk(kind, data):
            body = kind + data
            return struct.pack(">I", len(data)) + body + struct.pack(">I", binascii.crc32(body) & 0xffffffff)

        raw = b"".join(
            b"\x00" + b"".join(bytes(pixels[y][x]) for x in range(width))
            for y in range(height)
        )
        return (
            b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw))
            + chunk(b"IEND", b"")
        )

    @classmethod
    def _frame(cls, stage):
        width, height = 160, 90
        pixels = [[(232, 232, 226) for _ in range(width)] for _ in range(height)]

        def disk(cx, cy, radius, colour):
            for y in range(max(0, cy-radius), min(height, cy+radius+1)):
                for x in range(max(0, cx-radius), min(width, cx+radius+1)):
                    if (x-cx)**2 + (y-cy)**2 <= radius**2:
                        pixels[y][x] = colour

        def notch(cx, cy):
            disk(cx+5, cy-5, 3, (250, 250, 245))

        if stage == "before":
            disk(42, 45, 15, (205, 45, 48))
            notch(42, 45)
        elif stage == "occluded":
            # Opaque foreground barrier hides the tracked object.
            for y in range(12, 82):
                for x in range(62, 102):
                    pixels[y][x] = (75, 82, 88)
        elif stage == "reappeared":
            disk(116, 45, 15, (45, 95, 205))
            notch(116, 45)
        elif stage == "co_present":
            disk(116, 45, 15, (45, 95, 205))
            notch(116, 45)
            disk(42, 45, 15, (205, 45, 48))
            notch(42, 45)
        return cls._png(width, height, pixels)

    @staticmethod
    def _decode_fixture_png(path):
        """Decode the deliberately simple RGB/filter-0 PNGs made by _png."""
        data = path.read_bytes()
        if not data.startswith(b"\x89PNG\r\n\x1a\n"):
            raise AssertionError("fixture is not a PNG")
        offset, compressed = 8, bytearray()
        width = height = colour_type = bit_depth = None
        while offset < len(data):
            length = struct.unpack(">I", data[offset:offset + 4])[0]
            kind = data[offset + 4:offset + 8]
            payload = data[offset + 8:offset + 8 + length]
            offset += 12 + length
            if kind == b"IHDR":
                width, height, bit_depth, colour_type, compression, filtering, interlace = struct.unpack(">IIBBBBB", payload)
                if (bit_depth, colour_type, compression, filtering, interlace) != (8, 2, 0, 0, 0):
                    raise AssertionError("unsupported fixture PNG encoding")
            elif kind == b"IDAT":
                compressed.extend(payload)
            elif kind == b"IEND":
                break
        raw = zlib.decompress(bytes(compressed))
        stride = width * 3
        rows = []
        cursor = 0
        for _ in range(height):
            filter_type = raw[cursor]
            cursor += 1
            if filter_type != 0:
                raise AssertionError("fixture PNG must use filter type 0")
            row = raw[cursor:cursor + stride]
            cursor += stride
            rows.append([tuple(row[x:x + 3]) for x in range(0, stride, 3)])
        return rows

    @staticmethod
    def _components(mask):
        height = len(mask)
        width = len(mask[0]) if height else 0
        seen, found = set(), []
        for y in range(height):
            for x in range(width):
                if not mask[y][x] or (x, y) in seen:
                    continue
                queue = deque([(x, y)])
                seen.add((x, y))
                points = []
                while queue:
                    px, py = queue.popleft()
                    points.append((px, py))
                    for nx, ny in ((px - 1, py), (px + 1, py), (px, py - 1), (px, py + 1)):
                        if 0 <= nx < width and 0 <= ny < height and mask[ny][nx] and (nx, ny) not in seen:
                            seen.add((nx, ny))
                            queue.append((nx, ny))
                found.append(points)
        return found

    @classmethod
    def _independent_frame_read(cls, path):
        """Extract coloured connected components and local white marks without reading FV packet files."""
        pixels = cls._decode_fixture_png(path)
        height, width = len(pixels), len(pixels[0])
        red_mask = [[r > 150 and r > g * 2 and r > b * 2 for r, g, b in row] for row in pixels]
        blue_mask = [[b > 150 and b > r * 2 and b > g * 1.2 for r, g, b in row] for row in pixels]
        white_mask = [[r > 245 and g > 245 and b > 240 for r, g, b in row] for row in pixels]
        marks = []
        for component in cls._components(white_mask):
            if len(component) >= 10:
                marks.append((
                    sum(x for x, _ in component) / len(component),
                    sum(y for _, y in component) / len(component),
                ))
        objects = []
        for colour, mask in (("red", red_mask), ("blue", blue_mask)):
            for component in cls._components(mask):
                if len(component) < 100:
                    continue
                cx = sum(x for x, _ in component) / len(component)
                cy = sum(y for _, y in component) / len(component)
                nearest = min(marks, key=lambda p: (p[0] - cx) ** 2 + (p[1] - cy) ** 2) if marks else None
                objects.append({
                    "colour": colour,
                    "centre": (round(cx), round(cy)),
                    "area": len(component),
                    "mark_offset": None if nearest is None else (round(nearest[0] - cx), round(nearest[1] - cy)),
                })
        return sorted(objects, key=lambda obj: (obj["centre"][0], obj["centre"][1]))

    def test_source_frames_independently_recover_temporal_visual_structure(self):
        """A pixel-only probe reads source images first; packet claims are checked afterwards."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "packet"
            root.mkdir()
            self._make_temporal_packet(root)
            snapshot_dir = root / "snapshot" / "objs"

            before = self._independent_frame_read(snapshot_dir / "before.png")
            occluded = self._independent_frame_read(snapshot_dir / "occluded.png")
            reappeared = self._independent_frame_read(snapshot_dir / "reappeared.png")
            co_present = self._independent_frame_read(snapshot_dir / "co_present.png")

            # These observations are derived solely from decoded pixels, before loading OI/TD/TIR.
            self.assertEqual(len(before), 1)
            self.assertEqual(before[0]["colour"], "red")
            self.assertEqual(before[0]["centre"], (42, 45))
            self.assertEqual(before[0]["mark_offset"], (5, -5))
            self.assertEqual(occluded, [])
            self.assertEqual(len(reappeared), 1)
            self.assertEqual(reappeared[0]["colour"], "blue")
            self.assertEqual(reappeared[0]["centre"], (116, 45))
            self.assertEqual(reappeared[0]["mark_offset"], before[0]["mark_offset"])
            self.assertEqual(len(co_present), 2)
            self.assertEqual({obj["colour"] for obj in co_present}, {"red", "blue"})
            self.assertEqual({obj["centre"] for obj in co_present}, {(42, 45), (116, 45)})
            self.assertTrue(all(obj["mark_offset"] == (5, -5) for obj in co_present))

            # Only after the independent read do we inspect the authored FV claims.
            td = json.loads((root / "TD.json").read_text(encoding="utf-8"))
            tir = json.loads((root / "TIR.json").read_text(encoding="utf-8"))
            oi = json.loads((root / "OI.json").read_text(encoding="utf-8"))
            self.assertEqual(td["changes"][0]["before"], "red")
            self.assertEqual(td["changes"][0]["after"], "blue")
            self.assertEqual(td["changes"][0]["id"], oi["entities"][0]["canonical_id"])
            same = tir["correspondence_investigations"][0]["hypotheses"][0]
            distinct = tir["correspondence_investigations"][1]["hypotheses"][0]
            self.assertEqual(same["relation"], "same_instance")
            self.assertEqual(distinct["relation"], "distinct_instances")
            self.assertEqual(len(oi["entities"]), 2)

    def _make_temporal_packet(self, root):
        packet_id = "PKT-temporal-demo"
        first_id = packet_id + "-OBJ-first"
        second_id = packet_id + "-OBJ-second"
        source_id = "SRC-temporal-demo"
        snapshots = [
            ("SNAP-before", "before", 0, 0.0, "OBS-before"),
            ("SNAP-occluded", "occluded", 24, 1.0, None),
            ("SNAP-reappeared", "reappeared", 36, 1.5, "OBS-reappeared"),
            ("SNAP-co-present", "co_present", 48, 2.0, "OBS-co-present"),
        ]
        (root / "snapshot" / "objs").mkdir(parents=True)
        manifest_records = []
        for snapshot_id, stage, frame, time_s, _ in snapshots:
            rel = f"snapshot/objs/{stage}.png"
            data = self._frame(stage)
            (root / rel).write_bytes(data)
            manifest_records.append({
                "snapshot_id": snapshot_id, "path": rel,
                "source_frame_index": frame, "source_time_s": time_s,
                "sha256": hashlib.sha256(data).hexdigest(),
                "kind": "preserved_source_frame",
                "related_ids": [first_id] if stage != "co_present" else [first_id, second_id],
            })

        (root / "OI.json").write_text(json.dumps({
            "packet_id": packet_id, "inventory_lock": True,
            "entities": [
                {
                    "canonical_id": first_id, "label": "tracked sphere",
                    "properties": {"colour": "blue", "marking": "white notch"},
                    "uncertainty": [], "candidate_refs": ["CAND-before", "CAND-after"],
                    "assertion_evidence": [{
                        "assertion_path": "/properties/colour", "evidence_kind": "direct",
                        "observation_refs": ["OBS-before", "OBS-reappeared"],
                        "snapshot_refs": ["SNAP-before", "SNAP-reappeared"],
                    }],
                },
                {
                    "canonical_id": second_id, "label": "similar second sphere",
                    "properties": {"colour": "red", "marking": "white notch"},
                    "uncertainty": [], "candidate_refs": ["CAND-second"],
                    "assertion_evidence": [{
                        "assertion_path": "/properties/colour", "evidence_kind": "direct",
                        "observation_refs": ["OBS-co-present"],
                        "snapshot_refs": ["SNAP-co-present"],
                    }],
                },
            ],
        }), encoding="utf-8")

        (root / "MSRM.json").write_text(json.dumps({
            "packet_id": packet_id,
            "scenes": [{
                "scene_id": "SCN-temporal-demo",
                "entities": [
                    {"id": first_id, "position": "moves from left to right"},
                    {"id": second_id, "position": "left side at final observation"},
                ],
            }],
        }), encoding="utf-8")

        def observation(obs_id, candidate_id, description, snapshot_id):
            return {
                "source_id": source_id,
                "region": {"description": description},
                "visual_description": description, "candidate_id": candidate_id,
                "confidence": "high", "packet_disposition": "committed",
                "snapshot_refs": [snapshot_id],
            }

        intervals = [
            {
                "scene_id": "SCN-temporal-demo", "observation_id": "OBS-before", "start_s": 0, "end_s": 0.5,
                "start_frame": 0, "end_frame": 12, "evidence_frames": [0],
                "visible": [first_id],
                "observation": observation(
                    "OBS-before", "CAND-before",
                    "red sphere on the left with a distinctive white notch", "SNAP-before"
                ),
            },
            {
                "scene_id": "SCN-temporal-demo", "start_s": 0.5, "end_s": 1,
                "start_frame": 12, "end_frame": 24, "evidence_frames": [24],
                "visible": [], "occluded": [first_id],
            },
            {
                "scene_id": "SCN-temporal-demo", "observation_id": "OBS-reappeared", "start_s": 1, "end_s": 1.5,
                "start_frame": 24, "end_frame": 36, "evidence_frames": [36],
                "visible": [first_id],
                "observation": observation(
                    "OBS-reappeared", "CAND-after",
                    "blue sphere reappears on the right retaining the same white notch", "SNAP-reappeared"
                ),
            },
            {
                "scene_id": "SCN-temporal-demo", "observation_id": "OBS-co-present", "start_s": 1.5, "end_s": 2,
                "start_frame": 36, "end_frame": 48, "evidence_frames": [48],
                "visible": [first_id, second_id],
                "observation": observation(
                    "OBS-co-present", "CAND-second",
                    "the blue sphere and a separate red sphere are simultaneously visible", "SNAP-co-present"
                ),
            },
        ]
        (root / "TD.json").write_text(json.dumps({
            "packet_id": packet_id,
            "source": {
                "source_id": source_id, "frame_count": 49,
                "duration_s": 2.0, "dimensions": "160x90",
            },
            "timeline": intervals,
            "changes": [{
                "id": first_id, "change": "colour changed across occlusion",
                "property_path": "/properties/colour", "before": "red", "after": "blue",
                "observation_refs": ["OBS-before", "OBS-reappeared"],
            }],
        }), encoding="utf-8")

        (root / "TIR.json").write_text(json.dumps({
            "candidates": [
                {"candidate_id": "CAND-before", "status": "tracked",
                 "resolution_status": "resolved", "resolved_entity_id": first_id},
                {"candidate_id": "CAND-after", "status": "tracked",
                 "resolution_status": "resolved", "resolved_entity_id": first_id},
                {"candidate_id": "CAND-second", "status": "tracked",
                 "resolution_status": "resolved", "resolved_entity_id": second_id},
            ],
            "correspondence_investigations": [
                {
                    "correspondence_id": "CORR-occlusion",
                    "candidate_refs": ["CAND-before", "CAND-after"],
                    "compared_observation_refs": ["OBS-before", "OBS-reappeared"],
                    "hypotheses": [{
                        "hypothesis_id": "HYP-same", "candidate_refs": ["CAND-before", "CAND-after"],
                        "compared_observation_refs": ["OBS-before", "OBS-reappeared"],
                        "relation": "same_instance", "status": "confirmed",
                        "continuity_cues": ["occlusion_reappearance", "shape", "distinctive_marking", "temporal_order"],
                        "observation_refs": ["OBS-before", "OBS-reappeared"],
                        "snapshot_refs": ["SNAP-before", "SNAP-reappeared"],
                        "rationale": "The notch persists across occlusion while colour changes.",
                    }],
                },
                {
                    "correspondence_id": "CORR-co-present",
                    "candidate_refs": ["CAND-after", "CAND-second"],
                    "compared_observation_refs": ["OBS-reappeared", "OBS-co-present"],
                    "hypotheses": [{
                        "hypothesis_id": "HYP-distinct", "candidate_refs": ["CAND-after", "CAND-second"],
                        "compared_observation_refs": ["OBS-reappeared", "OBS-co-present"],
                        "relation": "distinct_instances", "status": "confirmed",
                        "continuity_cues": ["spatial_relationship", "distinctive_marking", "temporal_order"],
                        "observation_refs": ["OBS-reappeared", "OBS-co-present"],
                        "snapshot_refs": ["SNAP-co-present"],
                        "rationale": "Both spheres are simultaneously visible as separate objects.",
                    }],
                },
            ],
        }), encoding="utf-8")
        (root / "snapshot" / "manifest.json").write_text(json.dumps({
            "packet_id": packet_id, "snapshots": manifest_records,
        }), encoding="utf-8")
        (root / "dispute.json").write_text('{"status":"none"}', encoding="utf-8")

    def test_temporal_scenario_runs_through_cli_and_report_artifact(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "packet"
            root.mkdir()
            self._make_temporal_packet(root)
            report_path = Path(tmp) / "validation-report.json"

            exit_code = main([str(root), "--video", "--json", "--report", str(report_path)])

            self.assertEqual(exit_code, 0)
            self.assertTrue(report_path.is_file())
            report = json.loads(report_path.read_text(encoding="utf-8"))[0]
            self.assertEqual(report["result"], "PASS", report["errors"])
            self.assertEqual(report["compilation_gate"], "ELIGIBLE")
            self.assertEqual(report["observation_record_integrity"], "CHECKED")
            self.assertEqual(report["candidate_lineage_integrity"], "CHECKED")
            self.assertEqual(report["correspondence_integrity"], "CHECKED")
            self.assertEqual(report["temporal_change_integrity"], "CHECKED")
            self.assertEqual(report["assertion_evidence_integrity"], "CHECKED")
            self.assertEqual(report["evidence_reference_integrity"]["status"], "CHECKED")
            self.assertEqual(report["checks"]["cross_file_references"], "PASS")

            # The validator checks file integrity, not the visual meaning of pixels.
            (root / "snapshot" / "objs" / "reappeared.png").write_bytes(b"tampered")
            tampered = check_packet(root, require_td=True)
            self.assertEqual(tampered["result"], "FAIL")
            self.assertEqual(tampered["evidence_reference_integrity"]["status"], "FAIL")
            self.assertTrue(any("hash mismatch" in error for error in tampered["errors"]))


if __name__ == "__main__":
    unittest.main()
