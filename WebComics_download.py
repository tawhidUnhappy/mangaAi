#!/usr/bin/env python3
"""
Download lazy-loaded images from WebComicsApp-like pages.

Usage:
    python download_chapter.py --url "https://webcomicsapp/.../chapter-123"
"""

import os
import time
import random
import argparse
from urllib.parse import urlparse
import requests
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from webdriver_manager.chrome import ChromeDriverManager

# -----------------
# ARGUMENTS
# -----------------
parser = argparse.ArgumentParser(description="Download manga pages from WebComicsApp like a human.")
parser.add_argument("--url", required=True, help="Chapter URL to download")
parser.add_argument("--profile", default="./chrome-profile", help="Chrome user data dir (keeps login/profile)")
parser.add_argument("--out", default="./tmp/download", help="Base output directory")
parser.add_argument("--initial-wait", type=float, default=6.0, help="Initial page wait (seconds)")
parser.add_argument("--img-wait", type=float, default=10.0, help="Maximum wait for each image to appear (seconds)")
parser.add_argument("--download-retries", type=int, default=3, help="Number of retries when downloading an image")
args = parser.parse_args()

URL = args.url
PROFILE_PATH = os.path.abspath(args.profile)
BASE_SAVE_DIR = os.path.abspath(args.out)

# Save directly into BASE_SAVE_DIR instead of making a chapter subfolder
SAVE_DIR = BASE_SAVE_DIR
os.makedirs(SAVE_DIR, exist_ok=True)

# -----------------
# SELENIUM SETUP
# -----------------
chrome_options = Options()
chrome_options.add_argument(f"--user-data-dir={PROFILE_PATH}")
chrome_options.add_argument("--profile-directory=Default")
chrome_options.add_argument("--start-maximized")
# comment out the next line if you want to see the browser
# chrome_options.add_argument("--headless=new")
chrome_options.add_experimental_option("excludeSwitches", ["enable-logging"])

driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=chrome_options)
print("[INFO] Opening Chrome with saved profile...")
driver.get(URL)

# initial human-like wait for page & JS to populate the read-box placeholders
time.sleep(args.initial_wait + random.uniform(0, 2.5))

# utility: get count of page boxes
def get_total_boxes():
    try:
        return int(driver.execute_script("return document.querySelectorAll('div.read-box').length || 0;"))
    except Exception:
        return 0

# utility: fetch the element for a given data-index (returns WebElement or None)
def get_box_by_index(i):
    try:
        sel = f'div.read-box[data-index="{i}"]'
        return driver.find_element(By.CSS_SELECTOR, sel)
    except Exception:
        return None

# utility: check an <img> element for candidate src values
def extract_img_url(img_el):
    # check many possible lazy attributes
    attrs = ["src", "data-src", "data-original", "data-lazy", "data-actualsrc", "data-lazy-src", "data-ks-lazyload"]
    for a in attrs:
        try:
            val = img_el.get_attribute(a)
            if val and len(val) > 8 and (val.startswith("http") or val.startswith("//")):
                # normalize protocol-relative URLs
                if val.startswith("//"):
                    val = "https:" + val
                return val
        except Exception:
            continue
    return None

# utility: wait until an <img> appears inside the div and returns a valid url or None (timeout)
def wait_for_image_in_box(div_el, timeout=args.img_wait):
    deadline = time.time() + timeout
    last_src = None
    while time.time() < deadline:
        try:
            imgs = div_el.find_elements(By.TAG_NAME, "img")
            for img in imgs:
                src = extract_img_url(img)
                if src:
                    # sometime the element has a tiny placeholder src like data:, skip those
                    if src.startswith("data:"):
                        continue
                    # good URL
                    return src
            # if no img found, try to query children with more specific selector
            try:
                candidate = div_el.find_element(By.CSS_SELECTOR, "img.el-image_inner")
                src = extract_img_url(candidate)
                if src and not src.startswith("data:"):
                    return src
            except Exception:
                pass
        except Exception:
            pass
        # nudge the page a bit to encourage lazy loading (small random scroll)
        try:
            driver.execute_script("arguments[0].scrollIntoView({block: 'center', inline: 'nearest'});", div_el)
        except Exception:
            try:
                driver.execute_script("window.scrollBy(0, 300);")
            except Exception:
                pass
        time.sleep(0.35 + random.random() * 0.25)
    return None

# prepare requests session for faster downloads and retry logic
session = requests.Session()
session.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/115.0 Safari/537.36",
    "Referer": URL
})

def download_with_retries(img_url, outpath, max_retries=args.download_retries):
    attempt = 0
    while attempt < max_retries:
        try:
            with session.get(img_url, stream=True, timeout=20) as r:
                r.raise_for_status()
                # create/overwrite file
                with open(outpath, "wb") as f:
                    for chunk in r.iter_content(chunk_size=8192):
                        if chunk:
                            f.write(chunk)
            return True
        except Exception as e:
            attempt += 1
            wait = 1.0 + attempt * 1.5 + random.random()
            print(f"[WARN] Download failed (attempt {attempt}/{max_retries}) for {img_url}: {e}. Retrying in {wait:.1f}s")
            time.sleep(wait)
    return False

# Get total number of div.read-box placeholders
total = get_total_boxes()
if total == 0:
    print("[WARN] No read-box elements found initially. Will try to scroll and re-evaluate.")
    # try to scroll and re-check a few times
    for _ in range(6):
        driver.execute_script("window.scrollBy(0, window.innerHeight);")
        time.sleep(0.8 + random.random() * 0.6)
        total = get_total_boxes()
        if total > 0:
            break

if total == 0:
    print("[ERROR] Could not find any page containers (div.read-box). Exiting.")
    driver.quit()
    raise SystemExit(1)

print(f"[INFO] Found {total} page containers. Starting sequential download...")

# decide zero padding width
pad = len(str(total))

downloaded_indices = set()
for i in range(1, total + 1):
    # find the container for this index
    div = get_box_by_index(i)
    if not div:
        # sometimes the node isn't present, try a small scroll and retry a couple times
        print(f"[WARN] Container for index {i} not found, attempting to nudge page then retry")
        driver.execute_script("window.scrollBy(0, window.innerHeight/3);")
        time.sleep(0.6 + random.random() * 0.8)
        div = get_box_by_index(i)
        if not div:
            print(f"[WARN] Skipping index {i} because container still not found.")
            continue

    # compute filename upfront
    # we'll try to preserve the extension of the image if possible later; start with .jpg default
    filename_stub = f"{int(i):0{pad}d}"
    # if file already exists, skip
    # check any common extensions to avoid re-downloading
    found_existing = False
    for ext in (".jpg", ".jpeg", ".png", ".webp", ".gif"):
        if os.path.exists(os.path.join(SAVE_DIR, filename_stub + ext)):
            print(f"[INFO] Already have page {i} as {filename_stub + ext}, skipping.")
            downloaded_indices.add(i)
            found_existing = True
            break
    if found_existing:
        continue

    # scroll this specific box into view to trigger lazy-loading
    try:
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", div)
    except Exception:
        driver.execute_script("window.scrollBy(0, 300);")
    # small randomized delay to let in-view JS run
    time.sleep(0.8 + random.random() * 1.1)

    # wait/poll for an image url to appear in this box
    img_url = wait_for_image_in_box(div, timeout=args.img_wait)
    if not img_url:
        print(f"[WARN] No image URL appeared for index {i} after waiting {args.img_wait}s. Skipping.")
        # small extra nudge before continuing anyway
        driver.execute_script("window.scrollBy(0, window.innerHeight/4);")
        time.sleep(0.6 + random.random())
        continue

    # ensure absolute url
    if img_url.startswith("//"):
        img_url = "https:" + img_url

    # determine extension from URL path
    parsed = urlparse(img_url)
    _, ext = os.path.splitext(parsed.path)
    ext = ext.split("?")[0] if ext else ""
    if not ext:
        # fallback try to guess from content-type by doing a HEAD request
        try:
            head = session.head(img_url, allow_redirects=True, timeout=10)
            ctype = head.headers.get("content-type", "")
            if "jpeg" in ctype:
                ext = ".jpg"
            elif "png" in ctype:
                ext = ".png"
            elif "webp" in ctype:
                ext = ".webp"
            elif "gif" in ctype:
                ext = ".gif"
            else:
                ext = ".jpg"
        except Exception:
            ext = ".jpg"
    outpath = os.path.join(SAVE_DIR, filename_stub + ext)

    print(f"[INFO] Downloading page {i} -> {outpath} from {img_url}")
    ok = download_with_retries(img_url, outpath, max_retries=args.download_retries)
    if ok:
        print(f"[OK] Saved page {i}")
        downloaded_indices.add(i)
    else:
        print(f"[ERROR] Failed to download page {i} after retries. Will continue with next pages.")

    # small human-like delay between page downloads
    time.sleep(0.8 + random.random() * 1.6)

print(f"[DONE] Completed. Saved {len(downloaded_indices)} pages to {SAVE_DIR}")
driver.quit()
