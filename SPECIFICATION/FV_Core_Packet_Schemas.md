# FV core packet schemas (draft)

Status: **draft, non-normative.** The Working Process Specification remains the authority. These schemas encode the fields the specification already names, so packets can be checked by machine and queried the same way. If a schema and the specification disagree, the specification wins and the schema should be corrected.

| Packet file | Schema | Spec sections |
|---|---|---|
| `OI.json` | `FV_OI_Schema.json` | 8.1, 9.2, 10.2, 12 |
| `MSRM.json` | `FV_MSRM_Schema.json` | 8.2, 9.3, 10.3, 11 |
| `TD.json` | `FV_TD_Schema.json` | 6.3, 8.3, 9.4, 10.4 |
| `TIR.json` | `FV_TIR_Schema.json` | 17.18 |
| `dispute.json` | `FV_Dispute_Schema.json` | 8.5 |
| `snapshot/manifest.json` | `FV_Snapshot_Manifest_Schema.json` | 8.7 |

Existing, unchanged: `FV_Packet_Provenance_Schema.json`, `FV_Viewpoint_Schema.json`, and the audit report schemas.

## Design

- **Core fields required, everything else open.** Each schema requires only what lookups depend on and leaves `additionalProperties` open, so packets can carry richer, evolving content.
- **Field names come from the specification** (temporal ledger, observation record, dispute record, uncertainty states). The duckling packet was used as a worked example, not as the definition.
- **Typed IDs are enforced** (`<TYPE>-<hash>`, spec 10.1A). Legacy packets may keep legacy IDs under the spec's compatibility rule, so ID failures on legacy packets are expected and signal what an upgrade would need.
- **Loose where the specification is loose.** Times may be seconds, timecodes (`00:12.4`) or frame ranges. Dispute records require only `dispute_id`, `issue` and `resolution_status`, because the spec says the other fields "should" be present. The snapshot manifest is optional and has no required root field, because the spec does not define its structure.
- **TIR is barely constrained** because the spec describes it as a richer, messier workspace than TD. Only candidate records and the sampling log are shaped when present.

## What each schema requires

| File | Required |
|---|---|
| OI | `entities[]`; each entity: `canonical_id`, `properties`, `uncertainty` (explicit, may be empty). `category_status` and `identity_continuity.status`, when present, must use Confirmed / Probable / Unresolved / Rejected. |
| MSRM | `scenes[]` (at least one); each scene: `scene_id` and at least one of `entities` (each `id` + `position`), `entities_present`, `relationships`, `relations`. Relationships need `subject`, `relation`, `object`. |
| TD | `timeline[]` (at least one); each interval: `visible[]` and a time range (`start`/`end`, `start_s`/`end_s`, or `start_frame`/`end_frame`). Changes, in an interval or at top level, need `id` (or legacy `entity_id`). |
| TIR | Nothing at root. Candidates need `candidate_id` and `status`; sampling-log entries need `pass`. |
| dispute | `status` ∈ none / open / resolved. `open` requires at least one dispute record; `none` allows none. |
| snapshot manifest | Nothing at root. Each snapshot needs `path` (or legacy `file`) inside `snapshot/verification/`, `snapshot/objs/` or `snapshot/disputes/`, with no nested folders. |

## How to check a packet

```bash
pip install -r TOOLS/requirements.txt
python TOOLS/fv_validate_packet_schemas.py examples/videos/Duckling_preening_81313 --video
```

This checks every present packet file that has a schema, including provenance and viewpoint, and performs bounded structural checks across files. It checks packet-ID agreement, OI identity uniqueness, selected MSRM/TD references, TD interval ordering and evidence-frame bounds, snapshot file existence and SHA-256 hashes, and the video TD requirement. An open dispute blocks the compilation gate; an absent/invalid dispute state leaves that gate unresolved.

The validator also reports inventory closure and bounded evidence-reference integrity:
- `OI.json.inventory_lock: true` is treated as an explicit inventory lock. A false value or explanatory string is treated as unlocked and blocks compilation; a missing or invalid value leaves compilation readiness unresolved. A locked inventory with unresolved OI identity references is reported as broken and blocks compilation.
- Explicit TD evidence-frame references and snapshot-manifest source frame/time, hashes, paths, and `related_ids` references are checked against available source bounds, preserved files, and declared OI identities. The report distinguishes `CHECKED`, `PARTIAL`, `FAIL`, and `NOT_ASSESSABLE`; missing source bounds are counted as unverifiable rather than silently passed.
- OI may declare `assertion_evidence[]` per entity. Each entry maps an entity-relative JSON Pointer (`assertion_path`) to an `evidence_kind` (`direct`, `inference`, `uncertainty`, or `instruction`) and optional TD `observation_refs[]` and snapshot-manifest `snapshot_refs[]`. Direct and inference entries require at least one source reference; instruction entries cannot cite source evidence. The validator checks that the path resolves and that observation/snapshot IDs exist. It reports `assertion_evidence_integrity` as `CHECKED`, `FAIL`, or `NOT_ASSESSABLE`.
- TIR may contain structured `correspondence_investigations[]` with candidate sets, competing identity/component/appearance hypotheses, statuses, component-quality notes, searched-for/observed details, and TD/snapshot evidence references. The validator checks unique IDs, candidate/evidence references, contradictory confirmed same-instance/distinct-instance claims (including transitive same-instance chains), and consistency with already-resolved OI identities. Legacy free-form correspondence notes remain accepted and are reported as partial/not assessable.
- TIR candidate records may carry `resolution_status` (`unresolved`, `resolved`, `rejected`, `non_entity`, or `deferred`) and `resolved_entity_id` when identity resolution links that candidate to an OI canonical identity; a resolved status requires the target ID, while non-resolved outcomes prohibit it; OI entities may carry `candidate_refs[]` as the reverse lineage. TD observation `candidate_id` references resolve against TIR when TIR is present. The validator checks candidate uniqueness, reference existence, and consistency of paired links; it does not infer identity or treat processing promotion as object commitment. Legacy packets without TIR remain assessable, with unavailable candidate lineage reported as partial/not assessable.
- TD intervals may carry an additive nested `observation` payload with source ID, described region, visual description, candidate, interpretation, confidence, alternatives, packet disposition, and snapshot references. The validator checks source-ID agreement, duplicate observation IDs, snapshot references, and optional pixel/normalized bounding boxes against source dimensions. It reports `observation_record_integrity` as `CHECKED`, `PARTIAL`, `FAIL`, or `NOT_ASSESSABLE`; legacy intervals without the nested payload remain accepted and are counted as unstructured.
- These checks validate reference integrity, not whether an observation genuinely supports a semantic claim. The validator cannot establish semantic entailment or independently inspect the visual evidence. Legacy OI without `assertion_evidence[]` remains structurally assessable; its per-assertion traceability is `NOT_ASSESSABLE`, not a pass.
- Legacy packets without an explicit inventory lock remain structurally assessable, but compilation readiness is unresolved until closure is declared.

## End-to-end temporal packet exercise

The core regression suite now builds a complete temporary video packet from deterministic PNG source frames and sends it through the actual validator CLI with `--video --json --report`. The sequence exercises: (1) a red sphere with a distinctive notch; (2) temporary occlusion by an opaque foreground barrier; (3) reappearance as a blue sphere retaining the notch; and (4) simultaneous visibility of that sphere and a visually similar second sphere. The packet links TD observations to TIR candidates, records same-instance and distinct-instance hypotheses, resolves candidates into two OI entities, records the colour transition against the persistent first entity, links OI assertions to observations/snapshots, and verifies snapshot hashes and source bounds.

The test asserts that the CLI produces a standalone report, all relevant integrity checks are reported, and the compilation gate is eligible. It then tampers with one preserved snapshot and verifies that the hash check fails. This is an end-to-end **packet and validator** exercise, not a test that FV can independently perceive the PNGs or prove that the authored identity hypotheses are visually correct. That semantic step still requires an independent visual analysis of the source sequence.

### Independent source-frame probe

A second regression reads the preserved PNG frames directly, without loading OI, TD or TIR, and independently extracts coloured connected components, their centres, and the offset of a distinctive white mark. It checks the observed sequence (one red object, no visible object during occlusion, one blue reappearance with the same local mark geometry, then two co-present objects) before loading the packet and comparing those observations with the authored temporal and identity claims.

This is a deliberately narrow, deterministic pixel-level probe for the synthetic fixture—not a general FV vision model, not a learned recogniser, and not proof that a real-world marking establishes physical identity. Its purpose is to catch packet claims that contradict independently measured source pixels and to make the source/packet boundary executable in regression tests.

This is not a complete implementation of `fv validate`, does not establish visual truth, and does not perform an independent audit. A schema/structural failure—especially on a legacy packet—is not by itself proof of FV semantic invalidity. The validator never edits or upgrades packets. Unit tests: `TOOLS/test_fv_core_packet_schemas.py`; CI runs them on Python 3.11, 3.12 and 3.13 and validates the Duckling video example.

## Test against repository examples (2026-11-26)

104 packet files across 23 example packets; 54 pass. The duckling packet passes every schema; every legacy packet fails at least one file.

| Packet | OI | MSRM | TD | TIR | dispute | manifest |
|---|---|---|---|---|---|---|
| `images/blue_chairs` | fail | fail | — | — | — | — |
| `images/desk_with_objects` | fail | fail | — | — | — | — |
| `images/kitchen_interior_design` | fail | fail | — | — | — | — |
| `images/restaurant_kitchen` | fail | fail | — | — | — | — |
| `images/small_room_interior` | fail | fail | — | — | — | — |
| `lidar/kitti/merged/KITTI_Merged_Global_Buildings` | fail | fail | fail | — | pass | pass |
| `lidar/kitti/odometry/KITTI_Lidar_Assembled_Landscape` | pass | fail | fail | — | pass | pass |
| `lidar/kitti/odometry/KITTI_Sequence07_Assembled` | fail | fail | fail | — | pass | pass |
| `lidar/mayan/Mayan_Pyramids_LiDAR_Stitching` | fail | fail | fail | pass | pass | pass |
| `lidar/mayan/merged/Mayan_Pyramids_Merged_Global_61k` | fail | fail | fail | pass | pass | pass |
| `telescope/hubble/Telescope_Hubble_UDF_Stitching` | fail | fail | fail | pass | pass | pass |
| `videos/A_Trip_to_the_Moon_FV_Packet` | fail | fail | fail | — | — | — |
| `videos/Alice_in_wonderland` | fail | fail | fail | — | — | — |
| `videos/CCTV_Snapshot_TD_Reconstruction_Experiment/PKT-CCTV-001` | pass | fail | fail | pass | pass | fail |
| `videos/CCTV_Snapshot_TD_Reconstruction_Experiment/PKT-CCTV-002` | pass | fail | fail | — | pass | pass |
| `videos/CCTV_Snapshot_TD_Reconstruction_Experiment/PKT-CCTV-003` | pass | pass | fail | pass | pass | pass |
| `videos/Cat_jumping_backwards` | pass | fail | fail | — | pass | fail |
| `videos/Duckling_preening_81313` | pass | pass | pass | pass | pass | pass |
| `videos/Old_macdonald` | fail | fail | fail | — | — | — |
| `videos/fullerton_transit_center_cctv/MERGED_Global` | fail | fail | pass | pass | pass | pass |
| `videos/fullerton_transit_center_cctv/Part1_00-00_to_11-23` | fail | pass | pass | pass | pass | pass |
| `videos/fullerton_transit_center_cctv/Part2_11-23_to_22-46` | fail | pass | pass | pass | pass | pass |
| `videos/fullerton_transit_center_cctv/Part3_22-46_to_34-10` | fail | pass | pass | pass | pass | pass |

"—" means the packet has no such file. Failure causes, most common first:

| Cause | Files | Meaning |
|---|---|---|
| Untyped legacy IDs | 31 | Allowed for legacy packets; an upgrade would need typed IDs. |
| TD interval without a time range, or with a null time | 7 | Those intervals cannot answer "when" questions. |
| OI entity without `uncertainty` | 6 | Certainty is not explicit. |
| Different top-level layout (no `entities` / `timeline`, or MSRM as a list) | 9 | Older layouts (e.g. Moon, Old MacDonald, merged LiDAR); need restructuring before they can be queried uniformly. |
| TD interval without `visible` | 5 | Presence in that interval is not recorded. |
| OI entity without `properties` | 2 | |
| Snapshot manifest `snapshots` is a note, not a list | 1 | Cat example: snapshots were never preserved. |

Legacy packets were not modified. Upgrading them is a separate `fv upgrade` decision.

## Open questions

- Should these schemas become normative (referenced from spec section 13.1 "Load packet and verify schema") after review?
- Should the spec settle one time representation for TD (seconds vs. timecode vs. frames), or keep all three?
- Should `PC.json` (project constants) get a schema? The spec describes its role but not its fields; it was left out.


## Cross-packet identity continuity

- TIR `source_packets[]` declares each input packet and its source OI entity IDs; media ID/hash are optional source-identification metadata.
- TIR `cross_packet_correspondence[]` records hypotheses over explicit `(packet_id, canonical_id)` source-entity endpoints. Confirmed same-instance and distinct-instance conclusions are checked for direct and transitive contradictions.
- OI `source_entity_refs[]` maps preserved source entities into a merged OI identity without changing their original packet-scoped IDs.
- The validator checks source manifest references, prevents one source entity from mapping to multiple merged identities, requires confirmed same-instance correspondence before multiple source entities share one merged OI identity, and rejects confirmed distinct-instance endpoints mapped together.
- These are structural consistency checks only. They do not inspect unavailable source packets or prove that cited visual evidence supports an identity conclusion.


## Temporal identity and change evidence

TD change records may carry an entity-relative `property_path`, `before`, `after`, and `observation_refs[]`. Structured property transitions require both values and at least one reference to a declared TD observation. The entity ID on the change remains the persistent identity; a changed property does not create a new entity.

TIR correspondence investigations and their hypotheses may declare `compared_observation_refs[]` to identify the temporal observations whose candidate identities are being compared. These references are distinct from supporting `observation_refs[]`. When compared observations carry candidate IDs, those candidates must be included in the investigation/hypothesis candidate set. Optional `continuity_cues[]` records the observable cue classes considered.

The validator checks the structural links and required fields. It does not assess whether visual evidence proves continuity, change, or distinct identity. Similar appearance is not proof of identity, and changed appearance is not proof of a new instance.
