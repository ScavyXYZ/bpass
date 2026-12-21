#include <cassert>
#include "../../src/main.cpp"

void send(const char* message) {
    Serial.data = message;
    while (Serial.available()) loop();
}

#if defined(CONFIG_IDF_TARGET_ESP32C3)
constexpr bool second = true;
#else
constexpr bool second = false;
#endif
int main() {
    setup();
    send("BP1:GR");
    assert(!pins[green[0]]);
    send("RG\n");
    assert(pins[green[0]] && pins[red[1]] == second && pins[red[2]] && pins[green[3]]);
    assert(!pins[red[0]] && !pins[green[1]] && !pins[green[2]] && !pins[red[3]]);
#if defined(CONFIG_IDF_TARGET_ESP32C3)
    assert(pins[8] == LOW);
#endif
    clockMs = 700;
    send("BP1:GGGX\nBP1:GGGGextra\n");
    assert(!pins[green[1]] && !pins[green[2]]);
    clockMs = 1000;
    loop();
    assert(pins[red[0]] && !pins[green[0]] && !pins[green[3]]);
#if defined(CONFIG_IDF_TARGET_ESP32C3)
    assert(pins[8] == HIGH);
#endif
    clockMs = UINT32_MAX - 10;
    send("BP1:-G--\n");
    clockMs = 100;
    loop();
    assert(!pins[red[0]] && pins[green[1]] == second && !pins[red[1]]);
    clockMs = 1001;
    loop();
    assert(!pins[green[1]]);
    send("BP1:----\n");
    assert(!pins[red[0]] && !pins[green[0]]);
#if !defined(CONFIG_IDF_TARGET_ESP32C3)
    assert(red[0] == 18 && green[0] == 19);
    assert(red[1] == 23 && green[1] == 5);
    assert(red[2] == 13 && green[2] == 12);
    assert(red[3] == 14 && green[3] == 27);
    assert(red[4] == 16 && green[4] == 17);
    send("BP1:RRRRG\n");
    assert(pins[17] && !pins[16]);
    send("BP1:RRRRR\n");
    assert(!pins[17] && pins[16]);
    send("BP1:RRRRG\n");
    // A legacy four-channel server clears the fifth channel rather than retaining a grant.
    send("BP1:RRRR\n");
    assert(!pins[17] && !pins[16]);
#endif
    send("TEST:ALL\n");
    for (size_t i = 0; i < channels; ++i) {
        const bool enabled = i != 1 || second;
        assert(pins[red[i]] == enabled && pins[green[i]] == enabled);
    }
    send("BP1:RRRR\nBP1:BBBB\n");
    assert(pins[red[0]] && !pins[green[0]]);
    send("TEST:ALL\n");
    clockMs += timeoutMs;
    loop();
    for (size_t i = 0; i < channels; ++i) assert(!pins[green[i]]);
}
