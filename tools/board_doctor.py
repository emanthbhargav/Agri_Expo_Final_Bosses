"""Find the ESP32 USB-serial port and report diagnostics.

Usage (from the project venv):
    python tools/board_doctor.py
"""
import platform
import subprocess
import sys

try:
    from serial.tools import list_ports
except ImportError:
    print("pyserial is not installed. Run: pip install -r requirements.txt")
    sys.exit(2)

KNOWN_CHIPS = {
    (0x10C4, 0xEA60): "Silicon Labs CP210x (common on ESP32 DevKits)",
    (0x10C4, 0xEA70): "Silicon Labs CP210x",
    (0x1A86, 0x7523): "CH340 (common on cheap ESP32 DevKits; needs CH340 driver)",
    (0x1A86, 0x55D4): "CH9102",
    (0x303A, 0x1001): "Espressif USB-JTAG/serial (native USB on newer chips)",
    (0x0403, 0x6001): "FTDI FT232",
}


def pnp_devices():
    if platform.system() != "Windows":
        return []
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command",
             "Get-CimInstance Win32_PnPEntity | Where-Object { $_.Name -match "
             "'COM\\\\d+|CP210|CH340|CH910|USB Serial|Silicon Labs' } | "
             "ForEach-Object { \"$($_.Status)|$($_.Name)|$($_.DeviceID)\" }"],
            text=True, stderr=subprocess.DEVNULL)
        return [line.strip() for line in out.splitlines() if line.strip()]
    except Exception:
        return []


def find_esp_port():
    """Return the most likely ESP32 port name or None."""
    preferred = []
    others = []
    for p in list_ports.comports():
        desc = "%s %s" % (p.description or "", p.manufacturer or "")
        vid_pid = (p.vid, p.pid)
        if vid_pid in KNOWN_CHIPS or any(k in desc.upper() for k in ("CP210", "CH340", "CH910", "USB SERIAL", "ESP32", "JTAG")):
            preferred.append(p.device)
        elif p.device and p.device.upper() not in ("COM1",):
            others.append(p.device)
    if preferred:
        return preferred[0]
    if len(others) == 1:
        return others[0]
    return None


def main():
    print("Serial ports visible to Windows:")
    ports = sorted(list_ports.comports(), key=lambda p: p.device)
    if not ports:
        print("  (none)")
    for p in ports:
        vidpid = ""
        if p.vid is not None and p.pid is not None:
            tag = KNOWN_CHIPS.get((p.vid, p.pid), "")
            vidpid = "  [%04X:%04X %s]" % (p.vid, p.pid, tag)
        print("  %-6s %s%s" % (p.device, p.description or "", vidpid))

    devs = pnp_devices()
    if devs:
        print("\nWindows PnP entries:")
        for line in devs:
            print("  " + line)

    port = find_esp_port()
    print("")
    if port:
        print("Most likely ESP32 port: %s" % port)
        print("Next steps:")
        print("  python tools/flash_micropython.py --port %s   (only if MicroPython is not installed yet)" % port)
        print("  python tools/deploy.py --port %s" % port)
        print("  python tools/monitor.py --port %s" % port)
        return 0

    print("No ESP32 USB-serial port found.")
    print("Checklist:")
    print("  1. Use a DATA cable (many USB cables are charge-only). The board LED is not enough.")
    print("  2. Device Manager -> Ports (COM & LPT): look for 'Silicon Labs CP210x' or 'USB-SERIAL CH340'.")
    print("  3. If it shows under 'Other devices' with a warning, install the matching driver:")
    print("     CP210x VCP driver (Silicon Labs) or CH340/CH341 driver (WCH).")
    print("  4. Try another USB port (prefer a USB 2.0 port on a desktop PC).")
    print("  5. If upload fails, hold the BOOT button, tap EN/RST, release BOOT, then retry.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
