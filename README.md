# Trust Issues

Trust Issues is a local IoT demonstrator for the ESP32-S3. Its dashboard shows live temperature, humidity, light and motion readings, keeps a SQLite history, and lets you control an RGB LED manually or through sensor rules. A simulator provides virtual sensors and an LED so you can try the same workflow without hardware.

Individual IoT coursework by MD Asif Sarder at the University Politehnica of Bucharest.

## Quick start on Windows x64

1. Download the repository as a ZIP and extract it, or clone it with Git.
2. Double-click `START-DEMO.cmd`. Choose **1. Simulator** or **2. Connected ESP32**. For hardware mode, select the paired board's COM port.
3. If the browser does not open automatically, open the dashboard URL printed by the launcher. Press **Ctrl+C** in the launcher to end the session.

The repository includes the Windows x64 Python runtime and the built dashboard. For a new ESP32-S3 N16R8 board, follow the [wiring guide](docs/WIRING.md) and open `USB-SETUP.cmd` to flash and pair it.

## Try the simulator

Select **demo-node** and click **Cover light sensor**. The relative light reading should drop to around 10–20%. To trigger the virtual LED, uncover the sensor, enable the **Low light** rule, set the threshold to **30%**, choose **amber**, and save the rule. Cover the sensor again and look for the acknowledged command in **Command history**.

Under **Trust score**, **Signal Quest** awards up to 10 points after five consecutive verified readings when the selected device is below 100. Enable **RGB follows trust score** to see the current score band on its LED. Turn it off while demonstrating the low-light rule if you want the LED to stay amber.

## How it works

The ESP32 sends telemetry over USB serial. The Python gateway checks HMAC signatures and sequence numbers, stores readings and integrity events in SQLite, and returns signed LED commands. The device acknowledges commands in a later reading. The React dashboard displays readings, trust scores, automation rules, and command acknowledgments. The in-app security lab uses built-in fixtures to demonstrate integrity decisions and their effect on the trust score.

## Hardware and security model

The hardware build uses an ESP32-S3 N16R8, a DHT11 temperature and humidity sensor, a photoresistor, an HC-SR501 PIR motion sensor, an I²C OLED, and a common-anode RGB LED. See the [wiring guide](docs/WIRING.md) for the GPIO map and components.

HMAC authenticates messages and detects changes to signed data. Sequence checks reject old readings, and heartbeat monitoring flags an offline device. Telemetry remains readable on the serial connection, and a device with a compromised key can send authenticated false readings.

## Run from source

On Linux or macOS with Python 3.11 or newer, run these commands from the repository root:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r gateway/requirements.txt
python -m tools.launch --mode demo
```

For a paired board, use `python -m tools.launch --mode usb --port /dev/ttyACM0` and substitute your serial port. See the [project guide](docs/GUIDE.md) for dashboard and firmware builds, test commands, and demo walkthroughs.

| Directory | Contents |
| --- | --- |
| [dashboard](dashboard/) | React and TypeScript dashboard source |
| [gateway](gateway/) | FastAPI app, simulator, serial interface and trust scoring |
| [firmware](firmware/) | PlatformIO firmware and standalone hardware test |
| [release](release/) | Prebuilt dashboard and ESP32-S3 flash images |
| [runtime](runtime/) | Portable Windows x64 runtime |
| [tests](tests/) | Unit tests and browser smoke checks |
| [docs](docs/) | Setup guide, wiring diagrams and project material |
