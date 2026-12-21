#include <Arduino.h>
#include <cstring>

// Active-high external LEDs. Classic ESP32: channels 1-4 are entrances;
// channel 5 displays the checkout result (G = paid, R = failed, - = idle).
// No relay or motor outputs. Payment and access decisions remain on the host.
namespace {
#if defined(CONFIG_IDF_TARGET_ESP32C3)
// SuperMini: leave GPIO18/19 for native USB. GPIO8 drives the onboard LED.
constexpr uint8_t onboard = 8;
constexpr uint8_t red[] = {4, 6, 0, 3};
constexpr uint8_t green[] = {5, 7, 1, 10};
#else
constexpr uint8_t red[] = {18, 23, 13, 14, 16};
constexpr uint8_t green[] = {19, 5, 12, 27, 17};
#endif
constexpr size_t channels = sizeof(red) / sizeof(red[0]);
static_assert(channels == sizeof(green) / sizeof(green[0]), "Each channel needs a red and green pin");
constexpr uint32_t timeoutMs = 1000;
char states[channels];
char line[4 + channels];  // BP1: plus four legacy or five channel states, followed by LF.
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
    // Only an explicit diagnostic frame can energize both LEDs in a pair.
    const bool lampTest = !overflow && used == 8 && memcmp(line, "TEST:ALL", 8) == 0;
    const size_t length = used;
    bool valid = !overflow && length >= 8 && length <= sizeof(line) && memcmp(line, "BP1:", 4) == 0;
    used = 0;
    overflow = false;
    for (size_t i = 4; valid && i < length; ++i) {
        valid = line[i] == 'G' || line[i] == 'R' || line[i] == '-';
    }
    if (!valid && !lampTest) return;
    char next[channels];
    memset(next, lampTest ? 'B' : '-', sizeof(next));
    if (!lampTest) memcpy(next, line + 4, length - 4);
#if !defined(CONFIG_IDF_TARGET_ESP32C3)
    next[1] = '-';  // GPIO23 and GPIO5 are out of service, including lamp tests.
#endif
    bool changed = !online || memcmp(states, next, sizeof(states)) != 0;
    memcpy(states, next, sizeof(states));
    receivedAt = now;
    online = true;
    if (changed) {
        char ack[4 + channels + 1] = "LED:";
        memcpy(ack + 4, states, sizeof(states));
        Serial.println(ack);
    }
}

void display(uint32_t now) {
    if (now - receivedAt >= timeoutMs) online = false;
    for (size_t i = 0; i < sizeof(states); ++i) {
        const bool both = online && states[i] == 'B';
        const bool pass = both || (online && states[i] == 'G');
        const bool stop = online ? (both || states[i] == 'R') : (i == 0 && (now % 1000) < 250);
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
    memset(states, '-', sizeof(states));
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
#if !defined(CONFIG_IDF_TARGET_ESP32C3)
    Serial.println("MASK:10111");
#endif
    Serial.println("BPASS-LED/1");
}

void loop() {
    const uint32_t now = millis();
    for (int n = 0; n < 64 && Serial.available(); ++n) {
        consume(static_cast<char>(Serial.read()), now);
    }
    display(now);
    if (now - announcedAt >= 500) {
#if !defined(CONFIG_IDF_TARGET_ESP32C3)
        Serial.println("MASK:10111");
#endif
        Serial.println("BPASS-LED/1");
        announcedAt = now;
    }
    delay(5);
}
