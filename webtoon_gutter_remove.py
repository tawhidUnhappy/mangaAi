#!/usr/bin/env python3
"""
webcomic_cropper_recursive_ordered.py

This script stitches webcomic images into a single vertical strip in numerical
order. It then detects gutters and recursively crops the image into individual
panels, saving them in the correct top-to-bottom reading order.

It implements the "Perfect Anchor" rule to distinguish between true gutters
and large solid-color areas like speech bubbles.
"""
import json
import re
import shutil
from collections import Counter
from pathlib import Path

from PIL import Image
import numpy as np

# --- Allow PIL to handle very large images ---
Image.MAX_IMAGE_PIXELS = None

# ====== CONFIGURATION ======
# Change these paths to match your project structure
INPUT_DIR = Path("./tmp/download")
OUTPUT_DIR = Path("./tmp/cropped_panels")

# --- Processing Parameters ---

# 1. Open and read the JSON file
with open("config.json", "r", encoding="utf-8") as f:
    config = json.load(f)

# --- Gutter Detection ---
GUTTER_SOLIDITY_THRESHOLD = config["GUTTER_SOLIDITY_THRESHOLD"]
PERFECT_GUTTER_THRESHOLD = config["PERFECT_GUTTER_THRESHOLD"]
MIN_GUTTER_HEIGHT = config["MIN_GUTTER_HEIGHT"]
TOLERANCE = config["TOLERANCE"]

# --- Panel Dimensions ---
MIN_PANEL_HEIGHT = config["MIN_PANEL_HEIGHT"]
PADDING = config["PADDING"]


def find_dominant_gutter_color(color_counts: Counter):
    """
    Intelligently selects the most likely gutter color from the entire stitched image.
    Prioritizes colors close to white or black, then falls back to the most common color.
    """
    if not color_counts:
        return (255, 255, 255)

    candidates = color_counts.most_common(5)
    best_color = None
    min_dist = float("inf")

    for color_np, _ in candidates:
        color = tuple(int(c) for c in color_np)
        dist_to_white = sum(abs(c - 255) for c in color)
        dist_to_black = sum(color)

        if dist_to_white < 50 and dist_to_white < min_dist:
            min_dist = dist_to_white
            best_color = color

        if dist_to_black < 50 and dist_to_black < min_dist:
            min_dist = dist_to_black
            best_color = color

    if best_color:
        print(f"  [Gutter] Detected gutter color (B/W priority): {best_color}")
        return best_color
    else:
        fallback_color = tuple(int(c) for c in candidates[0][0])
        print(f"  [Gutter] Using most common color as fallback: {fallback_color}")
        return fallback_color


def get_padding_color(img: Image.Image) -> tuple:
    """
    Determines the gutter color for a single image by sampling its left and
    right edges. This is used for padding smaller images.
    """
    # Ensure image is in RGB for numpy processing
    if img.mode != 'RGB':
        img = img.convert('RGB')

    arr = np.array(img)
    H, W = arr.shape[:2]

    # Sample a thin strip from the left and right edges
    edge_width = min(5, W // 2)  # Sample 5px or less
    left_edge = arr[:, :edge_width, :]
    right_edge = arr[:, -edge_width:, :]

    # Combine the edge samples and find the most common color
    edge_pixels = np.vstack([left_edge.reshape(-1, 3), right_edge.reshape(-1, 3)])
    colors, counts = np.unique(edge_pixels, axis=0, return_counts=True)
    dominant_color = colors[counts.argmax()]

    return tuple(dominant_color)


def stitch_images(input_dir: Path) -> Image.Image:
    """
    Stitches all images in a directory into a single vertical strip.
    It determines the most common image width to use as a canvas,
    cropping wider images and padding narrower ones.
    """
    files = [
        f
        for f in input_dir.iterdir()
        if re.search(r"\.(jpg|jpeg|png|webp)$", f.name, re.IGNORECASE)
    ]
    if not files:
        raise FileNotFoundError(f"No images found in {input_dir}")

    files.sort(
        key=lambda f: (
            int(re.findall(r"\d+", f.stem)[-1]) if re.findall(r"\d+", f.stem) else -1
        )
    )

    # --- CANVAS WIDTH DETERMINATION ---
    print("Step 1a: Determining optimal canvas width...")
    widths = Counter(Image.open(f).width for f in files)
    canvas_width = widths.most_common(1)[0][0]
    print(f"  > Most common width is {canvas_width}px. This will be the canvas width.")

    # --- IMAGE PROCESSING & LOADING ---
    images = []
    total_height = 0
    print("\nStep 1b: Processing and loading images...")
    for f in files:
        img = Image.open(f)
        if img.mode != "RGBA":
            img = img.convert("RGBA")

        # --- RESIZING LOGIC ---
        if img.width > canvas_width:
            # Crop wider images from both sides
            left = (img.width - canvas_width) // 2
            right = left + canvas_width
            img = img.crop((left, 0, right, img.height))
            print(f"  - Cropped {f.name} to {img.width}x{img.height}")

        elif img.width < canvas_width:
            # Pad smaller images
            padding_color = get_padding_color(img.convert("RGB"))
            new_img = Image.new("RGBA", (canvas_width, img.height), padding_color + (255,))
            left = (canvas_width - img.width) // 2
            new_img.paste(img, (left, 0), img)
            img = new_img
            print(f"  - Padded {f.name} to {img.width}x{img.height} with color {padding_color}")

        images.append(img)
        total_height += img.height

    if not images:
        raise ValueError("Image list is empty after loading.")

    print(
        f"\nStep 1c: Stitching {len(images)} images into a single {canvas_width}x{total_height} strip..."
    )

    combined = Image.new("RGBA", (canvas_width, total_height), (255, 255, 255, 255))
    y_offset = 0
    for img in images:
        combined.paste(img, (0, y_offset), img if img.mode == 'RGBA' else None)
        y_offset += img.height

    combined_rgb = combined.convert("RGB")
    return combined_rgb


def gutter_split_image(panel_img: Image.Image):
    """
    Splits a single image into multiple panels based on gutter detection.
    This function returns a list of panels already in top-to-bottom order.
    """
    arr = np.array(panel_img)
    H, W = arr.shape[0], arr.shape[1]

    sample_indices = np.linspace(0, H - 1, num=min(H, 1000), dtype=int)
    row_means_rounded = np.round(arr[sample_indices].mean(axis=1)).astype(int)
    color_counts = Counter(map(tuple, row_means_rounded))

    if not color_counts:
        return []

    gutter_color = find_dominant_gutter_color(color_counts)

    pixel_matches_gutter = np.all(np.abs(arr - gutter_color) <= TOLERANCE, axis=2)
    match_percentage_per_row = np.mean(pixel_matches_gutter, axis=1)

    is_mostly_solid_row = match_percentage_per_row >= GUTTER_SOLIDITY_THRESHOLD

    panels, in_panel, start_row, gutter_run = [], False, 0, 0

    for y in range(H):
        if is_mostly_solid_row[y]:
            gutter_run += 1
        else:
            if gutter_run >= MIN_GUTTER_HEIGHT and in_panel:
                gutter_start_y = y - gutter_run
                block_solidities = match_percentage_per_row[gutter_start_y:y]
                is_a_real_gutter = np.any(block_solidities >= PERFECT_GUTTER_THRESHOLD)

                if is_a_real_gutter:
                    end_row = gutter_start_y
                    if end_row - start_row >= MIN_PANEL_HEIGHT:
                        panels.append(
                            panel_img.crop(
                                (
                                    0,
                                    max(0, start_row - PADDING),
                                    W,
                                    min(H, end_row + PADDING),
                                )
                            )
                        )
                    in_panel = False
                else:
                    print(
                        f"  > Gutter candidate at Y={gutter_start_y} rejected (no perfectly solid anchor)."
                    )

            gutter_run = 0
            if not in_panel:
                in_panel = True
                start_row = y

    if in_panel and H - start_row >= MIN_PANEL_HEIGHT:
        panels.append(panel_img.crop((0, max(0, start_row - PADDING), W, H)))

    return panels


def pipeline(input_dir=INPUT_DIR, output_dir=OUTPUT_DIR):
    """
    The main execution pipeline. It stitches, recursively splits, and saves panels.
    """
    print("--- Setting up environment ---")
    if output_dir.exists():
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True)

    if not input_dir.exists():
        print(f"Error: Input directory not found at '{input_dir}'")
        print("Please create it and add your images.")
        input_dir.mkdir(parents=True)
        return

    try:
        combined_image = stitch_images(input_dir)
    except (FileNotFoundError, ValueError) as e:
        print(f"Error during stitching: {e}")
        return

    print("\nStep 2: Performing iterative splitting...")

    panels_to_process = gutter_split_image(combined_image)
    final_panels = []

    while panels_to_process:
        panel = panels_to_process.pop(0)
        sub_panels = gutter_split_image(panel)

        if len(sub_panels) > 1:
            print(
                f"  > Split a panel into {len(sub_panels)} sub-panels. Re-analyzing them."
            )
            panels_to_process[0:0] = sub_panels
        else:
            final_panels.append(panel)

    print(
        f"\nStep 3: Processing complete. A total of {len(final_panels)} final panels were produced."
    )

    print("\nStep 4: Saving final panels in correct reading order...")
    for i, panel in enumerate(final_panels):
        out_path = output_dir / f"{i+1:03d}.jpg"

        if panel.height > 65535:
            print(
                f"  [Error] Could not save {out_path.name}. Panel height ({panel.height}px) exceeds JPEG limit."
            )
            continue

        try:
            panel.convert("RGB").save(out_path, "JPEG", quality=95, optimize=True)
            print(f"  [Save] {out_path.name} ({panel.width}x{panel.height})")
        except Exception as e:
            print(f"  [Error] Could not save {out_path.name}. Reason: {e}")

    print(f"\n✅ Finished. Saved {len(final_panels)} panel(s) to {output_dir}")


if __name__ == "__main__":
    pipeline()