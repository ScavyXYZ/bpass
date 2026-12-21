[bpass](../../README.en.md) · [Українська](../uk/operations.md)

# Operations and data protection

## Roles and access boundaries

| Role | Typical permissions |
|---|---|
| `viewer` | Read permitted operational data |
| `operator` | Enroll, verify, monitor the board, view passage photos and charge balances |
| `admin` | Manage users, permissions and hardware, credit balances and manually unlock |
| `member` | Participant profile without console sign-in |

Use individual staff accounts with the minimum required privileges. Keep the server on `127.0.0.1`. Do not publish the console, feeds, Swagger or WebSockets through a tunnel. Sign out after the presentation. Default session lifetime is 60 minutes.

## Data lifecycle

- The mode directory contains `facepass.sqlite3` and `template.key`. Fernet protects templates and passage photos. Names, permissions and amounts require OS-level protection. Restrict directory access and use disk encryption.
- Revocation through `DELETE /api/enrollment/{user_id}` removes the template, revokes consent and disables hands-free entry and face payment. Review historical records and backups separately.
- Default retention is 30 days. Background cleanup covers access events, associated photos by cascading deletion, completed verification sessions and system events. Profiles, templates and wallet entries have separate lifecycles.
- Review logs, screenshots, recordings and camera URLs before sharing. Keep databases, keys, tokens, passwords, biometric material and backups out of Git.

## Back up before changes

1. Confirm the actual mode directory. Reconcile recent receipts and ensure no operation is in progress. Stop the server with Ctrl+C.
2. Copy the **entire mode directory**, including any SQLite WAL and SHM files, to a new protected destination outside the repository. Control access to the key separately. Record code and model versions and non-secret launch settings.
3. Restore the copy into an isolated test directory. Never overlay the active database. Check the restored copy with the following command.

```powershell
$copy = Read-Host 'Absolute path to the restored mode directory'
if (-not (Test-Path -LiteralPath "$copy\template.key" -PathType Leaf)) { throw 'Missing key' }
.\.venv\Scripts\python.exe -c "import pathlib,sqlite3,sys; p=pathlib.Path(sys.argv[1]).resolve()/'facepass.sqlite3'; db=sqlite3.connect(p.as_uri()+'?mode=ro',uri=True); print(db.execute('PRAGMA integrity_check').fetchall()); db.close()" $copy
```

4. Expect `[('ok',)]`. This command does not verify the key. Isolate the test from live cameras and the ESP32. Verify profiles, the last balance and decryption of an authorized sample. On error, preserve the original key.
5. Reconcile activity since the backup before resuming. A restore can bring back old permissions, revoked consent or an earlier balance.

## Troubleshoot without resetting data

| Symptom | Check first |
|---|---|
| Profiles missing or login fails | Check port, mode and `FACEPASS_DATA_DIR`. Creating a fresh database will not restore an old one |
| Green or frozen feed | Check the phone client, close competing capture apps, verify the preview index and reconnect the source |
| Smooth preview, slow decisions | Check inference rate, lighting, model queue and provider. Repeat with one camera |
| Models unavailable | Run `scripts/install_models.py --liveness --check` with the same Python. Check files and DLLs |
| LEDs dark | Check camera mapping, serial port and [board mask](esp32.md). Close serial monitors |
| Suspected false grant or duplicate debit | Pause the station. Record time, operation ID and mode. Reconcile the ledger without repeating the charge |

After recovery repeat the [acceptance checks](operator.md), including denial.
