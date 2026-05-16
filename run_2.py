import subprocess
import os

# --- CONFIG ---
webtoon_url = ""
python_cmd = "python"  # currently active Python/Conda env
# -------------


# --- COMMANDS ---
commands = [
    # Follow-up processing scripts
    f"{python_cmd} ./audio2.py",
    f"{python_cmd} ./generate_video_v4.py",
    f"{python_cmd} ./copy_cropped_panels.py",
    # f"{python_cmd} ./bg.py --volume 0.30",
]

# --- EXECUTE ---
for cmd in commands:
    print(f"\n>>> Running: {cmd}\n")
    process = subprocess.Popen(cmd, shell=True)
    process.communicate()  # wait for command to finish and show logs
    if process.returncode != 0:
        print(f"\nCommand failed: {cmd}\nStopping execution.")
        break
else:
    print("\nAll steps completed successfully!")
