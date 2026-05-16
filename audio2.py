#!/usr/bin/env python3
import os
import json
import asyncio
import re
import unicodedata
import edge_tts
import string
import traceback

# ---------- CONFIG ----------
VOICE = "en-US-GuyNeural"
OUTPUT_DIR = "./tmp/audio"
NARRATION_FILE = "./tmp/narration.json"

os.makedirs(OUTPUT_DIR, exist_ok=True)


def clean_text(text: str) -> str:
    """
    Normalize and sanitize text for TTS:
    - lowercase everything
    - normalize unicode
    - remove non-printable/control characters
    - replace profanity/asterisks
    - collapse whitespace
    - add a period if missing
    """
    if not isinstance(text, str):
        return ""
    text = text.lower()
    text = unicodedata.normalize("NFC", text)

    # Remove non-printable characters (but keep whitespace)
    text = "".join(ch for ch in text if ch in string.printable or ch.isspace())

    # Replace profanity (edge tts blocks these)
    text = re.sub(r"s\*+\w*", "censored", text)
    text = re.sub(r"f\*+\w*", "censored", text)

    # Replace ellipses with a pause indicator (simple)
    text = text.replace("...", ". ").replace("…", ". ")

    # Replace fancy punctuation
    text = text.replace("’", "'").replace("“", '"').replace("”", '"')
    text = text.replace("—", ", ").replace("–", "-")

    # Collapse extra spaces/newlines
    text = re.sub(r"\s+", " ", text).strip()

    # If text is just punctuation, return empty
    if not re.search(r"[a-z0-9]", text):
        return ""

    # Add period if ending with alphanumeric
    if text and text[-1].isalnum():
        text += "."

    return text


async def generate_and_save_mp3(text: str, voice: str, out_mp3_path: str):
    """
    Use edge-tts to generate MP3 and save directly to out_mp3_path.
    This avoids loading/rewriting the file and is much faster.
    """
    try:
        communicate = edge_tts.Communicate(text, voice, rate="+0%")
        # edge-tts will infer format from filename extension; save directly to final path
        await communicate.save(out_mp3_path)
    except Exception as e:
        # surface the exception to caller
        raise


async def main():
    if not os.path.exists(NARRATION_FILE):
        print(f"[!] Narration file not found: {NARRATION_FILE}")
        return

    with open(NARRATION_FILE, "r", encoding="utf-8") as f:
        try:
            narrations = json.load(f)
        except Exception as e:
            print(f"[!] Failed to parse narration file: {e}")
            return

    print(f"[+] Found {len(narrations)} narration entries.")

    for idx, entry in enumerate(narrations, start=1):
        image_name = entry.get("image", f"output_{idx}")
        narration = clean_text(entry.get("narration", ""))

        if len(narration) < 2:
            print(f"[!] Skipping {image_name} — empty or invalid narration.")
            continue

        base_name = os.path.splitext(os.path.basename(image_name))[0]
        output_path = os.path.join(OUTPUT_DIR, f"{base_name}.mp3")

        print(f"[{idx}/{len(narrations)}] Generating audio for: {image_name}")

        try:
            await generate_and_save_mp3(narration, VOICE, output_path)
            print(f"    ✔ Saved MP3: {output_path}")
        except Exception as e:
            print(f"    [✖] Failed to generate {image_name}: {e}")
            traceback.print_exc()

    print("\n[+] Audio generation complete.")


if __name__ == "__main__":
    asyncio.run(main())
