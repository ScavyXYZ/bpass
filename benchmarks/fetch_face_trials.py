"""Download the exact research samples only after reviewing dataset terms."""
import hashlib
import shutil
import tarfile
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1] / "artifacts/eval"
BASE = "https://huggingface.co/datasets/UniqueData/printed_photos_attacks/resolve/main/data/"
HASHES = {
    "attack": "bd1c6477a1359967aa0f14bd7848bf84b69f734d921e70ef896bcab3d3b282ff",
    "live_selfie": "2199fc3bc541e1f663f6509a6fbe91dbd01785299f512ae8f7f2c0cea67bc7f2",
    "live_video": "3986afb1c8ae8e2481761b23e5b4d11481aff00cdf66f236aacaec5e510624da",
}


def fetch(url, path, expected):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        temp = path.with_suffix(".part")
        with httpx.stream("GET", url, follow_redirects=True, timeout=120) as response:
            response.raise_for_status()
            with temp.open("wb") as out:
                for chunk in response.iter_bytes():
                    out.write(chunk)
        temp.replace(path)
    with path.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != expected:
            raise ValueError(f"Unexpected dataset version: {path}")


def main():
    fetch("https://www.cl.cam.ac.uk/Research/DTG/attarchive/pub/data/att_faces.zip",
          ROOT / "att_faces.zip", "509d763bd2276aa054d260d7f1000e8be212738134f2f83d8ff13bc2adf1c8ec")
    for key, digest in HASHES.items():
        folder = ROOT / "paired" / key
        path = folder.with_suffix(".tar.gz")
        fetch(BASE + path.name, path, digest)
        folder.mkdir(exist_ok=True)
        with tarfile.open(path) as archive:
            for entry in archive:
                name = Path(entry.name)
                if entry.isfile() and name.stem in {str(i) for i in range(26)} and name.suffix.lower() in {
                    ".jpg", ".mp4", ".mov"
                }:
                    with archive.extractfile(entry) as src, (folder / name.name).open("wb") as dst:
                        shutil.copyfileobj(src, dst)


if __name__ == "__main__":
    main()
