#!/usr/bin/env python3
"""
add_bg_music_loop.py

Adds background music (looped if shorter than the video) to a video,
then normalizes and boosts the loudness of the final audio.

Defaults:
 - Input video: ./tmp/final.mp4
 - Music: ./music/bg.mp3
 - Output: ./tmp/final_with_music.mp4
 - Music volume: 0.20 (20% of original)

Usage:
  python add_bg_music_loop.py
  python add_bg_music_loop.py --video ./tmp/final.mp4 --music ./music/bg.mp3 --output ./tmp/final_with_music.mp4 --volume 0.15
"""

import argparse
import shutil
import subprocess
import sys
import json
import os

def check_tool(name):
    if shutil.which(name) is None:
        print(f"ERROR: '{name}' not found in PATH. Install ffmpeg and make sure '{name}' is accessible.")
        sys.exit(1)

def has_audio(path):
    try:
        cmd = ["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "json", path]
        r = subprocess.run(cmd, capture_output=True, text=True, check=True)
        j = json.loads(r.stdout or "{}")
        return bool(j.get("streams"))
    except Exception:
        return False

def build_cmd(video, music, out, vol, video_has_audio):
    loop_prefix = ["-stream_loop", "-1"]

    if video_has_audio:
        filter_complex = (
            f"[1:a]volume={vol}[bg];"
            f"[0:a]aresample=async=1:first_pts=0[orig];"
            f"[bg]aresample=async=1:first_pts=0[bgfixed];"
            f"[orig][bgfixed]amix=inputs=2:normalize=0:dropout_transition=0[mix];"
            f"[mix]loudnorm=I=-14:TP=-1.0:LRA=11[aout]"
        )
    else:
        filter_complex = (
            f"[1:a]volume={vol},aresample=async=1:first_pts=0[bg];"
            f"[bg]loudnorm=I=-14:TP=-1.0:LRA=11[aout]"
        )

    cmd = (
        ["ffmpeg", "-y", "-i", video] +
        loop_prefix + ["-i", music, "-filter_complex", filter_complex] +
        ["-map", "0:v", "-map", "[aout]"] +
        ["-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", out]
    )
    return cmd

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--video", "-v", default="./tmp/final.mp4")
    p.add_argument("--music", "-m", default="./music/bg.mp3")
    p.add_argument("--output", "-o", default="./tmp/final_with_music.mp4")
    p.add_argument("--volume", type=float, default=0.20, help="BG music volume multiplier (0.0 - 1.0)")
    args = p.parse_args()

    check_tool("ffmpeg")
    check_tool("ffprobe")

    if not os.path.exists(args.video):
        print(f"ERROR: video file not found: {args.video}")
        sys.exit(1)
    if not os.path.exists(args.music):
        print(f"ERROR: music file not found: {args.music}")
        sys.exit(1)

    video_has_audio = has_audio(args.video)
    print(f"Video has audio: {video_has_audio}  |  BG volume: {args.volume}")
    print(f"Using background music file: {args.music}")

    cmd = build_cmd(args.video, args.music, args.output, args.volume, video_has_audio)
    print("Running ffmpeg:\n", " ".join(cmd))

    try:
        subprocess.run(cmd, check=True)
        print(f"✅ Done — output saved to: {args.output}")
    except subprocess.CalledProcessError as e:
        print("❌ ffmpeg failed!", e)
        sys.exit(1)

if __name__ == "__main__":
    main()
