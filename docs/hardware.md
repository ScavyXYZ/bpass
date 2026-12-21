# Hardware integration

> [Чинна інструкція](uk/esp32.md) · [Current guide](en/esp32.md) · [Index](README.md)
>
> Стенд / Showcase · 3 входи / entrances + 1 каса / checkout · `classic_checks=True` · [режими / modes](en/recognition.md)

**Automatic terminal mode uses virtual locks only.** The serial adapter described below is a separate integration. The [operator monitor](console.md) shows authorization and live video. It does not receive a physical crossing signal.

Mock is the default for every access point and is always required in demo mode. It maintains per-door monotonic unlock deadlines, auto-lock state and a bounded command replay cache. The UI shows virtual actuator state. Production must explicitly configure serial hardware through `PUT /api/hardware/{point_id}`; disconnected devices fail closed and do not silently become mock.

## ESP32 LED display

The [USB LED simulator](../firmware/led/README.md) shows up to four mock terminals and a dedicated fifth checkout channel on a classic ESP32. It is independent of the actuator protocol below. Keep the terminal configured as mock. The optional LED port is dedicated to the display and cannot be shared with another controller. Demo mode may send colors to this display while all lock operations remain simulated.

## ESP32 model door

`firmware/platformio.ini` targets `esp32dev`, Arduino, ArduinoJson and ESP32Servo. Install PlatformIO separately, copy `firmware/include/secrets.example.h` to `secrets.h`, and provision a fresh random ASCII shared key of at least 32 bytes. `secrets.h` is ignored by Git. Firmware refuses to operate with the example key.

| Signal | Default ESP32 pin |
|---|---|
| Servo PWM | GPIO 18 |
| Status LED | GPIO 2 |
| Buzzer control | GPIO 19 |
| Door sensor, INPUT_PULLUP | GPIO 23 |

Use an independently powered servo with common ground; confirm voltage/current requirements for your exact parts. The sensor reports LOW as CLOSED. This is a model-door design, not a certified real lock installation. Emergency egress must function without backend, network, servo logic or biometric verification.

```powershell
pio run --project-dir firmware
pio run --project-dir firmware --target upload --upload-port COM5
```

On 2026-12-13 PlatformIO compiled the ESP32 firmware in a temporary copy with the example header and system certificates for uv. The binary was not flashed. No controller, actuator or sensor was tested.

## Backend selection

After authenticating as production administrator, submit:

```json
{ "kind": "serial", "port": "COM5", "key": "your-separately-provisioned-random-shared-key" }
```

to `PUT /api/hardware/{point_id}` with the session cookie and `X-FacePass-Client: console`. Linux uses a device such as `/dev/ttyUSB0`. Keys are encrypted in SQLite and never returned. The configuration endpoint returns connected/failed state; physical device absence does not prevent API startup. `{"kind":"mock"}` explicitly restores a virtual actuator. Configuring serial in demo returns 409.

The adapter reads/writes at 115200 baud with one-second bounded serial operations, serialized exchanges, signed ACK validation, periodic challenge heartbeats and connection monitoring. Reconnect retries occur for failed ports. The firmware includes a random boot nonce and monotonically increasing sequence; stale commands fail. Exact duplicate command/sequence pairs ACK without restarting the servo timer. No unrestricted network actuator is implemented.

Envelopes are newline-delimited JSON, limited to 1024 bytes, containing an exact `payload` string and hex HMAC-SHA256. Commands use `HELLO|challenge` or `OPEN|boot_nonce|sequence|UUID|duration_ms`. Duration must be 1000–10000 ms. Responses sign JSON containing `ok`, `id`, `boot`, `sequence`, `state`, `sensor`. There is authentication and integrity, not transport encryption. The serial physical connection and host remain trusted.

Software tests cover valid signed ACK, tampered MAC rejection, unavailable COM port isolation, demo actuator blocking, and mock replay behavior. Actual firmware replay behavior, timing, electrical safety and serial interoperability still need hardware validation.
