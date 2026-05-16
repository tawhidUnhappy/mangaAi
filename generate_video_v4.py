#!/usr/bin/env python3
"""
render_fast.py (simplified)
Pipeline using PIL + ffmpeg to create per-panel MP4s using existing .mp3 narration files,
then concat them into a final MP4. Removed loudness normalization and BGM mixing.
"""
import os
import fnmatch
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed
from PIL import Image, ImageOps
import shutil
import math
import time
import json
import re
import unicodedata

#--------------- code to sync the video file name with the episode number
def sanitize_filename(s, replacement='_'):
    """Return a filesystem-safe filename string (keeps unicode, removes invalid chars)."""
    if not isinstance(s, str):
        s = str(s)
    s = s.strip()
    # Normalize unicode so similar characters are handled consistently
    s = unicodedata.normalize('NFKC', s)

    # Remove control characters and characters invalid on Windows (also safe on POSIX)
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f]', replacement, s)

    # Collapse repeated replacements (e.g. "a///b" -> "a_b")
    s = re.sub(rf'{re.escape(replacement)}+', replacement, s)

    # Trim trailing dots/spaces (Windows doesn't like them)
    s = s.strip(' .')

    if not s:
        s = 'untitled'

    # Avoid Windows reserved names like CON, PRN, AUX, NUL, COM1..COM9, LPT1..LPT9
    if re.fullmatch(r'(?i)(con|prn|aux|nul|com[1-9]|lpt[1-9])(\..*)?', s):
        s = '_' + s

    return s

with open("config.json", "r", encoding="utf-8") as f:
    WebtoonManga = json.load(f)

chapter = sanitize_filename(WebtoonManga.get("chapter_num", ""))
name = sanitize_filename(WebtoonManga.get("name", ""))

output_dir = "./videos"
os.makedirs(output_dir, exist_ok=True)






# ─── CONFIGURATION ─────────────────────────────────────────────────────────
IMAGE_ROOT = "./tmp/cropped_panels"
AUDIO_ROOT = "./tmp/audio"        # should contain generated .mp3 (or .wav) files
FRAMES_DIR = "./tmp/frames"
CLIPS_DIR = "./tmp/clips"
OUTPUT_PATH = f'./videos/({chapter})_{name}.mp4'

BACKGROUND_IMAGE_PATH = "./background_image/WATER_MARK_BACKGROUND.png"

FPS = 24
TARGET_RES = (3840 , 2160)

NVENC_PRESET = ""
NVENC_CQ = "19"

IMAGE_EXTS = (".jpg", ".jpeg", ".png")
# Accept MP3 files (preferred) and WAV as fallback.
AUDIO_EXTS = (".mp3", ".wav")
MAX_FRAME_WORKERS = 6
# ────────────────────────────────────────────────────────────────────────────


def find_files(root, pattern):
    for path, dirs, files in os.walk(root):
        for name in fnmatch.filter(files, pattern):
            yield os.path.join(path, name)


def collect_matching_pairs():
    """
    Find image/audio pairs by base filename (case-insensitive).
    Searches AUDIO_EXTS in order of preference (first match wins).
    """
    audio_map = {}
    # iterate extensions in declared order so earlier extensions have priority
    for ext in AUDIO_EXTS:
        for a in find_files(AUDIO_ROOT, f"*{ext}"):
            base = os.path.splitext(os.path.basename(a))[0].lower()
            # only set if not already present (preserve earlier ext priority)
            if base not in audio_map:
                audio_map[base] = a

    pairs = []
    for ext in IMAGE_EXTS:
        for im in find_files(IMAGE_ROOT, f"*{ext}"):
            base = os.path.splitext(os.path.basename(im))[0]
            a = audio_map.get(base.lower())
            if a:
                pairs.append((im, a))
                print(f"[MATCH] {base} -> image + audio ({os.path.basename(a)})")
    pairs = sorted(pairs, key=lambda p: os.path.basename(p[0]))
    return pairs


def run_quiet(cmd, silent=True):
    """
    Run subprocess. If silent=True, stdout/stderr are captured and only printed on error.
    If silent=False, run verbosely.
    """
    try:
        if silent:
            completed = subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        else:
            completed = subprocess.run(cmd, check=True, text=True)
            return completed.stdout if hasattr(completed, "stdout") else ""
        return completed.stdout if hasattr(completed, "stdout") else ""
    except subprocess.CalledProcessError as e:
        out = e.stdout or ""
        err = e.stderr or ""
        print("[ERROR] Command failed:")
        print(" ".join(cmd))
        if out:
            print("[ffmpeg stdout]")
            print(out.strip())
        if err:
            print("[ffmpeg stderr]")
            print(err.strip())
        raise


def check_nvenc_available():
    try:
        out = subprocess.check_output(["ffmpeg", "-encoders"], stderr=subprocess.STDOUT, text=True)
        return "h264_nvenc" in out or "hevc_nvenc" in out
    except Exception:
        return False


def load_background_canvas():
    """
    Load background image if present and fit to TARGET_RES. If not found, use black canvas.
    """
    if os.path.exists(BACKGROUND_IMAGE_PATH):
        print(f"[INFO] Loading background {BACKGROUND_IMAGE_PATH}")
        with Image.open(BACKGROUND_IMAGE_PATH).convert("RGB") as bg:
            canvas = ImageOps.fit(bg, TARGET_RES, Image.Resampling.LANCZOS)
            return canvas.copy()
    else:
        print("[INFO] Background not found; using black canvas.")
        return Image.new("RGB", TARGET_RES, (0, 0, 0))


def prerender_frame(panel_path, canvas, out_path):
    with Image.open(panel_path).convert("RGBA") as panel_img:
        panel_img_contained = ImageOps.contain(panel_img, TARGET_RES, Image.Resampling.LANCZOS)
        frame = canvas.copy()
        x = (TARGET_RES[0] - panel_img_contained.width) // 2
        y = (TARGET_RES[1] - panel_img_contained.height) // 2
        frame.paste(panel_img_contained, (x, y), panel_img_contained)
        frame.save(out_path, "PNG", optimize=True)


def prerender_all_frames(pairs, canvas, frames_dir=FRAMES_DIR, max_workers=MAX_FRAME_WORKERS):
    os.makedirs(frames_dir, exist_ok=True)
    print("[INFO] Pre-rendering frames (parallel)...")
    results = {}
    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        futures = {}
        for img_path, _ in pairs:
            base = os.path.splitext(os.path.basename(img_path))[0]
            out = os.path.join(frames_dir, f"{base}.png")
            if os.path.exists(out):
                results[base.lower()] = out
                continue
            futures[ex.submit(prerender_frame, img_path, canvas, out)] = (img_path, out)
        for fut in as_completed(futures):
            img_path, out = futures[fut]
            try:
                fut.result()
                results[os.path.splitext(os.path.basename(img_path))[0].lower()] = out
                print(f"[FRAME] {os.path.basename(img_path)} -> {out}")
            except Exception as e:
                print(f"[ERR] rendering frame {img_path}: {e}")
    return results


def create_clip_from_image_and_audio(frame_png, audio_path, out_mp4, fps=FPS, nvenc=True, preset=NVENC_PRESET, cq=NVENC_CQ):
    """
    Create a single-clip MP4 from a static image + audio.
    Only include -preset/-cq if non-empty. Retry with libx264 if NVENC fails.
    """
    def _build_cmd(codec_v, use_nvenc_flags):
        cmd = [
            "ffmpeg", "-y",
            "-loop", "1", "-framerate", str(fps), "-i", frame_png,
            "-i", audio_path,
            "-c:v", codec_v
        ]
        if use_nvenc_flags and codec_v in ("h264_nvenc", "hevc_nvenc"):
            if preset:
                cmd += ["-preset", preset]
            if cq:
                cmd += ["-cq:v", cq]
        else:
            cmd += ["-preset", "veryfast", "-crf", "20"]
        cmd += [
            "-pix_fmt", "yuv420p",
            "-shortest",
            "-c:a", "aac",
            "-b:a", "192k",
            "-movflags", "+faststart",
            out_mp4
        ]
        return cmd

    # Try NVENC first if requested
    if nvenc:
        codec_v = "h264_nvenc"
        cmd = _build_cmd(codec_v, use_nvenc_flags=True)
        print(f"[ENCODER] Attempting NVENC for {os.path.basename(out_mp4)}")
        try:
            run_quiet(cmd)
            print(f"[OK] NVENC encoded {os.path.basename(out_mp4)}")
            return
        except subprocess.CalledProcessError:
            print(f"[WARN] NVENC failed for {os.path.basename(out_mp4)}; falling back to libx264.")

    # Fallback to libx264
    codec_v = "libx264"
    cmd = _build_cmd(codec_v, use_nvenc_flags=False)
    print(f"[ENCODER] Using CPU (libx264) for {os.path.basename(out_mp4)}")
    run_quiet(cmd)
    print(f"[OK] CPU encoded {os.path.basename(out_mp4)}")


def build_clips(pairs, frames_map, clips_dir=CLIPS_DIR, use_nvenc=True):
    os.makedirs(clips_dir, exist_ok=True)
    need_nvenc = use_nvenc and check_nvenc_available()
    if use_nvenc and not need_nvenc:
        print("[WARN] NVENC not available in ffmpeg; falling back to libx264 (CPU).")
        need_nvenc = False

    clip_paths = []
    print("[INFO] Creating per-clip MP4s (sequential encode recommended to avoid NVENC saturation)...")
    for img_path, audio_path in pairs:
        base = os.path.splitext(os.path.basename(img_path))[0]
        base_l = base.lower()
        frame = frames_map.get(base_l)
        if not frame:
            print(f"[WARN] No pre-rendered frame for {base}; skipping.")
            continue
        out_mp4 = os.path.join(clips_dir, f"{base}.mp4")
        print(f"[ENC] {base} -> {out_mp4} (using audio: {os.path.basename(audio_path)})")
        create_clip_from_image_and_audio(frame, audio_path, out_mp4, nvenc=need_nvenc)
        clip_paths.append(out_mp4)
    return clip_paths


def concat_clips_ffmpeg(clip_paths, out_final):
    concat_txt = os.path.join(os.path.dirname(out_final), "concat_list.txt")
    with open(concat_txt, "w", encoding="utf-8") as f:
        base_dir = os.path.dirname(concat_txt)
        for p in clip_paths:
            rel = os.path.relpath(p, start=base_dir).replace("\\", "/")
            f.write(f"file '{rel}'\n")

    # show concat_list.txt so you can inspect it in the console (helpful for debugging)
    try:
        with open(concat_txt, "r", encoding="utf-8") as tf:
            print("[DEBUG] concat_list.txt contents:")
            for line in tf:
                print("  " + line.strip())
    except Exception:
        pass


    # Try stream copy first (fast)
    cmd_copy = ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_txt, "-c", "copy", out_final]
    try:
        print("[INFO] Attempting stream-copy concat (fast).")
        run_quiet(cmd_copy)
        print("[OK] Stream-copy concat succeeded.")
        return out_final
    except subprocess.CalledProcessError:
        print("[WARN] stream copy concat failed; re-encoding final file.")

    # Decide encoder for re-encode
    use_nvenc = check_nvenc_available()
    if use_nvenc:
        enc = "h264_nvenc"
        print("[INFO] Re-encoding final file using NVENC (GPU).")
    else:
        enc = "libx264"
        print("[INFO] Re-encoding final file using libx264 (CPU).")

    cmd_reencode = [
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_txt,
        "-c:v", enc
    ]
    # Only add NVENC-specific options when using NVENC and they are non-empty
    if enc in ("h264_nvenc", "hevc_nvenc"):
        if NVENC_PRESET:
            cmd_reencode += ["-preset", NVENC_PRESET]
        if NVENC_CQ:
            cmd_reencode += ["-cq:v", NVENC_CQ]
    else:
        cmd_reencode += ["-preset", "veryfast", "-crf", "20"]

    cmd_reencode += ["-c:a", "aac", "-b:a", "192k", out_final]

    run_quiet(cmd_reencode)
    print("[OK] Re-encode concat succeeded.")
    return out_final



def cleanup_temp_dirs(*dirs):
    for d in dirs:
        if os.path.exists(d):
            try:
                shutil.rmtree(d)
                print(f"[CLEAN] removed {d}")
            except Exception as e:
                print(f"[WARN] could not remove {d}: {e}")


def main():
    os.makedirs(os.path.dirname(OUTPUT_PATH) or ".", exist_ok=True)
    pairs = collect_matching_pairs()
        # after pairs collected
    nvenc_available = check_nvenc_available()
    print(f"[INFO] NVENC available: {nvenc_available}")
    if nvenc_available:
        print("[INFO] Default: will attempt GPU (NVENC) first, then fallback to CPU if needed.")
    else:
        print("[INFO] Default: NVENC not available — using CPU (libx264).")

    if not pairs:
        print("[ERROR] No image+audio pairs found. Exiting.")
        return

    canvas = load_background_canvas()
    start_time = time.time()

    # NO normalization step — use MP3/WAV as-is
    frames_map = prerender_all_frames(pairs, canvas)
    clip_paths = build_clips(pairs, frames_map)
    if not clip_paths:
        print("[ERROR] No clips were created. Exiting.")
        return

    concat_clips_ffmpeg(clip_paths, OUTPUT_PATH)

    total = time.time() - start_time
    print("[DONE] final file:", OUTPUT_PATH)
    print(f"[TOTAL TIME] {total:.2f}s")

    # Optional: cleanup temporary directories (uncomment to enable)
    # cleanup_temp_dirs(FRAMES_DIR, CLIPS_DIR)

if __name__ == "__main__":
    main()
