import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from PIL import Image, ImageDraw

from TOOLS.fv_source_frame_probe import build_td_interval, main, probe_image
from TOOLS.fv_validate_packet_schemas import check_packet


class SourceFrameProbeTests(unittest.TestCase):
    def _make_unfamiliar_scene(self, path, image_format="PNG"):
        image = Image.new("RGB", (128, 96), (184, 177, 163))
        draw = ImageDraw.Draw(image)
        # Deliberately use colours and arrangements unrelated to the temporal fixture.
        draw.rectangle((12, 14, 42, 54), fill=(42, 156, 119))
        draw.ellipse((76, 18, 111, 53), fill=(146, 75, 173))
        draw.rectangle((18, 69, 31, 82), fill=(42, 156, 119))
        image.save(path, format=image_format, quality=95)

    def test_discovers_unlabelled_regions_in_an_unfamiliar_palette(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "unfamiliar.png"
            self._make_unfamiliar_scene(path)
            result = probe_image(path, min_region_pixels=20)

        self.assertEqual(result["original_dimensions"], [128, 96])
        self.assertEqual(result["working_dimensions"], [128, 96])
        self.assertGreaterEqual(result["region_count"], 4)
        self.assertEqual(result["method"]["type"], "connected_colour_regions")
        self.assertTrue(all("region_id" in region for region in result["regions"]))
        self.assertTrue(all("bbox" in region and "centroid" in region for region in result["regions"]))
        self.assertTrue(all("mean_rgb" in region for region in result["regions"]))
        self.assertFalse(any("object_label" in region for region in result["regions"]))

        # The two disconnected green areas remain separate measured regions.
        green_regions = [
            region for region in result["regions"]
            if region["mean_rgb"][1] > 120 and region["mean_rgb"][0] < 80
        ]
        self.assertEqual(len(green_regions), 2)

    def test_reads_jpeg_and_reports_downscaling(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "large.jpg"
            image = Image.new("RGB", (800, 400), (90, 100, 110))
            ImageDraw.Draw(image).rectangle((100, 80, 300, 280), fill=(210, 170, 60))
            image.save(path, quality=98)
            result = probe_image(path, max_side=200, min_region_pixels=8)

        self.assertEqual(result["original_dimensions"], [800, 400])
        self.assertEqual(result["working_dimensions"], [200, 100])
        self.assertTrue(result["downscaled"])
        self.assertGreaterEqual(result["region_count"], 2)

    def test_rejects_invalid_image_and_invalid_parameters(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "not-an-image.txt"
            path.write_text("not an image", encoding="utf-8")
            with self.assertRaises(ValueError):
                probe_image(path)
        with self.assertRaises(ValueError):
            probe_image(path, colour_bins=0)
        with self.assertRaises(ValueError):
            probe_image(path, min_region_pixels=0)

    def test_partial_occlusion_yields_separate_measured_fragments_not_identity_claims(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "partially-occluded.png"
            image = Image.new("RGB", (160, 100), (190, 185, 170))
            draw = ImageDraw.Draw(image)
            draw.rectangle((30, 25, 125, 75), fill=(32, 144, 112))
            # A foreground region matching the background hides the middle of the shape.
            draw.rectangle((75, 20, 84, 80), fill=(190, 185, 170))
            image.save(path)
            result = probe_image(path, min_region_pixels=20)

        fragments = [
            region for region in result["regions"]
            if region["mean_rgb"][1] > 120 and region["mean_rgb"][0] < 80
        ]
        self.assertEqual(len(fragments), 2)
        self.assertEqual(
            {tuple(region["bbox"]) for region in fragments},
            {(30, 25, 75, 76), (85, 25, 126, 76)},
        )
        self.assertTrue(any("No object identity" in item for item in result["limitations"]))

    def test_changed_geometry_is_measured_without_assuming_a_persistent_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            first_path = Path(tmp) / "first.png"
            second_path = Path(tmp) / "second.png"
            first = Image.new("RGB", (160, 100), (180, 180, 180))
            second = Image.new("RGB", (160, 100), (180, 180, 180))
            ImageDraw.Draw(first).rectangle((10, 20, 30, 40), fill=(38, 126, 174))
            ImageDraw.Draw(second).rectangle((90, 50, 130, 70), fill=(38, 126, 174))
            first.save(first_path)
            second.save(second_path)
            first_result = probe_image(first_path, min_region_pixels=20)
            second_result = probe_image(second_path, min_region_pixels=20)

        def coloured_region(result):
            return next(
                region for region in result["regions"]
                if region["mean_rgb"][2] > 150 and region["mean_rgb"][0] < 80
            )

        first_region = coloured_region(first_result)
        second_region = coloured_region(second_result)
        self.assertEqual(first_region["centroid"], [20.0, 30.0])
        self.assertEqual(second_region["centroid"], [110.0, 60.0])
        self.assertNotEqual(first_region["bbox"], second_region["bbox"])

    def test_cli_emits_machine_readable_source_measurements(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cli-input.png"
            self._make_unfamiliar_scene(path)
            output = io.StringIO()
            with redirect_stdout(output):
                exit_code = main([str(path), "--min-region-pixels", "20"])
        result = json.loads(output.getvalue())
        self.assertEqual(exit_code, 0)
        self.assertEqual(result["source"], str(path))
        self.assertIn("regions", result)

    def test_source_coordinates_and_td_observation_record_are_machine_checkable(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "scaled.png"
            image = Image.new("RGB", (800, 400), (180, 180, 180))
            ImageDraw.Draw(image).rectangle((100, 80, 299, 279), fill=(210, 80, 40))
            image.save(path)
            result = probe_image(path, max_side=200, min_region_pixels=8)
            interval = build_td_interval(result, "SRC-123abc", 17, 1)

        self.assertEqual(interval["start_frame"], 17)
        self.assertEqual(interval["end_frame"], 18)
        self.assertEqual(interval["evidence_frames"], [17])
        observation = interval["observation"]
        self.assertEqual(observation["source_id"], "SRC-123abc")
        self.assertEqual(observation["packet_disposition"], "not_committed")
        self.assertEqual(observation["confidence"], "unresolved")
        region = observation["region"]
        self.assertEqual(region["coordinate_space"], "pixels")
        self.assertGreater(region["width"], 0)
        self.assertGreater(region["height"], 0)
        self.assertLessEqual(region["x"] + region["width"], 800)
        self.assertLessEqual(region["y"] + region["height"], 400)
        self.assertEqual(observation["visual_description"], region["description"])

    def test_td_observation_ids_are_stable_for_same_source_region_and_frame(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "stable.png"
            self._make_unfamiliar_scene(path)
            result = probe_image(path, min_region_pixels=20)
            first = build_td_interval(result, "SRC-123abc", 4, 1)
            second = build_td_interval(result, "SRC-123abc", 4, 1)
        self.assertEqual(first["observation_id"], second["observation_id"])

    def test_td_observation_export_rejects_missing_or_invalid_source_coordinates(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "input.png"
            self._make_unfamiliar_scene(path)
            result = probe_image(path, min_region_pixels=20)
        with self.assertRaises(ValueError):
            build_td_interval(result, "not-a-typed-id", 0, 0)
        with self.assertRaises(ValueError):
            build_td_interval(result, "SRC-123abc", -1, 0)
        with self.assertRaises(ValueError):
            build_td_interval(result, "SRC-123abc", True, 0)
        with self.assertRaises(ValueError):
            build_td_interval(result, "SRC-123abc", 0, len(result["regions"]))

    def test_cli_can_emit_td_intervals_for_a_video_frame(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "frame.png"
            self._make_unfamiliar_scene(path)
            output = io.StringIO()
            with redirect_stdout(output):
                exit_code = main([
                    str(path), "--min-region-pixels", "20",
                    "--td-source-id", "SRC-123abc", "--frame-index", "9", "--region-index", "1",
                ])
        result = json.loads(output.getvalue())
        self.assertEqual(exit_code, 0)
        self.assertEqual(result["td_timeline_interval"]["evidence_frames"], [9])
        self.assertEqual(result["td_timeline_interval"]["observation"]["source_id"], "SRC-123abc")


    def test_exported_td_observation_passes_packet_validator(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            frame_path = root / "frame.png"
            self._make_unfamiliar_scene(frame_path)
            probe = probe_image(frame_path, min_region_pixels=20)
            interval = build_td_interval(probe, "SRC-123abc", 9, 1)

            (root / "OI.json").write_text(json.dumps({
                "packet_id": "PKT-test",
                "entities": [{
                    "canonical_id": "PKT-test-OBJ-a1",
                    "properties": {},
                    "uncertainty": [],
                }],
            }), encoding="utf-8")
            (root / "MSRM.json").write_text(json.dumps({
                "packet_id": "PKT-test",
                "scenes": [{"scene_id": "SCN-test", "entities": []}],
            }), encoding="utf-8")
            (root / "TD.json").write_text(json.dumps({
                "packet_id": "PKT-test",
                "source": {
                    "source_id": "SRC-123abc",
                    "frame_count": 25,
                    "duration_s": 1.0,
                    "dimensions": "128x96",
                },
                "timeline": [{**interval, "scene_id": "SCN-test", "visible": []}],
            }), encoding="utf-8")
            (root / "dispute.json").write_text('{"status":"none"}', encoding="utf-8")

            report = check_packet(root, require_td=True)

        self.assertEqual(report["result"], "PASS", report["errors"])
        self.assertEqual(report["observation_record_integrity"], "CHECKED")
        self.assertEqual(report["evidence_reference_integrity"]["status"], "CHECKED")


if __name__ == "__main__":
    unittest.main()
