#include <cassert>
#include "../../src/main.cpp"

void send(const char* message) {
    Serial.data = message;
    while (Serial.available()) loop();
}

int main() {
    setup();
    send("BP1:GR");
    assert(!pins[green[0]]);
    send("RG\n");
    assert(pins[green[0]] && pins[red[1]] && pins[red[2]] && pins[green[3]]);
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
    assert(!pins[red[0]] && pins[green[1]] && !pins[red[1]]);
    clockMs = 1001;
    loop();
    assert(!pins[green[1]]);
    send("BP1:----\n");
    assert(!pins[red[0]] && !pins[green[0]]);
}
