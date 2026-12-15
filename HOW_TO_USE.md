# How to Use Faking Vision

**Historical v0.24 change note:** temporal analysis separated Static Change Propensity (SCP), Current Change Propensity (CCP), Evidence Yield (EY), and change-generator relationships; explicit task objectives may alter sampling priority but remain separate from source evidence. Later normative additions and current operating rules are documented below and in the authoritative Working Process Specification.

This guide is a quick route into the repository. The **FV Working
Process Specification is authoritative**. This guide does not replace
it.

## Foundational prerequisites: Making Vision and research

Before performing visual analysis, investigation, assembly, merge,
reconstruction, or audit, read both the current
[Making Vision V2 material](https://www.memoryprism.com/readings/making-vision-v2)
(repository copy: [docs/making-vision-v2.md](docs/making-vision-v2.md), which
satisfies the prerequisite when the URL is unreachable) and the repository's
[FV research foundations](docs/FV_RESEARCH_FOUNDATIONS.md). Making Vision V1
([docs/making-vision-v1.md](docs/making-vision-v1.md)) is historical context
only; V2 supersedes it.
Making Vision is the architectural synthesis; the research document maps
empirical/theoretical findings to FV procedures and states their limits. The
active agent skill treats both as prerequisites. If either cannot be accessed,
disclose that limitation and do not perform those visual operations;
documentation-only work may continue.

## What FV is intended to prevent

The failure target is not just incorrect object naming. An AI can produce a coherent but wrong scene model: it may miss or merge entities, lose components, misassign boundaries, overlook low-salience changes, confuse appearance with identity, infer physical scale from an uncalibrated image, or silently turn a plausible interpretation into an observed fact.

Do not treat fluent description or a plausible scene narrative as proof of complete analysis. FV preserves source-supported structure, alternatives, uncertainty, temporal evidence, calibration assumptions, and the boundary between observation, inference, and packet commitment. Reconstruction is then independently audited against the packet.

Use the processing architecture as an allocation model:

`current sensory input → economical/background processing → candidate or perturbation → selective promotion for additional processing → deeper processing → action and/or persistence`

Promotion means that a candidate, state, region, or event warrants additional
processing. It is not recognition, identification, confirmation of an object,
or permission to commit a persistent identity to the FV packet. A promoted
candidate may remain ambiguous or be rejected after further investigation.

Keep processing allocation separate from packet commitment. Preserve directly
supported boundaries, free space, relative position, movement, and other
visual structure even when object identity is unknown. Commit entities,
identities, and correspondences only when source evidence supports them.

Making Vision is a working architectural synthesis, not an established
published biological theory. Treat its constructs as testable architecture;
do not present promotion, maplets, or the unified selective-allocation model
as established neural mechanisms.

## FV artifact output

FV operations produce actual artifacts, not merely prose responses.

- `fv analyse` creates the structured FV packet as files and packages image and video packets as a ZIP when packaging is available. The ZIP is the primary deliverable; human-readable analysis is supplementary.
- `fv investigate` preserves a persistent investigation record/report when the investigation produces a result that needs to be retained.
- `fv assemble` creates the registered/assembled representation and retains source-view relationships, provenance, transformations, diagnostics, and unresolved conflicts.
- `fv merge` creates the reconciled packet/object inventory and preserves packet-scoped identities, provenance, and correspondence decisions.
- `fv create` creates the requested packet as actual files when file creation is available.
- `fv rebuild` / `fv upgrade` creates a separate rebuilt packet and migration report, then validates the rebuilt copy against the target specification. The original packet remains preserved unless an in-place replacement is explicitly requested.
- `fv edit` preserves the edited packet and edit-log provenance, including before/after information for successful changes.
- `fv edit viewpoint` preserves the source viewpoint initialisation, records the render-pose edit, validates against the viewpoint schema, and does not change OI/MSRM scene content.
- `fv resolve` preserves the dispute/resolution record and reconciled packet state when applicable.
- `fv validate` produces a validation report artifact and does not silently repair the packet.
- `fv compile` produces the compiled renderer specification and/or reconstruction artifact available to the environment.
- `fv audit` produces an independent JSON audit artifact when file creation is available; the JSON report is primary and a human-readable summary is supplementary.

**Batch audit is separate:** the offline `TOOLS/fv_audit_batch.py` utility aggregates existing audit reports. It is not a native `fv audit batch` skill command and does not re-audit media.

**Experimental source-frame probe:** `TOOLS/fv_source_frame_probe.py` is a separate, label-free image-measurement utility for testing source-first observation. Run:

```bash
python TOOLS/fv_source_frame_probe.py path/to/source-image.png --max-side 512 --min-region-pixels 16
```

For a selected video frame, the probe can also emit one machine-checkable TD timeline interval:

```bash
python TOOLS/fv_source_frame_probe.py path/to/frame.png \
  --td-source-id SRC-<source-id> --frame-index 298 --region-index 0
```

Supply the exact `TD.source.source_id` and zero-based source frame index. The region index selects one measured proposal because the current TD specification defines one structured observation payload per timeline interval; do not create overlapping intervals for multiple regions in the same frame. Unselected proposals remain measurements, not packet observations. The emitted interval uses source-pixel coordinates (mapped back from any working-image downscale), carries the frame in `evidence_frames[]`, and is marked unresolved/not committed. It does not assign an OI identity or candidate. The operator must assess the region and integrate supported observations into the packet; the output is an interval fragment, not a complete TD.json file.

It reports connected colour regions, bounding boxes, centroids, mean RGB values, and the image scaling used. It does not identify semantic objects, infer identity, track objects across frames, or validate FV packet claims. Treat its regions as candidate measurements only; it is not a replacement for the FV Working Process Specification or a general-purpose vision model.

When file creation and packaging are available, do not substitute a textual dump of the packet for the packet ZIP. Do not simulate file creation by printing what the files would contain.

## FV command map

The textarea commands are operational boundaries, not claims that a standalone FV CLI exists.

| Command | Use it for | Main result |
|---|---|---|
| `fv analyse` | Analyse a raw image, video, CCTV sequence, LiDAR-camera sequence, scientific sequence, animation, or other visual source. | Source-grounded FV analysis packet. |
| `fv investigate` | Investigate a specified object, event, relationship, correspondence, or question in supplied media or across observations; return findings and relevant timing. | Evidence-grounded findings, investigation record/report when retained, and packet updates where appropriate. |
| `fv assemble` | Put partial or overlapping observations together into a larger spatial/visual representation: LiDAR scans, telescope fields, aerial/satellite imagery, microscopy tiles, overlapping photographs, etc. | Registered/assembled representation with provenance and unresolved registration issues preserved. |
| `fv merge` | Reconcile independently produced FV packets and compare packet-scoped object declarations. | Merged packet/object inventory with provenance preserved and identity normalization only where supported. |
| `fv create` | Deliberately construct a new FV packet from established FV information or an explicit specification. | Requested packet type, including a reconstruction packet where applicable. |
| `fv rebuild` (alias: `fv upgrade`) | Migrate an existing/legacy packet to a specified or current FV version while preserving historical provenance. | Separate rebuilt packet, migration report, and target-version validation result. |
| `fv edit` | Make intentional changes to existing packet content, such as object properties, viewpoints, or environmental conditions. | Edited packet state with before/after values and provenance recorded; not a version-migration operation. |
| `fv edit viewpoint` | List/inspect source viewpoints and render VPOs; edit render-preset pose/state without changing source initialisation. | Updated render VPO state and edit-log entry, validated against the viewpoint schema. |
| `fv resolve` | Resolve an open dispute or competing interpretation. | Reconciled packet or explicitly still-unresolved packet, with resolution history preserved. |
| `fv validate` | Check packet structure, evidence, consistency, disputes, and readiness. | Validation report; no silent repair. |
| `fv compile` | Convert a **resolved and validated** packet into renderer instructions and, where supported, reconstruct. | Compiled renderer specification and/or reconstruction artifact. |
| `fv audit` | Independently test the reconstruction against the packet and source where available. | Independent audit report. |


### Validation and compilation report rebuild status

Both `fv validate` and `fv compile` must explicitly say whether a packet may need version migration. They report one of: **REBUILD NOT INDICATED**, **REBUILD MAY BE NEEDED**, **REBUILD RECOMMENDED**, **REBUILD REQUIRED**, or **ASSESSMENT INDETERMINATE**, with the reason and next step.

A legacy packet can still validate and compile through an expressly documented compatibility path. In that case, report the rebuild warning without falsely failing the packet. If migration is required to satisfy a target rule, `fv compile` stops and directs the operator to `fv rebuild` / `fv upgrade`, then validate again. Neither validation nor compilation silently rebuilds or edits the packet.


### Rebuild is not edit

`fv rebuild` (also accepted as `fv upgrade`) migrates an existing packet's structure and representation to a target FV specification version. It preserves the original packet and its historical version claim, records the new mapping as a migration event, and validates the rebuilt copy against the target version. It must not invent missing evidence, resolve disputes, or imply that legacy content was originally authored under the newer standard.

`fv edit` remains the operation for intentional changes to packet content: object properties, viewpoints, environmental conditions, and other supported edits. It does not perform version migration. Rebuild may identify a required content change that needs an explicit `fv edit`, human input, or source re-analysis; it must not silently perform those operations.

Use `fv rebuild [packet] [--to <FV-version>]`; if no target is supplied, the current authoritative Working Process Specification itself is the target. Its v0.24 base and later normative additions are not assigned a consolidated release number, so describe that target in the migration report without inventing a new version label. The missing consolidated label does not by itself block migration. `fv upgrade` is an alias, not a separate workflow.

### The important distinctions

**Assemble is not merge.**

`assemble` combines partial observations that cover portions of a larger visual/spatial view. It may require registration, overlap handling, coordinate alignment, or spatial stitching. It does not automatically establish that similarly appearing objects across the inputs are one persistent object.

`merge` combines already-produced FV knowledge. It compares packet-scoped declarations, source evidence, temporal continuity, properties, relationships, and preserved visual evidence before establishing normalized persistent identity.

**Create is not analyse.**

`analyse` derives a packet from a source through the FV observation procedure. `create` constructs a packet from information that has already been established or explicitly specified. If supplied literature contains already established structured information, `create` may construct a packet from that information while preserving its provenance and evidence status. If a published image or video is the visual source to be inspected, use `fv analyse` instead. In either case, external knowledge must not be turned into direct visual evidence.

**Compile is not resolve.**

If a packet contains an open dispute, failed reconciliation, or failed validation, compilation stops and the packet returns to the appropriate earlier operation. The compiler must never solve an unresolved visual question by inventing an answer.

### Command chaining

A typical reconstruction path is:

`analyse / investigate / assemble / merge / create → (optional rebuild/upgrade) → (resolve if required) → validate → compile → audit`

Some jobs can skip operations that are not needed. `resolve` is required when a dispute or unresolved issue blocks the requested downstream operation. `validate` is the final packet gate before `compile`.

## 1. Analyse an image with FV

Give the AI the source image together with:

the current canonical Markdown specification at `SPECIFICATION/FV_Working_Process_Specification.md`. The active skill links to this file but does not embed the full current specification. If the repository is unavailable to the agent, supply this specification; the separately archived v0.24 snapshot is historical reference only.

The image-analysis path is an **allocation loop**, not a mandatory serial coarse-to-fine pipeline:

`current sensory input + persistent knowledge/internal state/environmental context → economical broad processing ↔ selective allocation of deeper processing → evidence assessment → supported packet commitment`

Broad processing preserves useful current structure—boundaries, surfaces, free space, relative position, components, shading, occlusion and other relations—even when object identity is unknown. It can generate candidates and perturbations, but not every candidate or change is automatically promoted.

Promotion means allocating additional processing to a candidate, state, region or event. It is not recognition, confirmation, identity assignment or packet commitment. Promotion may be influenced by salience, uncertainty, task relevance, novelty, information value, risk, expectations, learned relevance, internal/physiological state, energy, environmental statistics and anticipated consequences. Allocation is continually recalibrated as the sensory field, internal state and environmental regime change. A promoted candidate may remain unresolved or be rejected.

After additional inspection, distinguish:
- directly observed structure and appearance;
- relational conclusions derived from observed elements;
- calibrated or knowledge-supported inference;
- unresolved alternatives.

Commit entities, identities, correspondences and relationships to authoritative packet records only when the source evidence supports them. Keep the processing-allocation decision and the packet-commitment decision separate.

A useful operational outline is therefore:

`source → broad structural observation → candidate/perturbation generation where applicable → selective additional inspection where warranted → alternative/discriminating-evidence checks → evidence-grounded entity/identity decisions → packet commitment → validation → export`

This outline describes common work, not a fixed sequence every candidate must pass through.

### Component candidature

When an object is ambiguous, do not wait for whole-object recognition. A visible component can generate a candidate set, but candidate generation does not automatically require expensive inspection.

Use the component to identify potentially discriminating evidence:

`observed component/relationship → candidate set → decide whether additional inspection is warranted → search for discriminating components/relationships → strengthen, weaken, reject or retain unresolved`

The decision to inspect further is an allocation decision. It may be driven by task relevance, uncertainty, risk, information value or expected consequence as well as visual salience. Do not promote every candidate simply because it exists.

A component is evidence, not identity. Preserve multiple evidence-supported candidates when necessary. Record what additional component or relationship was sought, what was observed, and why a candidate was strengthened, weakened, rejected, or left unresolved. Do not let later recognition rewrite the earlier evidence path.

For cross-media identity, keep TIR ambiguous until correspondence is supported:

- record the component report used for the correspondence hypothesis;
- label component quality as **high, weak, or transient**;
- use wording such as **“Initial investigation suggests same object based on [component-report]”**;
- if correspondence remains unresolved, record the competing candidates and what discriminating component/relationship should be searched for;
- if the said object is the same object across multiple investigated media, search for expected/discriminating components and relationships;
- do not treat an unobserved expected component as negative evidence when the view is occluded, cropped, blurred, too small, or otherwise uninformative;
- commit a correspondence as persistent identity only when source evidence supports it.

The resulting FV packet uses:

-   **OI** --- Object Inventory: what entities/instances exist and which
    properties/components matter.
-   **MSRM** --- Map Spatial Relationship Manager: where entities are
    and how they are spatially related.
-   **PC** --- optional project-wide constants/canonical object database
    capability.

Keep observation, interpretation, and packet commitment distinct.
Observe visible structure before semantic naming where identity is
uncertain. Do not commit something to the closed reconstruction
inventory merely because it is plausible or typical.

Every material packet assertion must remain traceable to source evidence
or be explicitly represented as inference/uncertainty.

## 2. Analyse a video with FV

Give the AI the source video together with:

the current canonical Markdown specification at `SPECIFICATION/FV_Working_Process_Specification.md`. The active skill links to this file but does not embed the full current specification. If the repository is unavailable to the agent, supply this specification; the separately archived v0.24 snapshot is historical reference only.

The video path uses:

-   **OI**
-   **MSRM**
-   **TD** --- Temporal Data
-   **PC** --- optional where applicable

**TD is mandatory for a video reconstruction target.** TD owns the video
observation records; do not create a separate `observation.json` or
`observations.json` unless a future FV specification explicitly defines
one. Newly generated packets also include root-level `viewpoint.json`.
TD references active viewpoint IDs and records supported viewpoint state
changes and camera/viewpoint switches. A moving camera retains its ID.

Video analysis should:

1.  Establish scenes/intervals and temporal structure.
2.  Use **Adaptive Temporal Decomposition (ATD)** rather than treating a
    fixed sampling rate as the fundamental temporal model.
3.  Acquire additional temporal evidence where observable structure,
    identity continuity, spatial relationships, state changes, or
    uncertainty justify it.
4.  Assess correspondence across observations; maintain persistent identity only when source evidence supports it. Candidate continuity, category similarity or motion alone is not identity proof.
5.  Distinguish movement from duplication.
6.  Distinguish occlusion and off-screen absence from deletion.
7.  Record entry/exit and state/behaviour changes.
8.  Commit evidence-supported temporal statements to **TD**.
9.  Preserve richer provisional investigation in **TIR** when needed.

Every source frame actually captured or retained as an evidence observation
must undergo the applicable FV image-analysis procedure: visual inventory,
candidate generation, entity/component/appearance decision, identity
assessment where temporal context permits, and evidence assessment and packet commitment
where warranted. Temporal sampling selects which frames to acquire; it does
not replace analysis of a selected frame.

### Audio-assisted temporal analysis

When audio is intentionally included:

Preserve the source audio with the video identity and relevant time alignment
under the packet-level `audio/` directory, alongside its timestamped
`transcript.json`. The transcript is an interpretation/extraction of the
audio, not a substitute for the source audio. Audio and visual evidence are
separate streams; keep packet claims traceable to the audio segment or visual
observation that supports them. Preserve unclear speech and uncertainty.
Speaker/voice attribution is optional and must be source-supported.

1. Generate the timestamped transcript early, before the initial temporary TIR/TD investigation.
2. Keep the transcript as a provisional variable; it is not source truth.
3. Use transcript segments as additional cues for adaptive sampling.
4. Test the transcript against the source audio and the independently observed visual evidence.
5. Track transcription fidelity, cross-modal visual support, unresolved content, and timing/context mismatch cumulatively.
6. Do not discard the transcript channel because of a small number of apparent errors.
7. If a transcript claim identifies a potential gap, sample the relevant time/interval even if the claim is not yet visually supported, then update TIR.
8. Commit only source-supported results to TD.
9. If commentary does not match the current scene, preserve the discrepancy rather than assuming it is false, satirical, fabricated, or intentionally misleading.

### TIR versus TD

**TIR (Temporal Investigation Record)** is the persistent investigative
workspace. It may contain observations, measurements, hypotheses,
competing interpretations, sampling decisions, rejected hypotheses, and
unresolved questions.

**TD (Temporal Data)** is the authoritative temporal record committed to
the FV packet.

TIR is not a weaker version of TD. It records the investigation from
which evidence-supported temporal statements are derived. Provisional
reasoning may be revised as new evidence is acquired; only supported
statements are committed to TD.

### ATD

A frame is source evidence at a particular instant. An observation
interval is the basic temporal representation unit.

ATD recursively increases temporal resolution only where the current
representation cannot adequately account for the source. Do not assume
that an interval midpoint is an event boundary merely because it was
sampled there.

Activity magnitude and interval width are separate controls: a highly
active region does not by itself determine the temporal precision
required.


### Change Propensity and propagation

Use **Static Change Propensity (SCP)** as the baseline attention prior for an
object. Use **Current Change Propensity (CCP)** for its present change-priority
state. CCP may change as observations, interactions, and propagation occur;
SCP does not automatically change.

Record **`change_generator_obj_ids`** when source evidence supports which
object(s) generated or transmitted a perturbation. An affected object may
become a subsequent generator. Do not invent an unobserved causal chain.

Use **Evidence Yield (EY)** as a temporal evidence record rather than a scalar:

```text
EY = {
    current: <current evidence/state>,
    frameid: <source frame>,
    previous: [<earlier evidence records>]
}
```

EY describes what evidence an object or region is producing now in relation
to its previous observations. CP/CCP directs attention; EY records evidence;
generator IDs record supported propagation relationships.

**Incongruity** is an expectation/observation mismatch, such as low expected
change followed by meaningful EY. It is a reason to investigate further, not
an object identity or explanation.

If an experiment supplies an explicit **task objective**, it may change
sampling priority (for example, tracking a specified thing across multiple
videos). The objective is an external instruction, not source evidence. It
specifies what to investigate, not what happened.


## 3. Investigate a visual question with FV

Use `fv investigate` when you want an object, event, relationship, or correspondence investigated in supplied media—not only when comparing observations across multiple sources. You can simply name the object (for example, investigate the kitten in this video); you do not need to formulate a question. You can also ask a specific question about it.

Examples:

- investigate the kitten in a video;
- find out what a kitten did in a video and when each action occurred;
- determine whether a white dog appears anywhere in an image;
- determine whether a delivery person appeared during the period covered by CCTV;
- track a specified object across multiple videos;
- investigate whether two observed objects correspond;
- determine when a relationship changed;
- investigate an appearance/disappearance or ambiguous event;
- inspect multiple media for evidence relevant to one target.

The investigation workspace is **TIR**. Keep hypotheses, competing interpretations, rejected hypotheses, sampling decisions, evidence paths, and unresolved questions there. Commit only evidence-supported conclusions to the authoritative packet records.

For video, use temporal observations and adaptive sampling as needed to locate actions/events and their timing. Return the answer directly with relevant timestamps or intervals; the user should not have to open TD files to get an ordinary investigative finding. Report coverage gaps and uncertainty. Claim that something did not occur only when the available media coverage is adequate to support that conclusion.

A task objective can change where the system spends attention. It cannot supply missing identity, event, motivation, or temporal facts. There is no separate `fv query` command or mode: question-directed analysis of supplied media is part of `fv investigate`.

`fv investigate` should return the finding, evidence path, relevant source observations, correspondence/component evidence where relevant, supported conclusions, and unresolved issues. If the investigation changes the packet, the affected packet must still pass the normal validation lifecycle.

## 4. Assemble partial or overlapping observations

Use `fv assemble` when multiple observations are pieces of a larger visual or spatial view.

Typical inputs include:

- overlapping LiDAR scans;
- telescope fields of view;
- satellite or aerial image tiles;
- microscopy tiles;
- overlapping photographs;
- other partial observations that must be registered into a larger representation.

The assembly process may establish geometric registration, overlap, coordinate alignment, and source correspondence needed to place the observations together. Preserve source provenance and unresolved registration conflicts.

Do not silently convert assembly correspondence into global object identity. If the assembled material requires object reconciliation across packets, use `fv merge`.

## 5. Merge independently produced FV packets

Use `fv merge` when separate FV packets need to be reconciled.

Before normalizing identity, compare:

- source and packet provenance;
- temporal continuity;
- visible structural properties and components;
- spatial relationships;
- preserved snapshots;
- other evidence relevant to the correspondence.

Packet-scoped IDs remain intact during this process. A normalized persistent identity is established only after the evidence supports equivalence.

## 6. Create a new FV packet deliberately

Use `fv create` when the required packet is being constructed from already established FV information or an explicit specification rather than directly analysing a raw source.

The command may be used to create a reconstruction packet or other explicitly supported packet type. It must not manufacture visual facts. Any supplied inference, external knowledge, or test instruction must remain distinguishable from source-derived evidence.

## 7. Analyse published media

When an image or video published in a paper, report, archive, or other
literature source is the visual input, use `fv analyse`. The published
media is the source to be inspected; the surrounding text is provenance
and context, not a substitute for what the image or video visibly shows.

Keep the publication identity and precise media locator (figure, page,
frame, timestamp, or crop where available) traceable. If the publication
also supplies measurements, annotations, or interpretations, record
those as externally supplied information and keep them distinct from
direct visual observations. Do not add scene content because it is
typical of the source category or asserted by the accompanying text.

Use `fv create` only when constructing a packet from already established
FV information or an explicit packet specification, as described above.

## 8. Packet closure, identity, and uncertainty

The packet is the reconstruction source of truth.

Once the object/component inventory is locked, reconstruction may not
create new semantic entities to make the result more plausible.

Core distinctions must survive the pipeline:

-   appearance is not automatically an entity;
-   movement is not duplication;
-   off-screen is not deleted;
-   scene membership and identity existence are distinct;
-   unresolved information must not silently become certain;
-   object and background inventories remain distinct.

For video, persistent identity is maintained across scenes and temporal
observations unless evidence supports a genuinely different instance.

When multiple packet-scoped declarations are later merged, do not assume
local IDs are globally identical. Compare declarations, preserve packet
provenance, test continuity and visual evidence, and only then establish
a normalized persistent identity.

**PC as an object database is an experimental capability, not a
validated claim.** Packet-scoped PC IDs use the form
`<packet_id>-<object_id>` before merge.

## 9. Render an image from an FV packet

Give the renderer/generator:

-   the valid FV packet;
-   the FV Working Process Specification;
-   any renderer-specific operational information required by that
    generator.

The process is:

`packet → verify packet → compile into a lossless renderer specification → apply renderer-specific syntax → validate compilation → generate → independently audit`

The compiler may translate syntax for the chosen renderer, but may not
add semantic content, world knowledge, props, motivations, genre
conventions, or other undeclared scene information.

The packet's closed object/component inventory remains authoritative.

A renderer's capabilities and limitations are renderer facts, not FV
packet facts.

## 10. Render a video from an FV packet

Use a valid video packet containing **OI + MSRM + TD** (and **PC** only
where applicable).

The process is:

`packet → verify identities/occupancy/temporal structure → compile → apply renderer-specific syntax → validate compilation → generate → independently audit`

Preserve persistent identities and temporal relationships. Do not create
duplicate identities merely because movement, scene transitions,
occlusion, or rendering difficulty makes reconstruction harder.

Temporal information that is not encoded in TD must not be invented
during reconstruction or temporal querying.

If a temporal question cannot be answered from the recorded TD at its
actual precision, report insufficient temporal information rather than
infer the missing timing from OI, MSRM, scene category, or world
knowledge.

## 11. Prompt compilation is a separate fidelity boundary

The packet-to-prompt/compiler step must be auditable.

A lossless compilation preserves:

-   identity;
-   object/background separation;
-   scene membership;
-   spatial relationships;
-   temporal ordering and transitions;
-   state changes;
-   uncertainty.

Do not use compilation as an opportunity to improve prose by adding
semantic detail.

Compiler deviations should be treated separately from packet errors.
Useful failure classes include:

-   **PC-S** --- semantic addition
-   **PC-D** --- semantic deletion
-   **PC-T** --- temporal alteration
-   **PC-I** --- identity alteration
-   **PC-C** --- contradiction
-   **PC-B** --- background expansion
-   **PC-U** --- uncertainty collapse

## 12. Independently audit the reconstruction

Do not use the generator's explanation as evidence of what its output
contains.

Audit the generated result against the FV packet for:

-   object count and identity continuity;
-   component inventory;
-   scene occupancy;
-   spatial relationships;
-   temporal sequence and state changes;
-   behaviour;
-   style;
-   unsupported semantic additions;
-   unsupported background expansion.

Classify deviations rather than simply asking whether the output "looks
right."

Useful failure classes include:

-   **INV-O** --- object invention
-   **INV-C** --- component invention
-   **ID-S** --- identity split
-   **ID-M** --- identity merge
-   **SP-D** --- spatial deviation
-   **TM-D** --- temporal deviation
-   **BH-D** --- behaviour deviation
-   **ST-D** --- style deviation
-   **DET-U** --- unsupported detail
-   **UNC** --- evaluator uncertainty

Generated imagery is not source evidence unless supported by the FV
packet. Every reconstruction should be independently FV-audited.

## 13. Evidence-grade disputes

A suspected failure is not automatically a confirmed failure.

A material dispute should preserve the relevant source/evidence location
or snapshot, affected record, classification, confidence/resolution
state, and other required dispute fields.

`dispute.json` is the packet-level rendering gate:

-   `none` --- no open dispute blocks rendering;
-   `open` --- rendering is blocked;
-   `resolved` --- rendering may proceed after the required
    human-resolution, AI-reprocessing, and validation lifecycle.

Resolved disputes preserve `dispute.reconciled.json` and the human
resolution separately.

Human resolution does not directly repair the packet. The affected
analysis/packet records must be reprocessed and validated before the
dispute can be cleared.

## 14. Five distinct correctness questions

Keep these separate:

1.  **Source-analysis fidelity** --- was the source analysed correctly?
2.  **Packet fidelity** --- was that analysis converted into the
    intended packet without semantic drift?
3.  **Compilation fidelity** --- was the packet converted into renderer
    instructions without semantic drift?
4.  **Render fidelity** --- did the generator reproduce the packet?
5.  **Evaluation fidelity** --- is the failure claim itself supported by
    evidence?

A failed reconstruction does not automatically mean the packet was
wrong. A correct packet and correct compilation can still produce a
failed reconstruction.

## 15. "I haven't been taught to create an image/video from a packet."

The FV specification already defines the reconstruction task and
packet-to-renderer compilation boundary.

The distinction is:

-   **FV specifies what must be reconstructed.**
-   **The compiler translates that representation into renderer-specific
    syntax.**
-   **The renderer's capabilities and limitations are renderer facts,
    not FV packet facts.**

FV does not require a particular rendering technology. A renderer may
need operational instructions, but those instructions do not authorize
rewriting the FV packet to fit the renderer.

If an AI can analyse the source and create the packet but refuses
reconstruction because it has not been taught a particular generator's
controls, that is a renderer/tool-use limitation, not a missing semantic
definition in FV.

If a renderer cannot work directly from a packet, it may be given a
compiled prompt, but the compilation must remain lossless with respect
to packet semantics.

## Minimal paths

**Source → packet**

`image + FV specification → FV packet`

`video + FV specification → FV packet (OI + MSRM + TD)`

**Packet → image**

`FV image packet → verify → lossless renderer compilation → image reconstruction → independent audit`

**Packet → video**

`FV video packet → verify identity/occupancy/temporal structure → lossless renderer compilation → video reconstruction → independent audit`


## Version labels and legacy compatibility

The current authoritative Working Process Specification is a v0.24 base with later normative additions labelled v0.26 and v0.27; no consolidated release number has been assigned. The v0.25 material below is a historical design addition, not a standalone normative packet release. Prototype editor version selectors and local import defaults are not full FV version support or packet migration. See [FV versioning status](docs/FV_VERSIONING_STATUS.md) before assigning or interpreting a packet version.

### Change log — v0.22

- Added SCP/CCP separation for temporal attention.
- Added change-generator IDs and propagation tracking.
- Added structured EY with current/frameid/previous history.
- Added operational incongruity.
- Added explicit task-objective handling as a separate sampling-priority input.


### Change log — v0.23

- Added component-driven candidature and verification.
- Added targeted search for discriminating components and relationships.
- Clarified preservation of candidate alternatives and forward evidence paths.
- Added the fruit confusion-set pattern for component-based differentiation.

### Change log — v0.24

- Added ambiguous TIR correspondence/identity handling across multiple investigated media.
- Added component-quality labels: high, weak, and transient.
- Added provisional correspondence wording and discriminating-component search for identity resolution.
- Clarified that an unobserved expected component is not negative evidence when the view is uninformative or occluded.

## Image packet editing — v0.25 design addition

The image-only `fv edit` interface is an agent interaction convention, not a claim that a standalone executable exists.

```text
fv edit
fv edit <object-name/object-id> --list
fv edit <object-name/object-id> <property-id>
```

With no arguments, list available objects. With `--list`, list the selected object's properties. The property form identifies a direct edit; syntax for supplying the new value remains unspecified. Do not proceed unless the target is sufficiently unique and the property is applicable. Never guess between ambiguous objects. Record successful edits only.

The v0.25 design also proposed a separate environment packet, `edit_base` values (`singleton` or `collection`), and a dedicated FV version-marker file. Their schemas and dependent-record rules were left open. Treat those as historical design proposals, not established packet requirements: the v0.26 normative addition below defines the current environmental record responsibilities, while the current rebuild rules prohibit inventing an undocumented version-marker file.

### v0.26: classify an object's response to an environmental edit

An environment change, a change in an object's appearance/state, and a behaviour or position change are distinct claims. Classify each object's response **for this edit**:

- **Passive response:** appearance/state changes without asserting behaviour or position change.
- **Active response:** behaviour or position changes in response to the new environment. Update MSRM when a position or spatial relation changes.

These are response categories, not permanent labels. Do not assume that every living thing must move or that non-living objects can never move. Ground the expected response in source evidence, task/test requirements, object capability, and stated uncertainty.

In `ENVIRONMENT.json`, `environmental_stress` is exactly one of `none`, `low`, or `high`. Put explanations elsewhere; do not encode prose in the enum. High stress prompts the agent to inspect affected objects, but is not by itself proof that a particular object must move.

Keep the packet records consistent:

- `ENVIRONMENT.json`: changed conditions and environmental stress.
- `OI.json`: object state and, where supported, `behavior_before`, `behavior_after`, and applicable response/insulation state. Label inferred rationale as inference.
- `MSRM.json`: current spatial state and auditable before/after detail for asserted spatial changes.
- `edit_log.json`: changed properties, affected object IDs, passive/active response classification, provenance, validation, and before/after references. Use `affected_objects_passive` as IDs and `affected_objects_active` as records keyed by `id` with before/after response and `msrm_changed`.

### Validation

Fail when an explicit test expectation is contradicted, such as the negative harsh-sun case requiring the exposed cat to be flagged. If high stress makes a response worth investigating but the evidence does not determine that response, mark it unresolved or request review rather than applying a universal rule. When a packet asserts active shelter/shade seeking, independently check that the object is actually sheltered in the edited image and that OI, MSRM, and the edit log agree.

Keep syntax checks, structural checks, FV semantic validation, and independent visual audit as separate results. Preserve legacy packet provenance and do not treat missing environment data in a legacy packet as an automatic failure. Do not publish source images as creator-owned or licence-cleared without source URLs and rights evidence.

### Change log — v0.27

- Added `fv rebuild` / `fv upgrade` as a distinct packet-version migration operation. It preserves historical evidence/provenance and requires target-version validation; it does not replace editing, dispute resolution, or compilation.
