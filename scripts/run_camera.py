"""Launch real local face verification on a USB webcam, with a separate production workspace."""

import argparse
import getpass
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--camera", type=int, default=0, help="USB camera device index")
    parser.add_argument("--port", type=int, default=8001)
    participants = parser.add_mutually_exclusive_group()
    participants.add_argument("--turnstile-file", type=Path, help="UTF-8, one opted-in identifier per line")
    parser.add_argument("--lane", action="append", help="Camera name or ID, repeat for separate lanes")
    participants.add_argument(
        "--turnstile",
        nargs="+",
        metavar="IDENTIFIER",
        help="Hands-free USB/IP pilot for opted-in member identifiers",
    )
    parser.add_argument(
        "--check", action="store_true", help="Check real model readiness without opening a camera"
    )
    args = parser.parse_args()
    if args.camera < 0:
        parser.error("Camera index must be nonnegative")
    if args.turnstile_file:
        os.environ["FACEPASS_TURNSTILE_FILE"] = str(args.turnstile_file.resolve())
    if args.lane:
        os.environ["FACEPASS_TURNSTILE_CAMERAS"] = json.dumps(args.lane)
    os.chdir(ROOT)
    os.environ["FACEPASS_MODE"] = "production"
    if not args.lane and not args.turnstile and not args.turnstile_file:
        os.environ.setdefault("FACEPASS_PROTOTYPE", "true")
    if args.turnstile:
        os.environ["FACEPASS_TURNSTILE_USERS"] = json.dumps(args.turnstile)
    from app.core.config import Config
    from app.vision.engine import VisionEngine

    config = Config()
    engine = VisionEngine(config)
    if not engine.ready:
        print(engine.error, file=sys.stderr)
        print("Run: .\\.venv\\Scripts\\python.exe scripts\\install_models.py", file=sys.stderr)
        return 1
    print(f"Real face models loaded: {engine.provider}; model {engine.model_id}", flush=True)
    pad = engine.liveness.status()
    if pad["available"]:
        print(
            f"Local anti-spoof models ready; face unlock requires {config.liveness_live_frames} consecutive LIVE matches and a valid permission.",
            flush=True,
        )
    else:
        print(f"Face unlock blocked: {pad['error']}", flush=True)
    if args.check:
        return 0 if pad["available"] else 1
    if config.turnstile_users and not pad["available"]:
        return 1
    # Release preflight model resources before the service loads its single shared instance.
    model_id = engine.model_id
    del engine
    if not (config.directory / "facepass.sqlite3").is_file() and not config.admin_password:
        password = getpass.getpass("Create production administrator password (12+ characters): ")
        if len(password) < 12:
            raise SystemExit("Password must contain at least 12 characters")
        os.environ["FACEPASS_ADMIN_PASSWORD"] = password
        config = Config()
    from app.database.store import Store
    from app.database.seed import seed

    store = Store(config.directory / "facepass.sqlite3")
    seed(store, config)
    if not store.one("SELECT id FROM access_points WHERE id='webcam-door'"):
        store.insert("access_points", dict(id="webcam-door", name="Local webcam entrance"))
        store.insert("hardware_devices", dict(id="webcam-mock", access_point_id="webcam-door", kind="mock"))
    if not store.one("SELECT id FROM cameras WHERE id='webcam-local'") and store.one(
        "SELECT id FROM access_points WHERE id='webcam-door' AND deleted_at IS NULL"
    ):
        store.insert(
            "cameras",
            dict(
                id="webcam-local",
                name="Local USB webcam",
                source_type="usb",
                source=str(args.camera),
                width=1280,
                height=720,
                capture_fps=30,
                inference_fps=8,
                access_point_id="webcam-door",
            ),
        )
    else:
        print("Existing webcam configuration preserved; edit it through Camera settings if necessary.")
    print(f"Console: http://127.0.0.1:{args.port}/console/ (admin + your password)", flush=True)
    if config.turnstile_users:
        from app.verification.turnstile import resolve_lanes

        try:
            lanes = resolve_lanes(store, config.turnstile_cameras)
        except ValueError as exc:
            parser.error(str(exc))
        enrolled = {
            row["identifier"]
            for row in store.all(
                """SELECT u.identifier FROM users u JOIN biometric_templates b ON b.user_id=u.id
               WHERE u.active=1 AND b.model=? AND EXISTS
               (SELECT 1 FROM consent_records c WHERE c.user_id=u.id AND c.revoked_at IS NULL)""",
                (model_id,),
            )
        }
        available = len(enrolled.intersection(config.turnstile_users))
        if not available:
            parser.error("No eligible participants. Check identifiers, enrollment and consent.")
        print(
            f"Hands-free pilot: {len(lanes)} lanes, {available}/{len(config.turnstile_users)} eligible.",
            flush=True,
        )
    else:
        print("Enroll your profile, grant access, then Start verification with method Face.", flush=True)
    import uvicorn

    uvicorn.run("app.main:app", host="127.0.0.1", port=args.port, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
