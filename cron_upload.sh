#!/bin/bash
# YouTube Shorts Upload - Cron Wrapper

export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:$PATH"
export PYTHONUNBUFFERED=1

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
LOG_DIR="$SCRIPT_DIR/logs"
PYTHON="/usr/bin/python3"
mkdir -p "$LOG_DIR"

TIMESTAMP=$(date +"%Y-%m-%d_%H-%M-%S")
LOG_FILE="$LOG_DIR/upload_${TIMESTAMP}.log"

exec >> "$LOG_FILE" 2>&1

echo "=== YouTube Upload Cron Job ==="
echo "Started: $(date)"

# Ensure ADB server is running and connected
adb start-server
# Set ADB_DEVICE to your phone's "IP:PORT" (Developer options > Wireless debugging)
adb connect "${ADB_DEVICE:-192.168.1.100:5555}"
sleep 3

# Run the upload with caffeinate (prevents Mac sleep)
# -u flag for unbuffered Python output
caffeinate -i $PYTHON -u "$SCRIPT_DIR/upload_runner.py" "$@"

echo "Finished: $(date)"
echo "Exit code: $?"
