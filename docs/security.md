# Security and privacy

> [Чинна інструкція](uk/operations.md) · [Current guide](en/operations.md) · [Index](README.md)
>
> Стенд / Showcase · 3 входи / entrances + 1 каса / checkout · `classic_checks=True` · [режими / modes](en/recognition.md)

## Trust boundary

The production camera launcher enables automatic identification by default. Each eligible camera compares faces against the shared gallery while the server runs, even with the console closed. The gallery requires active consent, an active profile, a compatible template and enrollment for hands-free use or explicit inclusion in the configured list. Restrict camera placement and access to live views and photos. The separate claimed-identity API supports operator-initiated verification. Demo biometric results are simulated.

Roles are fixed: viewer reads operational data, operator starts verification/enrollment and controls camera lifecycle, administrator manages users/configuration/permissions and manual unlock. Member profiles cannot log into the console. A QR/NFC/profile selection is only a claimed identifier; PIN or biometric verification must follow.

Passwords and PINs use salted scrypt (`N=16384,r=8,p=1`), with constant-time comparisons. Sessions use 256-bit random tokens; only SHA-256 token digests are stored. Cookies are HttpOnly/SameSite=Strict, with configurable Secure and absolute expiration. Authentication and verification attempts are limited per IP and claimed identifier. Mutations require a custom header and same-origin checks. No broad CORS policy is enabled.

## Biometric handling

Templates and camera/hardware secret configuration are Fernet authenticated-encrypted. Key files reside beside the mode-specific database, with best-effort POSIX permissions. **A database plus its key is decryptable**: configure Windows NTFS ACLs, encrypted storage/BitLocker, a separate service account and protected backups. Windows ACL provisioning is an operator responsibility; `chmod` alone does not establish Windows access control. Keys are never exposed through the API or committed.

Enrollment accepts three consistent quality samples; enrollment frames stay in memory. A granted face check with an image stores an encrypted JPEG in `passages` with the direction and camera and terminal names. The image normally contains a face crop but may include the full frame if no usable box is available. Operators and administrators can retrieve it. The default event retention is 30 days. Deleting an access event cascades to its photo. Removing a terminal preserves historical photos. Consent is recorded with policy version/time. Revocation deletes the template and terminates active face sessions. User deletion removes the profile and attributable access/session/audit records in a transaction. Retention deletes old access/session/system events and expired login sessions; consent remains until profile deletion. SQLite deletion/WAL cleanup does not guarantee forensic erasure; protect media and backups separately.

## Fail-closed decisions

MiniFASNetV2/V1SE now provide local RGB presentation-attack classification at two context scales. Both must confidently predict LIVE, and three consecutive frames must also match the same identity before authorization. Missing weights, invalid hashes, disabled PAD, runtime errors or uncertain outputs never grant access. A poor/no-face frame resets the sequence. This is experimental model-based PAD, not certified spoof resistance: cameras, lighting, screens, masks, compression and distribution shift can cause false acceptance/rejection. No blink heuristic or measured deployment accuracy is claimed. Validate against actual live/attack samples before relying on a physical lock. PIN remains available independently of biometric consent.

The Access Controller rechecks current active profile, point, permission, expiry and schedule after verification. Hardware failures/invalid ACKs deny. Demo can never command physical hardware. Manual unlock is admin-only and audited. A physical installation needs independently functioning emergency egress; the supplied servo is for a model door only.

## Operational limits

Use one backend worker, loopback by default, HTTPS for non-loopback deployments, a trusted administrator and controlled camera network. Admin-specified network/file sources deliberately access local resources; administrators are trusted to configure them. SQLite writes and in-memory rate limits are single-host designs. Audit records are not signed or tamper-proof. The project has no MFA, external identity provider, automated key rotation or penetration-test certification.
