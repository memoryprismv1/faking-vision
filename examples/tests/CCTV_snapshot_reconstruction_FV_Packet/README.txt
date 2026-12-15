FV PACKET - CCTV snapshot reconstruction video (test 3, blind analysis)
======================================================================

Packet ID: PKT-4d225b2b4c
Specification: Current authoritative FV Working Process Specification (v0.24 base with later normative additions v0.26 and v0.27; consolidated release label unassigned)
Operation: fv analyse (long video; composite presentation)
Generated: 2026-11-26T13:31:13+00:00 by Claude Opus 5.5 (agent declaration)
DISPUTES: NONE

Source: examples/videos/CCTV_Snapshot_TD_Reconstruction_Experiment/FV_CCTV_snapshot_TD_reconstruction.mp4 (212 s at 1 fps, 1280x720, no audio).
SHA-256 d1ba0024bc0de96c0ab7f9ae6a3e98fd1d65255f624240f10595d6874cd2a1ee

What the video is
-----------------
A presentation, not raw footage: a title card, three sections (PKT-CCTV-001: 52 stills, -002: 50, -003: 105; each
introduced by a card whose count matches), and an end card. Each still shows a parking-lot camera view framed by text:
a packet label, a 'SOURCE t=' time and a caption. The packet treats that text as claims by the media and checks them.

What the stills show
--------------------
- Section 1: one elevated wide view of a parking lot. A person walks toward the camera (8-15 s); a silver sedan crosses
  an aisle (12-13 s); a blue vehicle crosses the background road (21-27 s, one or two vehicles).
- Section 2: the same wide view, then the camera moves to tight views of a pole with two placards and a close-up.
- Section 3: starts on the close-up, the camera widens and tightens several times, then settles on wide views; a
  light-coloured sedan moves among the parked rows (191-198 s).

Caption checks: 4 supported, 1 contradicted (plate 'not legible' - it is legible; characters deliberately not
transcribed), 1 partly contradicted (a caption stays on screen over close-ups it does not describe).

Two clocks: TD start/end are playback seconds; overlay_source_t is the time printed on each still (a media claim,
restarting in each section).

Files: packet_provenance.json, viewpoint.json, OI.json, MSRM.json, TD.json (22 intervals), TIR.json, dispute.json, snapshot/ (9 frames).
