"""Offline evaluation. Inputs in artifacts/eval. No API, enrollment, door, ledger or biometric output."""
import sys
import json
import zipfile
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
# ruff: noqa: E402
from app.core.config import Config
from app.vision.engine import VisionEngine
from app.vision.motion import HeadTurn
from app.vision.passive import PassivePresence
from app.verification.gallery import Gallery

data = ROOT / "artifacts/eval"


def still_test(engine, cfg):
    gallery = Gallery(SimpleNamespace(config=cfg))
    counts = Counter()
    queries = []
    with zipfile.ZipFile(data / "att_faces.zip") as archive:
        for subject in range(1, 41):
            samples = []
            for index in range(1, 11):
                pixels = archive.read(f"s{subject}/{index}.pgm")
                image = cv2.imdecode(np.frombuffer(pixels, np.uint8), cv2.IMREAD_COLOR)
                image = cv2.resize(image, (368, 448), interpolation=cv2.INTER_CUBIC)
                image = cv2.copyMakeBorder(image, 64, 64, 104, 104, cv2.BORDER_CONSTANT, value=(40, 40, 40))
                obs = engine.observe(image)
                counts["images"] += 1
                if obs.embedding is not None:
                    counts["usable"] += 1
                    counts[obs.liveness] += 1
                    turn = HeadTurn()
                    if any(turn.check(obs, k / 8) for k in range(32)):
                        counts["static_motion_pass"] += 1
                if index <= 3:
                    if obs.embedding is not None:
                        samples.append(obs.embedding)
                else:
                    queries.append((subject, obs.embedding))
            if samples:
                avg = np.mean(samples, axis=0)
                gallery.people.append(subject)
                gallery.matrix = [avg / np.linalg.norm(avg)] if gallery.matrix is None else [
                    *gallery.matrix, avg / np.linalg.norm(avg)
                ]
    gallery.matrix = np.stack(gallery.matrix)
    counts["references"] = len(gallery.people)
    for subject, vector in queries:
        counts["queries"] += 1
        if vector is None or subject not in gallery.people:
            counts["unusable"] += 1
            continue
        result = gallery.match(vector)
        counts["correct" if result == subject else "wrong" if result else "rejected"] += 1
        # Remove true subject for an open-set probe against everyone else.
        negative = Gallery(SimpleNamespace(config=cfg))
        mask = np.array(gallery.people) != subject
        negative.people = list(np.array(gallery.people)[mask])
        negative.matrix = gallery.matrix[mask]
        counts["open_queries"] += 1
        if negative.match(vector) is not None:
            counts["false_accept"] += 1
    return dict(counts)


def sample(path, hz=8):
    cap = cv2.VideoCapture(str(path))
    try:
        fps = cap.get(cv2.CAP_PROP_FPS)
        if not cap.isOpened() or not fps > 0:
            raise ValueError(path.name)
        index = 0
        for k in range(round(12 * hz)):
            target = round(k * fps / hz)
            if target < index:
                continue
            while index < target:
                if not cap.grab():
                    return
                index += 1
            ok, image = cap.read()
            if not ok:
                return
            index += 1
            yield target / fps, image
    finally:
        cap.release()


def clip_test(engine, cfg, path, reference, hz=8):
    stats = Counter()
    motion = HeadTurn()
    passive = PassivePresence()
    stats["passive_pass"] = stats["strict_pass"] = 0
    strict = PassivePresence(strict=True)
    checkout_blocked = False
    stats["checkout_before_spoof"] = 0
    live = matched = 0
    for t, image in sample(path, hz):
        obs = engine.observe(image)
        stats["frames"] += 1
        checkout_blocked |= obs.liveness == "SPOOF"
        valid = obs.embedding is not None
        if valid:
            stats["face"] = 1
        live = live + 1 if valid and obs.liveness == "LIVE" else 0
        if live >= cfg.liveness_live_frames:
            stats["pad_streak"] = 1
        if reference is not None and valid and engine.similarity(reference, obs.embedding) >= cfg.turnstile_threshold:
            stats["identity"] = 1
            matched = matched + 1 if live else 0
        else:
            matched = 0
        if not matched:
            motion.reset()
            passive.reset()
            strict.reset()
        else:
            strict.push(obs, t)
            if strict.confirmed(cfg.passive_frames):
                stats["strict_pass"] = 1
                if not checkout_blocked:
                    stats["checkout_before_spoof"] = 1
            passive.push(obs, t)
            if passive.confirmed(cfg.passive_frames):
                stats["passive_pass"] = 1
            complete = motion.check(obs, t)
            if matched >= cfg.liveness_live_frames:
                stats["match_pad"] = 1
                if complete:
                    stats["match_pad_motion"] = 1
    if not stats["frames"]:
        raise ValueError("Empty clip")
    stats["clips"] = 1
    return stats


def paired_test(engine, cfg, hz=8):
    folder = data / "paired"
    scores = {name: Counter() for name in ("live_video", "attack")}
    refs = 0
    for index in range(26):
        image = cv2.imread(str(folder / "live_selfie" / f"{index}.jpg"))
        if image is None:
            raise ValueError("Missing selfie")
        reference = engine.observe(image).embedding
        refs += int(reference is not None)
        for name, stats in scores.items():
            stats.update(clip_test(engine, cfg, next((folder / name).glob(f"{index}.*")), reference, hz))
        print(index, scores, flush=True)
    return {"usable_references": refs, **scores}


if __name__ == "__main__":
    cfg = Config(_env_file=None, mode="production", device="cuda")
    engine = VisionEngine(cfg)
    assert engine.ready and engine.liveness.status()["available"]
    trials = [("orl", still_test), ("paired", paired_test)]
    if "stand" in sys.argv[1:]:
        trials.append(("stand", lambda engine, cfg: paired_test(engine, cfg, 6)))
    if "checkout" in sys.argv[1:]:
        trials.append(("checkout", lambda engine, cfg: paired_test(engine, cfg, 12.5)))
    for key, test in trials:
        if len(sys.argv) > 1 and key not in sys.argv[1:]:
            continue
        result = test(engine, cfg)
        print(key, result, flush=True)
        (data / (key + ".json")).write_text(json.dumps(result, indent=2))
