#!/bin/bash
# Run this ONCE with sudo to enable Mac wake-from-sleep for scheduled uploads
# Usage: sudo bash setup_mac_wake.sh

echo "Setting up Mac wake schedule for YouTube uploads..."
echo "This will wake your Mac 5 minutes before each upload slot."
echo ""

# Schedule 3 daily wake events (pmset repeat supports multiple)
# 01:55 → for 02:00 upload
# 07:25 → for 07:30 upload  
# 15:55 → for 16:00 upload
pmset repeat wakeorpoweron MTWRFSU 01:55:00 wakeorpoweron MTWRFSU 07:25:00 wakeorpoweron MTWRFSU 15:55:00

if [ $? -eq 0 ]; then
    echo "✅ Mac wake schedule set successfully!"
    echo ""
    echo "Your Mac will now auto-wake at:"
    echo "  01:55 IST (before 02:00 upload → 4:30 PM ET for US)"
    echo "  07:25 IST (before 07:30 upload → 10:00 PM ET for US)"
    echo "  15:55 IST (before 16:00 upload → 6:30 AM ET for US)"
    echo ""
    echo "Current schedule:"
    pmset -g sched
    echo ""
    echo "You can safely sleep your Mac anytime — it will wake up automatically!"
    echo "To remove: sudo pmset repeat cancel"
else
    echo "❌ Failed. Make sure you run with sudo: sudo bash setup_mac_wake.sh"
fi
