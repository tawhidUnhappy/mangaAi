import subprocess
import os

# --- CONFIG ---
chapter_num = 3
webtoon_url = f"https://webcomicsapp.com/view/Dominating-the-Immortal-Cultivation-Realm/{chapter_num + 1}/6369fd2f8c252b181b1dc1dd-Ch-{chapter_num}"
python_cmd = "python"  # currently active Python/Conda env
output_dir = "./tmp/download"
image_format = "jpg"
# -------------


# Ensure output directory exists
os.makedirs(output_dir, exist_ok=True)

# --- COMMANDS ---
commands = [
    # Follow-up processing scripts
    f'{python_cmd} ./WebComics_download.py --url "{webtoon_url}"',
    f"{python_cmd} ./webtoon_gutter_remove.py",
    f"{python_cmd} ./webtoon_ai_crop.py",
    f'{python_cmd} rename.py "chapter{chapter_num}"',
    f'{python_cmd} ./watermark_images.py "./tmp/cropped_panels"',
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
