# iOS Developer Mode Enabler Tool for iOS 16

A simple Python utility to enable Developer Mode on connected iOS 16 devices using `pymobiledevice3`, designed for Windows and Linux environments where Xcode is unavailable.

## Supported iOS Versions

- **iOS 16**: **Supported**. The script turns on Developer Mode over USB and restarts the device. If the device has a passcode, iOS does not allow this from a computer. The script then shows the setting on the device and tells you how to turn it on there. You do not need to remove the passcode.
- **iOS 15 and lower**: **Not Required**. Developer Mode was introduced in iOS 16. Local developer-signed apps run natively without it.
- **iOS 17 and later**: **Not Supported** by this script. Turn on Developer Mode on the device in **Settings** > **Privacy & Security** > **Developer Mode**. If it is not in the list, first install an app with a signing utility such as Sideloadly or AltStore.

## Prerequisites

Before running the script, make sure you have the following installed on your machine:

1. **Python 3.9 or later**: Get it from [python.org](https://www.python.org/downloads/) or your Linux distribution. Verify by running `python --version`.
2. **iTunes / Apple Devices Drivers (Windows only)**:
   - For the tool to detect and communicate with your iOS device over USB, you must have Apple's USB drivers installed.
   - You can install these by downloading and installing **iTunes** (via the Microsoft Store or Apple website) or the **Apple Devices** app.
   - Open iTunes or Apple Devices once after you install it. If the script cannot read the device, open the app again or restart the PC.
3. **usbmuxd (Linux only)**: Install it from your distribution, for example with `sudo apt install usbmuxd`.
4. **USB Connection**:
   - Connect your iPhone/iPad to your computer via USB.
   - Unlock your device and tap **"Trust This Computer"** (entering your passcode if prompted).

## Installation

Download this repository (**Code** > **Download ZIP**) and extract it. Then install the required `pymobiledevice3` library.

Windows:

```bash
python -m pip install -U pymobiledevice3
```

Linux, where many distributions do not allow a system-wide `pip install`:

```bash
sudo apt install pipx
pipx ensurepath
pipx install pymobiledevice3
```

Then open a new terminal. To update the library later, run `pipx upgrade pymobiledevice3`.

## Usage

1. Open your terminal/command prompt.
2. Navigate to the script's directory.
3. Run the script (on Linux, use `python3` if `python` is not found):

```bash
python iOS_16_Enable_developer_mode.py
```

### How it works:
1. **System Diagnostics**: The script will verify that your Apple USB drivers are active and that `pymobiledevice3` is installed.
2. **Device Discovery**: The script will check for connected iOS devices.
   - If one device is found, it will display its name, model, iOS version, and UDID.
   - If multiple devices are found, it will prompt you to select the correct one.
3. **Status Check**: The script reads the Developer Mode status and stops if it is already on. If the device asks, unlock it and tap **Trust**.
4. **Confirmation Prompt**: You will be asked if you want to proceed. Developer Mode reduces the security of the device, so use it only if you need it. To turn it off later, use the same switch in **Settings** > **Privacy & Security** > **Developer Mode** and restart the device.
5. **Automatic Restart**: If no passcode is set, the script sends the request once. **Your iOS device restarts.** Keep it connected. The script waits up to 5 minutes and confirms the prompt after the restart for you.
6. **Result**: The script checks the status again. It reports success only if Developer Mode is on.

## Support this project

<p align="center"><sub><sub>
  <a href="https://github.com/sponsors/NightMean"><img src="https://raw.githubusercontent.com/NightMean/NightMean/main/assets/sponsors/sponsor-github.png" width="184" height="37" alt="Sponsor NightMean on GitHub"></a>
  <a href="https://www.buymeacoffee.com/nightmean"><img src="https://raw.githubusercontent.com/NightMean/NightMean/main/assets/sponsors/sponsor-buy-me-a-coffee.png" width="132" height="37" alt="Buy me a coffee"></a>
  <a href="https://ko-fi.com/nightmean"><img src="https://raw.githubusercontent.com/NightMean/NightMean/main/assets/sponsors/sponsor-ko-fi.png" width="184" height="37" alt="Support me on Ko-fi"></a>
</sub></sub></p>

## Credits

- **[doronz88](https://github.com/doronz88/pymobiledevice3)** — Built the pymobiledevice3 library.

## License

Licensed under the [GPL-3.0 license](LICENSE).