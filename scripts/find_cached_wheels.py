"""Recover selected dependency wheels from pip's existing HTTP cache, without networking."""

import argparse
import email
import os
import shutil
import zipfile
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("names", nargs="+")
args = parser.parse_args()
targets = {name.lower().replace("-", "_") for name in args.names}
cache = Path(os.environ.get("LOCALAPPDATA", Path.home() / ".cache")) / "pip" / "Cache" / "http-v2"
destination = Path(__file__).resolve().parents[1] / "artifacts" / "wheels"
destination.mkdir(parents=True, exist_ok=True)
found = set()
for file in cache.rglob("*.body"):
    try:
        with file.open("rb") as handle:
            if handle.read(4) != b"PK\x03\x04":
                continue
        with zipfile.ZipFile(file) as archive:
            metadata_file = next(
                (name for name in archive.namelist() if name.endswith(".dist-info/METADATA")), None
            )
            if not metadata_file:
                continue
            name = (
                metadata_file.split("/")[0]
                .rsplit(".dist-info", 1)[0]
                .rsplit("-", 1)[0]
                .lower()
                .replace("-", "_")
            )
            if name not in targets:
                continue
            metadata = email.message_from_bytes(archive.read(metadata_file))
            wheel = email.message_from_bytes(archive.read(metadata_file.replace("METADATA", "WHEEL")))
            filename = f"{name}-{metadata['Version']}-{wheel['Tag']}.whl"
            shutil.copyfile(file, destination / filename)
            found.add(name)
            print(destination / filename)
    except (OSError, zipfile.BadZipFile, KeyError):
        continue
print("Not cached:", ", ".join(sorted(targets - found)))
