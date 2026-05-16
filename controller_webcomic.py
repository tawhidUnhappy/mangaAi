import subprocess
import os
import shutil
import sys

def run_script(cmd):
    """Run a script and stop if it fails."""
    try:
        result = subprocess.run(cmd, shell=True, check=True)
    except subprocess.CalledProcessError:
        print(f"\n❌ Script failed: {cmd}")
        sys.exit(1)  # Stop everything
    return result

def clear_console():
    """Clear the terminal screen."""
    if os.name == "nt":
        subprocess.run("cls", shell=True)
    else:
        subprocess.run("clear", shell=True)

def main():
    while True:
        # Step 1: User edits run_1.py chapter number
        input("👉 Edit './Wrun_1.py' chapter number, then press Enter to continue...")

        # Step 2: Run run_1.py
        print("▶ Running run_1.py ...")
        run_script("python ./Wrun_1.py")

        # Step 3: Create empty narration.json
        os.makedirs("./tmp", exist_ok=True)
        narration_file = "./tmp/narration.json"
        if not os.path.exists(narration_file):
            open(narration_file, "w", encoding="utf-8").close()
        print(f"✅ Empty narration.json created at {narration_file}")

        # Step 4: Wait for user to edit narration.json
        input("👉 Edit './tmp/narration.json', then press Enter to continue...")

        # Step 5: Run run_2.py
        print("▶ Running run_2.py ...")
        run_script("python ./run_2.py")

        # Step 6: Wait for Enter before cleanup
        input("👉 Press Enter to clean up and start over...")

        # Step 7: Delete ./tmp
        if os.path.exists("./tmp"):
            shutil.rmtree("./tmp")
            print("🗑️ Deleted ./tmp")

        # Step 8: Clear console before next loop
        clear_console()
        print("🔄 Looping back to step 1...\n")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n👋 Exiting by user request.")
        sys.exit(0)
