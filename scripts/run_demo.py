"""One command demo launcher, no network access or hardware required after setup."""

import argparse
import os
import sys
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the local bpass server and console")
    parser.add_argument("--mode", choices=["demo", "production"], default="demo")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    os.chdir(root)
    sys.path.insert(0, str(root / "backend"))
    os.environ["FACEPASS_MODE"] = args.mode
    try:
        import uvicorn
    except ImportError:
        raise SystemExit("Install dependencies first: python -m pip install -r backend/requirements.txt")
    print(f"bpass {args.mode.upper()}: http://{args.host}:{args.port}")
    print("API documentation: /docs · Recovery console: /console/")
    if args.mode == "demo":
        print("DEMO login: admin / FacePass-Demo-2026! (fictional data only)")
    # One process owns the shared model and camera set. Do not use --workers >1.
    uvicorn.run("app.main:app", host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
