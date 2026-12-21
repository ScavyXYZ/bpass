# Testing and validation

> [Чинна інструкція](uk/development.md) · [Current guide](en/development.md) · [Index](README.md)

Під час перевірки шкільного сценарію у середовищі CUDA пройшли 93 тести бекенду, один пропущено через відсутність фото зі згодою учасника. Окремо запустіть `.\.venv\Scripts\python.exe -X utf8 scripts\school_test.py` з кореня проєкту. Chromium перевіряє роботу адміністратора й оператора, реєстрацію, рішення на двох входах, фото в журналі, оплату, відмову за недостатнього балансу і повернення до терміналів на вузькому екрані. Використовується тимчасова база й синтетична камера. [Сценарій ручної перевірки](school.md).

Після додавання CUDA 13 грудня 2026 року в GPU-середовищі пройшли 84 тести бекенду. Пропущено один тест, який потребує фото зі згодою учасника. У CPU-середовищі пройшли 83 тести, додатково пропущено перевірку CUDA. Для попередньої перевірки інтерфейсу пройшли 4 тести JavaScript і 2 компонентні тести React.

Run from the repository root:

```powershell
.\.venv\Scripts\python.exe scripts\test.py
node --test frontend/tests/utilities.test.mjs
.\.venv\Scripts\python.exe -m ruff check backend scripts demo benchmarks
```

`scripts/test.py` creates a unique temporary workspace under ignored `artifacts/`; it does not reuse the default system temp folder or production data. Backend fixtures create isolated demo databases and stop camera threads/tasks at teardown. Some model tests depend on local assets or an explicitly consented reference image.

## Результати перевірки консолі 13 грудня 2026 року

В окремій демобазі через Chromium перевірено створення користувача, симульовану реєстрацію, вхід і вихід із фото, фільтри, видалення користувача й термінала, повторне призначення камери, екран для відвідувача та перегляд оператора. Дві синтетичні камери одного термінала працювали одночасно. Під час відключення однієї друга продовжувала показувати відео. Після відновлення зв’язку обидві повернулися в режим очікування.

Окремо `scripts/probe_camera.py --index 0` отримав кадр 640×480 через DirectShow без збереження фото. Моделі завантажилися на CPU. Це не перевірка реального проходу людини.

У `demo/scenario.py` перевірено успішний збіг, розбіжність, негативний і невизначений результати перевірки живості. Із чотирьох спроб лише успішна створила запис із фото. Під час одного браузерного прогону Windows зареєструвала скидання з’єднання `WinError 10054`. Сценарій завершився успішно.

## Перевірка консолі прототипу

Використовуйте окрему тестову базу. Перед запуском у новому вікні PowerShell задайте `$env:FACEPASS_DATA_DIR = "data-console-check"`. Для реальних камер зупиніть інший процес, який займає ті самі пристрої.

1. У [демо](demo.md) відкрийте **Термінали → Перегляд**. Перевірте відео й статуси камер, закриття перегляду та повторне відкриття.
2. У [режимі реальних моделей](../README.md) створіть тестові вхід і вихід. Призначте камери, зареєструйте учасника за його згодою і дозвольте лише вхід.
3. Перевірте рішення на обох терміналах. У журналі має з’явитися дозвіл на вхід із фото й назвою камери. Відмова на виході не повинна створювати запис дозволу.
4. У тестовій базі видаліть термінал входу. Перевірте, що камера залишилася без призначення, а запис доступний через фільтр журналу. Після видалення тестового учасника його запис і фото мають зникнути.

## Historical results for the previous UI

The browser script below targets the previous interface. Its results do not validate the current four-tab console.

41 backend tests passed after hardware routing integration. Three Node utility/API tests passed. Coverage includes salted hashes, encryption-key persistence, auth/RBAC/session expiry/origin defense/rate limits, migrations/foreign keys, consent revocation/data deletion, individual permissions/expiry/UTC schedules, camera lifecycle/fault isolation, template encryption, perfect match/mismatch/spoof/unknown, PIN/revocation, bounded buffers/WebSocket queues, hardware replay/mock timers, signed serial ACK/MAC failures, unavailable ESP32 and demo/production separation.

Browser verification against the actual running backend:

```powershell
.\.venv\Scripts\python.exe scripts\browser_test.py
```

Eight scenario groups passed with no uncaught JavaScript errors: four decodable camera previews, dynamic camera creation, stop/start/delete, profile creation plus consent/enrollment wizard, permission plus simulated verification, consent revoke plus data deletion, navigation/settings persistence, and light/375px responsive rendering without horizontal overflow. Screenshots/results are generated in `artifacts/`. The script mutates demo data and removes its own created profile/camera; use a separate demo data directory for isolated presentation/testing. It does not execute against production intentionally.

The initial browser pass found a static-path bug and an asynchronous refresh race; both were fixed and then the complete scenario passed. Grid previews were subsequently changed to self-paced snapshots to avoid HTTP/1.1 stream starvation; the full browser scenario passed again with snapshot previews and an authenticated WebSocket connection. See the [historical report](validation-report.md).

## CUDA integration test

```powershell
$env:FACEPASS_TEST_CUDA = "1"
.\.venv-cuda\Scripts\python.exe -m pytest -q backend/tests/test_device.py
Remove-Item Env:FACEPASS_TEST_CUDA
```

The test requires local weights and a compatible GPU. It compares the outputs of SFace and both MiniFASNet models on identical synthetic inputs and inspects ONNX Runtime profiles for CUDA convolution kernels. It requires no camera or face images.

## React validation

```powershell
npm.cmd --prefix frontend install
npm.cmd --prefix frontend run build
npm.cmd --prefix frontend run test:components
```

On 2026-12-13 a clean temporary copy passed TypeScript checking, the Vite build and both component tests. Vite warned about a 739 kB minified JavaScript chunk. Browser workflows above target `/console/`. The optional React app at `/app/` was not exercised end to end.

No coverage percentage is claimed. Real-model accuracy, false acceptance/rejection, demographic robustness, production PAD, physical camera/ESP32 integration, Linux and long-duration soak tests were not measured. Those are deployment gates, not inferred from simulation tests.
