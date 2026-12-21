"""Real Iriun/USB showcase: 2–4 entrances and one separate checkout, in its own workspace."""

import argparse
import getpass
import os
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--usb", nargs="+", type=int, help="3 to 5 USB indices; last one is the checkout")
    parser.add_argument("--configure-only", action="store_true", help="Prepare camera settings without opening devices or creating an account")
    parser.add_argument("--list-devices", action="store_true", help="List USB devices without opening video")
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data" / "showcase")
    parser.add_argument("--port", type=int, default=8001)
    parser.add_argument("--device", choices=("auto", "cpu", "cuda"), default="auto")
    parser.add_argument("--led-port", help="Optional USB port for the ESP32 LED firmware")
    parser.add_argument("--check", action="store_true", help="Check models only; do not create data or open cameras")
    args = parser.parse_args(argv)
    if args.list_devices:
        if sys.platform != "win32":
            parser.error("Device discovery currently supports Windows only.")
        import cv2
        from cv2_enumerate_cameras import enumerate_cameras

        devices = list(enumerate_cameras(cv2.CAP_DSHOW))
        for camera in devices:
            print(f"USB {camera.index}: {camera.name}")
        if not devices:
            print("No USB cameras found. Start the Iriun desktop client and connect the phones.")
        return 0
    if not 1 <= args.port <= 65535:
        parser.error("Port must be between 1 and 65535.")
    if not args.check and (
        not args.usb or len(args.usb) not in (3, 4, 5) or len(set(args.usb)) != len(args.usb)
        or any(i < 0 or i > 999 for i in args.usb)
    ):
        parser.error("Pass 3 to 5 different USB indices: --usb 0 1 2 (last camera is the checkout).")
    os.chdir(ROOT)
    from app.core.config import Config
    from app.vision.engine import VisionEngine

    config = Config(
        _env_file=None, mode="production", prototype=True, classic_checks=True, device=args.device,
        data_dir=args.data_dir.resolve(), turnstile_users=[], turnstile_file=None,
        led_port=args.led_port,
        led_points=[f"showcase-door-{i}" for i in range(1, len(args.usb or []))],
        led_checkout_camera=f"showcase-cam-{len(args.usb)}" if args.usb else None,
    )
    engine = VisionEngine(config)
    if not engine.ready or not engine.liveness.status()["available"]:
        print("Models are not ready. Run: python scripts/install_models.py --liveness", file=sys.stderr)
        print(engine.error or engine.liveness.status().get("error"), file=sys.stderr)
        return 1
    print(f"Models ready: {engine.provider}", flush=True)
    del engine
    if args.check:
        return 0
    from app.services.showcase import prepare_showcase

    try:
        created = prepare_showcase(config, args.usb)
    except ValueError as exc:
        parser.error(str(exc))
    print("New showcase configured." if created else "Existing showcase retained; no profiles or balances reset.")
    print(f"Workspace: {config.directory}")
    print(f"Checkout: USB {args.usb[-1]}. Entrance cameras: {', '.join(map(str, args.usb[:-1]))}.")
    if args.configure_only:
        print("Camera settings saved. No cameras opened and no account created. Run without --configure-only to start.")
        return 0
    with sqlite3.connect((config.directory / "facepass.sqlite3").as_uri() + "?mode=ro", uri=True) as db:
        admin = db.execute("SELECT id FROM users WHERE identifier='admin'").fetchone()
    if not admin and not config.admin_password:
        password = getpass.getpass("Create showcase administrator password (12+ characters): ")
        if len(password) < 12:
            parser.error("Password must contain at least 12 characters.")
        config.admin_password = password
    print(f"Console: http://127.0.0.1:{args.port}/console/?tab=points (admin + your password)")
    print("Open 'Перевірка стенда' before the presentation. Ctrl+C stops the server.", flush=True)
    from app.main import create_app
    import uvicorn

    uvicorn.run(create_app(config), host="127.0.0.1", port=args.port, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
