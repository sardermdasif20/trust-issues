#include "hardware.h"

namespace {
hw::Hardware hardware;
uint32_t lastStep = 0;
size_t step = 0;
bool ledEnabled = false;
bool invertLight = false;
const char* const ORDER[] = {"red", "green", "blue", "off"};

void input() {
    while (Serial.available()) {
        switch (Serial.read()) {
        case 'a':
        case 'A':
            hardware.beginLed(true);
            ledEnabled = true;
            step = 0;
            Serial.println(F("RGB enabled for common anode."));
            break;
        case 'c':
        case 'C':
            hardware.beginLed(false);
            ledEnabled = true;
            step = 0;
            Serial.println(F("RGB enabled for common cathode."));
            break;
        case 'l':
        case 'L':
            invertLight = !invertLight;
            break;
        case 'x':
        case 'X':
            hardware.applyColor("off");
            for (const uint8_t pin : hw::CHANNELS) pinMode(pin, INPUT);
            ledEnabled = false;
            break;
        default:
            break;
        }
    }
}
}

void setup() {
    Serial.begin(115200);
    hardware.begin();
}

void loop() {
    input();
    if (static_cast<uint32_t>(millis() - lastStep) < hw::SAMPLE_MS) {
        delay(10);
        return;
    }
    lastStep = millis();
    const hw::Readings reading = hardware.read(invertLight);
    if (ledEnabled) {
        hardware.applyColor(ORDER[step]);
        step = (step + 1) % (sizeof(ORDER) / sizeof(ORDER[0]));
    }
    if (isfinite(reading.temp)) Serial.printf("DHT11 temperature: %.1f C\n", reading.temp);
    else Serial.println(F("DHT11 temperature: no reading"));
    if (isfinite(reading.humidity)) Serial.printf("DHT11 humidity: %.1f %%RH\n", reading.humidity);
    else Serial.println(F("DHT11 humidity: no reading"));
    Serial.printf("Photoresistor AO: %u / 4095 (%u%%, %s)\n", reading.adc, reading.light,
                  invertLight ? "inverted" : "normal");
    Serial.printf("PIR: %s\n", !reading.pirReady ? "warming for 60 s" : reading.motion ? "motion" : "clear");
    if (hardware.oledAddress) Serial.printf("OLED responding and in use: 0x%02X\n", hardware.oledAddress);
    else Serial.println(F("OLED: neither 0x3C nor 0x3D initialized"));
    if (ledEnabled) Serial.printf("RGB step: %s. X stops the cycle.\n\n", hardware.led);
    else Serial.println(F("RGB inputs idle. A = common anode, C = common cathode, L = invert light.\n"));
    hardware.draw(reading, "Hardware test");
}
