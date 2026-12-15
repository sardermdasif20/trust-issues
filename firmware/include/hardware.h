#pragma once

#include <Arduino.h>
#include <Wire.h>
#include <Adafruit_SSD1306.h>
#include <DHT.h>

namespace hw {
constexpr uint8_t DHT_PIN = 4;
constexpr uint8_t LIGHT_PIN = 5;
constexpr uint8_t RED_PIN = 6;
constexpr uint8_t GREEN_PIN = 7;
constexpr uint8_t BLUE_PIN = 8;
constexpr uint8_t PIR_PIN = 10;
constexpr uint8_t SDA_PIN = 12;
constexpr uint8_t SCL_PIN = 13;
constexpr uint32_t PIR_WARMUP_MS = 60000;
constexpr uint32_t SAMPLE_MS = 3000;

const char* const COLORS[] = {"off", "red", "green", "blue", "amber", "cyan", "magenta", "white"};
constexpr uint8_t MASKS[] = {0, 1, 2, 4, 3, 6, 5, 7};
constexpr uint8_t CHANNELS[] = {RED_PIN, GREEN_PIN, BLUE_PIN};

struct Readings {
    float temp;
    float humidity;
    uint16_t adc;
    uint8_t light;
    bool pirReady;
    bool motion;
};

class Hardware {
public:
    void begin() {
        started = millis();
        dht.begin();
        pinMode(PIR_PIN, INPUT);
        analogReadResolution(12);
        analogSetPinAttenuation(LIGHT_PIN, ADC_11db);
        Wire.begin(SDA_PIN, SCL_PIN, 100000);
        for (const uint8_t address : {0x3C, 0x3D}) {
            Wire.beginTransmission(address);
            const bool found = Wire.endTransmission() == 0;
            Serial.printf("OLED 0x%02X: %s\n", address, found ? "responds" : "no response");
            if (found && !oledAddress && display.begin(SSD1306_SWITCHCAPVCC, address, true, false)) {
                oledAddress = address;
            }
        }
        Serial.printf("Flash: %u MiB; PSRAM: %u MiB\n", ESP.getFlashChipSize() >> 20, ESP.getPsramSize() >> 20);
    }

    void beginLed(bool commonAnode) {
        anode = commonAnode;
        for (const uint8_t pin : CHANNELS) {
            digitalWrite(pin, anode ? HIGH : LOW);
            pinMode(pin, OUTPUT);
        }
        applyColor("off");
    }

    bool applyColor(const String& requested) {
        for (size_t color = 0; color < sizeof(MASKS); ++color) {
            if (requested != COLORS[color]) continue;
            for (size_t index = 0; index < 3; ++index) {
                const bool on = MASKS[color] & (1U << index);
                digitalWrite(CHANNELS[index], on != anode ? HIGH : LOW);
            }
            led = COLORS[color];
            return true;
        }
        return false;
    }

    Readings read(bool lightInverted) {
        uint32_t total = 0;
        for (uint8_t index = 0; index < 8; ++index) total += analogRead(LIGHT_PIN);
        const uint16_t adc = total / 8;
        const uint8_t relative = (adc * 100U + 2047U) / 4095U;
        return {dht.readTemperature(), dht.readHumidity(), adc,
                static_cast<uint8_t>(lightInverted ? 100 - relative : relative),
                static_cast<uint32_t>(millis() - started) >= PIR_WARMUP_MS,
                digitalRead(PIR_PIN) == HIGH};
    }

    void draw(const Readings& reading, const char* link) {
        if (!oledAddress) return;
        display.clearDisplay();
        display.setTextSize(1);
        display.setTextColor(SSD1306_WHITE);
        display.setCursor(0, 0);
        display.println(F("TRUST ISSUES"));
        display.print(F("Temp: "));
        if (isfinite(reading.temp)) display.printf("%.1f C\n", reading.temp);
        else display.println(F("--"));
        display.print(F("RH:   "));
        if (isfinite(reading.humidity)) display.printf("%.1f %%\n", reading.humidity);
        else display.println(F("--"));
        display.printf("Light: %u %%\n", reading.light);
        display.printf("PIR: %s\n", !reading.pirReady ? "warming" : reading.motion ? "motion" : "clear");
        display.printf("LED: %s\n", led);
        display.println(link);
        display.display();
    }

    uint8_t oledAddress = 0;
    const char* led = "off";

private:
    uint32_t started = 0;
    bool anode = false;
    DHT dht{DHT_PIN, DHT11};
    Adafruit_SSD1306 display{128, 64, &Wire, -1};
};
}
