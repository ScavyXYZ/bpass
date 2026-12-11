"""Install pinned YuNet/SFace weights atomically, verify hashes, then warm up the real engine."""

import argparse
import json
import os
import shutil
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.vision.assets import ASSETS, LIVENESS_ASSETS, ModelAsset, validate_asset  # noqa: E402


def install_asset(asset: ModelAsset, destination: Path, source_dir: Path | None = None) -> Path:
    destination.mkdir(parents=True, exist_ok=True)
    target = destination / asset.name
    if target.exists():
        validate_asset(target, asset)
        return target
    descriptor, temporary = tempfile.mkstemp(prefix=asset.name + ".", suffix=".part", dir=destination)
    os.close(descriptor)
    partial = Path(temporary)
    try:
        if source_dir is not None:
            source = source_dir / asset.name
            validate_asset(source, asset)
            shutil.copyfile(source, partial)
        else:
            request = urllib.request.Request(
                asset.url, headers={"User-Agent": "bpass-model-installer/1.0"}
            )
            with urllib.request.urlopen(request, timeout=30) as response, partial.open("wb") as handle:
                received = 0
                while block := response.read(1024 * 1024):
                    received += len(block)
                    if received > asset.size:
                        raise ValueError(f"Download larger than pinned model: {asset.name}")
                    handle.write(block)
        validate_asset(partial, asset)
        # Publish a complete file atomically without replacing an existing user file.
        try:
            os.link(partial, target)
        except FileExistsError:
            validate_asset(target, asset)
        return target
    finally:
        partial.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=ROOT / "models")
    parser.add_argument("--from-dir", type=Path, help="Import downloaded weights without network access")
    parser.add_argument("--check", action="store_true", help="Verify existing files only; never download")
    parser.add_argument(
        "--liveness",
        action="store_true",
        help="Also install and warm up the two MiniFASNet anti-spoof models",
    )
    args = parser.parse_args()
    try:
        for asset in (*ASSETS, *LIVENESS_ASSETS) if args.liveness else ASSETS:
            path = args.directory / asset.name
            if not args.check:
                path = install_asset(asset, args.directory, args.from_dir)
            digest = validate_asset(path, asset)
            print(f"VERIFIED {asset.name}: {asset.size} bytes, SHA-256 {digest}", flush=True)
        from app.core.config import Config
        from app.vision.engine import VisionEngine

        engine = VisionEngine(
            Config(
                detector=args.directory / ASSETS[0].name,
                recognizer=args.directory / ASSETS[1].name,
                liveness_v2=args.directory / LIVENESS_ASSETS[0].name,
                liveness_v1se=args.directory / LIVENESS_ASSETS[1].name,
            )
        )
        if not engine.ready:
            raise ValueError(engine.error or "Model warmup failed")
        if args.liveness and not engine.liveness.status()["available"]:
            raise ValueError(engine.liveness.status()["error"])
        print(json.dumps(engine.status(), indent=2))
        return 0
    except (OSError, ValueError, urllib.error.URLError) as exc:
        print(f"Model installation not completed: {exc}", file=sys.stderr)
        print(
            "If networking is blocked, download the two official files on a connected machine and use --from-dir PATH. Existing files were preserved.",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
