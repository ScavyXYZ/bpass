# Demo guide

After dependency installation, run `python scripts/run_demo.py`. Open `http://127.0.0.1:8000/console/` and sign in with the prefilled fictional administrator. Production has no default password.

Four original synthetic architectural scenes are generated locally at 1280×720. They contain no real people or external licensed footage. Capture, JPEG encoding, camera faults, database writes, access policy evaluation, telemetry and virtual actuator timers are real. Face embeddings and liveness observations are deterministic **simulations**; a moving target in the video is not a detected person.

The three fictional members have identifiers `FP-1001`–`FP-1003`, PINs `123451`–`123453`, and initial grants to `door-1`. The bootstrap administrator is a separate fourth profile. No face templates or consent records are seeded: use the enrollment wizard to create simulated templates voluntarily.

1. Enroll Alex Morgan on Main entrance, accept explicit consent, wait for three synthetic samples.
2. Start face verification with matching identity. The policy grants access to `door-1`; the virtual door auto-locks after three seconds.
3. Repeat with mismatch, spoof, uncertain liveness or another access point. These must deny.
4. Manage sources → Simulate disconnect. Other cameras continue; Reconnect restores the selected source.
5. Revoke the permission, then verify again. Identity can match while policy denies access.
6. Revoke biometric consent. The template is deleted; face sessions cannot start. PIN remains available if permitted.

`python demo/scenario.py` runs the match/mismatch/spoof/uncertain/disconnect sequence against an already running **demo** backend. It refuses production. Scenario repetitions are subject to the verification rate limit; wait one minute between rapid repeated runs.

Demo state persists across restarts. To create an independent clean workspace without deleting anything, use `$env:FACEPASS_DATA_DIR='data-presentation'` before launch. Mock hardware is mandatory in demo, even if a physical serial controller is attached. Performance charts always show measured utilization, not invented demo values.
