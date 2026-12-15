"""Source-first, label-free visual region proposals for FV experiments.

Run: python TOOLS/fv_source_frame_probe.py IMAGE [--max-side 512]

This module measures image regions only. It does not identify objects, infer identity,
or decide whether regions across frames belong to the same entity.
"""
import argparse
from collections import deque
import json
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

    for index, region in enumerate(selected, start=1):
        region["region_id"] = f"REGION-{index:03d}"
        region["area_ratio"] = round(region["pixel_count"] / (width * height), 6)

    return {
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

def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Measure label-free connected colour regions directly from a source image."
    )
    parser.add_argument("image", help="source image path (PNG, JPEG, or another Pillow-supported format)")
    parser.add_argument("--max-side", type=int, default=DEFAULT_MAX_SIDE)
    parser.add_argument("--colour-bins", type=int, default=DEFAULT_COLOUR_BINS)
    parser.add_argument("--min-region-pixels", type=int, default=DEFAULT_MIN_REGION_PIXELS)
    parser.add_argument("--max-regions", type=int, default=DEFAULT_MAX_REGIONS)
    args = parser.parse_args(argv)
    try:
        result = probe_image(
            args.image,
            max_side=args.max_side,
            colour_bins=args.colour_bins,
            min_region_pixels=args.min_region_pixels,
            max_regions=args.max_regions,
        )
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
