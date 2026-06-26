# Phone Automation — Unattended YouTube Uploader

Automates uploading videos to YouTube **through a real Android phone** using [ADB](https://developer.android.com/tools/adb) UI automation (and optionally [Termux](https://termux.dev/) on-device). Titles, descriptions, and tags are pulled from a metadata CSV, results are logged, and upload status can be synced back to Notion — so a queue of videos goes out on a schedule with no manual tapping.

## Why UI automation instead of the YouTube API?

The YouTube Data API has tight daily upload quotas. Driving the actual YouTube Android app via ADB sidesteps those quotas for low-volume, personal publishing — at the cost of being UI-dependent (the scripts dump and parse the on-screen view hierarchy to find each button).

## What's here

| Script | Role |
|---|---|
| `adb_youtube_upload.py` | Core flow: drives the YouTube app screen-by-screen via ADB to upload one video |
| `run_video.py` | Upload a single video by filename, reading title/description/tags from the metadata CSV |
| `upload_runner.py` / `upload_youtube.py` | Batch driver over a queue of pending videos |
| `select_thumbnail.py` | Picks/sets the custom thumbnail during upload |
| `schedule_generator.py` | Builds an upload schedule |
| `termux_scheduler.py` | On-device scheduler for running unattended inside Termux |
| `notion_update.py` | Syncs upload status back to a Notion database |
| `setup_*.sh`, `boot_start.sh`, `cron_upload.sh` | Environment setup, boot/cron hooks for unattended runs |

## Requirements

- A Mac/Linux host (or Termux on the phone) with **ADB** installed and USB debugging enabled on the device.
- Python 3.
- An Android phone signed in to the target YouTube account, with the YouTube app installed.
- *(optional)* A Notion integration token + database ID for status syncing.

```bash
python3 -m venv venv && source venv/bin/activate
pip install requests   # plus any libs your notion/openai helpers use
adb devices             # confirm the phone is connected
```

## Metadata CSV

`run_video.py` reads upload metadata from a CSV (filename, title, description, tags). A sample row:

```csv
filename,title,description,tags
V_29_1.mp4,My video title,My description text,"tag1,tag2"
```

> The real metadata CSV, logs, screenshots, and UI dumps are git-ignored — only the code is published.

## Usage

```bash
# Upload one video (validate first, don't publish)
python3 run_video.py --video V_29_1.mp4 --no-publish

# Real upload
python3 run_video.py --video V_29_1.mp4
```

## ⚠️ Notes

- **UI-dependent.** YouTube app updates can move buttons; the view-hierarchy selectors may need adjusting.
- Use this only with accounts and content you own, and within YouTube's Terms of Service.
- Configure secrets (e.g. the Notion token) via environment variables — never hard-code them.

## License

[MIT](LICENSE)
