#include <ArduinoJson.h>
#include <Preferences.h>
#include <mbedtls/md.h>

#include "hardware.h"

namespace {
constexpr uint64_t SEQUENCE_LIMIT = (1ULL << 53) - 1;
constexpr uint64_t SEQUENCE_BLOCK = 256;

hw::Hardware hardware;
Preferences settings;
String serialLine;
bool discardLine = false;
bool storageOK = false;
String device;
bool lightInverted = false;
uint8_t key[32];
bool configured = false;
uint64_t nextSequence = 0, reservedThrough = 0, pendingSequence = 0;
uint32_t lastSample = 0, lastHeartbeat = 0;
bool heartbeatAccepted = false;
String ackID;
const char* ackColor = "off";

int fromHex(char digit) {
    if (digit >= '0' && digit <= '9') return digit - '0';
    if (digit >= 'a' && digit <= 'f') return digit - 'a' + 10;
    return -1;
}

bool lowerHex(const String& value, size_t length) {
    if (value.length() != length) return false;
    for (size_t index = 0; index < length; ++index) {
        if (fromHex(value[index]) < 0) return false;
    }
    return true;
}

bool goodId(const String& id) {
    if (!id.length() || id.length() > 40 || id[0] == '-') return false;
    for (size_t index = 0; index < id.length(); ++index) {
        const char ch = id[index];
        if (!(ch >= 'a' && ch <= 'z') && !(ch >= '0' && ch <= '9') && ch != '-') return false;
    }
    return true;
}

bool validConfig(const JsonDocument& config) {
    return goodId(config["device"] | "") && lowerHex(config["key"] | "", 64) &&
           config["common_anode"].is<bool>() && config["light_inverted"].is<bool>();
}

bool loadConfig() {
    JsonDocument config;
    if (!storageOK || deserializeJson(config, settings.getString("config")) || !validConfig(config)) return false;
    device = config["device"].as<const char*>();
    const String secret = config["key"] | "";
    for (size_t index = 0; index < sizeof(key); ++index) {
        key[index] = (fromHex(secret[index * 2]) << 4) | fromHex(secret[index * 2 + 1]);
    }
    lightInverted = config["light_inverted"].as<bool>();
    hardware.beginLed(config["common_anode"].as<bool>());
    return true;
}

void handleResponse(const String& line);

void handleLine(const String& line) {
    if (line == "HELLO") {
        Serial.printf("TRUST USB 2 %s\n", configured ? device.c_str() : "-");
        return;
    }
    if (line.startsWith("R1 ")) {
        handleResponse(line);
        return;
    }
    if (!line.startsWith("CONFIG ")) return;
    const String input = line.substring(7);
    JsonDocument config;
    if (!storageOK || deserializeJson(config, input) || !validConfig(config) ||
            settings.putString("config", input) != input.length()) {
        Serial.println(F("CONFIG ERROR"));
        return;
    }
    configured = loadConfig();
    pendingSequence = 0;
    heartbeatAccepted = false;
    ackID = "";
    Serial.println(configured ? F("CONFIG OK") : F("CONFIG ERROR"));
}

void handleSerial() {
    while (Serial.available()) {
        const char ch = Serial.read();
        if (ch == '\n') {
            if (!discardLine) handleLine(serialLine);
            serialLine = "";
            discardLine = false;
        } else if (ch != '\r' && !discardLine) {
            if (serialLine.length() < 1024) serialLine += ch;
            else discardLine = true;
        }
    }
}

uint64_t sequence() {
    if (nextSequence > reservedThrough) {
        if (reservedThrough > SEQUENCE_LIMIT - SEQUENCE_BLOCK) return 0;
        const uint64_t newLimit = reservedThrough + SEQUENCE_BLOCK;
        if (settings.putULong64("seq_end", newLimit) != sizeof(newLimit)) return 0;
        reservedThrough = newLimit;
    }
    return nextSequence++;
}

String sign(const char* type, const String& body) {
    const String data = String("trust-v1\n") + type + "\n" + device + "\n" + body;
    uint8_t result[32];
    const auto* digest = mbedtls_md_info_from_type(MBEDTLS_MD_SHA256);
    if (mbedtls_md_hmac(digest, key, sizeof(key), reinterpret_cast<const uint8_t*>(data.c_str()),
                        data.length(), result) != 0) return "";
    char output[65];
    const char* digits = "0123456789abcdef";
    for (size_t index = 0; index < sizeof(result); ++index) {
        output[2 * index] = digits[result[index] >> 4];
        output[2 * index + 1] = digits[result[index] & 15];
    }
    output[64] = '\0';
    return String(output);
}

bool signaturesMatch(const String& expected, const String& supplied) {
    if (expected.length() != 64 || supplied.length() != 64) return false;
    uint8_t difference = 0;
    for (size_t index = 0; index < 64; ++index) difference |= expected[index] ^ supplied[index];
    return difference == 0;
}

void submit(const hw::Readings& reading) {
    const uint64_t seq = sequence();
    if (!seq) {
        Serial.println(F("Sequence reservation failed. Telemetry disabled."));
        return;
    }
    JsonDocument sample;
    sample["seq"] = seq;
    sample["temp_c"] = nullptr;
    sample["humidity"] = nullptr;
    if (isfinite(reading.temp) && reading.temp >= 0 && reading.temp <= 100) sample["temp_c"] = reading.temp;
    if (isfinite(reading.humidity) && reading.humidity >= 0 && reading.humidity <= 100)
        sample["humidity"] = reading.humidity;
    sample["light"] = reading.light;
    sample["motion"] = nullptr;
    if (reading.pirReady) sample["motion"] = reading.motion;
    sample["adc"] = reading.adc;
    sample["oled"] = nullptr;
    if (hardware.oledAddress) sample["oled"] = hardware.oledAddress;
    sample["led"] = hardware.led;
    sample["ack"] = nullptr;
    if (ackID.length()) {
        JsonObject ack = sample["ack"].to<JsonObject>();
        ack["id"] = ackID;
        ack["color"] = ackColor;
    }
    String body;
    serializeJson(sample, body);
    const String signedBody = sign("telemetry", body);
    if (signedBody.isEmpty()) return;
    if (!Serial) return;
    pendingSequence = seq;
    Serial.print(F("T1 "));
    Serial.print(device);
    Serial.print(' ');
    Serial.print(signedBody);
    Serial.print(' ');
    Serial.println(body);
}

void handleResponse(const String& line) {
    if (!configured || !pendingSequence || line.length() < 69 || line[67] != ' ') return;
    const String mac = line.substring(3, 67);
    const String response = line.substring(68);
    if (!signaturesMatch(sign("response", response), mac)) return;
    JsonDocument reply;
    if (deserializeJson(reply, response) || reply["seq"].as<uint64_t>() != pendingSequence) return;
    pendingSequence = 0;
    lastHeartbeat = millis();
    heartbeatAccepted = true;
    ackID = "";
    JsonObject command = reply["command"].as<JsonObject>();
    if (!command.isNull()) {
        const String requestedID = command["id"] | "";
        const String requestedColor = command["color"] | "";
        if (lowerHex(requestedID, 32) && hardware.applyColor(requestedColor)) {
            ackID = requestedID;
            ackColor = hardware.led;
        }
    }
}
}

void setup() {
    Serial.begin(115200);
    storageOK = settings.begin("trustusb", false);
    reservedThrough = storageOK ? settings.getULong64("seq_end", 0) : 0;
    nextSequence = reservedThrough + 1;
    configured = loadConfig();
    hardware.begin();
    if (!configured) Serial.println(F("USB setup needed. Run USB-SETUP.cmd."));
}

void loop() {
    handleSerial();
    if (static_cast<uint32_t>(millis() - lastSample) < hw::SAMPLE_MS) {
        delay(10);
        return;
    }
    lastSample = millis();
    const hw::Readings reading = hardware.read(lightInverted);
    if (configured && Serial) submit(reading);
    const char* link = !configured ? "USB pairing needed" :
        heartbeatAccepted && static_cast<uint32_t>(millis() - lastHeartbeat) < 12000 ? "USB link verified" : "Waiting for PC";
    hardware.draw(reading, link);
}
