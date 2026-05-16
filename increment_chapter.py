#!/usr/bin/env python3
"""
increment_chapter.py

Atomically increments "chapter_num" in config.json (default ./config.json).
Usage:
    python increment_chapter.py
    python increment_chapter.py --config ./path/to/config.json
Exits:
    0 on success, non-zero on error.
"""
import json
import os
import sys
import argparse
from tempfile import NamedTemporaryFile

def read_config(path):
    if not os.path.exists(path):
        print(f"❌ Config file not found: {path}")
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            cfg = json.load(f)
    except Exception as e:
        print(f"❌ Failed to read/parse JSON config {path}: {e}")
        return None
    if "chapter_num" not in cfg:
        print("❌ 'chapter_num' missing from config.json — please add it and try again.")
        return None
    try:
        cfg["chapter_num"] = int(cfg["chapter_num"])
    except Exception:
        print("❌ 'chapter_num' must be an integer in config.json.")
        return None
    return cfg

def atomic_write_json(path, data):
    dirpath = os.path.dirname(path) or "."
    try:
        with NamedTemporaryFile("w", dir=dirpath, delete=False, encoding="utf-8") as tf:
            json.dump(data, tf, indent=2, ensure_ascii=False)
            tmpname = tf.name
        os.replace(tmpname, path)
        return True
    except Exception as e:
        print(f"❌ Failed to write config file atomically: {e}")
        try:
            if 'tmpname' in locals() and os.path.exists(tmpname):
                os.remove(tmpname)
        except Exception:
            pass
        return False

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", "-c", default="./config.json", help="path to config.json")
    args = ap.parse_args()

    cfg = read_config(args.config)
    if cfg is None:
        sys.exit(2)

    cfg["chapter_num"] = int(cfg["chapter_num"]) + 1

    ok = atomic_write_json(args.config, cfg)
    if not ok:
        print("❌ Config not updated.")
        sys.exit(3)

    print(f"✅ Incremented chapter_num to {cfg['chapter_num']} in {args.config}")
    sys.exit(0)

if __name__ == "__main__":
    main()
