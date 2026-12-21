[bpass](../../README.en.md) · [Українська](../uk/recognition.md)

# Interpreting recognition results

**Before comparing percentages, inspect `classic_checks` in `GET /api/system`.** The standard `run_showcase.py` launcher selects simplified checks. The `Config` class defaults to strict checks.

| Check | Simplified | Strict |
|---|---|---|
| Enrollment | 3 consistent samples, no gesture. UNKNOWN is accepted, SPOOF cancels enrollment | 3 LIVE samples with a turn and return to center |
| Automatic entry | 3 distinct consecutive LIVE matches | At least 5 strong matches or a longer qualifying sequence |
| Checkout | 3 distinct consecutive LIVE matches | At least 5 matches, each score ≥ 0.99 |
| Entry and payment | No head turn | No head turn |

These are defaults for real models. Higher configured frame counts still apply. Simplified enrollment requires direct supervision. A historical three-LIVE-match rule accepted 4 of 26 printed photos. The exact rate for the current simplified implementation has not been measured.

## From frame to decision

1. YuNet locates the face and landmarks. One whole face must be visible with a short edge of at least 80 pixels. Brightness and sharpness are checked.
2. SFace pools the aligned image and its reflection into one normalized vector. This counts as one sample. Gallery search defaults to similarity ≥ 0.60 and a lead ≥ 0.08 over the runner-up. Claimed-identity comparison uses a separate 0.45 threshold.
3. Both MiniFASNet models assess presentation attacks. LIVE requires both models to select live with scores ≥ 0.90. The lower score is used. This is a model output, not the probability of a correct grant.
4. An uncertain entry or checkout frame resets the sequence. An identical vector adds no evidence. Gaps over 0.75 seconds reset progress. Checkout stops at SPOOF.
5. Entry depends on current permissions. Checkout separately verifies the profile, consent, station availability and balance.

In strict mode, clipped context in images with a short edge of at least 800 pixels can trigger additional crops. This processing is inactive at 640×480 and 1280×720.

Strict automatic entry also permits a longer sequence. The last five observations span at least 0.45 s and the last six fit within 0.75 s. The scoring window spans 0.60–2 s. A majority must score ≥ 0.95. With default settings one of the last five must score ≥ 0.99 less than 0.60 s ago. Checkout excludes this alternative.

## Strict-mode measurements

| Scenario | Genuine clips accepted | Prints accepted |
|---|---:|---:|
| Entry, 8 checks/s | 24/26 (92.3%) | 0/26 |
| Entry, 6 checks/s | 17/26 (65.4%) | 0/26 |
| Checkout, 12.5 checks/s | 24/26 (92.3%) | 0/26 |

[UniqueData](https://huggingface.co/datasets/UniqueData/printed_photos_attacks) provides paired genuine and printed-photo clips. Up to 12 seconds of each clip were compared with one selfie. The same data informed tuning. The trial excludes real queues, full gallery search, permissions, balance changes, screen replay and injected USB streams. Zero observed print accepts in a small sample cannot guarantee protection.

A separate [ORL](https://www.cl.cam.ac.uk/research/dtg/attarchive/facedatabase.html) trial returned 275 correct identifications in 280 attempts using still images of 40 people. It measures matching without a liveness requirement.

## Reproduction

Review dataset terms before downloading. Run on CUDA separately from the presentation. Inputs and results go to `artifacts/eval`. Keep the samples private.

```powershell
.\.venv-cuda\Scripts\python.exe benchmarks\fetch_face_trials.py
.\.venv-cuda\Scripts\python.exe benchmarks\face_trials.py orl paired checkout stand
.\.venv-cuda\Scripts\python.exe benchmarks\face_speed.py
```

Read `passive_pass` for entry and `checkout_before_spoof` for checkout. For prints also inspect `strict_pass` across the entire clip. [Saved results](../../benchmarks/face_trials.results.json) do not update automatically. For the next test use independent volunteers, separate days and actual cameras. Record rejections, false accepts, spoof accepts and decision time separately.
