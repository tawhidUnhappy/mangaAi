#!/usr/bin/env python3
import json
import os
import sys
import glob
import subprocess
from tempfile import NamedTemporaryFile

# Path to the JSON config file the user will manually edit
CONFIG_PATH = "./config.json"

def read_config(path):
    if not os.path.exists(path):
        print(f"❌ Config file not found: {path}")
        sys.exit(1)
    try:
        with open(path, "r", encoding="utf-8") as f:
            cfg = json.load(f)
    except Exception as e:
        print(f"❌ Failed to read/parse JSON config {path}: {e}")
        sys.exit(1)

    # Required keys
    if "webtoon_url" not in cfg:
        print("❌ 'webtoon_url' missing from config.json — please add it and try again.")
        sys.exit(1)
    if "chapter_num" not in cfg:
        print("❌ 'chapter_num' missing from config.json — please add it and try again.")
        sys.exit(1)

    # Normalize types
    try:
        cfg["chapter_num"] = int(cfg["chapter_num"])
    except Exception:
        print("❌ 'chapter_num' must be an integer in config.json.")
        sys.exit(1)

    # Optional fields with sensible internal defaults (these are not the 'required' url/chapter)
    cfg.setdefault("python_cmd", "python")
    cfg.setdefault("output_dir", "./tmp/download")
    cfg.setdefault("image_format", "jpg")

    return cfg

def atomic_write_json(path, data):
    # write to temp file then replace
    dirpath = os.path.dirname(path) or "."
    with NamedTemporaryFile("w", dir=dirpath, delete=False, encoding="utf-8") as tf:
        json.dump(data, tf, indent=2, ensure_ascii=False)
        tmpname = tf.name
    os.replace(tmpname, path)

def ensure_output_dir(path):
    os.makedirs(path, exist_ok=True)

def run_and_check_download(cmd, output_dir, image_format):
    print(f"\n>>> Running downloader: {cmd}\n")
    proc = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    stdout = proc.stdout or ""
    stderr = proc.stderr or ""

    print("--- downloader stdout (truncated) ---")
    print(stdout[:400])
    print("--- downloader stderr (truncated) ---")
    print(stderr[:400])

    if proc.returncode != 0:
        print(f"\n❌ Downloader exited with code {proc.returncode}. Crashing now.")
        sys.exit(1)

    combined = (stdout + "\n" + stderr).lower()
    failure_keywords = ["fail", "error", "exception", "traceback", "could not", "not found"]
    for kw in failure_keywords:
        if kw in combined:
            print(f"\n❌ Found failure keyword in downloader output: '{kw}'. Crashing now.")
            sys.exit(1)

    pattern = os.path.join(output_dir, "**", f"*.{image_format}")
    files = glob.glob(pattern, recursive=True)
    if not files:
        print(f"\n❌ No .{image_format} files found under {output_dir}. Crashing now.")
        sys.exit(1)

    zero_size_files = [f for f in files if os.path.getsize(f) == 0]
    if zero_size_files:
        print("\n❌ Found zero-byte image files (likely failed downloads):")
        for z in zero_size_files[:10]:
            print("   ", z)
        print("Crashing now.")
        sys.exit(1)

    print(f"\n✅ Downloader appears to have completed successfully. Found {len(files)} .{image_format} files.")

def main():
    cfg = read_config(CONFIG_PATH)
    webtoon_url = cfg["webtoon_url"]
    chapter = cfg["chapter_num"]
    python_cmd = cfg["python_cmd"]
    output_dir = cfg["output_dir"]
    image_format = cfg["image_format"]

    ensure_output_dir(output_dir)

    downloader_cmd = (
        f'webtoon-downloader "{webtoon_url}" '
        f"--start {chapter} --end {chapter} "
        f'--out "{output_dir}" --image-format {image_format} '
        f"--retry-strategy exponential "
        f"--concurrent-chapters 1 --concurrent-pages 5"
    )

    follow_up_commands = [
        f"{python_cmd} ./webtoon_gutter_remove.py",
        f"{python_cmd} ./webtoon_ai_crop.py",
        f'{python_cmd} ./rename.py "chapter{chapter}"',
        f'{python_cmd} ./watermark_images.py "./tmp/cropped_panels"',
    ]

    # 1) Run downloader and validate it
    run_and_check_download(downloader_cmd, output_dir, image_format)

    # 2) Run follow-up pipeline
    for cmd in follow_up_commands:
        print(f"\n>>> Running: {cmd}\n")
        try:
            subprocess.run(cmd, shell=True, check=True)
        except subprocess.CalledProcessError as e:
            print(f"\n❌ Command failed with exit code {e.returncode}: {cmd}")
            print("❌ Pipeline failed. Config will NOT be updated. Fix the issue and re-run.")
            sys.exit(1)

    # Success — do NOT modify config.json
    print("\n✅ All steps completed successfully! (config.json left unchanged)")

if __name__ == "__main__":
    main()
