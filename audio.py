#!/usr/bin/env python3
"""
audio.py

Generate local TTS narration MP3s using Coqui TTS on GPU.
Reads configuration from an external config.json file.
"""
import os
import json
import unicodedata
import string
import re
import traceback
import subprocess
from pathlib import Path

# Coqui TTS API
from TTS.api import TTS

# ---------- CONFIG FILE PATH ----------
CONFIG_FILE = "./config.json"

# ---------- helpers ----------
def clean_text(text: str) -> str:
    if not isinstance(text, str):
        return ""
    text = text.lower()
    text = unicodedata.normalize("NFC", text)
    text = "".join(ch for ch in text if ch in string.printable or ch.isspace())
    text = re.sub(r"s\*+\w*", "censored", text)
    text = re.sub(r"f\*+\w*", "censored", text)
    text = text.replace("...", ". ").replace("…", ". ")
    text = text.replace("’", "'").replace("“", '"').replace("”", '"')
    text = text.replace("—", ", ").replace("–", "-")
    text = re.sub(r"\s+", " ", text).strip()
    if not re.search(r"[a-z0-9]", text):
        return ""
    if text and text[-1].isalnum():
        text += "."
    return text

def ensure_dir(path):
    Path(path).mkdir(parents=True, exist_ok=True)

def ffmpeg_convert(in_path: str, out_path: str) -> bool:
    """Convert audio using ffmpeg. Returns True on success."""
    try:
        cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", in_path, out_path]
        subprocess.run(cmd, check=True)
        return True
    except Exception:
        return False

# ---------- main ----------
def main():
    """
    Main function to load config and generate all audio files.
    """
    # --- Load Configuration from JSON ---
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            config = json.load(f)
    except FileNotFoundError:
        raise SystemExit(f"[!] Configuration file not found: {CONFIG_FILE}")
    except json.JSONDecodeError:
        raise SystemExit(f"[!] Failed to parse JSON from: {CONFIG_FILE}. Please check for syntax errors.")

    # --- Get settings from config ---
    model_name = config.get("model_name", "tts_models/en/vctk/vits")
    speaker_id = config.get("speaker_id", "p225")
    output_dir = config.get("output_dir", "./tmp/audio")
    narration_file = config.get("narration_file", "./tmp/narration.json")
    output_format = config.get("output_format", "mp3")
    use_gpu = config.get("use_gpu", True)

    ensure_dir(output_dir)

    # --- Load narrations ---
    try:
        with open(narration_file, "r", encoding="utf-8") as f:
            narrations = json.load(f)
    except FileNotFoundError:
        raise SystemExit(f"[!] Narration file not found: {narration_file}")

    if not isinstance(narrations, list):
        raise SystemExit(f"{narration_file} must contain a JSON list of entries.")

    # --- Init TTS (coqui) ---
    print(f"Loading model: {model_name} (gpu={use_gpu}) - this may take a moment...")
    tts = None
    gpu_enabled = use_gpu
    try:
        tts = TTS(model_name=model_name, gpu=gpu_enabled, progress_bar=False)
    except Exception:
        print("Failed to init with gpu=True, trying cpu fallback...")
        traceback.print_exc()
        tts = TTS(model_name=model_name, gpu=False, progress_bar=False)
        gpu_enabled = False

    import torch
    print("torch:", torch.__version__, "cuda available:", torch.cuda.is_available())
    if gpu_enabled and torch.cuda.is_available():
        try:
            print("device:", torch.cuda.get_device_name(0))
        except Exception as e:
            print(f"Could not get device name: {e}")

    print(f"\n[+] Generating {len(narrations)} files to {output_dir} (format={output_format})\n")

    for idx, entry in enumerate(narrations, start=1):
        image_name = entry.get("image", f"output_{idx}")
        narration = clean_text(entry.get("narration", ""))

        if not narration:
            print(f"[{idx}/{len(narrations)}] Skipping {image_name} — empty/invalid text.")
            continue

        base = Path(image_name).stem
        out_path = Path(output_dir) / f"{base}.{output_format}"

        print(f"[{idx}/{len(narrations)}] {base} -> {out_path.name}")

        tmp_wav = Path(output_dir) / f"{base}.wav"
        try:
            tts.tts_to_file(text=narration, speaker=speaker_id, file_path=str(tmp_wav))
            
            if output_format.lower() == "mp3":
                converted = ffmpeg_convert(str(tmp_wav), str(out_path))
                if converted:
                    tmp_wav.unlink(missing_ok=True)
                    print("    ✔ saved:", out_path)
                else:
                    print("    ✖ ffmpeg conversion failed; keeping wav:", tmp_wav)
            else:
                print("    ✔ saved:", tmp_wav)

        except Exception as e:
            print(f"    ✖ Failed to generate audio for {base} : {e}")
            traceback.print_exc()

    print("\n[+] Done.")

if __name__ == "__main__":
    main()