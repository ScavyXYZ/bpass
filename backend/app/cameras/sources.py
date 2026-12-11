"""Original synthetic scenes: no people, personal images or external video licenses."""

import math

import cv2
import numpy as np


def synthetic_frame(width: int, height: int, seed: int, sequence: int) -> np.ndarray:
    frame = np.full((height, width, 3), (30 + seed % 4 * 3, 34, 39), dtype=np.uint8)

    def point(x: float, y: float) -> tuple[int, int]:
        return int(x * width), int(y * height)

    # Architectural vestibule with moving calibration target, deliberately not a face.
    cv2.fillPoly(
        frame, [np.array([point(0, 0), point(0.3, 0.24), point(0.3, 0.82), point(0, 1)])], (48, 52, 57)
    )
    cv2.fillPoly(
        frame, [np.array([point(1, 0), point(0.7, 0.24), point(0.7, 0.82), point(1, 1)])], (40, 44, 49)
    )
    cv2.rectangle(frame, point(0.3, 0.24), point(0.7, 0.82), (60, 65, 68), -1)
    cv2.rectangle(frame, point(0.39, 0.28), point(0.61, 0.82), (22, 28, 31), -1)
    cv2.rectangle(frame, point(0.40, 0.30), point(0.60, 0.81), (57, 66, 71), 2)
    cv2.line(frame, point(0.5, 0.3), point(0.5, 0.81), (80, 87, 90), 2)
    cv2.rectangle(frame, point(0.55, 0.53), point(0.56, 0.59), (119, 137, 139), -1)
    cv2.fillPoly(
        frame, [np.array([point(0, 1), point(0.3, 0.82), point(0.7, 0.82), point(1, 1)])], (48, 53, 57)
    )
    for y in (0.86, 0.92, 0.99):
        cv2.line(frame, point(0, y), point(1, y), (65, 70, 74), 1)
    cv2.rectangle(frame, point(0.07, 0.21), point(0.23, 0.38), (66, 80, 84), -1)
    cv2.putText(
        frame,
        f"ZONE {seed:02}",
        point(0.085, 0.30),
        cv2.FONT_HERSHEY_SIMPLEX,
        max(0.4, width / 1600),
        (173, 194, 194),
        1,
        cv2.LINE_AA,
    )
    x = 0.5 + 0.08 * math.sin(sequence / 35 + seed)
    cv2.circle(frame, point(x, 0.67), int(height * 0.025), (94, 145, 149), 2)
    cv2.putText(
        frame,
        "SYNTHETIC / NO BIOMETRIC INPUT",
        point(0.03, 0.94),
        cv2.FONT_HERSHEY_SIMPLEX,
        max(0.35, width / 2200),
        (182, 192, 195),
        1,
        cv2.LINE_AA,
    )
    return frame
