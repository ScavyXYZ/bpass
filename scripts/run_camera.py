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
    parser.add_argument("--camera", type=int, help="Create a starter terminal and USB camera with this index")
    parser.add_argument("--port", type=int, default=8001)
    parser.add_argument("--led-port", help="USB serial port for the ESP32 LED display")
    parser.add_argument("--led-point", action="append", help="Terminal ID or name, repeat in LED order")
    parser.add_argument("--device", choices=("auto", "cpu", "cuda"), help="SFace and MiniFASNet device")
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
    if args.camera is not None and args.camera < 0:
        parser.error("Camera index must be nonnegative")
    if args.turnstile_file:
        os.environ["FACEPASS_TURNSTILE_FILE"] = str(args.turnstile_file.resolve())
    if args.lane:
        os.environ["FACEPASS_TURNSTILE_CAMERAS"] = json.dumps(args.lane)
    os.chdir(ROOT)
    os.environ["FACEPASS_MODE"] = "production"
    if args.led_port:
        os.environ["FACEPASS_LED_PORT"] = args.led_port
    if args.led_point:
        os.environ["FACEPASS_LED_POINTS"] = json.dumps(args.led_point)
    if args.device:
        os.environ["FACEPASS_DEVICE"] = args.device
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
        if not (config.detector.is_file() and config.recognizer.is_file()):
            print(f'Run: & "{sys.executable}" scripts/install_models.py --liveness', file=sys.stderr)
        elif config.device == "cuda":
            print(
                "Check the GPU environment and CUDA/cuDNN libraries (docs/installation.md).", file=sys.stderr
            )
        return 1
    print(f"Real face models loaded: {engine.provider}; model {engine.model_id}", flush=True)
    pad = engine.liveness.status()
    if pad["available"]:
        print(
            f"MiniFASNet: {pad['provider']}. Face unlock requires "
            f"{config.liveness_live_frames} consecutive LIVE matches, a head turn and a valid permission.",
            flush=True,
        )
    else:
        print(f"Face unlock blocked: {pad['error']}", flush=True)
    if args.check:
        return 0 if pad["available"] else 1
    if (config.turnstile_users or config.device == "cuda") and not pad["available"]:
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
    if args.camera is not None and not store.one("SELECT id FROM access_points WHERE id='webcam-door'"):
        store.insert("access_points", dict(id="webcam-door", name="Local webcam entrance"))
        store.insert("hardware_devices", dict(id="webcam-mock", access_point_id="webcam-door", kind="mock"))
    if (
        args.camera is not None
        and not store.one("SELECT id FROM cameras WHERE id='webcam-local'")
        and store.one("SELECT id FROM access_points WHERE id='webcam-door' AND deleted_at IS NULL")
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
    print(f"Console: http://127.0.0.1:{args.port}/console/ (admin + your password)", flush=True)
    if config.led_port:
        from app.hardware.led import resolve_points

        try:
            points = resolve_points(store, config.led_points, config.mode)
        except ValueError as exc:
            parser.error(str(exc))
        print(f"ESP32 LEDs on {config.led_port}, channels: {', '.join(points)}", flush=True)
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
    elif config.prototype:
        print("Automatic mode: enroll consenting users and assign terminals in the console.", flush=True)
    else:
        print("Automatic mode is off. Use the verification API for claimed-profile checks.", flush=True)
    import uvicorn

    uvicorn.run("app.main:app", host="127.0.0.1", port=args.port, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
