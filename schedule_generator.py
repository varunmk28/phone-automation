#!/usr/bin/env python3
"""
Build the production upload schedule.

- Reads the metadata CSV (proper multi-line aware parsing).
- Finds each video file on disk (recursively, so variant subfolders like
  'V_29_ Discovery Call/V_29_1.mp4' are matched).
- Lays them out 3 per day across the slots [02:00, 07:30, 16:00] using a
  round-robin that NEVER puts two videos from the same base group (V29, V30…)
  on the same day. Variant groups (3-4 videos each) get spread across days.

Writes upload_schedule.json next to this script.
"""
import os
import re
import csv
import json
from collections import defaultdict, deque
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
IS_TERMUX = "TERMUX_VERSION" in os.environ or os.path.exists("/data/data/com.termux")

# Override with the VIDEO_DIR env var; otherwise default to a generic queue dir.
VIDEO_DIR = os.environ.get("VIDEO_DIR") or (
    "/sdcard/Download/VideoQueue" if IS_TERMUX
    else os.path.expanduser("~/VideoQueue"))

CSV_PATH = os.path.join(VIDEO_DIR, "22-05-2026-youtube-metadata.csv")
OUTPUT_PATH = os.path.join(HERE, "upload_schedule.json")

UPLOAD_TIMES = ["02:00", "07:30", "16:00"]
SLOTS_PER_DAY = 3


def base_group(name):
    """Base group number, e.g. V_29_1.mp4 -> 29, 'Video 14.mp4' -> 14."""
    m = re.match(r'(?:Video\s*|V_?)(\d+)', name, re.IGNORECASE)
    return int(m.group(1)) if m else None


def variant_key(name):
    """Sort variants within a group: _1,_2,_3 then _MG/others last."""
    m = re.match(r'.*?_(\d+)', name)
    if m:
        return (0, int(m.group(1)))
    return (1, name)


def find_file(base, name):
    direct = os.path.join(base, name)
    if os.path.exists(direct):
        return direct
    for root, _dirs, files in os.walk(base):
        if name in files:
            return os.path.join(root, name)
    return None


def read_videos():
    """Return [{video_name, file_path, title, tags, base}] for rows with files."""
    videos = []
    with open(CSV_PATH, encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        next(reader, None)  # header
        for row in reader:
            if not row or not row[0].strip():
                continue
            name = row[0].strip()
            path = find_file(VIDEO_DIR, name)
            if not path:
                print(f"  ⚠️  no file for '{name}' — skipped")
                continue
            videos.append({
                "video_name": name,
                "file_path": path,
                "title": row[1].strip() if len(row) > 1 else "",
                "tags": row[3].strip() if len(row) > 3 else "",
                "base": base_group(name),
            })
    return videos


def round_robin_order(videos):
    """Flatten videos so same-group variants are spaced apart."""
    groups = defaultdict(list)
    for v in videos:
        groups[v["base"]].append(v)
    queues = [deque(sorted(groups[g], key=lambda v: variant_key(v["video_name"])))
              for g in sorted(groups, key=lambda x: (x is None, x))]
    flat = []
    while any(queues):
        for q in queues:
            if q:
                flat.append(q.popleft())
    return flat


def lay_out_days(flat):
    """Chunk into days of 3, never repeating a base group within a day."""
    pending = deque(flat)
    days = []
    while pending:
        day, day_groups, deferred = [], set(), deque()
        while pending and len(day) < SLOTS_PER_DAY:
            v = pending.popleft()
            if v["base"] in day_groups and v["base"] is not None:
                deferred.append(v)
            else:
                day.append(v)
                day_groups.add(v["base"])
        pending.extendleft(reversed(deferred))  # carry skipped to next day
        days.append(day)
    return days


def generate(start_date_str):
    videos = read_videos()
    print(f"Found {len(videos)} videos with files.")
    flat = round_robin_order(videos)
    days = lay_out_days(flat)

    start = datetime.strptime(start_date_str, "%Y-%m-%d")
    schedule = {
        "upload_times": UPLOAD_TIMES,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "total_videos": sum(len(d) for d in days),
        "total_days": len(days),
        "days": [],
    }
    for i, day in enumerate(days):
        date = (start + timedelta(days=i)).strftime("%Y-%m-%d")
        entry = {"date": date, "day_number": i + 1, "uploads": []}
        for j, v in enumerate(day):
            entry["uploads"].append({
                "slot": UPLOAD_TIMES[j] if j < len(UPLOAD_TIMES) else UPLOAD_TIMES[-1],
                "video_name": v["video_name"],
                "base_group": v["base"],
                "title": v["title"],
                "status": "pending",
            })
        schedule["days"].append(entry)

    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(schedule, f, indent=2, ensure_ascii=False)

    print(f"\n✅ {schedule['total_videos']} videos over {schedule['total_days']} days -> {OUTPUT_PATH}\n")
    for d in schedule["days"]:
        line = ", ".join(f"{u['slot']} {u['video_name']} (V{u['base_group']})" for u in d["uploads"])
        print(f"  {d['date']}: {line}")
    return schedule


if __name__ == "__main__":
    import sys
    start = sys.argv[1] if len(sys.argv) > 1 else datetime.now().strftime("%Y-%m-%d")
    generate(start)
