#!/usr/bin/env python3
"""
stream_to_tinyscreen.py v6
Usage: python3 stream_to_tinyscreen.py your_video.mp4
Requirements: pip install pyserial opencv-python numpy
"""

import sys, time, glob, serial, cv2
import numpy as np

SCREEN_W   = 96
SCREEN_H   = 64
BAUD_RATE  = 500000
TARGET_FPS = 2
MAGIC      = bytes([0xDE, 0xAD, 0xBE, 0xEF])

def find_port():
    candidates = glob.glob("/dev/cu.usbmodem*") or glob.glob("/dev/ttyACM*")
    if len(candidates) == 1:
        print(f"  Found: {candidates[0]}")
        return candidates[0]
    elif len(candidates) > 1:
        for i, p in enumerate(candidates): print(f"  [{i}] {p}")
        return candidates[int(input("  Select: ").strip())]
    return None

def to_bgr565_be(frame_bgr):
    """BGR565 big-endian — confirmed working format for TinyScreen+"""
    b = frame_bgr[:, :, 0].astype(np.uint16)
    g = frame_bgr[:, :, 1].astype(np.uint16)
    r = frame_bgr[:, :, 2].astype(np.uint16)
    px = ((b & 0xF8) << 8) | ((g & 0xFC) << 3) | (r >> 3)
    hi = (px >> 8).astype(np.uint8)
    lo = (px & 0xFF).astype(np.uint8)
    return np.stack([hi, lo], axis=-1).tobytes()

def scale_frame(frame):
    h, w = frame.shape[:2]
    if w == SCREEN_W and h == SCREEN_H:
        return frame  # already correct size, skip resize
    scale = max(SCREEN_W / w, SCREEN_H / h)
    nw, nh = int(w * scale), int(h * scale)
    res = cv2.resize(frame, (nw, nh), interpolation=cv2.INTER_AREA)
    x = (nw - SCREEN_W) // 2
    y = (nh - SCREEN_H) // 2
    return res[y:y + SCREEN_H, x:x + SCREEN_W]

def xor_cs(data):
    cs = 0
    for b in data: cs ^= b
    return cs

def main():
    if len(sys.argv) < 2:
        print("Usage: python3 stream_to_tinyscreen.py video.mp4")
        sys.exit(1)

    path = sys.argv[1]
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        print(f"Cannot open: {path}"); sys.exit(1)

    total   = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    src_fps = cap.get(cv2.CAP_PROP_FPS) or 30
    print(f"\nVideo: {path}")
    print(f"  {int(src_fps)} fps, {total} frames, ~{total/src_fps:.1f}s")
    print(f"  Streaming at {TARGET_FPS} fps → {SCREEN_W}x{SCREEN_H}\n")

    port = find_port()
    if not port:
        print("No TinyScreen+ found."); sys.exit(1)

    print(f"Connecting ({BAUD_RATE} baud)...")
    ser = serial.Serial(port, BAUD_RATE, timeout=3)
    time.sleep(2)

    print("Handshaking...")
    ser.reset_input_buffer()
    deadline = time.time() + 15
    ready = False
    while time.time() < deadline:
        ser.write(b"HELLO"); ser.flush(); time.sleep(0.3)
        while ser.in_waiting:
            if ser.readline().decode("utf-8", errors="ignore").strip() == "READY":
                ready = True; break
        if ready: break

    if not ready:
        print("No READY received."); ser.close(); sys.exit(1)

    print("Connected! Top-left button = Pause | Ctrl+C = Stop\n")

    step        = max(1, round(src_fps / TARGET_FPS))
    frame_delay = 1.0 / TARGET_FPS
    frame_idx   = 0
    sent        = 0
    errors      = 0
    t0          = time.time()
    paused      = False

    try:
        while frame_idx < total:
            while ser.in_waiting:
                msg = ser.readline().decode("utf-8", errors="ignore").strip()
                if msg == "PAUSE": paused = True;  print("\n  ⏸  Paused")
                elif msg == "PLAY": paused = False; print("\n  ▶  Playing")

            if paused: time.sleep(0.05); continue

            cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
            ret, frame = cap.read()
            if not ret: break

            frame_bytes = to_bgr565_be(scale_frame(frame))
            cs = xor_cs(frame_bytes)

            t_frame = time.time()
            ser.write(MAGIC + frame_bytes + bytes([cs]))
            ser.flush()

            ack = ser.readline().decode("utf-8", errors="ignore").strip()
            if ack == "ERR":
                errors += 1
                print(f"\n  Resync (errors: {errors})", end="")
                time.sleep(0.05)
                continue

            sent += 1
            elapsed = time.time() - t0
            fps_actual = sent / elapsed if elapsed > 0 else 0
            pct = frame_idx / max(total - 1, 1) * 100
            print(f"\r  Frame {sent:4d} | {pct:5.1f}% | {fps_actual:.1f} fps | errors: {errors}", end="", flush=True)

            sleep_for = frame_delay - (time.time() - t_frame)
            if sleep_for > 0: time.sleep(sleep_for)

            frame_idx += step

    except KeyboardInterrupt:
        print("\n\nStopped.")
    finally:
        cap.release()
        ser.close()
        print(f"\nDone. {sent} frames sent, {errors} errors.")

if __name__ == "__main__":
    main()
