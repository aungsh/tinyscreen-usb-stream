#!/usr/bin/env python3
"""
slideshow_to_tinyscreen.py
Sends a folder of PNGs to TinyScreen+ with per-image display durations.

Usage:
  python3 slideshow_to_tinyscreen.py /path/to/folder

  Inside the folder, create a file called "durations.txt" to set
  how long each image shows (in seconds). Example:

    slide1.png 5
    slide2.png 2.5
    slide3.png 10

  Any image not listed will use the DEFAULT_DURATION below.

Requirements: pip install pyserial opencv-python numpy
"""

import sys, os, time, glob, serial, cv2
import numpy as np

SCREEN_W         = 96
SCREEN_H         = 64
BAUD_RATE        = 500000
MAGIC            = bytes([0xDE, 0xAD, 0xBE, 0xEF])
DEFAULT_DURATION = 3.0   # seconds per image if not specified in durations.txt

# ── helpers ────────────────────────────────────────────────────────────────

def find_port():
    import glob as g
    candidates = g.glob("/dev/cu.usbmodem*") or g.glob("/dev/ttyACM*")
    if len(candidates) == 1:
        print(f"  Found: {candidates[0]}")
        return candidates[0]
    elif len(candidates) > 1:
        for i, p in enumerate(candidates): print(f"  [{i}] {p}")
        return candidates[int(input("  Select: ").strip())]
    return None

def to_rgb565_be(frame_bgr):
    b = frame_bgr[:, :, 0].astype(np.uint16)
    g = frame_bgr[:, :, 1].astype(np.uint16)
    r = frame_bgr[:, :, 2].astype(np.uint16)
    px = ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)
    px_be = ((px >> 8) | ((px & 0xFF) << 8)).astype(np.uint16)
    return px_be.tobytes()

def scale_frame(frame):
    h, w = frame.shape[:2]
    scale = max(SCREEN_W / w, SCREEN_H / h)
    nw, nh = int(w * scale), int(h * scale)
    res = cv2.resize(frame, (nw, nh), interpolation=cv2.INTER_AREA)
    x = (nw - SCREEN_W) // 2
    y = (nh - SCREEN_H) // 2
    return res[y:y + SCREEN_H, x:x + SCREEN_W]

def xor_checksum(data: bytes) -> int:
    cs = 0
    for b in data: cs ^= b
    return cs

def send_frame(ser, frame_bgr):
    """Send one frame, retry up to 3 times. Returns True on success."""
    frame_bytes = to_rgb565_be(scale_frame(frame_bgr))
    cs = xor_checksum(frame_bytes)
    for attempt in range(3):
        ser.write(MAGIC + frame_bytes + bytes([cs]))
        ser.flush()
        ack = ser.readline().decode("utf-8", errors="ignore").strip()
        if ack == "OK":
            return True
        print(f"\n  Retry {attempt+1}/3...", end="")
        time.sleep(0.1)
    return False

def load_durations(folder):
    """Load per-image durations from durations.txt if it exists."""
    durations = {}
    path = os.path.join(folder, "durations.txt")
    if os.path.exists(path):
        with open(path) as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"): continue
                parts = line.rsplit(None, 1)
                if len(parts) == 2:
                    fname, secs = parts
                    try:
                        durations[fname.strip()] = float(secs)
                    except ValueError:
                        pass
        print(f"  Loaded durations.txt ({len(durations)} entries)")
    else:
        print(f"  No durations.txt found — all images will show for {DEFAULT_DURATION}s")
        print(f"  (Create durations.txt in your folder to set per-image times)")
    return durations

# ── main ───────────────────────────────────────────────────────────────────

def main():
    if len(sys.argv) < 2:
        print("Usage: python3 slideshow_to_tinyscreen.py /path/to/png/folder")
        sys.exit(1)

    folder = sys.argv[1]
    if not os.path.isdir(folder):
        print(f"Not a folder: {folder}"); sys.exit(1)

    # Collect PNGs (sorted by filename)
    images = sorted(
        glob.glob(os.path.join(folder, "*.png")) +
        glob.glob(os.path.join(folder, "*.jpg")) +
        glob.glob(os.path.join(folder, "*.jpeg"))
    )
    if not images:
        print("No PNG/JPG images found in folder."); sys.exit(1)

    durations = load_durations(folder)

    print(f"\nFound {len(images)} images in: {folder}")
    for img in images:
        name = os.path.basename(img)
        secs = durations.get(name, DEFAULT_DURATION)
        print(f"  {name:40s}  {secs}s")

    port = find_port()
    if not port:
        print("No TinyScreen+ found."); sys.exit(1)

    print(f"\nConnecting ({BAUD_RATE} baud)...")
    ser = serial.Serial(port, BAUD_RATE, timeout=3)
    time.sleep(2)

    print("Handshaking...")
    ser.reset_input_buffer()
    deadline = time.time() + 15
    ready = False
    while time.time() < deadline:
        ser.write(b"HELLO")
        ser.flush()
        time.sleep(0.3)
        while ser.in_waiting:
            line = ser.readline().decode("utf-8", errors="ignore").strip()
            if line == "READY":
                ready = True; break
        if ready: break

    if not ready:
        print("No READY received."); ser.close(); sys.exit(1)

    print("Connected! Starting slideshow...\n")
    print("  Controls: top-left button = Next image | Ctrl+C = Stop\n")

    idx = 0
    while idx < len(images):
        path = images[idx]
        name = os.path.basename(path)
        secs = durations.get(name, DEFAULT_DURATION)

        frame = cv2.imread(path)
        if frame is None:
            print(f"  Could not read {name}, skipping")
            idx += 1
            continue

        print(f"\r  [{idx+1}/{len(images)}] {name} ({secs}s)", end="", flush=True)

        ok = send_frame(ser, frame)
        if not ok:
            print(f"\n  Failed to send {name} after retries, skipping")
            idx += 1
            continue

        # Wait for duration, watching for button press (NEXT signal)
        deadline = time.time() + secs
        skip = False
        while time.time() < deadline:
            if ser.in_waiting:
                msg = ser.readline().decode("utf-8", errors="ignore").strip()
                if msg == "NEXT":
                    skip = True; break
            time.sleep(0.05)

        idx += 1

    print("\n\nSlideshow complete.")
    ser.close()

if __name__ == "__main__":
    main()
