"""Source-first, label-free visual region proposals for FV experiments.

Run: python TOOLS/fv_source_frame_probe.py IMAGE [--max-side 512]

This module measures image regions only. It does not identify objects, infer identity,
or decide whether regions across frames belong to the same entity.
"""
import argparse
import hashlib
from collections import deque
import json
import re
from pathlib import Path

from PIL import Image, UnidentifiedImageError


DEFAULT_MAX_SIDE = 512
DEFAULT_COLOUR_BINS = 8
DEFAULT_MIN_REGION_PIXELS = 16
DEFAULT_MAX_REGIONS = 100


def _load_rgb(path, max_side):
    if max_side < 1:
        raise ValueError("max_side must be positive")
    try:
        with Image.open(Path(path)) as source:
            source.load()
            image = source.convert("RGB")
    except (OSError, UnidentifiedImageError) as exc:
        raise ValueError(f"cannot decode source image: {path}") from exc

    original_width, original_height = image.size
    scale = min(1.0, max_side / max(original_width, original_height))
    if scale < 1.0:
        size = (
            max(1, round(original_width * scale)),
            max(1, round(original_height * scale)),
        )
        image = image.resize(size, Image.Resampling.LANCZOS)
    return image, (original_width, original_height)


def _connected_regions(image, colour_bins, min_region_pixels):
    width, height = image.size
    pixels = image.load()
    quantized = [
        tuple(channel * colour_bins // 256 for channel in pixels[x, y])
        for y in range(height)
        for x in range(width)
    ]
    visited = bytearray(width * height)
    regions = []

    for start in range(width * height):
        if visited[start]:
            continue
        colour = quantized[start]
        queue = deque([start])
        visited[start] = 1
        count = sum_x = sum_y = sum_r = sum_g = sum_b = 0
        min_x, min_y = width, height
        max_x = max_y = -1

        while queue:
            index = queue.popleft()
            x, y = index % width, index // width
            r, g, b = pixels[x, y]
            count += 1
            sum_x += x
            sum_y += y
            sum_r += r
            sum_g += g
            sum_b += b
            min_x, min_y = min(min_x, x), min(min_y, y)
            max_x, max_y = max(max_x, x), max(max_y, y)

            neighbours = []
            if x:
                neighbours.append(index - 1)
            if x + 1 < width:
                neighbours.append(index + 1)
            if y:
                neighbours.append(index - width)
            if y + 1 < height:
                neighbours.append(index + width)
            for neighbour in neighbours:
                if not visited[neighbour] and quantized[neighbour] == colour:
                    visited[neighbour] = 1
                    queue.append(neighbour)

        if count < min_region_pixels:
            continue
        regions.append({
            "pixel_count": count,
            "bbox": [min_x, min_y, max_x + 1, max_y + 1],
            "centroid": [round(sum_x / count, 2), round(sum_y / count, 2)],
            "mean_rgb": [
                round(sum_r / count),
                round(sum_g / count),
                round(sum_b / count),
            ],
            "quantized_rgb_bin": list(colour),
        })

    regions.sort(key=lambda region: (
        -region["pixel_count"], region["bbox"][1], region["bbox"][0]
    ))
    return regions


def probe_image(path, *, max_side=DEFAULT_MAX_SIDE, colour_bins=DEFAULT_COLOUR_BINS,
                min_region_pixels=DEFAULT_MIN_REGION_PIXELS,
                max_regions=DEFAULT_MAX_REGIONS):
    """Return label-free connected colour regions measured directly from an image.

    Coordinates refer to the decoded working image. If the image is downscaled,
    original_dimensions and working_dimensions make that transformation explicit.
    """
    if not 1 <= colour_bins <= 16:
        raise ValueError("colour_bins must be between 1 and 16")
    if min_region_pixels < 1:
        raise ValueError("min_region_pixels must be positive")
    if max_regions < 1:
        raise ValueError("max_regions must be positive")

    image, original_dimensions = _load_rgb(path, max_side)
    regions = _connected_regions(image, colour_bins, min_region_pixels)
    total_regions = len(regions)
    selected = regions[:max_regions]
    width, height = image.size
    original_width, original_height = original_dimensions
    scale_x = original_width / width
    scale_y = original_height / height

    for index, region in enumerate(selected, start=1):
        x1, y1, x2, y2 = region["bbox"]
        source_bbox = [
            max(0, int(round(x1 * scale_x))),
            max(0, int(round(y1 * scale_y))),
            min(original_width, int(round(x2 * scale_x))),
            min(original_height, int(round(y2 * scale_y))),
        ]
        region["working_bbox"] = region["bbox"]
        region["source_bbox"] = source_bbox
        region["region_id"] = f"REGION-{index:03d}"
        region["area_ratio"] = round(region["pixel_count"] / (width * height), 6)

    source_hash = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    return {
        "source_sha256": source_hash,
        "source": str(path),
        "original_dimensions": list(original_dimensions),
        "working_dimensions": [width, height],
        "downscaled": image.size != original_dimensions,
        "method": {
            "type": "connected_colour_regions",
            "colour_bins_per_channel": colour_bins,
            "minimum_region_pixels": min_region_pixels,
            "connectivity": 4,
        },
        "region_count": total_regions,
        "returned_region_count": len(selected),
        "regions_truncated": total_regions > len(selected),
        "regions": selected,
        "limitations": [
            "Regions are colour-connected pixel groups, not semantic object detections.",
            "One object may produce multiple regions; multiple objects may share one region.",
            "No object identity, tracking, or cross-frame correspondence is inferred.",
            "Small details may be omitted by the minimum-area threshold or downscaling.",
        ],
    }


def build_td_interval(result, source_id, frame_index, region_index):
    """Convert one measured region into one source-located TD observation.

    The current TD specification defines one observation payload per timeline
    interval. Therefore the caller must select exactly one region; unselected
    region proposals remain in the probe output and are not packet observations.
    """
    if not isinstance(source_id, str) or not re.fullmatch(
        r"^[A-Z][A-Z0-9]*-[A-Za-z0-9][A-Za-z0-9_-]*$", source_id
    ):
        raise ValueError("source_id must be a valid typed FV ID")
    if isinstance(frame_index, bool) or not isinstance(frame_index, int) or frame_index < 0:
        raise ValueError("frame_index must be a non-negative integer")
    if isinstance(region_index, bool) or not isinstance(region_index, int):
        raise ValueError("region_index must be an integer")
    if not 0 <= region_index < len(result["regions"]):
        raise ValueError("region_index is outside the returned region list")

    region = result["regions"][region_index]
    x1, y1, x2, y2 = region["source_bbox"]
    if x2 <= x1 or y2 <= y1:
        raise ValueError("selected region has no positive source-pixel extent")
    identity_material = (
        f"{result['source_sha256']}:{frame_index}:"
        f"{x1}:{y1}:{x2}:{y2}"
    )
    observation_hash = hashlib.sha256(identity_material.encode("utf-8")).hexdigest()[:16]
    mean_rgb = region["mean_rgb"]
    description = (
        f"Connected colour region; mean RGB {mean_rgb}; "
        f"bounding extent {x2 - x1} by {y2 - y1} source pixels."
    )
    return {
        "observation_id": f"OBS-{observation_hash}",
        "start_frame": frame_index,
        "end_frame": frame_index + 1,
        "evidence_frames": [frame_index],
        "observation": {
            "source_id": source_id,
            "region": {
                "description": description,
                "coordinate_space": "pixels",
                "x": x1,
                "y": y1,
                "width": x2 - x1,
                "height": y2 - y1,
            },
            "visual_description": description,
            "confidence": "unresolved",
            "packet_disposition": "not_committed",
        },
    }


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Measure label-free connected colour regions directly from a source image."
    )
    parser.add_argument("image", help="source image path (PNG, JPEG, or another Pillow-supported format)")
    parser.add_argument("--max-side", type=int, default=DEFAULT_MAX_SIDE)
    parser.add_argument("--colour-bins", type=int, default=DEFAULT_COLOUR_BINS)
    parser.add_argument("--min-region-pixels", type=int, default=DEFAULT_MIN_REGION_PIXELS)
    parser.add_argument("--max-regions", type=int, default=DEFAULT_MAX_REGIONS)
    parser.add_argument("--td-source-id", help="TD.source.source_id for machine-readable video observations")
    parser.add_argument("--frame-index", type=int, help="zero-based source frame index; required with --td-source-id")
    parser.add_argument("--region-index", type=int, help="zero-based region index to export as the frame observation; required with --td-source-id")
    args = parser.parse_args(argv)
    td_args = (args.td_source_id, args.frame_index, args.region_index)
    if any(value is not None for value in td_args) and not all(value is not None for value in td_args):
        parser.error("--td-source-id, --frame-index, and --region-index must be supplied together")
    try:
        result = probe_image(
            args.image,
            max_side=args.max_side,
            colour_bins=args.colour_bins,
            min_region_pixels=args.min_region_pixels,
            max_regions=args.max_regions,
        )
        if args.td_source_id is not None:
            result["td_timeline_interval"] = build_td_interval(result, args.td_source_id, args.frame_index, args.region_index)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
