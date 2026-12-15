# FV analysis tests — 2026-11-26

Three blind `fv analyse` runs on media already in the FV repository. Each packet was built before reading the existing packet or notes for that media, then compared against them. All three packets pass every FV schema (`TOOLS/fv_validate_packet_schemas.py`).

| Test | Media | Kind | Packet | Compared with |
|---|---|---|---|---|
| 1 | `examples/images/restaurant_kitchen/RestaurantKitchen.jpg` | still photo, dense scene | 24 entities, 5 unresolved candidates | legacy image packet (14 entities) |
| 2 | `examples/videos/Old_macdonald/omni_rendering.mp4` | generated animation, 10 s, 3 shots | 7 characters, 3 shot viewpoints, 10 intervals | the packet it was rendered from |
| 3 | `examples/videos/CCTV_Snapshot_TD_Reconstruction_Experiment/FV_CCTV_snapshot_TD_reconstruction.mp4` | composite presentation, 212 s at 1 fps | 8 entities/groups, 22 intervals, 6 caption checks | experiment README and process log |

## What worked
- **Detail from close inspection:** brand text, a wristwatch and a ring (test 1); a person, a crossing sedan and a road vehicle confirmed in specific frames (test 3).
- **Occlusion discipline:** a "third cow" was rejected, and a disappearing cow was correctly treated as hidden behind a sheep rather than gone (test 2).
- **Blind audit:** analysing the generated clip without its target found two cows and two ducks where the packet declared one of each, 10 s instead of 24 s, and a hard cut where a dissolve was asked for (test 2).
- **Long-video sampling:** random reconnaissance found a section card and a distinct camera view that the 4-second grid skipped (test 3).
- **Media text treated as claims:** captions printed in the video were checked against the pictures: 4 supported, 1 contradicted, 1 partly contradicted (test 3).
- **Blind inferences confirmed afterwards:** pan-tilt-zoom camera; consecutive source segments (test 3).

## What it missed or could not settle
- A dark, low-contrast section of the oven installation was skipped in the blind pass (test 1); added afterwards and labelled as such.
- A duck that appears without a visible entry, and a cow whose identity breaks across a cut, remain unresolved (test 2).
- One blue vehicle or two (test 3).

## Findings about existing repository records
- Restaurant kitchen legacy packet puts the bowl stacks on a shelf; the photo shows them on top of the GARLAND unit.
- Old MacDonald rendering does not match its packet (duration, extra animals, transitions); no audit report existed.
- CCTV PKT-CCTV-003 says the view widens then stays wide; its stills tighten and return to a close-up in between. A caption says the plate markings are not legible; they are (not transcribed here, for privacy).

## Process improvements suggested
1. Add a "dark / low-contrast regions" check to the image inventory pass.
2. For generated media, keep an explicit "appearance without entry" check (it caught the duck).
3. For media with burned-in text, OCR every frame and test captions as claims, with two clocks in TD.
4. Turn the test-2 comparison into a formal `fv audit` report; the analysis half is done.

## Limits of this test
- Same agent built, checked and compared each packet; no independent reviewer.
- Test media came from the repository, so two of the three are generated or assembled media rather than raw camera footage.
- Some timeline intervals list an entity as visible across an interval where it was only checked in part of it (noted in each TD).

## Detailed notes

## Test 1 — RestaurantKitchen.jpg (still image)
- Blind analysis: 24 committed entities, 5 unresolved candidates, background separate. Schema: PASS.
- Legacy packet: 14 entities (walls/counters counted as entities; no brand text, no wristwatch, microwave, bins, shelf items).
- Agreement: 2 workers, oven stack, left unit, bowl stacks, salad, green board with food, blue tool, pan near left worker, foreground counter.
- Disagreement: legacy puts bowl stacks on a shelf; source shows them on top of the GARLAND unit.
- Miss found by comparison: dark slatted section under the oven hood left of the decks (legacy: "dark cooking unit"). Added post-comparison, labelled.
- Lesson: region crops catch fine detail (text, watch, ring) but a dark low-contrast area was skipped; add a "dark/low-contrast region" check to the inventory pass.

## Test 2 — Old MacDonald generated clip (10 s, 3 shots)
- Blind analysis: 7 characters, 3 shot viewpoints, 10 timeline intervals, 10 change events; cuts at frames 95/144; fades in/out. Schema: PASS.
- Occlusion discipline held: apparent "third cow" rejected (Cow 1 emerging from behind farmer); sheep emergence and Cow 2 disappearance both explained by occlusion rather than new/removed identities.
- Unresolved, honestly: shot-1 cow correspondence across cuts; Duck 2 appears at frame 201 with no visible entry (possible generation artefact).
- Compared with the packet it was rendered from (informal audit):
  - Duration: target 24 s / 5 scenes; render 10 s / 3 shots (scenes 3-5 collapsed).
  - Inventory: target has 1 cow and 1 duck; render shows 2 cows and 2 ducks -> closed-inventory violations, found blind.
  - Transitions: target "gentle dissolve" after scene 1; render hard cut. Pig "trots in" -> already present at shot start. Sheep "enters beside fence" -> emerges from behind farmer.
  - Matches: fade-in from white, waving, grazing cow, camera pan, walking, pig rolls, slight camera rise, cheering finale with all animals.
- Lesson: blind analysis of a rendering plus comparison against its packet is already most of fv audit; a formal audit report could be produced from this.

## Test 3 — CCTV snapshot reconstruction video (212 s, 1 fps, composite)
- Long-video procedure run as specified: 4 s global pass (53 frames), 27 random reconnaissance frames (seeded), dense windows, OCR of every overlay, targeted caption checks. Schema: PASS.
- Random reconnaissance earned its keep: it found the PKT-CCTV-002 section card (54 s) and a distinct low-angle view (78 s) that the 4 s grid skipped.
- Recognised the file as a presentation (cards + stills + text), kept two clocks (playback vs printed source time), and treated captions as claims to test: 4 supported, 1 contradicted, 1 partly contradicted.
  - Contradicted: "markings not reliably legible" — the plate characters are legible; deliberately not transcribed (privacy). Verified absent from all packet files.
  - Partly contradicted: a caption claiming rows of vehicles stays on screen over tight/close-up pole views (frames 117-129).
- Blind inferences later confirmed by the experiment's docs: pan-tilt-zoom camera (source file name BLK-HDPTZ12), and Part 1 -> Part 2 being consecutive segments.
- Finding about the existing record: PKT-CCTV-003's README says the view widens then stays wide; its own stills show it tightening and returning to the close-up in between.
