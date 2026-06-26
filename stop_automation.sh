#!/data/data/com.termux/files/usr/bin/bash
# Stop the unattended scheduler and release the wake-lock.
pkill -f "termux_scheduler.py" 2>/dev/null && echo "Scheduler stopped" || echo "Scheduler was not running"
termux-wake-unlock 2>/dev/null
