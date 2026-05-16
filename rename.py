import os
import sys

# ==== Configuration ====
FOLDER_PATH = "./tmp/cropped_panels"

# Get prefix from command line
if len(sys.argv) < 2:
    print("Usage: python rename.py <prefix>")
    print("Example: python rename.py chapter3")
    exit()

PREFIX = sys.argv[1]

# ==== Rename Logic ====
if not os.path.isdir(FOLDER_PATH):
    print(f"Folder not found: {FOLDER_PATH}")
    exit()

for filename in os.listdir(FOLDER_PATH):
    if filename.lower().endswith(('.jpg', '.jpeg', '.png', '.webp')):
        old_path = os.path.join(FOLDER_PATH, filename)
        new_name = f"{PREFIX}_{filename}"
        new_path = os.path.join(FOLDER_PATH, new_name)

        # Avoid overwriting files
        if os.path.exists(new_path):
            print(f"Skipping (already exists): {new_name}")
            continue

        os.rename(old_path, new_path)
        print(f"Renamed: {filename} -> {new_name}")

print("Renaming completed.")
