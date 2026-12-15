# Physical build

Open the [interactive wiring viewer](wiring-viewer.html) in a browser to isolate one module at a time and highlight a jumper’s two ends. It works offline after extraction. Print or zoom into the [detailed breadboard layout](wiring-detailed.png) and the [close-up assembly sheet](wiring-closeups.png). Use the [electrical schematic](schematic.png) to trace how the nets connect. [Editable detailed layout](wiring-detailed.svg) · [Editable close-ups](wiring-closeups.svg) · [Editable schematic](schematic.svg)

The ESP32 stays beside the breadboard on a nonconductive surface. The two 22-pin rows shown use the Espressif DevKitC-1 reference header layout. Match the names printed on your exact board because N16R8 variants can use other header arrangements. The detailed layout uses illustrated module faces and enlarged labels so you can follow the jumpers. Rail labels such as **L13** and **R4** count holes from the left within each half. Those numbers belong to the drawing. On your own board you can use any empty hole in the matching rail half after checking continuity.

## If the ESP32 was getting hot

Keep the ESP32 disconnected from USB while you remove all modules and jumpers. Inspect the board for damage. Only if it looks and smells normal, test the bare board on a dry, nonconductive surface using its USB cable. If it gets hot quickly again, unplug it and stop using it. Once the bare board runs normally, add one component at a time with USB unplugged between changes. Check for sudden heating after each addition.

## Build in this order

1. **ESP32 alone.** Connect the native USB data port and upload the standalone test with `USB-SETUP.cmd` option 1. Its RGB GPIOs begin in input mode.
2. **Rails and DHT11.** With USB unplugged, wire 3V3 to the upper + left segment and GND to the upper − left segment. If upper − is split, bridge the two halves. Leave both lower rails unused. Use a meter in continuity mode on the unpowered board to check the split and confirm that 3V3 and GND do not show a sustained short. Connect the DHT11 and check its temperature and humidity in the hardware monitor.
3. **Photoresistor and OLED.** Add each module individually. Cover the photoresistor and record whether raw counts rise. Observe which OLED address responds. The board test reports the selected address.
4. **RGB LED.** Identify its common pin type using the resistor test below. Connect the four legs to separate upper strips in row A. Each resistor bridges the center gap, which electrically separates E from F. With all three resistors and the correct common connected, enable the RGB test in the monitor.
5. **PIR last.** Connect VCC directly to the ESP32’s USB-powered 5 V header and connect GND to shared ground. Leave OUT disconnected. With USB power and a multimeter in DC volts, wait at least 60 seconds, then measure OUT against GND in idle and while detecting movement. Connect OUT to GPIO10 with USB unplugged only if you verified **at most 3.3 V**. Stop before connecting OUT if the measured high exceeds 3.3 V.

The PIR uses a direct, insulated 5 V jumper. No breadboard rail should carry 5 V in this build. Arduino pin numbers refer to the printed **GPIO** labels, not physical header position or the order in the figure.

## Pin-by-pin table

| Part or contact | Connect to | Placement |
|---|---|---|
| ESP32 **3V3** | Upper + left, L3 | 3.3 V rail |
| ESP32 **GND** | Upper − left, L5 | Shared ground |
| Upper − L25 | Upper − R1 | Add the ground bridge if the rail is split |
| DHT11 left **S** | **GPIO4** | Grille facing you, pins down |
| DHT11 middle | Upper + left **3V3**, L13 | Grille facing you |
| DHT11 right **−** | Upper − **GND**, L15 | Grille facing you |
| Photoresistor **AO** | **GPIO5** | Use the AO label |
| Photoresistor **DO** | Open | Leave the pin free |
| Photoresistor **VCC** | Upper + left **3V3**, L19 | 3.3 V power |
| Photoresistor **GND** | Upper − **GND**, R4 | Shared ground |
| OLED leftmost **GND** | Upper − **GND**, R11 | Screen facing you, pins at top |
| OLED second **VCC** | Upper + left **3V3**, L23 | Screen facing you, pins at top |
| OLED third **SCL** | **GPIO13** | Clock |
| OLED rightmost **SDA** | **GPIO12** | Data |
| RGB **R** | **A8** | Red leg |
| RGB **common** | **A9** | **B9** to upper GND L7 for cathode, or upper 3V3 L9 for anode |
| RGB **G** | **A10** | Green leg |
| RGB **B** | **A11** | Blue leg |
| Red 220 Ω | **E8 ↔ F8** | Resistor crosses the center gap |
| Green 220 Ω | **E10 ↔ F10** | Resistor crosses the center gap |
| Blue 220 Ω | **E11 ↔ F11** | Resistor crosses the center gap |
| ESP32 **GPIO6** | **J8** | Red resistor input |
| ESP32 **GPIO7** | **J10** | Green resistor input |
| ESP32 **GPIO8** | **J11** | Blue resistor input |
| PIR **VCC** | ESP32 USB-powered **5V** | Direct wire, outside the breadboard rails |
| PIR **GND** | Upper − **GND**, R22 | Shared ground |
| PIR **OUT** | **GPIO10** | Connect only after measuring ≤3.3 V |

## Identify LED common type

Orient the legs as you identified them, **R, common, G, B** from left to right. Disconnect the three ESP32 GPIO wires while you test.

| Connection using one 220 Ω resistor | If red lights |
|---|---|
| Common → GND, red → 220 Ω → 3V3 | Common cathode |
| Common → 3V3, red → 220 Ω → GND | Common anode |

Switch off USB between tests. Use only one common jumper and exactly one resistor for each color. Select the verified type in the hardware monitor and again when pairing the main USB firmware.

## Component references

Product photos help identify the module types. PCB shape, silkscreen and pin spacing can differ by revision. [Espressif board](https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s3/esp32-s3-devkitc-1/user_guide_v1.1.html) · [DHT11](https://arduinomodules.info/ky-015-temperature-humidity-sensor-module/) · [Photoresistor](https://www.electronicscomp.com/ldr-light-sensor-module-india) · [PIR](https://www.adafruit.com/product/189) · [RGB LED](https://www.adafruit.com/product/159) · [Resistors](https://www.adafruit.com/product/2780) · [OLED](https://lastminuteengineers.com/oled-display-esp32-tutorial/)

## Tinkercad Circuit availability

The earlier public Tinkercad Circuits check showed Arduino and micro:bit examples. Opening its component tutorial editor required sign-in, so the exact board and module catalog entries could not be verified and no share link was created. The two diagrams above cover the actual wiring for the USB edition. [Autodesk Circuits](https://www.tinkercad.com/circuits) · [Component tutorial](https://www.tinkercad.com/learn/overview/O3TGIRML20FZS0U?type=circuits)
