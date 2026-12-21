# Demo guide

> [Чинна інструкція](uk/setup.md) · [Current guide](en/setup.md) · [Index](README.md)

After dependency installation, run `python scripts/run_demo.py`. Open `http://127.0.0.1:8000/console/` and sign in with the prefilled fictional administrator. Production has no default password.

Four original synthetic architectural scenes are generated locally at 1280×720. They contain no real people or external licensed footage. Capture, JPEG encoding, camera faults, database writes, access policy evaluation, telemetry and virtual actuator timers are real. Face embeddings and liveness observations are deterministic **simulations**; a moving target in the video is not a detected person.

The three fictional members have identifiers `FP-1001`–`FP-1003`, PINs `123451`–`123453`, and initial grants to `door-1`. The bootstrap administrator is a separate fourth profile. No face templates or consent records are seeded: use the enrollment wizard to create simulated templates voluntarily.

## Перевірка інтерфейсу

1. У **Камери** перегляньте синтетичні джерела. У **Термінали → Перегляд** відкрийте відео потрібного термінала.
2. У **Користувачі** знайдіть `FP-1001`, виберіть **Додати обличчя** та пройдіть симульовану реєстрацію з трьох кадрів.
3. Для симуляції рішень запустіть наведений нижче сценарій з іншого вікна термінала. Демо не запускає автоматичний пошук за обличчям. Для нього потрібен [запуск із реальною камерою](../README.md).
4. Поверніться в **Журнал** для перегляду дозволів із фото. Загальний перелік подій доступний через `/api/events`.

`python demo/scenario.py` runs the match/mismatch/spoof/uncertain/disconnect sequence against an already running **demo** backend. It refuses production. Scenario repetitions are subject to the verification rate limit; wait one minute between rapid repeated runs.

Demo state persists across restarts. To create an independent clean workspace without deleting anything, use `$env:FACEPASS_DATA_DIR='data-presentation'` before launch. Mock hardware is mandatory in demo, even if a physical serial controller is attached.
