#!/data/data/com.termux/files/usr/bin/bash
# One-time setup for unattended on-device uploading.
# Run this INSIDE Termux:  bash /sdcard/Download/phone-automation/setup_unattended.sh
set -e

PROJ="$HOME/phone-automation"
echo "=================================================="
echo "  Unattended Upload — Termux Setup"
echo "=================================================="

# 1. Packages
echo "[1/5] Installing packages (python, android-tools)..."
pkg install -y python android-tools >/dev/null 2>&1 || pkg install -y python android-tools

# 2. Sync project files from shared storage
echo "[2/5] Syncing project files into $PROJ ..."
mkdir -p "$PROJ"
if [ -d /sdcard/Download/phone-automation ]; then
  cp -rf /sdcard/Download/phone-automation/* "$PROJ"/ 2>/dev/null || true
fi
cd "$PROJ"
chmod +x *.sh 2>/dev/null || true
mkdir -p logs

# 3. Self-ADB loopback
echo "[3/5] Connecting self-ADB loopback (watch the phone for an Allow prompt)..."
adb start-server >/dev/null 2>&1
adb connect 127.0.0.1:5555 || true
adb devices

# 4. Termux:Boot autostart hook
echo "[4/5] Installing Termux:Boot autostart hook..."
mkdir -p "$HOME/.termux/boot"
cp -f "$PROJ/boot_start.sh" "$HOME/.termux/boot/start-automation.sh"
chmod +x "$HOME/.termux/boot/start-automation.sh"
echo "  -> ~/.termux/boot/start-automation.sh installed"
echo "  -> NOTE: the Termux:Boot add-on app must be installed (same source as"
echo "     Termux) and opened once for boot autostart to take effect."

# 5. Start the scheduler now
echo "[5/5] Starting the scheduler..."
bash "$PROJ/start_automation.sh"

echo "=================================================="
echo "  Setup complete."
echo "  - Status:   tail -f ~/phone-automation/logs/scheduler.log"
echo "  - Stop:     bash ~/phone-automation/stop_automation.sh"
echo "  - Restart:  bash ~/phone-automation/start_automation.sh"
echo "=================================================="
