#!/usr/bin/env python3
"""
YouTube Shorts Upload Automation via ADB
=========================================
Pure ADB coordinate-based automation with smart popup handling.
Supports CLI arguments for title, description, tags, and video path.

Usage:
  python3 adb_youtube_upload.py --video-path /path/to/video.mp4 \\
    --title "My Title" --description "My desc" --tags "tag1, tag2"

Device: Samsung Galaxy (1080x2340 resolution)
"""

import subprocess
import time
import sys
import re
import argparse
import json
import os
import base64

IS_TERMUX = "TERMUX_VERSION" in os.environ or os.path.exists("/data/data/com.termux")
DEVICE = "127.0.0.1:5555" if IS_TERMUX else os.environ.get("ADB_DEVICE", "192.168.1.100:5555")

ADB_KEYBOARD_IME = "com.android.adbkeyboard/.AdbIME"
_original_ime = None

# ─── ADB Helpers ──────────────────────────────────────────────────────

def adb(cmd):
    """Execute an adb command and return the result."""
    full = f"adb -s {DEVICE} {cmd}"
    result = subprocess.run(full, shell=True, capture_output=True, text=True, timeout=30)
    if result.returncode != 0 and result.stderr:
        print(f"  [warn] {result.stderr.strip()}")
    return result

def tap(x, y, label=""):
    print(f"  → tap ({x}, {y})  {label}")
    adb(f"shell input tap {x} {y}")

def swipe(x1, y1, x2, y2, duration_ms=300, label=""):
    print(f"  → swipe ({x1},{y1})→({x2},{y2})  {label}")
    adb(f"shell input swipe {x1} {y1} {x2} {y2} {duration_ms}")

def wait(seconds, reason=""):
    print(f"  ⏳ waiting {seconds}s  {reason}")
    time.sleep(seconds)

def dump_ui(retries=3):
    """Dump the UI hierarchy. uiautomator occasionally returns an empty or
    truncated dump (especially right after an animation), so retry until we
    get a plausible hierarchy."""
    for attempt in range(retries):
        adb("shell uiautomator dump /sdcard/window_dump.xml")
        time.sleep(1)
        result = adb("shell cat /sdcard/window_dump.xml")
        xml = result.stdout or ""
        if "<hierarchy" in xml and len(xml) > 1000:
            return xml
        time.sleep(1.5)
    return result.stdout if result.stdout else ""

def _input_text_fallback(text):
    """Last-resort typing via `input text` (single line, no newlines)."""
    safe = (text.replace(" ", "%s").replace("'", "\\'").replace('"', '\\"')
            .replace("&", "\\&").replace("(", "\\(").replace(")", "\\)")
            .replace("|", "\\|").replace(";", "\\;").replace("<", "\\<").replace(">", "\\>"))
    adb(f'shell input text "{safe}"')

def type_text(text):
    """Type text into the focused field.

    Prefers the ADBKeyboard IME's base64 broadcast, which reliably handles
    newlines, apostrophes, quotes, commas and unicode — none of which survive
    `adb shell input text`. Falls back to input text if ADBKeyboard isn't the
    active keyboard.
    """
    if not text:
        return
    if adb_keyboard_active():
        b64 = base64.b64encode(text.encode("utf-8")).decode("ascii")
        adb(f'shell am broadcast -a ADB_INPUT_B64 --es msg "{b64}"')
        # Typing a long description takes a moment to render.
        time.sleep(1.0 + min(len(text) / 800.0, 4.0))
    else:
        _input_text_fallback(text)

def clear_field():
    """Clear the focused text field."""
    if adb_keyboard_active():
        adb("shell am broadcast -a ADB_CLEAR_TEXT")
        time.sleep(0.5)
    else:
        adb("shell input keyevent KEYCODE_MOVE_END")
        adb("shell input keyevent --longpress " + " ".join(["67"] * 60))
        time.sleep(0.5)

# ─── Input Method (keyboard) management ───────────────────────────────

def current_ime():
    r = subprocess.run(
        f"adb -s {DEVICE} shell settings get secure default_input_method",
        shell=True, capture_output=True, text=True, timeout=10)
    return (r.stdout or "").strip()

def adb_keyboard_active():
    return "adbkeyboard" in current_ime().lower()

def enable_adb_keyboard():
    """Make ADBKeyboard the active IME (remembering the original)."""
    global _original_ime
    _original_ime = current_ime()
    if "adbkeyboard" in (_original_ime or "").lower():
        return True
    adb(f"shell ime enable {ADB_KEYBOARD_IME}")
    adb(f"shell ime set {ADB_KEYBOARD_IME}")
    time.sleep(1.5)
    ok = adb_keyboard_active()
    print(f"  ⌨️  ADBKeyboard active: {ok} (was: {_original_ime})")
    return ok

def restore_ime():
    """Restore the user's original keyboard."""
    if _original_ime and "adbkeyboard" not in _original_ime.lower() and _original_ime != "null":
        adb(f"shell ime set {_original_ime}")
        time.sleep(0.5)
        print(f"  ⌨️  Restored keyboard: {_original_ime}")

# ─── Foreground / Navigation Guards ───────────────────────────────────

def get_current_focus():
    """Return the mCurrentFocus line from the window manager."""
    r = subprocess.run(
        f"adb -s {DEVICE} shell dumpsys window",
        shell=True, capture_output=True, text=True, timeout=15
    )
    for line in (r.stdout or "").splitlines():
        if "mCurrentFocus" in line:
            return line.strip()
    return ""

def is_youtube_foreground():
    """True if YouTube currently owns the focused window."""
    return "com.google.android.youtube" in get_current_focus()

def tap_back_arrow(xml=None):
    """Tap the on-screen Back/Navigate-up arrow (NOT the system BACK key).
    Returns True if an arrow was found and tapped."""
    if xml is None:
        xml = dump_ui()
    for desc in ("Back", "Navigate up"):
        pos = find_node_bounds(xml, content_desc=desc)
        if pos:
            tap(pos[0], pos[1], f"on-screen back ({desc})")
            return True
    return False

def on_add_details(xml=None):
    """Detect the 'Add details' screen (the upload metadata hub)."""
    if xml is None:
        xml = dump_ui()
    return ("Caption your Short" in xml) or ("Show more" in xml) or ("Show less" in xml)

def full_width_clickable_rows(xml):
    """Return [(y1,y2)] for full-width clickable list rows, top to bottom."""
    rows = []
    for m in re.finditer(r'<node[^>]*clickable="true"[^>]*>', xml):
        s = m.group(0)
        bm = re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', s)
        if not bm:
            continue
        x1, y1, x2, y2 = [int(g) for g in bm.groups()]
        if x1 == 0 and x2 == 1080 and (y2 - y1) >= 120:
            rows.append((y1, y2))
    rows.sort()
    return rows

# ─── Smart UI Parsing ─────────────────────────────────────────────────

def find_node_bounds(xml_str, **match_attrs):
    if not xml_str:
        return None
    attr_map = {'text': 'text', 'content_desc': 'content-desc', 'resource_id': 'resource-id'}
    for key, value in match_attrs.items():
        xml_attr = attr_map.get(key, key)
        pattern = f'{xml_attr}="{re.escape(value)}"'
        for m in re.finditer(pattern, xml_str):
            start = xml_str.rfind('<node ', 0, m.start())
            if start == -1:
                continue
            end_tag = xml_str.find('>', start)
            if end_tag == -1:
                continue
            node_str = xml_str[start:end_tag+1]
            bounds_match = re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', node_str)
            if bounds_match:
                x1, y1, x2, y2 = [int(g) for g in bounds_match.groups()]
                return ((x1 + x2) // 2, (y1 + y2) // 2)
    return None

def find_clickable_with_text(xml_str, text, case_insensitive=True):
    if not xml_str:
        return None
    search_xml = xml_str.lower() if case_insensitive else xml_str
    search_text = text.lower() if case_insensitive else text
    if search_text not in search_xml:
        return None
    result = find_node_bounds(xml_str, text=text)
    if result:
        return result
    result = find_node_bounds(xml_str, content_desc=text)
    if result:
        return result
    if case_insensitive:
        for attr in ['text', 'content-desc']:
            pattern = f'{attr}="([^"]*)"'
            for m in re.finditer(pattern, xml_str):
                val = m.group(1)
                if search_text in val.lower():
                    start = xml_str.rfind('<node ', 0, m.start())
                    if start == -1:
                        continue
                    end_tag = xml_str.find('>', start)
                    node_str = xml_str[start:end_tag+1]
                    bounds_match = re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', node_str)
                    if bounds_match:
                        x1, y1, x2, y2 = [int(g) for g in bounds_match.groups()]
                        return ((x1 + x2) // 2, (y1 + y2) // 2)
    return None

# ─── Popup Dismissal ─────────────────────────────────────────────────

def dismiss_popups(max_attempts=3):
    """
    Smart popup dismissal: instead of keyword-scanning the entire XML
    (which causes false positives like "Subscriptions" matching "subscribe"),
    we look for actual dismiss/close buttons. If a dismiss button exists,
    there's a popup — tap it. If not, the screen is clean.
    
    NEVER presses BACK — that exits the app entirely.
    """
    print("\n  🔍 Checking for popups/overlays...")
    
    # Dismiss button texts (exact text on popup buttons)
    DISMISS_TEXTS = [
        "No thanks", "No, thanks", "Not now", "Skip", "Dismiss", "Got it",
        "Maybe later", "Don't allow", "DENY", "I'll do it later",
        "Skip trial", "Skip for now", "Not interested",
    ]
    
    # Dismiss button resource IDs (only exist in popup overlays)
    DISMISS_RESOURCE_IDS = [
        "com.google.android.youtube:id/dismiss_button",
        "com.google.android.youtube:id/close_button", 
        "com.google.android.youtube:id/negative_button",
        "com.google.android.youtube:id/skip_button",
        "com.google.android.youtube:id/dialog_dismiss_button",
        "com.google.android.youtube:id/offer_dismiss_button",
        "android:id/button2",
    ]
    
    # Close button content descriptions
    CLOSE_DESCS = ["Close", "Dismiss", "Close ad"]
    
    for attempt in range(max_attempts):
        xml = dump_ui()
        if not xml:
            wait(2)
            continue
        
        dismissed = False
        
        # Strategy 1: Look for known dismiss button texts
        for text in DISMISS_TEXTS:
            pos = find_clickable_with_text(xml, text, case_insensitive=False)
            if pos:
                print(f"  ⚠️  Popup found! Dismiss button: '{text}' (attempt {attempt+1})")
                tap(pos[0], pos[1], f"dismiss: {text}")
                wait(2)
                dismissed = True
                break
        
        if dismissed:
            continue
        
        # Strategy 2: Look for known dismiss resource IDs
        for rid in DISMISS_RESOURCE_IDS:
            if rid in xml:
                pos = find_node_bounds(xml, resource_id=rid)
                if pos:
                    print(f"  ⚠️  Popup found! Resource: {rid.split('/')[-1]} (attempt {attempt+1})")
                    tap(pos[0], pos[1], f"dismiss: {rid}")
                    wait(2)
                    dismissed = True
                    break
        
        if dismissed:
            continue
        
        # Strategy 3: Look for close button by content-desc
        for desc in CLOSE_DESCS:
            pos = find_node_bounds(xml, content_desc=desc)
            if pos:
                print(f"  ⚠️  Popup found! Close button: '{desc}' (attempt {attempt+1})")
                tap(pos[0], pos[1], f"dismiss: {desc}")
                wait(2)
                dismissed = True
                break
        
        if dismissed:
            continue
        
        # No dismiss button found = no popup. Screen is clean.
        print("  ✅ No popups detected, screen is clean")
        return xml
    
    print("  ✅ Popup check complete")
    return dump_ui()


# ─── ADB Connection ──────────────────────────────────────────────────

def ensure_adb_connected():
    """Ensure ADB is connected to the device with retries."""
    print(f"\n[ADB] Ensuring device connection ({DEVICE})...")
    for attempt in range(5):
        result = subprocess.run("adb devices", shell=True, capture_output=True, text=True, timeout=10)
        devices_out = result.stdout or ""
        if DEVICE in devices_out:
            if "device" in devices_out.split(DEVICE)[1].split("\n")[0]:
                print(f"  ✅ Device {DEVICE} connected")
                return True
        
        print(f"  → Connection attempt {attempt+1}/5...")
        subprocess.run(f"adb connect {DEVICE}", shell=True, capture_output=True, timeout=10)
        wait(3, "waiting for connection")
    
    print("  ❌ Failed to connect to device!")
    return False


# ─── Upload Steps ────────────────────────────────────────────────────

def step_0_wake():
    print("\n[STEP 0] Waking up device...")
    adb("shell input keyevent 224")  # WAKEUP
    wait(1)
    adb("shell input keyevent 82")   # MENU (dismiss lock)
    wait(2, "letting lock screen clear")
    swipe(540, 1800, 540, 800, 300, "swipe up to unlock")
    wait(2)

def step_1_launch_youtube():
    print("\n[STEP 1] Launching YouTube...")
    adb("shell am force-stop com.google.android.youtube")
    wait(1)
    adb("shell am start -n com.google.android.youtube/.HomeActivity")
    wait(6, "YouTube loading")
    dismiss_popups(max_attempts=5)
    xml = dump_ui()
    if xml and "bottom_bar" in xml.lower():
        print("  ✅ YouTube home screen confirmed")
    else:
        adb("shell input keyevent 4")
        wait(2)
        dismiss_popups(max_attempts=3)

def step_2_tap_create():
    print("\n[STEP 2] Tapping '+' Create button...")
    xml = dump_ui()
    pos = find_node_bounds(xml, content_desc="Create") if xml else None
    if not pos:
        pos = find_clickable_with_text(xml, "Create") if xml else None
    tap(pos[0], pos[1], "Create (dynamic)") if pos else tap(540, 2137, "Create (fallback)")
    wait(3, "create menu opening")
    dismiss_popups(max_attempts=2)

def step_3_tap_add():
    print("\n[STEP 3] Tapping 'Add' (gallery import)...")
    xml = dump_ui()
    pos = find_clickable_with_text(xml, "Add") if xml else None
    tap(pos[0], pos[1], "Add (dynamic)") if pos else tap(101, 1791, "Add (fallback)")
    wait(3, "gallery loading")

def step_4_select_video_by_name(target_name, max_scrolls=12):
    """Select the gallery tile whose content-desc matches the target filename.

    The YouTube picker exposes each item's filename as its content-desc, so we
    match by name instead of blind coordinates. If the file isn't on screen we
    scroll down and look again, up to max_scrolls times.
    """
    print(f"\n[STEP 4] Selecting video by name: {target_name}")
    target = target_name.strip().lower()

    for attempt in range(max_scrolls + 1):
        xml = dump_ui()
        # Find a tile whose content-desc equals (or contains) the filename.
        best = None
        for m in re.finditer(r'<node[^>]*content-desc="([^"]*)"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', xml):
            desc = m.group(1).strip().lower()
            if desc == target or (target and target in desc and desc.endswith(('.mp4', '.mov', '.m4v', target))):
                x1, y1, x2, y2 = (int(m.group(i)) for i in range(2, 6))
                # Only consider grid tiles (reasonably sized, below the header).
                if (x2 - x1) > 150 and (y2 - y1) > 150 and y1 > 450:
                    best = ((x1 + x2) // 2, (y1 + y2) // 2)
                    break
        if best:
            tap(best[0], best[1], f"video tile '{target_name}' (matched by name)")
            wait(2, "video loading")
            return True
        # Not found yet — scroll the grid down to load more.
        print(f"  …'{target_name}' not visible (attempt {attempt+1}); scrolling")
        swipe(540, 1900, 540, 800, 500, "scroll picker to load more")
        wait(1.5)

    print(f"  ❌ Could not find '{target_name}' in the picker after scrolling")
    return False

def step_5_tap_next_gallery():
    print("\n[STEP 5] Tapping 'Next' on gallery...")
    xml = dump_ui()
    pos = find_clickable_with_text(xml, "Next") if xml else None
    tap(pos[0], pos[1], "Next (dynamic)") if pos else tap(793, 2098, "Next (fallback)")
    wait(5, "video preview loading")
    tap(540, 1000, "settle animation")
    wait(2)

def step_6_tap_done_trim():
    print("\n[STEP 6] Tapping 'Done' on trim screen...")
    xml = dump_ui()
    pos = find_clickable_with_text(xml, "Done") if xml else None
    tap(pos[0], pos[1], "Done (dynamic)") if pos else tap(945, 2103, "Done (fallback)")
    wait(5, "editor loading")
    tap(540, 1000, "settle animation")
    wait(2)

def step_7_tap_next_editor():
    print("\n[STEP 7] Tapping 'Next' on editor...")
    xml = dump_ui()
    pos = find_clickable_with_text(xml, "Next") if xml else None
    tap(pos[0], pos[1], "Next (dynamic)") if pos else tap(796, 2108, "Next (fallback)")
    wait(3, "'Add details' screen loading")

def step_8_tap_edit_thumbnail():
    print("\n[STEP 8] Tapping Edit thumbnail...")
    xml = dump_ui()
    pos = find_node_bounds(xml, content_desc="Edit thumbnail") if xml else None
    tap(pos[0], pos[1], "Edit thumbnail (dynamic)") if pos else tap(90, 316, "Edit thumbnail (fallback)")
    wait(12, "thumbnail editor loading")
    tap(540, 1000, "settle animation")
    wait(2)

def step_9_select_last_frame():
    print("\n[STEP 9] Selecting LAST FRAME on filmstrip...")
    xml = dump_ui()
    if xml and "filmstrip" in xml.lower():
        bounds_match = re.search(
            r'resource-id="com\.google\.android\.youtube:id/shorts_timeline_filmstrip"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', xml)
        if bounds_match:
            x1, y1, x2, y2 = [int(g) for g in bounds_match.groups()]
            tap(x2 - 6, (y1 + y2) // 2, "filmstrip far-right (dynamic)")
            wait(2, "frame updating")
            return
    tap(1040, 2101, "filmstrip far-right (fallback)")
    wait(2, "frame updating")

def step_10_tap_done_thumbnail():
    print("\n[STEP 10] Tapping Done checkmark...")
    xml = dump_ui()
    pos = find_node_bounds(xml, resource_id="com.google.android.youtube:id/edit_thumbnail_done") if xml else None
    tap(pos[0], pos[1], "Done (dynamic)") if pos else tap(978, 175, "Done (fallback)")
    wait(2, "returning to editor")

def step_11_enter_caption(title):
    """Enter the caption/title on the Add Details screen.
    After thumbnail Done, we're already on this screen — NO extra 'Next' needed.
    """
    print(f"\n[STEP 11] Entering caption: '{title[:50]}...'")
    xml = dump_ui()
    
    # Verify we're on "Add details" screen
    if xml and "Caption your Short" in xml:
        print("  ✅ Confirmed: on Add details screen")
    
    pos = find_clickable_with_text(xml, "Caption your Short") if xml else None
    tap(pos[0], pos[1], "Caption (dynamic)") if pos else tap(678, 340, "Caption (fallback)")
    wait(1, "keyboard opening")
    
    # Clear field first
    clear_field()
    type_text(title)
    wait(1, "text entered")
    adb("shell input keyevent 4")  # dismiss keyboard
    wait(1, "keyboard dismissed")

def _is_expanded(xml):
    """Heuristic for the expanded Add-details list. Right after expanding,
    'Show less' sits below the fold (not in the dump), so we rely on the
    number of full-width list rows: collapsed shows ~2, expanded shows >=5."""
    if "Show less" in xml:
        return True
    if find_node_bounds(xml, content_desc="Show more") is not None:
        return False  # the 'Show more' affordance still present => collapsed
    return len(full_width_clickable_rows(xml)) >= 5

def expand_show_more():
    """Ensure the 'Show more' section is expanded. Returns True if expanded
    (or already expanded). Tapping 'Show more' reveals Description / Attributes."""
    xml = dump_ui()
    if _is_expanded(xml):
        return True
    pos = find_node_bounds(xml, content_desc="Show more")
    if not pos:
        pos = find_clickable_with_text(xml, "Show more")
    if pos:
        tap(pos[0], pos[1], "Show more (expand)")
        wait(2, "options expanding")
        return _is_expanded(dump_ui())
    return False

def step_12_enter_description(description):
    """Open the 'Add description' sub-screen, type, and return via its own
    Back arrow. The description row is the 3rd row of the freshly-expanded
    list (Visibility, Select audience, Description) at a deterministic y.
    NEVER uses the system BACK key to navigate the flow.
    """
    if not description:
        print("\n[STEP 12] No description provided, skipping")
        return True

    print(f"\n[STEP 12] Entering description...")
    if not expand_show_more():
        print("  ⚠️  Could not expand 'Show more'; skipping description")
        return False

    # Freshly expanded list: Visibility(~974), Audience(~1133), Description(~1292).
    # Take the 3rd full-width clickable row to avoid hardcoding when possible.
    xml = dump_ui()
    rows = full_width_clickable_rows(xml)
    if len(rows) >= 3:
        y1, y2 = rows[2]
        desc_y = (y1 + y2) // 2
    else:
        desc_y = 1292
    tap(540, desc_y, "Add description row")
    wait(2, "description screen opening")

    # Verify the description sub-screen actually opened (Back arrow + an EditText,
    # and NOT still the Add details hub).
    xml = dump_ui()
    if on_add_details(xml) or "EditText" not in xml:
        print("  ⚠️  Description screen did not open; aborting description (no BACK pressed)")
        return False
    print("  ✅ On Add description screen")

    # Focus the EditText and type.
    em = re.search(r'class="android\.widget\.EditText"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', xml)
    if em:
        x1, y1, x2, y2 = [int(g) for g in em.groups()]
        tap((x1 + x2) // 2, (y1 + y2) // 2, "focus description field")
    else:
        tap(540, 287, "focus description field (fallback)")
    wait(1, "keyboard opening")

    type_text(description[:4500])
    wait(1, "description entered")
    adb("shell input keyevent 4")  # close keyboard only
    wait(1, "keyboard closed")

    # Return using the on-screen Back arrow, then verify we're back on Add details.
    if not tap_back_arrow():
        adb("shell input keyevent 4")  # last resort
    wait(2, "returning to Add details")
    if on_add_details():
        print("  ✅ Back on Add details")
        return True
    print("  ⚠️  Not on Add details after description")
    return False

def step_13_enter_tags(tags):
    """Open Attributes → 'Add tags' field → type → return via Back arrow.

    The 'Attributes' row is the last full-width row directly above 'Show less'
    at the bottom of the expanded list. We locate it relative to 'Show less'
    rather than by fragile fixed coordinates, and never use the system BACK key.
    """
    if not tags:
        print("\n[STEP 13] No tags provided, skipping")
        return True

    print(f"\n[STEP 13] Entering tags: '{tags[:60]}...'")

    if not expand_show_more():
        print("  ⚠️  Could not expand 'Show more'; skipping tags")
        return False

    # Scroll down until 'Show less' (bottom of the expanded list) is visible.
    xml = dump_ui()
    for _ in range(5):
        if "Show less" in xml:
            break
        swipe(540, 1700, 540, 800, 400, "scroll toward bottom of details")
        wait(1.5)
        xml = dump_ui()

    sl = find_node_bounds(xml, content_desc="Show less")
    if not sl:
        sl = find_clickable_with_text(xml, "Show less")
    if not sl:
        print("  ⚠️  Could not reach 'Show less'; skipping tags")
        return False

    # Attributes = the full-width clickable row with the greatest y2 that is
    # still above 'Show less'.
    sl_y = sl[1]
    rows = full_width_clickable_rows(xml)
    attr_row = None
    for y1, y2 in rows:
        if y2 <= sl_y + 10 and (attr_row is None or y2 > attr_row[1]):
            attr_row = (y1, y2)
    if not attr_row:
        print("  ⚠️  Could not locate Attributes row; skipping tags")
        return False
    tap(540, (attr_row[0] + attr_row[1]) // 2, "Attributes row")
    wait(2, "Attributes screen opening")

    # Verify the Attributes screen (has an 'Add tags' field).
    xml = dump_ui()
    pos = find_node_bounds(xml, content_desc="Add tags")
    if not pos:
        pos = find_clickable_with_text(xml, "Add tags")
    if not pos:
        print("  ⚠️  'Add tags' not found; aborting tags (no BACK pressed)")
        return False
    tap(pos[0], pos[1], "Add tags field")
    wait(1, "tags field active")

    # Enter tags ONE AT A TIME, committing each as its own chip with a real
    # comma key event. Typing the whole comma-separated string at once does
    # NOT tokenize into separate tags.
    tag_list = [t.strip() for t in tags.split(",") if t.strip()]
    print(f"  → entering {len(tag_list)} tags individually")
    for t in tag_list:
        type_text(t)
        wait(0.4, f"typed tag '{t}'")
        adb("shell input keyevent 55")  # KEYCODE_COMMA — commits the chip
        wait(0.4, "comma commit")
    adb("shell input keyevent 4")  # close keyboard only
    wait(1, "keyboard closed")

    if not tap_back_arrow():
        adb("shell input keyevent 4")
    wait(2, "returning to Add details")
    if on_add_details():
        print("  ✅ Back on Add details")
        return True
    print("  ⚠️  Not on Add details after tags")
    return False

def step_15_tap_upload():
    print("\n[STEP 15] Tapping 'Upload Short'...")

    # The Upload button lives in a fixed bottom container that is always
    # visible regardless of scroll position — no scrolling required.
    if not is_youtube_foreground():
        print("  ⚠️  YouTube is not in the foreground before upload — aborting to avoid a bad upload")
        return False

    xml = dump_ui()
    pos = find_node_bounds(xml, resource_id="com.google.android.youtube:id/upload_bottom_button")
    if not pos:
        pos = find_clickable_with_text(xml, "Upload Short")

    if pos:
        tap(pos[0], pos[1], "Upload Short")
    else:
        tap(801, 2115, "Upload Short (fallback)")
    wait(3, "upload starting")
    return True

def step_16_wait_for_upload():
    print("\n[STEP 16] Waiting for upload to complete...")
    max_wait = 300  # 5 minutes max
    poll_interval = 10
    elapsed = 0

    while elapsed < max_wait:
        wait(poll_interval, f"checking upload ({elapsed}s elapsed)")
        elapsed += poll_interval
        xml = dump_ui()
        if not xml:
            continue
        
        if "bottom_bar_container" in xml:
            print("  ✅ Main YouTube screen detected - upload complete!")
            return True
        if "upload complete" in xml.lower() or "uploaded" in xml.lower():
            print("  ✅ Upload complete detected!")
            return True
        if "Home" in xml and "Shorts" in xml and "Subscriptions" in xml:
            print("  ✅ YouTube home - upload done!")
            return True
        if "uploading" in xml.lower() or "processing" in xml.lower():
            print(f"  ⏳ Upload in progress... ({elapsed}s)")
            continue
        print(f"  ⏳ Waiting... ({elapsed}s)")

    print("  ⚠️  Timed out (5 min). Upload may still be processing.")
    return False

def step_17_cleanup():
    """Clear YouTube from recents and lock the screen."""
    print("\n[STEP 17] Cleaning up...")
    
    # Restore the user's keyboard (we may have switched to ADBKeyboard)
    restore_ime()

    # Force stop YouTube
    adb("shell am force-stop com.google.android.youtube")
    wait(1)

    # Go home
    adb("shell input keyevent 3")  # HOME
    wait(1)
    
    # Lock the screen
    adb("shell input keyevent 223")  # KEYCODE_SLEEP / power off screen
    wait(1)
    print("  ✅ YouTube closed, screen locked")


# ─── Video Push ──────────────────────────────────────────────────────

STAGE_DIR = "/sdcard/DCIM/Camera"

def staged_name_for(video_path):
    """Deterministic, space-free staging filename so the picker shows a unique,
    easily-matchable content-desc and shell quoting is never an issue."""
    base = os.path.basename(video_path)
    safe = re.sub(r'[^A-Za-z0-9._-]', '_', base)
    if not safe.lower().endswith((".mp4", ".mov", ".m4v")):
        safe += ".mp4"
    return "UP_" + safe

def push_video_to_phone(video_path):
    """Stage the video into the camera folder under a unique name so it appears
    in the picker. Returns the staged filename (to match in the picker) or None."""
    stage_name = staged_name_for(video_path)
    stage_path = f"{STAGE_DIR}/{stage_name}"
    print(f"\n[PUSH] Staging video as: {stage_name}")

    # Remove any previous staged copy of THIS name.
    adb(f'shell rm -f "{stage_path}"')
    wait(1)

    if IS_TERMUX:
        print("  → Local copy on phone...")
        import shutil
        try:
            shutil.copy(video_path, stage_path)  # copy, NOT copy2 (don't keep old mtime)
            print("  ✅ Local copy completed")
            push_ok = True
        except Exception as e:
            print(f"  ❌ Local copy failed: {e}")
            push_ok = False
    else:
        result = subprocess.run(
            f'adb -s {DEVICE} push "{video_path}" "{stage_path}"',
            shell=True, capture_output=True, text=True, timeout=300
        )
        push_ok = (result.returncode == 0)
        print(f"  ✅ Video pushed" if push_ok else f"  ❌ Push failed: {result.stderr}")

    if not push_ok:
        return None

    # CRITICAL: stamp the staged file with the CURRENT time. The picker sorts by
    # date, and older source clips would otherwise be buried deep in the grid
    # (this is exactly why 'Video 14' could not be found). touch -> now -> top.
    adb(f'shell touch "{stage_path}"')
    wait(1)
    adb(f'shell am broadcast -a android.intent.action.MEDIA_SCANNER_SCAN_FILE -d file://{stage_path}')
    wait(3, "media scan completing")
    return stage_name

def cleanup_phone_video(stage_name):
    """Remove the staged video from the phone."""
    if not stage_name:
        return
    stage_path = f"{STAGE_DIR}/{stage_name}"
    print("\n[CLEANUP] Removing staged video from phone...")
    adb(f'shell rm -f "{stage_path}"')
    adb(f'shell am broadcast -a android.intent.action.MEDIA_SCANNER_SCAN_FILE -d file://{stage_path}')
    wait(1)
    print("  ✅ Staged video removed")


# ─── MAIN ─────────────────────────────────────────────────────────────

def run_flow(video_path=None, title="", description="", tags="",
             skip_push=False, skip_cleanup=False, no_publish=False):
    """Run the full upload flow. Importable so callers can pass multi-line
    metadata directly (no shell-arg escaping). Returns 0 on success."""
    print("=" * 60)
    print("  YouTube Shorts FULL Upload Automation (ADB)")
    print("=" * 60)
    print(f"  Title: {title[:60]}...")
    print(f"  Desc:  {description[:60]}..." if description else "  Desc:  (none)")
    print(f"  Tags:  {tags[:60]}..." if tags else "  Tags:  (none)")
    print(f"  Video: {video_path}")
    print("=" * 60)

    if not ensure_adb_connected():
        print("❌ Cannot connect to device. Aborting.")
        return 1

    staged_name = None
    if video_path and not skip_push:
        staged_name = push_video_to_phone(video_path)
        if not staged_name:
            print("❌ Failed to push video. Aborting.")
            return 1
    elif video_path:
        staged_name = staged_name_for(video_path)

    # Switch to ADBKeyboard so multi-line descriptions / quotes type correctly.
    enable_adb_keyboard()

    try:
        step_0_wake()
        step_1_launch_youtube()
        step_2_tap_create()
        step_3_tap_add()
        if not step_4_select_video_by_name(staged_name):
            print("❌ Target video not found in picker. Aborting before any wrong upload.")
            restore_ime()
            cleanup_phone_video(staged_name)
            return 1
        step_5_tap_next_gallery()
        step_6_tap_done_trim()
        step_7_tap_next_editor()
        step_8_tap_edit_thumbnail()
        step_9_select_last_frame()
        step_10_tap_done_thumbnail()
        print("\n  ✅ THUMBNAIL SET TO LAST FRAME")

        step_11_enter_caption(title)
        step_12_enter_description(description)
        step_13_enter_tags(tags)

        if no_publish:
            print("\n🛑 --no-publish set: stopping BEFORE upload for validation.")
            restore_ime()
            return 0

        if not step_15_tap_upload():
            print("\n❌ Upload button not tapped (foreground/UI guard). Aborting before publish.")
            if not skip_cleanup:
                step_17_cleanup()
            return 1
        upload_ok = step_16_wait_for_upload()
    finally:
        restore_ime()

    if not skip_cleanup:
        step_17_cleanup()
    if video_path and not skip_push:
        cleanup_phone_video(staged_name)

    print("\n" + "=" * 60)
    print("  ✅ YOUTUBE SHORT UPLOADED SUCCESSFULLY!" if upload_ok
          else "  ⚠️  UPLOAD MAY STILL BE PROCESSING")
    print("=" * 60)
    return 0 if upload_ok else 1


def main():
    parser = argparse.ArgumentParser(description="YouTube Shorts Upload Automation via ADB")
    parser.add_argument("--video-path", help="Path to the video file to upload")
    parser.add_argument("--title", default="Testing Phone Automation", help="Video title/caption")
    parser.add_argument("--description", default="", help="Video description")
    parser.add_argument("--tags", default="", help="Comma-separated tags")
    parser.add_argument("--skip-push", action="store_true", help="Skip pushing video (use existing on phone)")
    parser.add_argument("--skip-cleanup", action="store_true", help="Skip post-upload cleanup")
    parser.add_argument("--no-publish", action="store_true", help="Run full flow but STOP before tapping Upload (safe validation)")
    args = parser.parse_args()
    return run_flow(
        video_path=args.video_path, title=args.title,
        description=args.description, tags=args.tags,
        skip_push=args.skip_push, skip_cleanup=args.skip_cleanup,
        no_publish=args.no_publish,
    )


if __name__ == "__main__":
    sys.exit(main())
