#!/usr/bin/env python3
"""
manga_ui_automate.py

Automates the sequence you described using absolute screen coordinates (works across dual monitors).

This updated version makes mouse movements more human-like by:
 - calculating movement duration based on distance
 - adding small random variation to duration
 - using PyAutoGUI tweening for smoother motion
 - applying tiny post-move micro-jitters to mimic human hand adjustments
 - randomizing small delays before clicks and between actions

Additionally: ADDED an "auto-scroll" behavior (middle-click auto-scroll) that runs
just before the script clicks the Copy button. The autoscroll sequence will:
  - move to an "anchor" position and middle-click to enable auto-scroll
  - move to a "bottom" position so the page scrolls down automatically
  - wait a configurable duration (default 60s)
  - middle-click again to disable auto-scroll

Usage:
  1) Install dependencies: pip install pyautogui pyperclip
  2) Edit coordinates below if you want to change them.
  3) Run: python manga_ui_automate.py

Notes:
 - This script will move your mouse and send keyboard events. Keep a failsafe by moving the mouse to the top-left corner to abort (PyAutoGUI failsafe).
 - Be sure the target UI is visible and not obstructed by other windows.
 - The script will wait 5 minutes after opening files and 10 minutes after running before attempting to copy results — those waits match your requested steps.

"""

import time
import os
import sys
import random
import math
from pathlib import Path

try:
    import pyautogui
except Exception as e:
    print("pyautogui is required. Install with: pip install pyautogui")
    raise

try:
    import pyperclip
except Exception:
    print("pyperclip is required. Install with: pip install pyperclip")
    raise

# --- CONFIG: absolute coordinates (set from your recorded values) ---
COORDS = {
    "txt_box": (1242, 995),
    "add_plus": (1753, 980),
    "add_files": (1788, 817),
    "first_image": (1184, 179),
    "open_button": (1745, 496),
    "run_button": (1824, 981),
    # auto-scroll anchor (where you middle-click to enable auto-scroll)
    # and auto-scroll bottom (where you move so the page scrolls to bottom)
    # Defaults taken from your transcript — adjust if needed.
    "autoscroll_anchor": (1882, 172),
    "autoscroll_bottom": (1883, 927),
    "copy_button": (1802, 165),
    
}

# Where to save the clipboard result
OUTPUT_PATH = Path("./tmp/narration.json")
OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)

# The long prompt you provided. This will be pasted into the text-box.
# Read the entire text file into a string
with open("prompt.txt", "r", encoding="utf-8") as f:
    PROMPT = f.read()

# Safety: enable PyAutoGUI failsafe
pyautogui.FAILSAFE = True
# keep a small global pause but individual functions add randomness
pyautogui.PAUSE = 0.12

# Humanization parameters (tweak these to make movement faster/slower)
HUMANIZE = True
HUMAN_BASE_DURATION = 0.25   # minimum base seconds for any movement
HUMAN_DISTANCE_SCALE = 0.0015  # seconds per pixel of distance
HUMAN_DURATION_VARIATION = 0.35  # fraction of randomness to apply to duration
HUMAN_JITTER_MAX = 3  # pixels of micro-jitter after move


# small helper functions

def info(msg):
    print(f"[INFO] {msg}")


def _human_duration_for_dist(dist):
    """Return a duration (seconds) based on distance with randomness."""
    base = HUMAN_BASE_DURATION + dist * HUMAN_DISTANCE_SCALE
    # add gaussian randomness (mean 0, sd proportional to base)
    variation = base * HUMAN_DURATION_VARIATION
    dur = random.gauss(base, variation)
    # ensure reasonable bounds
    dur = max(0.05, dur)
    return dur


def human_move_to(x, y):
    """Move the mouse to (x,y) using a human-like duration and tiny jitters."""
    if not HUMANIZE:
        pyautogui.moveTo(x, y, duration=0.25)
        return

    cx, cy = pyautogui.position()
    dx = x - cx
    dy = y - cy
    dist = math.hypot(dx, dy)

    duration = _human_duration_for_dist(dist)
    # add small random tweak
    duration *= random.uniform(0.85, 1.25)

    # choose a tween for smoother motion
    try:
        tween = random.choice([pyautogui.easeInOutQuad, pyautogui.easeInOutCubic, pyautogui.easeInOutSine])
    except Exception:
        # fall back if tween not available
        tween = None

    if tween:
        pyautogui.moveTo(x, y, duration=duration, tween=tween)
    else:
        pyautogui.moveTo(x, y, duration=duration)

    # micro-jitter to mimic human adjustment
    for _ in range(random.randint(0, 2)):
        jx = random.randint(-HUMAN_JITTER_MAX, HUMAN_JITTER_MAX)
        jy = random.randint(-HUMAN_JITTER_MAX, HUMAN_JITTER_MAX)
        jd = random.uniform(0.03, 0.12)
        pyautogui.moveRel(jx, jy, duration=jd)


def click(name, coords=None, clicks=1, move_duration=0.3):
    """Move then click (with humanized movement and randomized small delays)."""
    if coords is None:
        coords = COORDS[name]
    x, y = coords
    info(f"Clicking {name} at ({x}, {y})")

    # human move
    human_move_to(x, y)

    # small natural pause before click
    pre_click = random.uniform(0.06, 0.22)
    time.sleep(pre_click)

    # click with a little randomness in the interval
    interval = random.uniform(0.08, 0.18)
    pyautogui.click(clicks=clicks, interval=interval)

    # small post-click pause
    post_click = random.uniform(0.08, 0.25)
    time.sleep(post_click)


def perform_autoscroll(anchor_coords, bottom_coords, hold_seconds=60):
    """Perform the middle-click auto-scroll sequence.

    anchor_coords: where to middle-click to enable auto-scroll
    bottom_coords: where to move so the page scrolls to bottom
    hold_seconds: how long to stay at bottom while auto-scrolling
    """
    info("move to a position to auto-scroll")
    human_move_to(*anchor_coords)
    time.sleep(random.uniform(0.12, 0.25))

    info("click mouse auto scroll button")
    # middle click to enable auto-scroll
    pyautogui.click(button='middle')
    time.sleep(random.uniform(0.12, 0.35))

    info("move to bottom so it auto scroll to bottom")
    human_move_to(*bottom_coords)
    time.sleep(random.uniform(0.12, 0.25))

    info(f"stay there for {hold_seconds} seconds")
    time.sleep(hold_seconds)

    info("click mouse auto scroll button to off it")
    # middle click again to disable auto-scroll
    pyautogui.click(button='middle')
    time.sleep(random.uniform(0.12, 0.25))


def main():
    info("Starting automation in 5 seconds. Move mouse to top-left to abort.")
    for i in range(5, 0, -1):
        print(i, end="... ", flush=True)
        time.sleep(1)
    print()

    try:
        # 1) Click the text box and paste the prompt
        click('txt_box')
        info("Copying prompt to clipboard and pasting...")
        pyperclip.copy(PROMPT)
        pyautogui.hotkey('ctrl', 'v')
        time.sleep(random.uniform(0.35, 0.9))

        # 2) Click add +
        click('add_plus')

        # 3) Click add files
        click('add_files')

        # 4) Click the first image (cropped panels filename first image)
        click('first_image')

        # 5) Select all (Ctrl+A)
        info('Selecting all (Ctrl+A)')
        pyautogui.hotkey('ctrl', 'a')
        time.sleep(random.uniform(0.25, 0.6))

        # 6) Click open button
        click('open_button')

        # 7) Wait 5 minutes (your requested wait)
        wait_seconds = 5 * 60
        info(f"Waiting {wait_seconds} seconds for file-processing to complete...")
        time.sleep(wait_seconds)

        # 8) Click run button
        click('run_button')

        # 9) Wait 10 minutes (your requested wait)
        wait_seconds = 10 * 60
        info(f"Waiting {wait_seconds} seconds for the run to finish...")
        time.sleep(wait_seconds)

        # --- NEW: perform auto-scroll sequence before clicking copy ---
        try:
            anchor = COORDS.get('autoscroll_anchor')
            bottom = COORDS.get('autoscroll_bottom')
            if anchor and bottom:
                # you can change the hold_seconds value here if you want shorter/longer
                perform_autoscroll(anchor, bottom, hold_seconds=60)
            else:
                info('Autoscroll coordinates not configured; skipping autoscroll step.')
        except Exception as e:
            # don't fail the whole script for autoscroll; just log and continue
            print(f"[WARN] Autoscroll sequence failed: {e}")

        # 10) Click copy button
        click('copy_button')

        # 11) Give a short moment for clipboard to populate
        time.sleep(1.0)

        info('Reading clipboard and saving to file...')
        clipboard_text = pyperclip.paste()

        if not clipboard_text:
            info('Warning: clipboard is empty. Saving empty file.')
        # Save raw clipboard contents to the output file
        with OUTPUT_PATH.open('w', encoding='utf-8') as f:
            f.write(clipboard_text)

        info(f"Saved clipboard contents to: {OUTPUT_PATH.resolve()}")

        # --- NEW: clear the clipboard after saving the file ---
        try:
            pyperclip.copy('')
            info('Clipboard cleared')
        except Exception as e:
            print(f"[WARN] Failed to clear clipboard: {e}")

    except pyautogui.FailSafeException:
        print('''
[ABORT] Failsafe triggered (mouse moved to top-left). Exiting.''')
        sys.exit(1)
    except Exception as e:
        print(f"[ERROR] {e}")
        # Try to save whatever is in the clipboard
        try:
            clipboard_text = pyperclip.paste()
            with OUTPUT_PATH.open('w', encoding='utf-8') as f:
                f.write(clipboard_text or "")
            info(f"Saved clipboard contents to: {OUTPUT_PATH.resolve()} (may be partial)")
            # clear clipboard even in the error path
            try:
                pyperclip.copy('')
                info('Clipboard cleared (after error)')
            except Exception as e2:
                print(f"[WARN] Failed to clear clipboard after error: {e2}")
        except Exception:
            pass
        raise


if __name__ == '__main__':
    main()
