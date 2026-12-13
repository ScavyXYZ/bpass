#include <Arduino.h>
#include <cstring>

// Active-high external LEDs. No relay or motor outputs.
namespace {
#if defined(CONFIG_IDF_TARGET_ESP32C3)
// SuperMini: leave GPIO18/19 for native USB. GPIO8 drives the onboard LED.
constexpr uint8_t onboard = 8;
constexpr uint8_t red[] = {4, 6, 0, 3};
constexpr uint8_t green[] = {5, 7, 1, 10};
#else
constexpr uint8_t red[] = {18, 21, 25, 32};
constexpr uint8_t green[] = {19, 22, 26, 33};
#endif
constexpr uint32_t timeoutMs = 1000;
char states[4] = {'-', '-', '-', '-'};
char line[8];  // BP1:GR-- followed by LF
size_t used = 0;
bool overflow = false;
uint32_t receivedAt = 0;
uint32_t announcedAt = 0;
bool online = false;

void consume(char c, uint32_t now) {
    if (c != '\n') {
        if (used < sizeof(line)) line[used++] = c;
        else overflow = true;
        return;
    }
    bool valid = !overflow && used == sizeof(line) && memcmp(line, "BP1:", 4) == 0;
    used = 0;
    overflow = false;
    for (size_t i = 4; valid && i < sizeof(line); ++i) {
        valid = line[i] == 'G' || line[i] == 'R' || line[i] == '-';
    }
    if (!valid) return;
    bool changed = !online || memcmp(states, line + 4, sizeof(states)) != 0;
    memcpy(states, line + 4, sizeof(states));
    receivedAt = now;
    online = true;
    if (changed) {
        char ack[] = "LED:----";
        memcpy(ack + 4, states, sizeof(states));
        Serial.println(ack);
    }
}

void display(uint32_t now) {
    if (now - receivedAt >= timeoutMs) online = false;
    for (size_t i = 0; i < sizeof(states); ++i) {
        const bool pass = online && states[i] == 'G';
        const bool stop = online ? states[i] == 'R' : (i == 0 && (now % 1000) < 250);
        if (!pass) digitalWrite(green[i], LOW);
        digitalWrite(red[i], stop ? HIGH : LOW);
        if (pass) digitalWrite(green[i], HIGH);
    }
#if defined(CONFIG_IDF_TARGET_ESP32C3)
    const bool anyPass = online && memchr(states, 'G', sizeof(states)) != nullptr;
    digitalWrite(onboard, anyPass ? LOW : HIGH);  // SuperMini blue LED is active low.
#endif
}
}  // namespace

void setup() {
#if defined(CONFIG_IDF_TARGET_ESP32C3)
    pinMode(onboard, OUTPUT);
    digitalWrite(onboard, HIGH);
#endif
    for (size_t i = 0; i < sizeof(states); ++i) {
        pinMode(green[i], OUTPUT);
        pinMode(red[i], OUTPUT);
    }
    Serial.begin(115200);
    display(millis());
    Serial.println("BPASS-LED/1");
}

void loop() {
    const uint32_t now = millis();
    for (int n = 0; n < 64 && Serial.available(); ++n) {
        consume(static_cast<char>(Serial.read()), now);
    }
    display(now);
    if (now - announcedAt >= 500) {
        Serial.println("BPASS-LED/1");
        announcedAt = now;
    }
    delay(5);
}
