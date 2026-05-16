#!/usr/bin/env python3
"""
controller.py (ai.py) - updated

Behavior (changes):
 - Only run_1.py uses retry logic (a retry-cycle of N attempts, and if that cycle
   fails it waits `error_wait` seconds then retries the cycle indefinitely;
   episodes cannot be skipped).
 - All other steps (manga_ui_automate.py, run_2.py, upload_youtube.py) are
   executed exactly once per attempt. If any of those fail, ./tmp is deleted and
   the pipeline restarts the episode from run_1.py (no retries for those steps).
 - This ensures we do not skip episodes but we keep run_1.py's robust retry behavior.

Config keys used:
 - total_episodes (required)
 - chapter_num (optional, default 0) -> used to compute how many episodes to run
 - retry_attempts (default 3)         -> used only for run_1.py attempts per cycle
 - retry_delay_seconds (default 5)    -> used only for run_1.py between attempts
 - error_wait (default 60)            -> used when run_1.py's attempt-cycle fails
"""

import json
import subprocess
import sys
import time
import os
import shutil
from pathlib import Path
from tempfile import NamedTemporaryFile

CONFIG_PATH = Path("./config.json")
TMP_DIR = Path("./tmp")
NARRATION_FILE = TMP_DIR / "narration.json"
INCREMENT_SCRIPT = Path("./increment_chapter.py")


def load_config():
    if not CONFIG_PATH.exists():
        print(f"[ERROR] Missing config file: {CONFIG_PATH.resolve()}")
        print("Create a config.json with at least {\"total_episodes\": <number>} and try again.")
        sys.exit(2)
    try:
        with CONFIG_PATH.open("r", encoding="utf-8") as f:
            cfg = json.load(f)
    except Exception as e:
        print(f"[ERROR] Failed to load config.json: {e}")
        sys.exit(2)

    if "total_episodes" not in cfg:
        print("[ERROR] config.json must contain 'total_episodes'")
        sys.exit(2)

    # sanitize / defaults
    cfg.setdefault("chapter_num", 0)
    cfg.setdefault("retry_attempts", 3)
    cfg.setdefault("retry_delay_seconds", 5)
    cfg.setdefault("error_wait", 60)

    # coerce numeric values to ints (with safe fallback)
    try:
        cfg["total_episodes"] = int(cfg["total_episodes"])
    except Exception:
        print("[ERROR] 'total_episodes' must be an integer in config.json")
        sys.exit(2)

    try:
        cfg["chapter_num"] = int(cfg.get("chapter_num", 0))
    except Exception:
        print("[ERROR] 'chapter_num' in config.json must be an integer if present")
        sys.exit(2)

    try:
        cfg["retry_attempts"] = int(cfg.get("retry_attempts", 3))
    except Exception:
        cfg["retry_attempts"] = 3
    try:
        cfg["retry_delay_seconds"] = int(cfg.get("retry_delay_seconds", 5))
    except Exception:
        cfg["retry_delay_seconds"] = 5
    try:
        cfg["error_wait"] = int(cfg.get("error_wait", 60))
    except Exception:
        cfg["error_wait"] = 60

    return cfg


def run_with_retries(cmd, retries=3, delay=5, cwd=None, clear_tmp_on_retry=True):
    """Run a shell command with retry logic. Used only for run_1.py.

    If clear_tmp_on_retry is True then clear_tmp() will be called before each retry attempt
    (only when an attempt fails and another retry will be performed).

    Returns True on success, False on final failure.
    """
    attempt = 0
    while True:
        attempt += 1
        try:
            print(f"▶ Running (attempt {attempt}/{retries}): {cmd}")
            if isinstance(cmd, str) and cmd.strip().startswith("python "):
                parts = cmd.strip().split()
                parts[0] = sys.executable
                proc = subprocess.run(parts, check=True, cwd=cwd)
            else:
                proc = subprocess.run(cmd, shell=isinstance(cmd, str), check=True, cwd=cwd)
            print(f"✅ Success: {cmd}")
            return True
        except subprocess.CalledProcessError as e:
            print(f"[ERROR] Command failed (attempt {attempt}): {cmd}")
            print(f"         returncode={getattr(e, 'returncode', 'unknown')}")
            if attempt >= retries:
                print(f"[ERROR] Reached max retries ({retries}) for: {cmd}")
                return False
            else:
                if clear_tmp_on_retry:
                    print("[INFO] Clearing ./tmp before next retry attempt...")
                    try:
                        clear_tmp()
                    except Exception as e2:
                        print(f"[WARN] Exception while clearing tmp before retry: {e2}")
                print(f"[INFO] Retrying in {delay} seconds...")
                time.sleep(delay)
        except KeyboardInterrupt:
            print("[ABORT] KeyboardInterrupt received. Exiting.")
            sys.exit(1)
        except Exception as e:
            print(f"[ERROR] Unexpected exception running command: {e}")
            if attempt >= retries:
                return False
            time.sleep(delay)


def run_once(cmd, cwd=None):
    """Run a command exactly once. Returns True on exit-code 0, False otherwise."""
    try:
        print(f"▶ Running once: {cmd}")
        if isinstance(cmd, str) and cmd.strip().startswith("python "):
            parts = cmd.strip().split()
            parts[0] = sys.executable
            proc = subprocess.run(parts, check=False, cwd=cwd)
        else:
            proc = subprocess.run(cmd, shell=isinstance(cmd, str), check=False, cwd=cwd)
        if proc.returncode == 0:
            print(f"✅ Success: {cmd}")
            return True
        else:
            print(f"[ERROR] Command exited with code {proc.returncode}: {cmd}")
            return False
    except KeyboardInterrupt:
        print("[ABORT] KeyboardInterrupt received. Exiting.")
        sys.exit(1)
    except Exception as e:
        print(f"[ERROR] Unexpected exception running command once: {e}")
        return False


def ensure_tmp_and_empty_narration():
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    with NARRATION_FILE.open("w", encoding="utf-8") as f:
        f.write("")
    print(f"✅ Ensured empty narration file at: {NARRATION_FILE.resolve()}")


def wait_for_narration_nonempty(timeout_seconds=600, poll_interval=5):
    started = time.time()
    while True:
        if NARRATION_FILE.exists() and NARRATION_FILE.stat().st_size > 0:
            print(f"✅ narration file populated: {NARRATION_FILE.resolve()}")
            return True
        elapsed = time.time() - started
        if elapsed >= timeout_seconds:
            print(f"[WARN] wait_for_narration_nonempty timed out after {timeout_seconds} seconds")
            return False
        print(f"[INFO] Waiting for narration to be populated... ({int(elapsed)}s elapsed)")
        time.sleep(poll_interval)


def clear_tmp():
    if TMP_DIR.exists():
        try:
            shutil.rmtree(TMP_DIR)
            if not TMP_DIR.exists():
                print(f"🗑️ Deleted {TMP_DIR}")
                return True
            else:
                print(f"[WARN] {TMP_DIR} still exists after attempted deletion.")
                return False
        except Exception as e:
            print(f"[WARN] Failed to delete {TMP_DIR}: {e}")
            return False
    else:
        print(f"ℹ️ {TMP_DIR} does not exist (treated as already cleaned).")
        return True


def atomic_write_json(path: Path, data: dict) -> bool:
    dirpath = path.parent or Path(".")
    tmpname = None
    try:
        with NamedTemporaryFile("w", dir=str(dirpath), delete=False, encoding="utf-8") as tf:
            json.dump(data, tf, indent=2, ensure_ascii=False)
            tmpname = Path(tf.name)
        os.replace(str(tmpname), str(path))
        return True
    except Exception as e:
        print(f"[ERROR] Failed to atomically write {path}: {e}")
        try:
            if tmpname and tmpname.exists():
                tmpname.unlink()
        except Exception:
            pass
        return False


def increment_chapter_inline(config_path: Path) -> bool:
    if not config_path.exists():
        print(f"[ERROR] Config not found at {config_path}")
        return False
    try:
        with config_path.open("r", encoding="utf-8") as f:
            cfg = json.load(f)
    except Exception as e:
        print(f"[ERROR] Could not read config.json for increment: {e}")
        return False

    if "chapter_num" not in cfg:
        print(f"[WARN] 'chapter_num' not present in {config_path}; cannot increment.")
        return False

    try:
        cfg["chapter_num"] = int(cfg["chapter_num"]) + 1
    except Exception as e:
        print(f"[ERROR] 'chapter_num' is not an int in {config_path}: {e}")
        return False

    ok = atomic_write_json(config_path, cfg)
    if ok:
        print(f"✅ Incremented chapter_num to {cfg['chapter_num']} in {config_path}")
    else:
        print(f"[ERROR] Failed to write updated config back to {config_path}")
    return ok


def try_increment_chapter(config_path: Path) -> bool:
    if INCREMENT_SCRIPT.exists():
        print(f"▶ Calling external increment script: {INCREMENT_SCRIPT}")
        try:
            proc = subprocess.run([sys.executable, str(INCREMENT_SCRIPT), "--config", str(config_path)])
            if proc.returncode == 0:
                print("✅ External increment script succeeded.")
                return True
            else:
                print(f"[WARN] External increment script exited with code {proc.returncode}. Falling back to inline increment.")
        except Exception as e:
            print(f"[WARN] Failed to invoke external increment script: {e}. Falling back to inline increment.")

    return increment_chapter_inline(config_path)


def main():
    # STARTUP: If ./tmp exists at script start, remove it so we begin fresh.
    try:
        if TMP_DIR.exists():
            print(f"[INFO] Detected existing {TMP_DIR} at startup. Removing to start fresh...")
            if not clear_tmp():
                print(f"[WARN] Could not fully remove {TMP_DIR} at startup; continuing but this may cause unexpected behaviour.")
        else:
            print(f"[INFO] No existing {TMP_DIR} detected at startup; starting fresh.")
    except Exception as e:
        print(f"[WARN] Exception while checking/removing {TMP_DIR} at startup: {e}")

    cfg = load_config()
    total = int(cfg["total_episodes"])  # integer
    current_chapter = int(cfg.get("chapter_num", 0))

    # compute remaining episodes to run using total - (chapter_num - 1) as requested
    remaining = total - (current_chapter - 1)

    if remaining <= 0:
        print(f"[INFO] Nothing to do: total_episodes ({total}) <= chapter_num ({current_chapter}). Exiting.")
        return

    retries = int(cfg.get("retry_attempts", 3))
    delay = int(cfg.get("retry_delay_seconds", 5))
    error_wait = int(cfg.get("error_wait", 60))

    print(f"[INFO] Starting pipeline to process {remaining} episode(s) (from chapter {current_chapter + 1} to {total}). run_1 retries-per-cycle={retries}, delay={delay}s")

    # We compute the number of loops once (total - (starting chapter_num - 1)). Each successful
    # episode will attempt to increment chapter_num in config.json. The loop count is fixed
    # so if external changes are made to chapter_num mid-run it will not affect how many
    # iterations this run will perform.
    for i in range(remaining):
        ep = current_chapter + i
        print("\n" + "#" * 50)
        print(f"[INFO] Episode {ep}/{total} - START")

        # Outer per-episode loop: only break when episode finished successfully.
        while True:
            # 1) run run_1.py (special infinite-retry cycle of retry-cycles)
            while True:
                ok = run_with_retries(f"python ./run_1.py", retries=retries, delay=delay, clear_tmp_on_retry=True)
                if ok:
                    break
                # run_1.py's attempt-cycle failed; wait error_wait and then retry the cycle
                print(f"[ERROR] run_1.py failed after {retries} attempts. Will wait {error_wait}s and then retry (episodes cannot be skipped).")
                try:
                    for remaining_wait in range(error_wait, 0, -1):
                        print(f"  Waiting to retry run_1.py... {remaining_wait}s remaining", end="\r", flush=True)
                        time.sleep(1)
                    print()
                except KeyboardInterrupt:
                    print("[ABORT] Interrupted while waiting to retry run_1.py. Exiting.")
                    sys.exit(1)

                # NEW: after waiting, clear ./tmp so the next retry cycle starts fresh for the same episode
                print("[INFO] Clearing ./tmp before retrying run_1.py after wait...")
                try:
                    clear_tmp()
                except Exception as e:
                    print(f"[WARN] Failed to clear ./tmp after wait: {e}")
                # loop continues to retry run_1.py's retry-cycle

            # 2) ensure empty narration file
            ensure_tmp_and_empty_narration()

            # 3) run manga_ui_automate.py exactly once
            if not run_once(f"python ./manga_ui_automate.py"):
                print(f"[ERROR] manga_ui_automate.py failed. Clearing ./tmp and restarting episode from run_1.py.")
                clear_tmp()
                continue  # restart episode from run_1.py

            # 3b) verify narration file is non-empty; if empty -> treat as failure and restart
            if not wait_for_narration_nonempty(timeout_seconds=60, poll_interval=5):
                print(f"[ERROR] narration.json not produced after manga_ui_automate.py. Clearing ./tmp and restarting episode from run_1.py.")
                clear_tmp()
                continue

            # 4) run run_2.py exactly once
            if not run_once(f"python ./run_2.py"):
                print(f"[ERROR] run_2.py failed. Clearing ./tmp and restarting episode from run_1.py.")
                clear_tmp()
                continue

            # 5) run upload_youtube.py exactly once
            # if not run_once(f"python ./upload_youtube.py"):
            #     print(f"[ERROR] upload_youtube.py failed. Clearing ./tmp and restarting episode from run_1.py.")
            #     clear_tmp()
            #     continue

            # Episode finished successfully — cleanup and attempt increment
            print(f"[INFO] Episode {ep}/{total} completed successfully. Attempting cleanup and increment...")

            deleted_ok = clear_tmp()

            if deleted_ok:
                increment_ok = try_increment_chapter(CONFIG_PATH)
                if not increment_ok:
                    print("[WARN] Chapter increment failed or skipped. Please inspect config.json or increment_chapter.py manually.")
            else:
                print("[WARN] Cleanup failed; not attempting to increment chapter_num. Fix the problem and retry.")

            # Break out of the per-episode while loop to proceed to the next episode
            break

    print("[INFO] All requested episodes processed. Exiting.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("[ABORT] User requested exit (KeyboardInterrupt). Exiting.")
        sys.exit(0)
