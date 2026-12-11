"""Read a single frame from the selected camera. No display, inference or image persistence."""

import argparse
import json
import sys

import cv2


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=int, default=0)
    args = parser.parse_args()
    if args.index < 0:
        parser.error("Camera index must be nonnegative")
    backends = (
        [("DSHOW", cv2.CAP_DSHOW), ("MSMF", cv2.CAP_MSMF)]
        if sys.platform == "win32"
        else [("ANY", cv2.CAP_ANY)]
    )
    for name, backend in backends:
        capture = cv2.VideoCapture(args.index, backend)
        try:
            ok, frame = capture.read() if capture.isOpened() else (False, None)
            result = dict(index=args.index, backend=name, opened=capture.isOpened(), frame_received=ok)
            if ok and frame is not None:
                result["resolution"] = [int(frame.shape[1]), int(frame.shape[0])]
            print(json.dumps(result), flush=True)
            if ok:
                return 0
        finally:
            capture.release()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
