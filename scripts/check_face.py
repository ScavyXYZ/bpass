"""Exercise real local face models on explicitly provided images; never opens a door or saves images."""

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, help="Consented enrollment/reference image")
    parser.add_argument("--probe", type=Path, help="Image of the claimed person to compare (not a gallery)")
    parser.add_argument("--consent", action="store_true", help="Confirm permission to process both images")
    parser.add_argument(
        "--output", type=Path, help="Optional JSON metrics report, never embeddings or images"
    )
    args = parser.parse_args()
    if bool(args.reference) != bool(args.probe):
        parser.error("Provide both --reference and --probe, or neither for model warmup only")
    if args.reference and not args.consent:
        parser.error("Explicit --consent is required to process face images")
    import cv2
    from app.core.config import Config
    from app.vision.engine import VisionEngine

    config = Config()
    engine = VisionEngine(config)
    report = engine.status()
    if not engine.ready:
        print(json.dumps(report, indent=2))
        return 1
    if args.reference:
        observations = []
        elapsed = []
        for path in (args.reference, args.probe):
            image = cv2.imread(str(path))
            if image is None:
                print(f"Cannot decode image: {path}", file=sys.stderr)
                return 1
            started = time.perf_counter()
            observation = engine.observe(image)
            elapsed.append(round((time.perf_counter() - started) * 1000, 2))
            if observation.embedding is None:
                print(json.dumps(dict(status=observation.state, reason=observation.reason), indent=2))
                return 2
            observations.append(observation)
        score = engine.similarity(observations[0].embedding, observations[1].embedding)
        report.update(
            similarity=score,
            threshold=config.similarity_threshold,
            face_match=score >= config.similarity_threshold,
            latency_ms=elapsed,
            liveness=observations[1].liveness,
            access_granted=False,
            explanation="1:1 face similarity only. Image files do not establish live presence. No hardware command issued.",
        )
    print(json.dumps(report, indent=2))
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
