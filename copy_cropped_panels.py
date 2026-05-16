#!/usr/bin/env python3
"""
copy_cropped_panels.py

Reads ./config.json for `chapter_num` and `name`, then copies
./tmp/cropped_panels -> ./videos/({chapter_num})_{name}

If the destination already exists, by default the script will
append an incremental suffix (_1, _2, ...) to avoid overwriting.
Use --overwrite to remove an existing destination before copying.
"""

import json
import shutil
from pathlib import Path
import argparse
import re
import sys

FORBIDDEN_CHARS = r'[:<>"/\\|?*\x00-\x1f]'

def sanitize_filename(name: str) -> str:
    """Remove characters not allowed in filenames and condense whitespace."""
    # replace forbidden chars with underscore
    name = re.sub(FORBIDDEN_CHARS, "_", name)
    # collapse repeated whitespace and underscores
    name = re.sub(r"\s+", " ", name).strip()
    name = re.sub(r"_+", "_", name)
    return name

def unique_path(base: Path) -> Path:
    """Return a Path that does not yet exist by adding _1, _2 ... if needed."""
    if not base.exists():
        return base
    index = 1
    while True:
        candidate = base.with_name(f"{base.name}_{index}")
        if not candidate.exists():
            return candidate
        index += 1

def main(overwrite: bool):
    config_path = Path("config.json")
    src = Path("./tmp/cropped_panels")
    videos_dir = Path("./videos")

    if not config_path.exists():
        print(f"Error: {config_path} not found.", file=sys.stderr)
        sys.exit(2)

    try:
        with config_path.open("r", encoding="utf-8") as f:
            cfg = json.load(f)
    except Exception as e:
        print(f"Error reading {config_path}: {e}", file=sys.stderr)
        sys.exit(2)

    chapter_num = cfg.get("chapter_num")
    name = cfg.get("name", "untitled")

    if chapter_num is None:
        # tolerate missing chapter_num; convert to string "unknown"
        chapter_num = "unknown"

    # build the folder name like: (chapter_num)_name
    raw_folder_name = f"({chapter_num})_{name}"
    folder_name = sanitize_filename(str(raw_folder_name))
    dest_base = videos_dir / folder_name

    if not src.exists() or not src.is_dir():
        print(f"Error: source folder '{src}' does not exist or is not a directory.", file=sys.stderr)
        sys.exit(3)

    videos_dir.mkdir(parents=True, exist_ok=True)

    if dest_base.exists():
        if overwrite:
            # remove existing destination entirely
            try:
                shutil.rmtree(dest_base)
            except Exception as e:
                print(f"Error removing existing destination '{dest_base}': {e}", file=sys.stderr)
                sys.exit(4)
            dest = dest_base
        else:
            dest = unique_path(dest_base)
    else:
        dest = dest_base

    try:
        # copytree will copy the directory and its contents
        shutil.copytree(src, dest)
    except Exception as e:
        print(f"Error copying '{src}' -> '{dest}': {e}", file=sys.stderr)
        sys.exit(5)

    print(f"Copied '{src}' -> '{dest}' successfully.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Copy ./tmp/cropped_panels into ./videos named from config.json")
    parser.add_argument("--overwrite", action="store_true", help="If destination exists, remove it before copying")
    args = parser.parse_args()
    main(overwrite=args.overwrite)
