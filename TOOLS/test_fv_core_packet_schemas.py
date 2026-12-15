import copy
import json
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "SPECIFICATION"
DUCKLING = ROOT / "examples" / "videos" / "Duckling_preening_81313"
NAMES = ["OI", "MSRM", "TD", "TIR", "Dispute", "Snapshot_Manifest"]


def validator(name):
    return Draft202012Validator(json.loads((SPEC / f"FV_{name}_Schema.json").read_text(encoding="utf-8")))


# Minimal examples copied from Working Process Specification sections 10.2-10.4.
SPEC_OI = {"entities": [
    {"canonical_id": "OBJ-a1b2c3d4", "category": "figure",
     "properties": {"appearance": "dark coat", "orientation": "facing right"}, "components": [], "uncertainty": []},
    {"canonical_id": "OBJ-c1d2e3f4", "category": "capsule",
     "properties": {"appearance": "small enclosed vehicle"}, "components": [], "uncertainty": []}]}
SPEC_MSRM = {"scenes": [{"scene_id": "SCN-01a2b3c4", "entities": [
    {"id": "OBJ-a1b2c3d4", "position": "left of center"}, {"id": "OBJ-c1d2e3f4", "position": "right of A1"}]}]}
SPEC_TD = {"timeline": [
    {"scene_id": "SCN-01a2b3c4", "start": 0, "end": 9, "visible": ["OBJ-a1b2c3d4", "OBJ-c1d2e3f4"], "off_screen": []},
    {"scene_id": "SCN-02b3c4d5", "start": 9, "end": 18, "visible": ["OBJ-a1b2c3d4"], "off_screen": ["OBJ-c1d2e3f4"],
     "changes": [{"id": "OBJ-a1b2c3d4", "change": "moved"}]}]}


class CoreSchemasAreValid(unittest.TestCase):
    def test_schemas_are_valid_json_schema(self):
        for name in NAMES:
            with self.subTest(name=name):
                Draft202012Validator.check_schema(json.loads((SPEC / f"FV_{name}_Schema.json").read_text(encoding="utf-8")))


class SpecExamplesPass(unittest.TestCase):
    def test_spec_minimal_examples(self):
        for name, doc in [("OI", SPEC_OI), ("MSRM", SPEC_MSRM), ("TD", SPEC_TD)]:
            with self.subTest(name=name):
                self.assertEqual(list(validator(name).iter_errors(doc)), [])

    def test_timecode_strings_accepted(self):
        doc = copy.deepcopy(SPEC_TD)
        doc["timeline"][0]["start"], doc["timeline"][0]["end"] = "00:00", "00:12.4"
        self.assertTrue(validator("TD").is_valid(doc))

    def test_dispute_gate_states(self):
        v = validator("Dispute")
        self.assertTrue(v.is_valid({"status": "none"}))
        self.assertTrue(v.is_valid({"status": "resolved"}))
        self.assertFalse(v.is_valid({"status": "open"}))  # open needs at least one dispute
        self.assertTrue(v.is_valid({"status": "open", "disputes": [
            {"dispute_id": "DSP-0a1b2c3d4e", "issue": "identity unclear", "resolution_status": "unresolved"}]}))
        self.assertFalse(v.is_valid({"status": "none", "disputes": [
            {"dispute_id": "DSP-0a1b2c3d4e", "issue": "x", "resolution_status": "unresolved"}]}))
        self.assertFalse(v.is_valid({"status": "pending"}))


class RulesAreEnforced(unittest.TestCase):
    def test_untyped_id_rejected(self):
        doc = copy.deepcopy(SPEC_OI)
        doc["entities"][0]["canonical_id"] = "A1"
        self.assertFalse(validator("OI").is_valid(doc))

    def test_uncertainty_must_be_explicit(self):
        doc = copy.deepcopy(SPEC_OI)
        del doc["entities"][0]["uncertainty"]
        self.assertFalse(validator("OI").is_valid(doc))

    def test_certainty_vocabulary(self):
        doc = copy.deepcopy(SPEC_OI)
        doc["entities"][0]["category_status"] = "likely"
        self.assertFalse(validator("OI").is_valid(doc))
        doc["entities"][0]["category_status"] = "probable"
        self.assertTrue(validator("OI").is_valid(doc))

    def test_interval_needs_time_and_visible(self):
        v = validator("TD")
        self.assertFalse(v.is_valid({"timeline": [{"visible": []}]}))
        self.assertFalse(v.is_valid({"timeline": [{"start": 0, "end": 1}]}))
        self.assertTrue(v.is_valid({"timeline": [{"start_frame": 0, "end_frame": 30, "visible": []}]}))

    def test_snapshot_paths_limited_to_permitted_folders(self):
        v = validator("Snapshot_Manifest")
        ok = {"snapshots": [{"snapshot_id": "SNAP-0a1b2c3d4e", "path": "snapshot/objs/a.jpg"}]}
        self.assertTrue(v.is_valid(ok))
        for bad in ["snapshot/objs/sub/a.jpg", "snapshot/frames/a.jpg", "objs/a.jpg"]:
            with self.subTest(path=bad):
                doc = copy.deepcopy(ok)
                doc["snapshots"][0]["path"] = bad
                self.assertFalse(v.is_valid(doc))


class DucklingExamplePasses(unittest.TestCase):
    def test_duckling_packet(self):
        files = {"OI": "OI.json", "MSRM": "MSRM.json", "TD": "TD.json", "TIR": "TIR.json",
                 "Dispute": "dispute.json", "Snapshot_Manifest": "snapshot/manifest.json"}
        for name, fn in files.items():
            with self.subTest(file=fn):
                doc = json.loads((DUCKLING / fn).read_text(encoding="utf-8"))
                errors = [e.message for e in validator(name).iter_errors(doc)]
                self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
