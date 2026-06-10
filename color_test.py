#!/usr/bin/env python3
"""color_test.py v4 - BGR565 big-endian to match setBitDepth(1)"""

import sys, time, glob, serial

SCREEN_W = 96
SCREEN_H = 64
BAUD     = 500000
MAGIC    = bytes([0xDE, 0xAD, 0xBE, 0xEF])

def find_port():
    candidates = glob.glob("/dev/cu.usbmodem*") or glob.glob("/dev/ttyACM*")
    if len(candidates) == 1: return candidates[0]
    if len(candidates) > 1:
        for i, p in enumerate(candidates): print(f"  [{i}] {p}")
        return candidates[int(input("  Select: ").strip())]
    return None

def make_solid(r, g, b):
    """BGR565 big-endian: high byte first, matching writePixel(color>>8) then (color)"""
    px = ((b & 0xF8) << 8) | ((g & 0xFC) << 3) | (r >> 3)
    hi = (px >> 8) & 0xFF
    lo = px & 0xFF
    return bytes([hi, lo]) * (SCREEN_W * SCREEN_H)

def xor_cs(data):
    cs = 0
    for b in data: cs ^= b
    return cs

def send(ser, data):
    cs = xor_cs(data)
    ser.write(MAGIC + data + bytes([cs]))
    ser.flush()
    return ser.readline().decode("utf-8", errors="ignore").strip()

def main():
    port = find_port()
    if not port: print("No device found."); sys.exit(1)
    print(f"Connecting on {port}...")
    ser = serial.Serial(port, BAUD, timeout=5)
    time.sleep(2)

    ser.reset_input_buffer()
    deadline = time.time() + 15
    ready = False
    while time.time() < deadline:
        ser.write(b"HELLO"); ser.flush(); time.sleep(0.3)
        while ser.in_waiting:
            if ser.readline().decode("utf-8", errors="ignore").strip() == "READY":
                ready = True; break
        if ready: break
    if not ready: print("No READY."); ser.close(); sys.exit(1)
    print("Connected!\n")

    for name, r, g, b in [("RED",255,0,0),("GREEN",0,255,0),("BLUE",0,0,255)]:
        print(f"{name}... ", end="", flush=True)
        ack = send(ser, make_solid(r, g, b))
        print(f"{ack} — what do you see?")
        time.sleep(3)

    ser.close()

if __name__ == "__main__":
    main()
