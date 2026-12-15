# Trust Issues

**Secure IoT telemetry and integrity monitoring**

Trust Issues is a local IoT monitoring project for a small equipment room. An ESP32-S3 reads temperature, humidity, relative light, and motion. A web dashboard displays live readings, stores measurement history, and controls a physical RGB LED. The gateway checks each reading’s signature and sequence number before accepting it.

**Author:** MD Asif Sarder  
**Institution:** University Politehnica of Bucharest  
**Project type:** Individual IoT coursework

## Features

- Live temperature and humidity from a DHT11, relative light from a photoresistor, and motion from an HC-SR501 PIR sensor.
- Local sensor display on a 0.96-inch I²C OLED.
- Two-way RGB LED control. The dashboard marks a command complete after receiving a matching signed acknowledgment from the device.
- Measurement history stored in SQLite.
- Low-light and motion rules that can change the RGB LED automatically.
- Real-time updates across multiple browser tabs using server-sent events.
- HMAC-SHA256 verification with a per-device key, sequence checks for replay detection, and heartbeat monitoring.
- An integrity event log, a per-device trust score, and a simulator for testing without hardware.

## Hardware

| Component | Purpose |
| --- | --- |
| ESP32-S3 N16R8 | Reads sensors, controls outputs, and communicates with the gateway over USB |
| DHT11 | Measures temperature and humidity |
| Photoresistor module | Measures relative light |
| HC-SR501 PIR | Detects motion |
| SSD1306-compatible I²C OLED | Shows readings locally |
| Common-anode RGB LED and three 220 Ω resistors | Provides a visible status indicator and demonstrates two-way control |

See [the wiring guide](docs/WIRING.md) for the GPIO map, power connections, and PIR output voltage check.

## Software

- **Firmware:** Arduino C++ and PlatformIO
- **Gateway:** Python and FastAPI
- **Storage:** SQLite
- **Dashboard:** React, TypeScript, and Vite
- **Device connection:** Native USB serial

## Run on Windows

Use the packaged Windows release. Extract the ZIP before running the launchers.

1. Open `START-DEMO.cmd`.
2. Choose **1. Simulator** to explore the dashboard using virtual sensors and a virtual LED.
3. Choose **2. Connected ESP32** to use an already paired board. Select its COM port and wait for **ESP32 connected**.
4. For a new board, use `USB-SETUP.cmd` to test the hardware, upload the dashboard firmware, and pair the device.

See [the project guide](docs/GUIDE.md) for setup, source builds, and troubleshooting.

## Demo

1. Connect the ESP32 and cover the physical photoresistor. Watch the relative light reading change.
2. Send a color from the dashboard. Show the physical RGB LED and the corresponding ACK in **Command history**.
3. Reopen the dashboard and show the saved readings in **Sensor history**.
4. Enable the PIR motion rule and open two browser tabs. Walk past the sensor and watch the LED and both tabs update.
5. In **Security lab**, enable **Show lab alerts on ESP32 RGB** and run **Sensor anomaly**. The dashboard labels the incident as simulated. The RGB command and acknowledgment travel over the real USB connection.

## Security scope

HMAC authenticates messages and detects changes to signed data. Sequence checks reject old readings, and heartbeat monitoring detects when accepted readings stop. USB telemetry remains readable. A device with a compromised key can still send authenticated false readings.

The simulator supports repeatable software tests. The physical build demonstrates actual sensor readings, LED output, and device acknowledgments.

## Repository layout

- `firmware/` — ESP32 firmware and PlatformIO profiles
- `gateway/` — USB communication, verification, storage, and automation
- `dashboard/` — React web interface
- `docs/` — setup guide, wiring diagrams, and project documentation
- `tests/` — automated software and simulated USB checks
