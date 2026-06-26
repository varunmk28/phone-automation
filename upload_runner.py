#!/usr/bin/env python3
"""
Production upload runner — invoked by the scheduler at each slot.

For the given slot (or "now"), it finds the video scheduled for today, skips
it if already posted, then runs the validated upload path (run_video.py).
Everything is logged so a failure can be traced to the exact stage:

  logs/runner.log                       high-level: which video, start, result
  logs/run_<date>_<slot>_<video>.log    FULL step-by-step output of that upload
  logs/upload_log.csv / .json           one row per attempt (written by run_video)

Usage:
  python3 upload_runner.py --slot 02:00     # used by the scheduler
  python3 upload_runner.py                  # auto-pick the nearest due slot
  python3 upload_runner.py --status         # print progress
"""
import os
import re
import sys
import json
import argparse
import subprocess
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
LOG_DIR = os.path.join(HERE, "logs")
SCHEDULE_PATH = os.path.join(HERE, "upload_schedule.json")
UPLOAD_LOG_JSON = os.path.join(LOG_DIR, "upload_log.json")
RUNNER_LOG = os.path.join(LOG_DIR, "runner.log")
SLOTS = ["02:00", "07:30", "16:00"]
WINDOW_MIN = 25


def log(msg):
    os.makedirs(LOG_DIR, exist_ok=True)
    line = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    with open(RUNNER_LOG, "a") as f:
        f.write(line + "\n")
    print(line, flush=True)


def load_json(path, default):
    try:
        return json.load(open(path))
    except Exception:
        return default


def posted_set():
    data = load_json(UPLOAD_LOG_JSON, [])
    return {e["video"] for e in data if e.get("status") == "posted"}


def nearest_slot(now):
    nm = now.hour * 60 + now.minute
    for s in SLOTS:
        sh, sm = map(int, s.split(":"))
        if sh * 60 + sm <= nm <= sh * 60 + sm + WINDOW_MIN:
            return s
    return None


def due_video(slot, today):
    sched = load_json(SCHEDULE_PATH, None)
    if not sched:
        log("no schedule found"); return None
    for day in sched["days"]:
        if day["date"] != today:
            continue
        for u in day["uploads"]:
            if u["slot"] == slot:
                return u["video_name"]
    return None


def mark_done(video):
    sched = load_json(SCHEDULE_PATH, None)
    if not sched:
        return
    for day in sched["days"]:
        for u in day["uploads"]:
            if u["video_name"] == video:
                u["status"] = "done"
    json.dump(sched, open(SCHEDULE_PATH, "w"), indent=2, ensure_ascii=False)


def run_one(video, slot, today):
    safe = re.sub(r'[^A-Za-z0-9._-]', '_', video)
    run_log = os.path.join(LOG_DIR, f"run_{today}_{slot.replace(':','')}_{safe}.log")
    log(f"START upload: {video} (slot {slot}) -> {os.path.basename(run_log)}")
    with open(run_log, "w") as lf:
        try:
            rc = subprocess.run(
                [sys.executable, "-u", os.path.join(HERE, "run_video.py"), "--video", video],
                cwd=HERE, stdout=lf, stderr=subprocess.STDOUT, timeout=900
            ).returncode
        except subprocess.TimeoutExpired:
            log(f"TIMEOUT upload: {video} (see {os.path.basename(run_log)})")
            return False
    ok = (rc == 0)
    log(f"{'OK' if ok else 'FAIL'} upload: {video} (rc={rc})")
    if ok:
        mark_done(video)
    return ok


def show_status():
    sched = load_json(SCHEDULE_PATH, None)
    posted = posted_set()
    if not sched:
        print("No schedule."); return
    done = sum(1 for d in sched["days"] for u in d["uploads"] if u["video_name"] in posted)
    print(f"Progress: {done}/{sched['total_videos']} posted")
    for d in sched["days"]:
        marks = " ".join("✅" if u["video_name"] in posted else "⏳" for u in d["uploads"])
        print(f"  {d['date']} [{marks}] " + ", ".join(u["video_name"] for u in d["uploads"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--slot", help="slot HH:MM (else auto-detect nearest)")
    ap.add_argument("--status", action="store_true")
    args = ap.parse_args()

    if args.status:
        show_status(); return 0

    now = datetime.now()
    today = now.strftime("%Y-%m-%d")
    slot = args.slot or nearest_slot(now)
    if not slot:
        log("no slot active right now; nothing to do"); return 0

    video = due_video(slot, today)
    if not video:
        log(f"no video scheduled for {today} {slot}"); return 0
    if video in posted_set():
        log(f"already posted: {video}; skipping"); return 0

    ok = run_one(video, slot, today)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
