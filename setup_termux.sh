#!/data/data/com.termux/files/usr/bin/bash

echo "=================================================="
echo "          Setting up Termux Environment           "
echo "=================================================="

# 1. Update pkg repo and install packages
echo -e "\nInstalling required packages (python, android-tools)..."
pkg update -y
pkg install -y python android-tools

# 2. Set up the local project folder
echo -e "\nCreating project folder ~/phone-automation..."
mkdir -p ~/phone-automation
cp -rf /sdcard/Download/phone-automation/* ~/phone-automation/
cd ~/phone-automation

# 3. Generate the local schedule
echo -e "\nGenerating local upload schedule..."
python3 schedule_generator.py

# 4. Connect to local ADB loopback
echo -e "\nConnecting to local ADB loopback on 127.0.0.1:5555..."
echo "👉 CRITICAL: Keep an eye on your phone screen! A prompt will appear asking for USB debugging."
echo "👉 Check 'Always allow from this computer' and tap 'Allow'."
echo "=================================================="

adb connect 127.0.0.1:5555

echo -e "\n=================================================="
echo "               Setup Completed!                   "
echo "=================================================="
echo "To run a test upload, paste these commands:"
echo "  cd ~/phone-automation"
echo "  python3 upload_runner.py --test"
echo "=================================================="
