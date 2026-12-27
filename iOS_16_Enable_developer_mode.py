#!/usr/bin/env python3
"""
iOS Developer Mode Enabler
--------------------------
Automates enabling iOS Developer Mode using pymobiledevice3.
"""

import json
import os
import re
import socket
import subprocess
import sys
import threading
import time

LIST_TIMEOUT = 60
# The device can show a "Trust This Computer?" prompt, and pymobiledevice3 waits for the answer.
STATUS_TIMEOUT = 120
# pymobiledevice3 waits up to 3 minutes for the device to come back after the restart.
ENABLE_TIMEOUT = 300
REVEAL_TIMEOUT = 30
# Limit for all result checks together.
RESULT_TIMEOUT = 60
# Match the complete message: a traceback of another error can also contain "passcode set".
PASSCODE_ERROR = re.compile(r"cannot enable developer.mode\b.*\bpasscode\b", re.IGNORECASE)
ANSI_COLOR = re.compile(r"\x1b\[[0-9;]*m")
LOG_PREFIX = re.compile(r"^\S+ \S+ \S+ \S+\[\d+\] [A-Z]+ ")

# On Windows, we need winreg to query Apple registry keys
if sys.platform == "win32":
    try:
        import winreg
    except ImportError:
        winreg = None
else:
    winreg = None


def check_itunes_drivers() -> bool:
    """
    Checks if Apple Mobile Device / iTunes drivers are installed on Windows.
    """
    # 1. Check if Apple's device service answers. The Microsoft Store apps run it
    # as a normal process, without the Windows service or the registry keys below.
    try:
        with socket.create_connection(("127.0.0.1", 27015), timeout=1):
            return True
    except OSError:
        pass

    # 2. Check if the Apple Mobile Device Service is running
    try:
        # Use the full path, because Windows also searches the current folder for programs.
        sc_path = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "sc.exe")
        result = subprocess.run(
            [sc_path, "query", "Apple Mobile Device Service"],
            capture_output=True,
            text=True,
            check=False
        )
        if result.returncode == 0 and "RUNNING" in result.stdout:
            return True
    except Exception:
        pass

    # 3. Check registry paths for Apple Mobile Device Support or iTunes
    if winreg:
        registry_paths = [
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Apple Inc.\Apple Mobile Device Support"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Apple Inc.\Apple Mobile Device Support"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Apple Computer, Inc.\iTunes"),
        ]
        for hive, path in registry_paths:
            try:
                with winreg.OpenKey(hive, path, 0, winreg.KEY_READ) as _:
                    return True
            except OSError:
                continue

    return False


def find_pymobiledevice3() -> list:
    """
    Returns the command that starts pymobiledevice3, or an empty list if it is not installed.
    The copy installed for this Python is preferred over another one on PATH.
    """
    try:
        import pymobiledevice3  # noqa: F401
        return [sys.executable, "-m", "pymobiledevice3"]
    except ImportError:
        # shutil.which also searches relative PATH entries and, on Windows, the current
        # folder. Those can contain an untrusted file.
        name = "pymobiledevice3.exe" if sys.platform == "win32" else "pymobiledevice3"
        for folder in os.environ.get("PATH", "").split(os.pathsep):
            executable = os.path.join(folder, name)
            if os.path.isabs(folder) and os.path.isfile(executable) and os.access(executable, os.X_OK):
                return [executable]
        return []


def clean_message(line: str) -> str:
    """
    Removes colors and the time, computer and process details from a pymobiledevice3 log line.
    """
    line = LOG_PREFIX.sub("", ANSI_COLOR.sub("", line)).rstrip()
    return "" if line.startswith("Run again with -v") else line


def run_pymobiledevice3(tool: list, args: list, timeout: float, live: bool = False) -> subprocess.CompletedProcess:
    """
    Runs one pymobiledevice3 command once and returns its result, whatever its exit code.
    With live=True its messages are also shown while it runs.
    Raises subprocess.TimeoutExpired if it does not finish in time.
    """
    # Without UTF-8, device names outside the Windows code page break the JSON output.
    # "python -m" also loads modules from the current folder, which can contain untrusted files.
    # PYTHONSAFEPATH stops that from Python 3.11 on, and cwd covers older versions.
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONSAFEPATH="1")
    command = tool + args
    process = subprocess.Popen(
        command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        encoding="utf-8", errors="replace", env=env,
        cwd=os.path.dirname(sys.executable) or None
    )
    messages = []

    def read_messages():
        for line in process.stderr:
            line = clean_message(line)
            if not line:
                continue
            messages.append(line)
            if live:
                print(f"    {line}")

    output = []
    readers = [
        threading.Thread(target=read_messages, daemon=True),
        threading.Thread(target=lambda: output.append(process.stdout.read()), daemon=True),
    ]
    for reader in readers:
        reader.start()
    try:
        # On Windows, Ctrl+C cannot interrupt one long wait.
        deadline = time.monotonic() + timeout
        while process.poll() is None:
            if time.monotonic() >= deadline:
                raise subprocess.TimeoutExpired(command, timeout)
            time.sleep(0.1)
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
        for reader in readers:
            reader.join(timeout=5)
    return subprocess.CompletedProcess(command, process.returncode, ANSI_COLOR.sub("", "".join(output)), "\n".join(messages))


def prompt_user(message: str) -> str:
    """
    Prints a message, explicitly flushes stdout, and reads a line from stdin.
    Raises EOFError when there is no input, so that callers do not ask again forever.
    """
    print(message, end="", flush=True)
    line = sys.stdin.readline() if sys.stdin else ""
    if not line:
        raise EOFError
    return line.strip()


def get_ios_major_version(version_str: str) -> int:
    """
    Parses the major version number from the product version string.
    Returns 0 if it cannot be parsed.
    """
    try:
        parts = version_str.split(".")
        if parts:
            return int(parts[0])
    except Exception:
        pass
    return 0


def list_connected_devices(tool: list) -> list:
    """
    Returns the iOS devices connected over USB as a list of dictionaries.
    Raises RuntimeError with the reason if they could not be read.
    """
    try:
        result = run_pymobiledevice3(tool, ["usbmux", "list", "--usb"], LIST_TIMEOUT)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"No answer within {LIST_TIMEOUT} seconds.")
    # Some versions report errors only on stderr and still exit with code 0.
    try:
        devices = json.loads(result.stdout)
    except ValueError:
        devices = None
    if result.returncode != 0 or not isinstance(devices, list):
        raise RuntimeError(result.stderr or f"pymobiledevice3 exited with code {result.returncode}.")
    return devices


def get_developer_mode_status(tool: list, udid: str, timeout: float = STATUS_TIMEOUT, live: bool = False):
    """
    Returns True or False, or None if the device did not report its Developer Mode status.
    """
    try:
        result = run_pymobiledevice3(tool, ["amfi", "developer-mode-status", "--udid", udid], timeout, live)
    except subprocess.TimeoutExpired:
        return None
    return {"true": True, "false": False}.get(result.stdout.strip().lower())


def wait_for_developer_mode(tool: list, udid: str) -> bool:
    """
    Checks the status a few times, because the device can still be starting its services.
    """
    deadline = time.monotonic() + RESULT_TIMEOUT
    for _ in range(5):
        if get_developer_mode_status(tool, udid, max(deadline - time.monotonic(), 1)):
            return True
        if time.monotonic() >= deadline:
            break
        time.sleep(2)
    return False


def print_settings_steps():
    print("  1. Open Settings > Privacy & Security > Developer Mode.")
    print("  2. Turn it on and tap Restart.")
    print("  3. After the restart, unlock the device, tap Turn On and enter your passcode.")


def enable_developer_mode(tool: list, udid: str) -> int:
    """
    Sends the enable request once, checks the result, and returns the exit code.
    """
    print("[*] Turning on Developer Mode. This can take up to 5 minutes.")
    print("    Keep the device connected.")
    try:
        result = run_pymobiledevice3(tool, ["amfi", "enable-developer-mode", "--udid", udid], ENABLE_TIMEOUT, live=True)
        messages = result.stdout + result.stderr
    except subprocess.TimeoutExpired:
        messages = ""
        print(f"[-] The device did not finish within {ENABLE_TIMEOUT // 60} minutes.", file=sys.stderr)

    if PASSCODE_ERROR.search(messages):
        print()
        print("[-] iOS does not let a computer turn on Developer Mode while a passcode is set.")
        print("    You do not need to remove the passcode. Turn it on in Settings instead:")
        print_settings_steps()
        # This makes the setting visible. If it fails, the last step below still helps.
        try:
            run_pymobiledevice3(tool, ["amfi", "reveal-developer-mode", "--udid", udid], REVEAL_TIMEOUT)
        except subprocess.TimeoutExpired:
            pass
        print("    If Developer Mode is not in the list, close Settings and open it again.")
        print("    If it is still missing, install an app with a tool such as Sideloadly or AltStore.")
        return 1

    print("[*] Checking the result...")
    if wait_for_developer_mode(tool, udid):
        print("[+] Developer Mode is on.")
        return 0

    print("[-] Could not confirm that Developer Mode is on.", file=sys.stderr)
    print("    If the device restarted, unlock it and tap Turn On if it asks.", file=sys.stderr)
    print("    Then run this tool again to check. It does not restart the device without asking.", file=sys.stderr)
    return 1


def main() -> int:
    # Device names can contain characters that this console or output file cannot show.
    # Line buffering keeps progress and error messages in order when output is redirected.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace", line_buffering=True)

    print("==============================================")
    print("   iOS Developer Mode Enabler Tool (iOS 16)   ")
    print("==============================================")
    print()

    # Step 1: Check Windows Drivers
    if sys.platform == "win32":
        print("[*] Checking Apple/iTunes USB drivers...")
        if not check_itunes_drivers():
            print("[-] WARNING: Apple Mobile Device Support drivers were not detected.")
            print("    Install iTunes or the 'Apple Devices' app, open it, and run this tool again.")
            print()
            choice = prompt_user("Do you want to attempt to proceed anyway? (y/N): ").lower()
            if choice != 'y':
                print("[*] Exiting.")
                sys.exit(1)
        else:
            print("[+] Apple/iTunes drivers detected.")

    # Step 2: Check pymobiledevice3 installation
    print("[*] Checking for pymobiledevice3...")
    tool = find_pymobiledevice3()
    if not tool:
        print("[-] ERROR: pymobiledevice3 was not found on your system.", file=sys.stderr)
        print("    Install it with one of these commands:", file=sys.stderr)
        print("    Windows: python -m pip install -U pymobiledevice3", file=sys.stderr)
        print("    Linux:   pipx install pymobiledevice3", file=sys.stderr)
        print("    On Linux, if it is already installed, run 'pipx ensurepath' and open a new terminal.", file=sys.stderr)
        print()
        sys.exit(1)
    else:
        print("[+] pymobiledevice3 detected.")

    # Step 3: Discover connected devices
    print("[*] Discovering connected iOS devices...")
    try:
        devices = list_connected_devices(tool)
    except RuntimeError as e:
        print("[-] ERROR: Could not read the connected devices.", file=sys.stderr)
        print(f"    {e}", file=sys.stderr)
        print("    Unlock the device, disconnect other iOS devices, and try again.", file=sys.stderr)
        if sys.platform == "win32":
            print("    If this does not help, open iTunes or 'Apple Devices', or restart the PC.", file=sys.stderr)
        else:
            print("    On Linux, also make sure that usbmuxd is installed.", file=sys.stderr)
        print("    An old pymobiledevice3 can also cause this. Update it if the error stays.", file=sys.stderr)
        return 1

    if not devices:
        print("[-] No iOS devices detected. Please make sure:")
        print("    1. The device is connected via USB.")
        print("    2. The device is unlocked.")
        print("    3. You have tapped 'Trust This Computer' on the device screen.")
        print()
        sys.exit(1)

    # Step 4: Device Selection
    selected_device = None
    if len(devices) == 1:
        selected_device = devices[0]
        print(f"[+] Found device: {selected_device.get('DeviceName', 'iPhone')} ({selected_device.get('DeviceClass', 'Unknown')})")
        print(f"    iOS Version: {selected_device.get('ProductVersion', 'Unknown')}")
        print(f"    UDID:        {selected_device.get('UniqueDeviceID', 'Unknown')}")
        print()
    else:
        print(f"[+] Found {len(devices)} connected devices:")
        for idx, dev in enumerate(devices):
            print(f"  {idx + 1}) {dev.get('DeviceName', 'iPhone')} ({dev.get('DeviceClass', 'Unknown')})")
            print(f"     iOS Version: {dev.get('ProductVersion', 'Unknown')}")
            print(f"     UDID:        {dev.get('UniqueDeviceID', 'Unknown')}")
            print()

        while True:
            try:
                choice_str = prompt_user(f"Select a device (1-{len(devices)}) or 'q' to quit: ")
                if choice_str.lower() == 'q':
                    print("[*] Exiting.")
                    sys.exit(0)
                choice_idx = int(choice_str) - 1
                if 0 <= choice_idx < len(devices):
                    selected_device = devices[choice_idx]
                    break
                else:
                    print("Invalid selection. Please choose a number in range.")
            except ValueError:
                print("Invalid input. Please enter a number.")

    udid = selected_device.get("UniqueDeviceID")
    if not udid:
        print("[-] ERROR: Could not retrieve device UDID.", file=sys.stderr)
        sys.exit(1)

    # Step 4.5: iOS Version Verification (Support iOS 16 only)
    version_str = selected_device.get('ProductVersion', '')
    major_version = get_ios_major_version(version_str)

    if major_version == 0:
        print("[-] ERROR: Could not read the iOS version. Unlock the device and try again.", file=sys.stderr)
        return 1
    elif major_version >= 17:
        print()
        print(f"[-] This tool supports only iOS 16. Your device is running iOS {version_str}.")
        print("    Turn on Developer Mode on the device:")
        print_settings_steps()
        print("    If Developer Mode is not in the list, first install an app with a tool")
        print("    such as Sideloadly or AltStore.")
        return 1
    elif major_version < 16:
        print()
        print(f"[*] Note: Your device is running iOS {version_str}.")
        print("    Developer Mode was introduced in iOS 16.")
        print("    For iOS 15 and lower, Developer Mode is not required")
        print("    to run development apps.")
        print("[*] Exiting.")
        sys.exit(0)

    # Step 5: Check the current state. This also asks for trust if it is missing.
    print("[*] Checking Developer Mode...")
    print("    Unlock the device. If it asks, tap Trust and enter your passcode.")
    status = get_developer_mode_status(tool, udid, live=True)
    if status is None:
        print("[-] ERROR: Could not read the Developer Mode status.", file=sys.stderr)
        print("    Disconnect the device and connect it again. Unlock it, tap Trust, and try again.", file=sys.stderr)
        return 1
    if status:
        print("[+] Developer Mode is already on. Nothing to do.")
        return 0

    # Step 6: Confirmation
    print()
    print("[!] Turning on Developer Mode restarts your device and reduces its security.")
    print("    Use it only if you need to run apps that you develop or sideload.")
    print("    After the restart, this tool confirms the 'Turn On Developer Mode?' prompt for you.")
    print("    If the device has a passcode, it does not restart. You then get the steps for Settings.")
    print()
    confirm = prompt_user("Do you want to turn on Developer Mode? (y/N): ").lower()
    if confirm != 'y':
        print("[*] Cancelled. Exiting.")
        return 0

    # Step 7: Enable and verify
    return enable_developer_mode(tool, udid)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except EOFError:
        print("\n[-] ERROR: No input is available. Run this tool in a terminal window.", file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        print("\n[*] Interrupted. If the device was already restarting, Developer Mode can still turn on.")
        sys.exit(130)
