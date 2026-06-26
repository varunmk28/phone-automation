#!/usr/bin/env python3
"""
Termux Unattended Upload Scheduler (on-device)
==============================================
Long-running daemon that fires the YouTube upload at the configured daily
slots. Designed to run inside Termux with a CPU wake-lock so Android does
not suspend it while it waits.

Robustness features:
- Acquires (and keeps) a Termux wake-lock.
- Fires each slot at most once per day, anywhere inside a tolerance window,
  so a momentarily-busy daemon never misses or double-fires a slot.
- Re-establishes the self-ADB loopback connection before every run.
- Wraps every run in try/except so a single failure never kills the daemon.
- Logs everything to logs/scheduler.log.

Env vars:
  DRY_RUN=1   -> do not actually upload; just log that a slot fired.
                 (used to validate scheduling without publishing)
"""

import os
import sys
import json
import time
import subprocess
from datetime import datetime

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
os.chdir(SCRIPT_DIR)
LOG_DIR = os.path.join(SCRIPT_DIR, "logs")
os.makedirs(LOG_DIR, exist_ok=True)
STATE_PATH = os.path.join(LOG_DIR, "slot_state.json")
SCHED_LOG = os.path.join(LOG_DIR, "scheduler.log")

DEVICE = "127.0.0.1:5555"
# Slots may be overridden for testing, e.g. SLOTS="15:30,15:45"
SLOTS = [s.strip() for s in os.environ.get("SLOTS", "02:00,07:30,16:00").split(",") if s.strip()]
WINDOW_MIN = 20                        # fire if within [slot, slot+WINDOW_MIN]
POLL_SECONDS = 60
DRY_RUN = os.environ.get("DRY_RUN") == "1"


def log(msg):
    line = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    try:
        with open(SCHED_LOG, "a") as f:
            f.write(line + "\n")
    except Exception:
        print(line, flush=True)  # fall back to stdout only if the file is unwritable


def load_state():
    try:
        with open(STATE_PATH) as f:
            return json.load(f)
    except Exception:
        return {}


def save_state(state):
    try:
        with open(STATE_PATH, "w") as f:
            json.dump(state, f, indent=2)
    except Exception as e:
        log(f"[warn] could not save state: {e}")


def acquire_wake_lock():
    try:
        subprocess.run("termux-wake-lock", shell=True, timeout=10)
        log("wake-lock acquired")
    except Exception as e:
        log(f"[warn] termux-wake-lock failed: {e}")


def ensure_adb():
    """Make sure the self-ADB loopback is connected. Returns True on success."""
    for attempt in range(5):
        r = subprocess.run(
            f"adb -s {DEVICE} shell echo ok",
            shell=True, capture_output=True, text=True, timeout=15
        )
        if r.returncode == 0 and "ok" in (r.stdout or ""):
            return True
        log(f"adb not ready (attempt {attempt+1}/5), reconnecting...")
        subprocess.run("adb start-server", shell=True, capture_output=True, timeout=15)
        subprocess.run(f"adb connect {DEVICE}", shell=True, capture_output=True, timeout=15)
        time.sleep(3)
    return False


def keep_screen_awake():
    """Lengthen the screen timeout so the UI flow is not interrupted."""
    try:
        subprocess.run(
            f"adb -s {DEVICE} shell settings put system screen_off_timeout 1800000",
            shell=True, capture_output=True, timeout=10
        )
    except Exception:
        pass


def fire_slot(slot):
    log(f"=== Slot {slot} fired ===")
    if not ensure_adb():
        log("ADB connection failed; aborting this slot")
        return False
    keep_screen_awake()

    if DRY_RUN:
        log("DRY_RUN: would run upload_runner.py now (no upload performed)")
        return True

    try:
        result = subprocess.run(
            [sys.executable, "-u", "upload_runner.py", "--slot", slot],
            cwd=SCRIPT_DIR, timeout=900
        )
        log(f"upload_runner exited with code {result.returncode}")
        return result.returncode == 0
    except subprocess.TimeoutExpired:
        log("upload_runner timed out (15 min)")
        return False
    except Exception as e:
        log(f"upload_runner error: {e}")
        return False


def within_window(now, slot):
    sh, sm = map(int, slot.split(":"))
    slot_min = sh * 60 + sm
    now_min = now.hour * 60 + now.minute
    return slot_min <= now_min <= slot_min + WINDOW_MIN


def main():
    log("=" * 60)
    log(f"Scheduler started (DRY_RUN={DRY_RUN}). Slots: {SLOTS}")
    acquire_wake_lock()
    ensure_adb()

    last_wakelock = time.time()
    while True:
        try:
            # Re-acquire wake-lock periodically (cheap, idempotent).
            if time.time() - last_wakelock > 1800:
                acquire_wake_lock()
                last_wakelock = time.time()

            now = datetime.now()
            today = now.strftime("%Y-%m-%d")
            state = load_state()
            done_today = state.get(today, [])

            for slot in SLOTS:
                if slot in done_today:
                    continue
                if within_window(now, slot):
                    fire_slot(slot)
                    done_today.append(slot)
                    state[today] = done_today
                    # prune old days
                    for d in list(state.keys()):
                        if d < today:
                            del state[d]
                    save_state(state)
        except Exception as e:
            log(f"[loop error] {e}")
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        log("Scheduler stopped (KeyboardInterrupt)")
        subprocess.run("termux-wake-unlock", shell=True)
        sys.exit(0)
