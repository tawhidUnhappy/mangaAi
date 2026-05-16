#!/usr/bin/env python3
import subprocess
import os
import shutil
import sys
from pathlib import Path

INCREMENT_SCRIPT = "./increment_chapter.py"
NARRATION_PATH = Path("./tmp/narration.json")
TMP_DIR = Path("./tmp")

def run_script(cmd):
    """Run a command and stop the whole controller if it fails."""
    try:
        # shell=True keeps the invocation simple (mirrors your prior setup).
        subprocess.run(cmd, shell=True, check=True)
    except subprocess.CalledProcessError:
        print(f"\n❌ Script failed: {cmd}")
        sys.exit(1)  # Stop everything so you can fix the problem

def clear_console():
    """Clear the terminal screen."""
    if os.name == "nt":
        subprocess.run("cls", shell=True)
    else:
        subprocess.run("clear", shell=True)

def ensure_empty_narration():
    """Ensure ./tmp exists and create an empty narration.json if missing."""
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    if not NARRATION_PATH.exists():
        NARRATION_PATH.touch()
        print(f"✅ Created empty narration file: {NARRATION_PATH}")
    else:
        print(f"ℹ️ Narration file already exists: {NARRATION_PATH}")

def delete_tmp_dir():
    """Delete ./tmp directory. Return True on success, False on failure."""
    if not TMP_DIR.exists():
        print("ℹ️ ./tmp does not exist; nothing to delete.")
        return True
    try:
        shutil.rmtree(TMP_DIR)
        if not TMP_DIR.exists():
            print("🗑️ Deleted ./tmp")
            return True
        else:
            print("❌ ./tmp still exists after attempted deletion.")
            return False
    except Exception as e:
        print(f"❌ Failed to delete ./tmp: {e}")
        return False

def try_increment(config_path="./config.json"):
    """
    Call increment_chapter.py to increment chapter_num.
    Use the same Python interpreter (sys.executable) to avoid 'python' vs 'python3' issues.
    Returns True on success, False otherwise.
    """
    if not os.path.exists(INCREMENT_SCRIPT):
        print(f"❌ Increment script not found at {INCREMENT_SCRIPT}. Skipping increment.")
        return False

    print(f"▶ Running increment script: {INCREMENT_SCRIPT}")
    try:
        proc = subprocess.run([sys.executable, INCREMENT_SCRIPT, "--config", config_path])
    except Exception as e:
        print(f"❌ Failed to invoke {INCREMENT_SCRIPT}: {e}")
        return False

    if proc.returncode == 0:
        print("✅ chapter_num incremented successfully.")
        return True
    else:
        print(f"❌ {INCREMENT_SCRIPT} exited with code {proc.returncode}. Config was not updated.")
        return False

def main():
    try:
        while True:
            # Step 1: Ask user to edit config.json (chapter + url)
            input("👉 Edit './config.json' chapter number and url, then press Enter to continue...")

            # Step 2: Run run_1.py
            print("▶ Running run_1.py ...")
            run_script("python ./run_1.py")

            # Step 3: Ensure ./tmp and ./tmp/narration.json exist
            ensure_empty_narration()

            # Step 4: Wait for user to edit narration.json
            input("👉 Edit './tmp/narration.json', then press Enter to continue...")

            # Step 5: Run run_2.py
            print("▶ Running run_2.py ...")
            run_script("python ./run_2.py")

            # Step 6: Run upload_youtube.py
            print("▶ Running upload_youtube.py ...")
            run_script("python ./upload_youtube.py")

            # Step 7: Ask user to press Enter to perform cleanup & increment
            input("👉 Press Enter to clean up (this will delete ./tmp) and attempt to increment chapter...")

            # Step 8: Delete ./tmp
            deleted = delete_tmp_dir()

            # Step 9: If deletion succeeded, attempt to run increment script
            if deleted:
                success = try_increment(config_path="./config.json")
                if not success:
                    print("⚠️ Increment failed or was skipped. Please check increment_chapter.py and config.json.")
            else:
                print("❌ Cleanup did not complete successfully; not attempting to increment chapter_num. Fix the problem and re-run.")

            # Step 10: Clear console and loop
            clear_console()
            print("🔄 Looping back to step 1...\n")

    except KeyboardInterrupt:
        print("\n👋 Exiting by user request.")
        sys.exit(0)

if __name__ == "__main__":
    main()
