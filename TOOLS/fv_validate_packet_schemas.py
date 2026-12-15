#!/usr/bin/env python3
"""Validate an FV packet folder against the FV JSON schemas.

Checks every packet file that has a schema: OI.json, MSRM.json, TD.json, TIR.json,
dispute.json, snapshot/manifest.json, packet_provenance.json and viewpoint.json.
Files that are absent are reported as "absent", not as failures, except that a video
packet should carry TD.json (spec 8.3) - pass --video to require it.

This is a schema check only. It does not check cross-references between files,
evidence, or FV semantics; that is fv validate's job. It never edits the packet.

Usage:
    python TOOLS/fv_validate_packet_schemas.py <packet_dir> [<packet_dir> ...] [--video] [--json]

Exit code 0 when every present file passes, 1 otherwise.
Requires Python 3.10+ and jsonschema (see requirements.txt).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "SPECIFICATION"
SCHEMAS = {
    "OI.json": "FV_OI_Schema.json",
    "MSRM.json": "FV_MSRM_Schema.json",
    "TD.json": "FV_TD_Schema.json",
    "TIR.json": "FV_TIR_Schema.json",
    "dispute.json": "FV_Dispute_Schema.json",
    "snapshot/manifest.json": "FV_Snapshot_Manifest_Schema.json",
    "packet_provenance.json": "FV_Packet_Provenance_Schema.json",
    "viewpoint.json": "FV_Viewpoint_Schema.json",
}


def load_validators() -> dict[str, Draft202012Validator]:
    out = {}
    for packet_file, schema_file in SCHEMAS.items():
        schema = json.loads((SPEC / schema_file).read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        out[packet_file] = Draft202012Validator(schema, format_checker=FormatChecker())
    return out


def check_packet(packet: Path, validators, require_td: bool) -> dict:
    results = []
    for packet_file, validator in validators.items():
        path = packet / packet_file
        if not path.exists():
            status = "FAIL" if (packet_file == "TD.json" and require_td) else "absent"
            results.append({"file": packet_file, "result": status,
                            "errors": ["TD.json is required for a video packet"] if status == "FAIL" else []})
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            results.append({"file": packet_file, "result": "FAIL", "errors": [f"does not parse: {exc}"]})
            continue
        errors = sorted(validator.iter_errors(data), key=lambda e: list(e.absolute_path))
        results.append({
            "file": packet_file,
            "result": "PASS" if not errors else "FAIL",
            "errors": [f"{'/'.join(map(str, e.absolute_path)) or '(root)'}: {e.message}" for e in errors[:20]],
            "error_count": len(errors),
        })
    ok = all(r["result"] != "FAIL" for r in results)
    return {"packet": str(packet), "result": "PASS" if ok else "FAIL", "files": results}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("packets", nargs="+", type=Path)
    ap.add_argument("--video", action="store_true", help="require TD.json")
    ap.add_argument("--json", action="store_true", help="print a JSON report")
    args = ap.parse_args(argv)
    validators = load_validators()
    reports = [check_packet(p, validators, args.video) for p in args.packets]
    if args.json:
        print(json.dumps(reports, indent=2))
    else:
        for rep in reports:
            print(f"{rep['result']}  {rep['packet']}")
            for r in rep["files"]:
                extra = f"  ({r.get('error_count', 0)} errors)" if r["result"] == "FAIL" else ""
                print(f"  {r['result']:6} {r['file']}{extra}")
                for e in r["errors"][:5]:
                    print(f"         - {e}")
    return 0 if all(r["result"] == "PASS" for r in reports) else 1


if __name__ == "__main__":
    sys.exit(main())
