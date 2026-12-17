"""Deploy the AGRI_SYNC MicroPython firmware to the ESP32 over USB.

Usage:
    python tools/deploy.py                 # auto port
    python tools/deploy.py --port COM5
    python tools/deploy.py --no-reset      # copy only, do not reboot

Copies boot.py, main.py, config/defaults.json, the agrisync package and
(if present) firmware/secrets.py to the device, then hard-resets it.

WDT-safe procedure: if the old firmware is running, it is stopped and
main.py is temporarily renamed + device reset so the copy runs at the
plain REPL (no 30 s watchdog can fire mid-copy). The new main.py is copied
in the same pass and the board is reset into the new firmware.
"""
import argparse
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FW_DIR = os.path.join(ROOT, "firmware")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from board_doctor import find_esp_port  # noqa: E402


def mpremote(port, args, timeout=120, check=False):
    cmd = [sys.executable, "-m", "mpremote", "connect", port] + args
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if check and proc.returncode != 0:
        raise RuntimeError("mpremote failed: %s\n%s\n%s" % (
            " ".join(args), proc.stdout, proc.stderr))
    return proc


def collect_files():
    """Return list of (local_path, remote_path)."""
    files = [
        (os.path.join(FW_DIR, "boot.py"), ":boot.py"),
        (os.path.join(FW_DIR, "main.py"), ":main.py"),
        (os.path.join(FW_DIR, "config", "defaults.json"), ":config/defaults.json"),
    ]
    pkg_root = os.path.join(FW_DIR, "agrisync")
    for dirpath, dirnames, filenames in os.walk(pkg_root):
        dirnames[:] = sorted(d for d in dirnames if d != "__pycache__")
        for fn in sorted(filenames):
            if not fn.endswith(".py"):
                continue
            local = os.path.join(dirpath, fn)
            rel = os.path.relpath(local, FW_DIR).replace("\\", "/")
            files.append((local, ":" + rel))
    secrets = os.path.join(FW_DIR, "secrets.py")
    if os.path.isfile(secrets):
        files.append((secrets, ":secrets.py"))
    return files


def ensure_dirs(port, dirs):
    code = (
        "import os\n"
        "for d in %r:\n"
        "    try:\n"
        "        os.mkdir(d)\n"
        "    except OSError:\n"
        "        pass\n"
        "print('dirs-ok')\n" % (dirs,)
    )
    proc = mpremote(port, ["exec", code], timeout=30)
    out = (proc.stdout or "") + (proc.stderr or "")
    if "dirs-ok" not in out:
        raise RuntimeError("Could not create device directories:\n" + out)


def main():
    ap = argparse.ArgumentParser(description="Deploy AGRI_SYNC firmware to the ESP32")
    ap.add_argument("--port", default=None)
    ap.add_argument("--no-reset", action="store_true")
    args = ap.parse_args()

    port = args.port or find_esp_port()
    if not port:
        print("No ESP32 port found. Run tools/board_doctor.py first.")
        return 1

    try:
        mp_ver = mpremote(port, ["exec", "import sys; print(sys.implementation)"], timeout=20)
    except Exception as exc:
        print("Could not talk to MicroPython on %s: %s" % (port, exc))
        print("Flash MicroPython first: python tools/flash_micropython.py --port %s" % port)
        return 1
    out = (mp_ver.stdout or "") + (mp_ver.stderr or "")
    if "micropython" not in out.lower():
        print("No MicroPython REPL on %s. Flash MicroPython first:\n  python tools/flash_micropython.py --port %s" % (port, port))
        return 1

    files = collect_files()
    dirs = ["config", "agrisync", "agrisync/domain", "agrisync/services", "agrisync/hal", "agrisync/store"]

    # 1) Park the old firmware so no watchdog runs during the copy.
    print("Stopping old firmware (if any) ...")
    park = (
        "import os, machine\n"
        "try:\n"
        "    if 'main.py' in os.listdir():\n"
        "        os.rename('main.py', 'main.py.bak')\n"
        "except Exception:\n"
        "    pass\n"
        "machine.reset()\n"
    )
    try:
        mpremote(port, ["exec", park], timeout=15)
    except Exception:
        pass
    time.sleep(2.0)

    # 2) Copy everything in one mpremote session.
    print("Deploying %d files to %s ..." % (len(files), port))
    ensure_dirs(port, dirs)
    for local, remote in files:
        if not os.path.isfile(local):
            raise RuntimeError("missing local file: " + local)
        proc = mpremote(port, ["fs", "cp", local, remote], timeout=60)
        if proc.returncode != 0:
            print("FAILED copying %s -> %s\n%s\n%s" % (local, remote, proc.stdout, proc.stderr))
            return 1
        print("  %-42s -> %s" % (os.path.relpath(local, ROOT), remote))

    # 3) Clean up the parked file and reset into the new firmware.
    cleanup = (
        "import os\n"
        "try:\n"
        "    os.remove('main.py.bak')\n"
        "except OSError:\n"
        "    pass\n"
    )
    try:
        mpremote(port, ["exec", cleanup], timeout=15)
    except Exception:
        pass
    if not args.no_reset:
        print("Resetting board ...")
        try:
            mpremote(port, ["reset"], timeout=15)
        except Exception:
            pass
        time.sleep(1.5)

    print("Deployed. Watch the board with: python tools/monitor.py --port %s" % port)
    return 0


if __name__ == "__main__":
    sys.exit(main())
