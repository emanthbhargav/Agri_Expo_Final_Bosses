"""USB serial monitor / simple terminal for the ESP32 (115200 baud).

Usage:
    python tools/monitor.py                     # auto port, interactive
    python tools/monitor.py --port COM5
    python tools/monitor.py --capture 12        # non-interactive: print 12 s then exit

Interactive keys: type a CLI line (e.g. 'status', 'help', 'json') and press
Enter; Ctrl-C to quit. Opening the port resets the ESP32 via DTR/RTS; the
boot banner and telemetry are printed.
"""
import argparse
import sys
import threading
import time

import serial

sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from board_doctor import find_esp_port  # noqa: E402


def open_port(port, baud):
    ser = serial.Serial()
    ser.port = port
    ser.baudrate = baud
    ser.timeout = 0.1
    ser.dtr = False
    ser.rts = False
    ser.open()
    # Release reset lines so the ESP32 runs normally.
    ser.dtr = False
    ser.rts = False
    return ser


def capture(port, baud, seconds):
    ser = open_port(port, baud)
    # Pulse EN low briefly to get a clean boot banner.
    ser.dtr = False
    ser.rts = True
    time.sleep(0.1)
    ser.rts = False
    deadline = time.time() + seconds
    buf = b""
    try:
        while time.time() < deadline:
            data = ser.read(256)
            if data:
                sys.stdout.write(data.decode("utf-8", "replace"))
                sys.stdout.flush()
    finally:
        ser.close()
    return 0


def interactive(port, baud):
    ser = open_port(port, baud)
    stop = threading.Event()

    def reader():
        while not stop.is_set():
            try:
                data = ser.read(512)
            except Exception:
                break
            if data:
                sys.stdout.write(data.decode("utf-8", "replace"))
                sys.stdout.flush()

    t = threading.Thread(target=reader, daemon=True)
    t.start()
    print("\n[monitor] Connected to %s @ %d. Type CLI commands + Enter. Ctrl-C to quit." % (port, baud))
    try:
        while True:
            line = sys.stdin.readline()
            if not line:
                time.sleep(0.1)
                continue
            ser.write(line.encode("utf-8"))
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        time.sleep(0.2)
        ser.close()
    return 0


def main():
    ap = argparse.ArgumentParser(description="AGRI_SYNC serial monitor")
    ap.add_argument("--port", default=None)
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--capture", type=float, default=None, help="capture N seconds then exit")
    args = ap.parse_args()
    port = args.port or find_esp_port()
    if not port:
        print("No ESP32 port found. Run tools/board_doctor.py first.")
        return 1
    try:
        if args.capture is not None:
            return capture(port, args.baud, args.capture)
        return interactive(port, args.baud)
    except serial.SerialException as exc:
        print("Serial error on %s: %s" % (port, exc))
        print("Close any other program using the port (Arduino IDE, another monitor) and retry.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
