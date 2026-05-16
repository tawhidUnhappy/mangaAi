#!/usr/bin/env python3
"""
upload_youtube_with_thumbnail.py

- Uploads ./tmp/final_with_music.mp4 to YouTube.
- Reads title & description from ./YouTube.json and series info from ./config.json.
- Prefixes the title with (chapter_num - 1).
- After the video upload completes, sets the thumbnail given in YouTube.json["thumbnail"] (if present).
- Saves OAuth token in token.pickle (reuse).
"""

import os
import sys
import json
import pickle
import mimetypes
from pathlib import Path

from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.errors import HttpError

# ---------- CONFIG ----------
CLIENT_SECRETS_FILE = "client_secret.json"   # OAuth2 Desktop client JSON
CREDENTIALS_PICKLE = "token.pickle"
SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]

VIDEO_PATH = "./tmp/final_with_music.mp4"
YOUTUBE_JSON = "YouTube.json"
CONFIG_JSON = "config.json"
# -----------------------------

def load_json(path):
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Required file not found: {path}")
    return json.loads(p.read_text(encoding="utf-8"))

def get_authenticated_service():
    creds = None
    if os.path.exists(CREDENTIALS_PICKLE):
        with open(CREDENTIALS_PICKLE, "rb") as f:
            creds = pickle.load(f)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists(CLIENT_SECRETS_FILE):
                raise FileNotFoundError(f"{CLIENT_SECRETS_FILE} not found. Create OAuth credentials in Google Cloud Console.")
            flow = InstalledAppFlow.from_client_secrets_file(CLIENT_SECRETS_FILE, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(CREDENTIALS_PICKLE, "wb") as f:
            pickle.dump(creds, f)

    return build("youtube", "v3", credentials=creds)

def prepare_metadata(yt_json, cfg):
    base_title = yt_json.get("title", "").strip()
    base_desc = yt_json.get("description", "").lstrip("\n")

    try:
        chapter_num = int(cfg.get("chapter_num"))
        chapter_prefix_num = chapter_num 
    except Exception:
        chapter_prefix_num = 0

    title = f"({chapter_prefix_num}) {base_title}"

    name = cfg.get("name", "").strip()
    webtoon_url = cfg.get("webtoon_url", "").strip()

    top_description = f"📖 Series: {name}\nRead it here: {webtoon_url}\n\n"
    description = top_description + base_desc
    return title, description

def set_thumbnail(youtube, video_id, thumbnail_path):
    p = Path(thumbnail_path)
    if not p.exists():
        print(f"Thumbnail file not found: {thumbnail_path}. Skipping thumbnail upload.")
        return False

    mime_type, _ = mimetypes.guess_type(str(p))
    if not mime_type:
        # default to jpeg
        mime_type = "image/jpeg"

    media = MediaFileUpload(str(p), mimetype=mime_type, resumable=False)
    print("Uploading thumbnail:", thumbnail_path)
    try:
        res = youtube.thumbnails().set(videoId=video_id, media_body=media).execute()
        print("Thumbnail upload response:", res)
        return True
    except HttpError as e:
        print("Failed to upload thumbnail:", e)
        return False

def upload_video(file_path, youtube_json_path=YOUTUBE_JSON, config_json_path=CONFIG_JSON):
    if not Path(file_path).exists():
        raise FileNotFoundError(f"Video file not found: {file_path}")

    yt_json = load_json(youtube_json_path)
    cfg = load_json(config_json_path)

    title, description = prepare_metadata(yt_json, cfg)

    category_id = str(yt_json.get("categoryId", "22"))
    privacy = yt_json.get("privacy", "public")
    tags = yt_json.get("tags") or yt_json.get("tagList") or None

    body = {
        "snippet": {
            "title": title,
            "description": description,
            "categoryId": category_id,
        },
        "status": {
            "privacyStatus": privacy
        }
    }
    if tags and isinstance(tags, list):
        body["snippet"]["tags"] = tags

    youtube = get_authenticated_service()
    media = MediaFileUpload(file_path, chunksize=-1, resumable=True)

    request = youtube.videos().insert(
        part="snippet,status",
        body=body,
        media_body=media
    )

    print(f"Uploading '{file_path}' as '{title}' (privacy={privacy}) ...")
    response = None
    try:
        while response is None:
            status, response = request.next_chunk()
            if status:
                pct = int(status.progress() * 100)
                print(f"  Upload progress: {pct}%")
    except HttpError as e:
        print("An HTTP error occurred during upload:", e)
        raise

    video_id = response.get("id")
    print("Upload complete! Video ID:", video_id)
    print("Watch: https://youtu.be/" + video_id)

    # Attempt to set thumbnail if provided
    thumbnail_path = yt_json.get("thumbnail")
    thumbnail_ok = False
    if thumbnail_path:
        thumbnail_ok = set_thumbnail(youtube, video_id, thumbnail_path)
    else:
        print("No thumbnail path provided in YouTube.json; skipping thumbnail upload.")

    # Final message
    if thumbnail_ok:
        print("Complete — upload + thumbnail set. You can safely delete the local video/thumbnail if desired.")
    else:
        print("Complete — upload finished. Thumbnail was not set (missing or failed). You can safely delete the local video if desired.")

    return {"video_id": video_id, "thumbnail_set": thumbnail_ok}

if __name__ == "__main__":
    try:
        upload_video(VIDEO_PATH)
    except Exception as exc:
        print("Error:", exc)
        sys.exit(1)
