#!/usr/bin/env python3
"""
Run the upload for ONE video by its exact filename, pulling title/description/
tags straight from the metadata CSV. Importing run_flow avoids passing the
multi-line description through a shell.

Usage (on the phone, inside Termux):
  python3 run_video.py --video V_29_1.mp4
  python3 run_video.py --video V_29_1.mp4 --no-publish   # validate, don't post
"""
import sys, os, csv, argparse, json
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import adb_youtube_upload as yt

LOG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")


def record_result(video, title, status):
    """Append the upload outcome to logs/upload_log.csv and .json so there is
    always a record (and a basis for syncing status to Notion)."""
    os.makedirs(LOG_DIR, exist_ok=True)
    ts = datetime.now().isoformat(timespec="seconds")
    csv_path = os.path.join(LOG_DIR, "upload_log.csv")
    new = not os.path.exists(csv_path)
    with open(csv_path, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["timestamp", "video", "title", "status"])
        w.writerow([ts, video, title, status])
    json_path = os.path.join(LOG_DIR, "upload_log.json")
    try:
        data = json.load(open(json_path)) if os.path.exists(json_path) else []
    except Exception:
        data = []
    data.append({"timestamp": ts, "video": video, "title": title, "status": status})
    json.dump(data, open(json_path, "w"), indent=2, ensure_ascii=False)

# Override with the VIDEO_DIR env var; otherwise default to a generic queue dir.
DEFAULT_BASE = os.environ.get("VIDEO_DIR") or (
    "/sdcard/Download/VideoQueue" if yt.IS_TERMUX
    else os.path.expanduser("~/VideoQueue"))


def read_meta(csv_path, video_name):
    with open(csv_path, encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        next(reader, None)  # header
        for row in reader:
            if row and row[0].strip() == video_name:
                return {
                    "title": row[1].strip() if len(row) > 1 else "",
                    "description": row[2].strip() if len(row) > 2 else "",
                    "tags": row[3].strip() if len(row) > 3 else "",
                }
    return None


def find_file(base, video_name):
    direct = os.path.join(base, video_name)
    if os.path.exists(direct):
        return direct
    for root, _dirs, files in os.walk(base):
        if video_name in files:
            return os.path.join(root, video_name)
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True, help="exact filename, e.g. V_29_1.mp4")
    ap.add_argument("--base", default=DEFAULT_BASE, help="root folder to search for the video")
    ap.add_argument("--csv", default=None, help="metadata CSV path")
    ap.add_argument("--no-publish", action="store_true")
    ap.add_argument("--skip-cleanup", action="store_true")
    args = ap.parse_args()

    csv_path = args.csv or os.path.join(args.base, "22-05-2026-youtube-metadata.csv")

    meta = read_meta(csv_path, args.video)
    if not meta:
        print(f"❌ No metadata row for '{args.video}' in {csv_path}")
        return 2
    path = find_file(args.base, args.video)
    if not path:
        print(f"❌ Video file '{args.video}' not found under {args.base}")
        return 2

    print(f"📄 Metadata + file resolved for {args.video}:")
    print(f"   path : {path}")
    print(f"   title: {meta['title']}")
    print(f"   tags : {meta['tags']}")

    rc = yt.run_flow(
        video_path=path,
        title=meta["title"],
        description=meta["description"],
        tags=meta["tags"],
        no_publish=args.no_publish,
        skip_cleanup=args.skip_cleanup,
    )
    if not args.no_publish:
        status = "posted" if rc == 0 else "failed"
        record_result(args.video, meta["title"], status)
        if rc == 0:
            try:
                import notion_update
                notion_update.mark_published(meta["title"])
            except Exception as e:
                print(f"[notion] skipped: {e}")
    return rc


if __name__ == "__main__":
    sys.exit(main())
