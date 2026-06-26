#!/data/data/com.termux/files/usr/bin/bash
# Termux:Boot entry point.
# This file is copied to ~/.termux/boot/ by setup_unattended.sh so that the
# scheduler restarts automatically after the phone reboots.
#
# NOTE on ADB after reboot: a plain `adb tcpip 5555` connection does NOT
# survive a reboot. If the loopback is down after boot, the upload step will
# fail until the connection is re-established. The reboot-proof fix is to
# enable Developer Options > Wireless debugging and pair adb once; then this
# script can rediscover and reconnect on its own.

sleep 30  # give the network + adbd time to come up after boot
exec "$HOME/phone-automation/start_automation.sh"
