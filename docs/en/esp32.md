[bpass](../../README.en.md) · [Українська](../uk/esp32.md)

# ESP32 indicators

[Firmware](../../firmware/led/src/main.cpp) · [Host driver](../../backend/app/hardware/led.py) · [Tests](../../firmware/led/test/host/check.cpp)

## Classic ESP32 DevKit pinout

Numbers are GPIO identifiers. After the first pair, logical entrance numbers differ from serial frame positions.

| Assignment | Frame position | Red | Green |
|---|---:|---:|---:|
| Entrance 1 | 1 | 18 | 19 |
| Disabled in firmware | 2 | 23 | 5 |
| Entrance 2 | 3 | 13 | 12 |
| Entrance 3 | 4 | 14 | 27 |
| Checkout | 5 | 16 | 17 |

Disconnect power before wiring. Use one 330 Ω resistor per LED. The longer lead is typically the anode and the flat edge marks the cathode. Check polarity against the component documentation.

```text
GPIO ─── 330 Ω ─── LED (+) ── LED (−) ─── GND
```

Connect all cathodes to common GND. Avoid pulling GPIO12 high during boot. Leave 23 and 5 unused. Check GPIO16/17 availability on your particular module. The ESP32-C3 uses a [different pinout](../../firmware/led/README.md).

## Flash only when needed

Stop bpass and close serial monitors. Install PlatformIO Core. Confirm the board type and port. This example overwrites firmware on the selected board. COM3 is an example.

```powershell
.\.venv\Scripts\python.exe -m serial.tools.list_ports -v
pio run -d firmware/led -e esp32dev
pio run -d firmware/led -e esp32dev -t upload --upload-port COM3
```

After a verified upload, start the server with LED support. Automatic detection expects exactly one CH340 adapter with VID/PID `1A86:7523`. Only one process can own the port at a time.

## Diagnostics

| Observation | Meaning |
|---|---|
| First red LED pulses once per second | No valid command for one second. Check port and server |
| One pair stays dark | Check assignment and online status. Physical pair two is always off |
| Steady red | Online locked entrance or idle checkout |
| Red blinks for about two seconds | Entry denied or payment failed |
| Green | Virtual entrance unlocked or payment confirmed for about three seconds |

**Protocol.** USB serial, 115200, 8N1, ASCII, LF. The board sends `MASK:10111` and `BPASS-LED/1`. The host skips the second position. Three red entrances and a green checkout use `BP1:R-RRG`. The reply `LED:R-RRG` confirms firmware state. Inspect the actual LEDs visually.

`TEST:ALL` lights both colors on enabled pairs. Expect `LED:B-BBB`. For continuous testing, repeat it more often than once per second with the server stopped. Finish with `BP1:-----` and release the port.
