"""Scripted hardware smoke test: deploys nothing, only talks to the running
firmware over the USB serial service CLI and prints the board's replies.

Usage:
    python tools/hw_smoke.py [--port COM5]
"""
import argparse
import sys
import time

import serial

sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from board_doctor import find_esp_port  # noqa: E402


def read_for(ser, seconds):
    end = time.time() + seconds
    buf = b""
    while time.time() < end:
        chunk = ser.read(512)
        if chunk:
            buf += chunk
    return buf.decode("utf-8", "replace")


def send(ser, line, wait=0.6):
    ser.write((line + "\n").encode())
    ser.flush()
    time.sleep(wait)
    return read_for(ser, 0.4)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", default=None)
    args = ap.parse_args()
    port = args.port or find_esp_port()
    ser = serial.Serial(port, 115200, timeout=0.1)
    ser.dtr = False
    ser.rts = False
    # reset via EN to get a clean boot
    ser.rts = True
    time.sleep(0.1)
    ser.rts = False
    boot = read_for(ser, 2.0)
    print("--- boot ---")
    print(boot[-600:])
    for cmd in ["help", "status", "mode auto", "run z1 5", "stop all", "mode manual", "cal"]:
        out = send(ser, cmd)
        print("--- %s ---" % cmd)
        print(out.strip()[-900:])
    ser.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
