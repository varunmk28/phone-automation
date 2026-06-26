#!/data/data/com.termux/files/usr/bin/bash
# Start the unattended YouTube upload scheduler in the background.
# Safe to run repeatedly: it will not start a second copy.

cd "$HOME/phone-automation" || exit 1
mkdir -p logs

# Keep the CPU awake so Android does not suspend this process.
termux-wake-lock 2>/dev/null

# Make sure the self-ADB loopback is up.
adb start-server >/dev/null 2>&1
adb connect 127.0.0.1:5555 >/dev/null 2>&1

# Don't launch a duplicate daemon.
if pgrep -f "termux_scheduler.py" >/dev/null 2>&1; then
    echo "Scheduler already running (pid $(pgrep -f termux_scheduler.py | tr '\n' ' '))"
    exit 0
fi

# The daemon writes its own scheduler.log; capture only uncaught crashes here.
nohup python3 -u termux_scheduler.py >> logs/scheduler.err 2>&1 &
echo "Scheduler started (pid $!). Logs: ~/phone-automation/logs/scheduler.log"
