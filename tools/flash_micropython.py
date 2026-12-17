"""Flash the official MicroPython ESP32_GENERIC firmware onto the board.

Usage:
    python tools/flash_micropython.py                # auto port, latest local/downloaded bin
    python tools/flash_micropython.py --port COM5 --baud 460800
    python tools/flash_micropython.py --firmware path/to/ESP32_GENERIC-xxxx.bin

If no local .bin exists in firmware_downloads/, the latest ESP32_GENERIC
stable build is downloaded from micropython.org. Target: classic ESP32
ESP32-D0WD with 4 MB flash (ESP32_GENERIC), flash offset 0x1000.
"""
import argparse
import os
import re
import subprocess
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DL_DIR = os.path.join(ROOT, "firmware_downloads")
DOWNLOAD_PAGE = "https://micropython.org/download/ESP32_GENERIC/"
FLASH_OFFSET = "0x1000"

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from board_doctor import find_esp_port  # noqa: E402


def find_local_bin():
    if not os.path.isdir(DL_DIR):
        return None
    bins = [f for f in os.listdir(DL_DIR) if f.startswith("ESP32_GENERIC-") and f.endswith(".bin")]
    if not bins:
        return None
    bins.sort(reverse=True)
    return os.path.join(DL_DIR, bins[0])


def download_latest():
    print("No local firmware image; looking up the latest ESP32_GENERIC build ...")
    req = urllib.request.Request(DOWNLOAD_PAGE, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        html = resp.read().decode("utf-8", "ignore")
    matches = re.findall(r'href="(/resources/firmware/ESP32_GENERIC-\d{8}-v[\d.]+\.bin)"', html)
    if not matches:
        matches = re.findall(r'(/resources/firmware/ESP32_GENERIC-[^"\']+\.bin)', html)
    if not matches:
        raise RuntimeError("Could not find an ESP32_GENERIC .bin on %s" % DOWNLOAD_PAGE)
    url = "https://micropython.org" + matches[0]
    os.makedirs(DL_DIR, exist_ok=True)
    dest = os.path.join(DL_DIR, os.path.basename(url))
    print("Downloading %s" % url)
    urllib.request.urlretrieve(url, dest)
    print("Saved %s (%d bytes)" % (dest, os.path.getsize(dest)))
    return dest


def run_esptool(args):
    cmd = [sys.executable, "-m", "esptool"] + args
    print("> " + " ".join(cmd))
    proc = subprocess.run(cmd)
    # esptool exits non-zero on some hosts only because of the final RTS reset
    # pulse, so callers verify the result with mpremote afterwards.
    return proc.returncode


def main():
    ap = argparse.ArgumentParser(description="Flash MicroPython ESP32_GENERIC firmware")
    ap.add_argument("--port", default=None, help="serial port, e.g. COM5 (auto-detected if omitted)")
    ap.add_argument("--baud", default="460800")
    ap.add_argument("--firmware", default=None, help="path to ESP32_GENERIC .bin")
    args = ap.parse_args()

    port = args.port or find_esp_port()
    if not port:
        print("No ESP32 port found. Run tools/board_doctor.py first.")
        return 1
    firmware = args.firmware or find_local_bin() or download_latest()
    if not os.path.isfile(firmware):
        print("Firmware image not found: %s" % firmware)
        return 1
    if os.path.getsize(firmware) < 500_000:
        print("Firmware image looks too small: %s" % firmware)
        return 1

    print("Port: %s   Firmware: %s" % (port, firmware))
    print("Step 1/2: erasing flash ...")
    run_esptool(["--port", port, "--baud", args.baud, "--chip", "esp32", "erase_flash"])
    time.sleep(1)
    print("Step 2/2: writing MicroPython at %s ..." % FLASH_OFFSET)
    run_esptool(["--port", port, "--baud", args.baud, "--chip", "esp32",
                 "write_flash", "-z", FLASH_OFFSET, firmware])
    time.sleep(1.5)

    print("Verifying ...")
    probe = subprocess.run(
        [sys.executable, "-m", "mpremote", "connect", port, "exec",
         "import sys; print(sys.implementation)"],
        capture_output=True, text=True, timeout=30)
    out = (probe.stdout or "") + (probe.stderr or "")
    if "micropython" in out.lower():
        print("MicroPython is running on %s." % port)
        print("Next: python tools/deploy.py --port %s" % port)
        return 0
    print("Could not verify MicroPython after flashing. Output:\n" + out)
    print("Tip: hold BOOT, tap EN/RST, release BOOT and retry, or check the CP210x/CH340 driver.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
