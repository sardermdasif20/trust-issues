# Trust Issues
## Oral presentation and individual Q&A

MD Asif Sarder · University Politehnica of Bucharest  
Solo developer

### Oral presentation · about four minutes

| Time | Show | Say |
| --- | --- | --- |
| 0:00–0:35 | Slides 1–3 | “I built Trust Issues to monitor a small equipment room. I put together the hardware, firmware, gateway, and dashboard. My goal was to show the readings and whether the system had accepted them as authentic and fresh.” |
| 0:35–1:15 | Slides 4–5 | “The ESP32 reads the DHT11, the light module and the PIR. It drives an OLED and a common-anode RGB LED. The modules share ground. The PIR takes 5 V from the board's USB-powered header, and I check its signal voltage before connecting it to GPIO10.” |
| 1:15–2:05 | Slides 6–8 | “The ESP32 sends signed readings over USB. FastAPI checks the HMAC and sequence number, stores accepted readings in SQLite, and streams updates to React. Commands go back to the device. The dashboard marks the RGB command complete after the board acknowledges it.” |
| 2:05–3:35 | Slide 9 and video | “Here is the physical board. I’ll cover the light sensor, send an RGB command and show its acknowledgment, then trigger a PIR rule while both browser tabs are open.” |
| 3:35–4:00 | Slide 10 | “The main result is a working loop between sensors, a verified dashboard and a physical actuator. I can distinguish a real device outage from a labeled simulation in the security lab.” |

### Recording checklist · 60–90 seconds

- **0–15 s** — Show the board next to the dashboard. Wait for **ESP32 connected**. Point to the temperature and humidity readings and cover the physical photoresistor so the light percentage changes.
- **15–35 s** — Send an RGB color. Keep the physical LED in view and pause on **Command history** long enough to show **completed** and the ACK number.
- **35–50 s** — Show **Sensor history**. If recording in cuts, reopen the gateway and show that the earlier readings are still present.
- **50–75 s** — Show two tabs, enable the **Motion detected** rule and walk past the PIR after it has warmed up. Show the LED change and both tabs update on their own.
- **Optional closing shot** — Use **Security lab → Show lab alerts on ESP32 RGB → Sensor anomaly**. Starting from 100 with score RGB enabled, show the simulated alert at 75, the cyan target, and the real USB response.

Embed the clip on slide 9 or keep it as a separate video beside the PowerPoint. Record from **Connected ESP32** mode for the hardware evidence.

### Individual Q&A

**What did you build yourself?**  
I handled hardware assembly and wiring, ESP32 firmware, the FastAPI gateway, SQLite persistence, the React dashboard, and testing and documentation.

**What are your two different sensors?**  
The DHT11 measures temperature and humidity. The photoresistor measures relative light, and the PIR provides a separate motion input.

**What does HMAC prove?**  
It shows that someone with the device key authenticated the message and that the signed bytes arrived intact. USB telemetry stays readable. A compromised device with the key could still sign false readings.

**How does replay protection work?**  
The gateway checks each authenticated sample's sequence number against the last accepted sequence for that device. It rejects a sample with an equal or older sequence, even if its signature is valid.

**How do you know the board got the LED command?**  
The board returns the command ID and applied color in a fresh signed sample. The gateway matches that acknowledgment to the pending command. Watching the LED provides the physical confirmation.

**Why use an RGB LED and a common-anode connection?**  
The LED gives a local status cue. My LED test showed that COM belongs on 3.3 V, so the firmware uses common-anode polarity. Each color channel has its own 220 Ω series resistor.

**Why does the PIR use 5 V while the GPIO input needs a voltage check?**  
The module takes power from the ESP32's USB-backed 5 V header. Its OUT signal enters a 3.3 V GPIO, so I check the actual module's high output against the shared ground before connecting it.

**Which two advanced features can you demonstrate?**  
A PIR motion transition automatically triggers an LED rule. Two browser clients receive the same real-time update through server-sent events. The low-light rule is another example of automation.

**Does the photoresistor measure lux? Does PIR identify people?**  
The photoresistor gives a relative ADC percentage suitable for detecting brighter and darker conditions. The PIR detects changes in infrared radiation and supplies a binary motion state.

**What part of the Security Lab demo is real?**  
The triggering event is a labeled simulation. In USB mode, the resulting RGB command and the device ACK travel over the connected board's USB link.

**What happens if the board stops sending data?**  
The gateway tracks the last accepted sample and shows an offline status when the heartbeat is overdue. SQLite keeps earlier readings available.

**What would you improve for deployment?**  
I would use calibrated sensors where measurement accuracy matters, protect the physical device and its key, and add notifications independent of the dashboard computer.

**What evidence can you point to?**  
The software tests cover signing, replay rejection, storage, automation and mocked USB acknowledgment. The video is the evidence for my own board, physical sensor responses and RGB output.
