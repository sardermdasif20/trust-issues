# Trust Issues

MD Asif Sarder · University Politehnica of Bucharest

## Open the dashboard

On Windows x64, close the previous Trust Issues window with Ctrl+C and extract this ZIP into its own folder. In File Explorer, double-click `START-DEMO.cmd`. Choose **2. Connected ESP32** for your paired board, select its normal COM port, and wait for **ESP32 connected** and a changing sequence number. Choose **1. Simulator** to use `demo-node` and its virtual LED. Option **5** in `USB-SETUP.cmd` also opens the paired board.

Trust Issues uses the existing `%LOCALAPPDATA%\TrustIssuesSignal` profile. If you are upgrading directly from the earlier USB edition, the first default launch copies the previous `TrustIssuesUSB` device records and SQLite history there. The Linux and macOS profile is `trust-issues-signal` under `$XDG_DATA_HOME` or `~/.local/share`. Use a new `TRUST_DATA_DIR` only when you want a separate profile such as a fresh simulator session. If you previously used a custom storage location, automatic import uses the original default profile. Windows launchers inherit environment variables from their parent shell, so open from File Explorer for the standard profile.

## Test the light sensor in the simulator

1. Select **1. Simulator** and check that `demo-node` is online. If a saved board is selected, click **View live simulator**. If the demo is paused, click **Resume device**.
2. Click **Cover light sensor**. **Relative light** falls from about 63–73% to 10–20%. Click **Uncover light sensor** to restore the brighter reading.
3. For an LED response, leave the sensor uncovered, enable the **Low light** rule, set **At or below (%)** to **30**, choose **amber** and click **Save rule**. Cover the sensor and wait for an amber command ACK in **Command history**. The **Virtual LED** field shows its reported color. To hold the rule color, turn **RGB follows trust score** off while demonstrating this rule. With score colors enabled, the virtual LED resumes the score color after the rule command.
4. Choose **2. Connected ESP32** to test your physical light sensor and RGB LED. Cover the actual photoresistor. Use the same rule setup with a threshold between your own uncovered and covered readings.

## Make a lab anomaly change the real LED

1. Launch `START-DEMO.cmd`, choose **2. Connected ESP32**, and wait for **ESP32 connected**. If the board's score is below 100, reset it from **Trust score** first.
2. Open **Security lab** and turn on **Show lab alerts on ESP32 RGB**. The box displays the connected board's name.
3. Click **Sensor anomaly**. The fixed lab observation records a blocked case and adds **Simulated board alert** to the board's Integrity events. The board's score moves from **100 to 75** and its RGB target becomes **cyan**. The lab marks the event as simulated and leaves sensor measurements untouched.
4. Wait for the next verified readings. Click **Check the signed USB ACK**. Confirm that the `trust` command is `completed` and has an ACK sequence. The gateway delivers the LED command in a signed reply to the board's telemetry, and the board acknowledges it in a later reading.

Each blocked lab fixture can lower the board's demo score by up to 25 points while the box is on. Starting at 100, wait for the LED after each fixture to see green → cyan → magenta → amber → red. **Reset trust score** restores 100 and targets green. Linked alerts enable **RGB follows trust score** for that device. Turn that off under **Trust score** when you want manual control of a steady color. With the lab checkbox off, fixtures stay in the lab.

## Reset, recover, and show the score on RGB

Select the intended device under **View device**, then click **Trust score** in the top navigation.

| Control | What to verify |
| --- | --- |
| **Reset trust score** → **Restore to 100** | The selected device returns to 100 and **Trust score reset** appears in Integrity events. The audit row records the increase. The score action leaves the pairing, sequence check, sensor history and prior rejection evidence available. |
| **Start Signal Quest** | A device below 100 lights one progress block per verified reading. Five in a row earn up to +10, with a cap of 100. A rejected packet for that device restarts the streak. A timed-out or paused board earns points only once valid readings resume. Repeat the quest to recover more points. |
| **RGB follows trust score** | Each device can enable this separately. The gateway sends an ordinary signed LED command when the reported color differs from the score band. In **Command history**, look for origin `trust`, status `completed`, and its ACK number. Allow a few telemetry cycles. Manual and automation commands take priority and the band color resumes afterward. |

| Score | RGB | Dashboard tier |
| --- | --- | --- |
| 0–19 | Red | Critical |
| 20–39 | Amber | High alert |
| 40–59 | Magenta | Guarded |
| 60–79 | Cyan | Recovering |
| 80–100 | Green | Healthy |

The ESP32 RESET button restarts the hardware. Score controls live in the dashboard. This edition uses the existing RGB wiring and signed USB protocol. The LED combines digital channels, so the exact color mix depends on the diode.

## Repeatable assessment demo

1. Connect the physical board. Show temperature and humidity from the DHT11, the changing light reading when you cover the photoresistor, and the OLED. Wait 60 seconds for the PIR before walking past it.
2. Send a manual LED color, show the physical LED and signed ACK, and show the saved graph. Open a second browser tab and enable a motion or low-light automation. Trigger it and compare both tabs and the physical LED.
3. Stop the USB session and open the simulator. Reset its score to 100 if needed. Enable **RGB follows trust score**, then choose **Replay sample** and **Tamper with sample**. Show the recorded decisions and the score falling to 65, with the simulator reporting cyan on its next valid acknowledgment.
4. Start **Signal Quest** and capture the five progress blocks. On completion, the score rises to 75. Start again to reach 85 and observe green. Use **Reset trust score** to reach 100, then show both quest and reset audit rows. Export the event evidence from **Security evidence**.
5. For a separate traffic-rate demonstration, choose **Broker-rate fixture** in **Security lab** under Hardened policy. Show the simulated quarantine and release it from the lab controls. For a heartbeat demonstration, pause the simulator and wait for **Offline** while history stays visible.

The key technical evidence is HMAC verification, replay detection, a signed command ACK, SQLite history, browser updates in two clients and rule execution. The previous edition ZIP retains its editable 10-slide presentation and extended assessment material.

## New boards and source builds

See [the wiring guide](WIRING.md) before wiring new hardware. In `USB-SETUP.cmd`, option **1** uploads the standalone test and **2** shows its Serial results. Options **3** and **4** install and pair the dashboard firmware. Pair using the actual LED polarity and the measured direction of the photoresistor's raw reading. Use the native USB data port and normal serial COM port after the bootloader restarts. Already paired boards use option **5**.

From the extracted folder on Linux or macOS with Python 3.11 or newer:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r gateway/requirements.txt
python -m tools.launch --mode demo
```

For an already paired board, use `python -m tools.launch --mode usb --port /dev/ttyACM0`, substituting the actual port. For the setup menu, install `esptool==5.7.0` and run `python -m tools.board`.

The archive contains both firmware images and the built dashboard. Rebuild only if editing source:

```sh
npm --prefix dashboard ci
npm --prefix dashboard run build
python -m pip install platformio==6.2.0
python -m platformio run -d firmware -e esp32s3_n16r8
python -m platformio run -d firmware -e hardware_test_n16r8
python -m platformio run -d firmware -e esp32s3_n16r8 -t upload --upload-port COM12
```

Replace `COM12` with the actual board's port and choose the intended firmware profile when uploading. For the automated checks, install `tests/requirements.txt` and Chromium via `python -m playwright install chromium`, then run:

```sh
python -m unittest discover -s tests -v
python -m tests.browser_smoke
python -m tests.pixel_link_smoke
```

The Linux test suite covers score reset, replay protection, profile import, RGB bands and the signed USB ACK using a mock serial device. The browser test covers lab fixture → signed USB color command → device ACK, and the simulator test covers two clients, the quest and the audited reset. The original firmware images ship unchanged. Verify the actual LED colors and Windows COM-port behavior on your board.
