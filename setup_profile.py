import os
import subprocess
import sys

# Path to Chrome executable (change if your Chrome is installed elsewhere)
CHROME_PATH = r"C:\Program Files\Google\Chrome\Application\chrome.exe"

# Local profile directory inside your project folder
PROFILE_PATH = os.path.abspath("./chrome-profile")

def open_chrome_with_profile():
    """Open Chrome using the custom profile."""
    print(f"Opening Chrome with profile at: {PROFILE_PATH}")
    try:
        subprocess.Popen([
            CHROME_PATH,
            f"--user-data-dir={PROFILE_PATH}",
            "--profile-directory=Default",
            "--new-window"
        ])
        print("\nChrome started successfully.")
        print("If this is your first time:")
        print(" → Log in to WebComics.")
        print(" → Accept cookies.")
        print(" → Then close Chrome completely.\n")
    except Exception as e:
        print(f"Error launching Chrome: {e}")
        sys.exit(1)

def main():
    if not os.path.exists(PROFILE_PATH):
        print("Profile does not exist yet. Creating new profile directory...")
        os.makedirs(PROFILE_PATH, exist_ok=True)
        open_chrome_with_profile()
    else:
        print("Profile already exists.")
        print("Opening Chrome with the existing profile...")
        open_chrome_with_profile()

if __name__ == "__main__":
    main()
