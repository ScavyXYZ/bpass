#pragma once
#include <cstdint>
#include <string>

constexpr int HIGH = 1, LOW = 0, OUTPUT = 1;
int pins[40] = {};
uint32_t clockMs = 0;
uint32_t millis() { return clockMs; }
void delay(int) {}
void pinMode(int, int) {}
void digitalWrite(int pin, int state) { pins[pin] = state; }
struct {
    std::string data;
    void begin(int) {}
    void println(const char*) {}
    bool available() { return !data.empty(); }
    int read() {
        const char c = data.front();
        data.erase(0, 1);
        return c;
    }
} Serial;
