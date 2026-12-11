# Testing and validation

Latest face-unlock validation: **65 backend tests passed / 1 skipped**, plus four Node utility/API tests. New coverage executes the real two-model PAD sessions and verifies three-frame mock-door opening, sequence reset and spoof/mismatch/permission failures. The skipped test requires an explicitly consented real face fixture. See `docs/face-unlock.md` and the current section of `docs/validation-report.md`; older numbers below describe earlier project stages.

Run from the repository root:

```powershell
.\.venv\Scripts\python.exe scripts\test.py
node --test frontend/tests/utilities.test.mjs
.\.venv\Scripts\python.exe -m ruff check backend scripts demo benchmarks
```

`scripts/test.py` creates a unique temporary workspace under ignored `artifacts/`; it does not reuse the default system temp folder or production data. Backend fixtures create isolated demo databases and stop camera threads/tasks at teardown. No test requires an actual camera, ESP32, GPU, model or network service.

## Recorded results

41 backend tests passed after hardware routing integration. Three Node utility/API tests passed. Coverage includes salted hashes, encryption-key persistence, auth/RBAC/session expiry/origin defense/rate limits, migrations/foreign keys, consent revocation/data deletion, individual permissions/expiry/UTC schedules, camera lifecycle/fault isolation, template encryption, perfect match/mismatch/spoof/unknown, PIN/revocation, bounded buffers/WebSocket queues, hardware replay/mock timers, signed serial ACK/MAC failures, unavailable ESP32 and demo/production separation.

Browser verification against the actual running backend:

```powershell
.\.venv\Scripts\python.exe scripts\browser_test.py
```

Eight scenario groups passed with no uncaught JavaScript errors: four decodable camera previews, dynamic camera creation, stop/start/delete, profile creation plus consent/enrollment wizard, permission plus simulated verification, consent revoke plus data deletion, navigation/settings persistence, and light/375px responsive rendering without horizontal overflow. Screenshots/results are generated in `artifacts/`. The script mutates demo data and removes its own created profile/camera; use a separate demo data directory for isolated presentation/testing. It does not execute against production intentionally.

The initial browser pass found a static-path bug and an asynchronous refresh race; both were fixed and then the complete scenario passed. Grid previews were subsequently changed to self-paced snapshots to avoid HTTP/1.1 stream starvation; the full browser scenario passed again with snapshot previews and an authenticated WebSocket connection. See `docs/validation-report.md`.

## React validation

```powershell
npm.cmd --prefix frontend install
npm.cmd --prefix frontend run build
npm.cmd --prefix frontend run test:components
```

React source JSX/TypeScript syntax and internal module resolution were parsed with existing esbuild. This is **not** TypeScript typechecking or a dependency-resolved production build. Registry access was blocked; React component tests and full build remain unexecuted. The browser results above apply to `/console/`, not `/app/`.

No coverage percentage is claimed. Real-model accuracy, false acceptance/rejection, demographic robustness, production PAD, physical camera/ESP32 integration, Linux and long-duration soak tests were not measured. Those are deployment gates, not inferred from simulation tests.
