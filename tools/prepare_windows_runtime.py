"""Assemble the Windows x64 portable runtime from Python.org and resolved wheels."""
import argparse
import csv
import hashlib
from pathlib import Path
from zipfile import ZipFile


def build(python_zip, wheels, output):
    output.mkdir(parents=True, exist_ok=False)
    site = output / "site-packages"
    site.mkdir()
    with ZipFile(python_zip) as archive:
        archive.extractall(output)
    dependencies = []
    for wheel in sorted(wheels.glob("*.whl")):
        with ZipFile(wheel) as archive:
            for member in archive.infolist():
                parts = Path(member.filename).parts
                if any(part.endswith(".data") for part in parts):
                    # Wheel-internal scripts are unused. The launcher invokes modules directly.
                    if len(parts) > 2 and parts[1] in ("purelib", "platlib") and not member.is_dir():
                        destination = site.joinpath(*parts[2:])
                        destination.parent.mkdir(parents=True, exist_ok=True)
                        destination.write_bytes(archive.read(member))
                    continue
                archive.extract(member, site)
        dependencies.append((wheel.name, hashlib.sha256(wheel.read_bytes()).hexdigest()))
    config, = output.glob("python*._pth")
    stdlib, = output.glob("python3*.zip")
    config.write_text(f"{stdlib.name}\n.\nsite-packages\nimport site\n", encoding="ascii", newline="\r\n")
    with (output / "dependencies.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(("wheel", "sha256"))
        writer.writerows(dependencies)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("python_zip", type=Path)
    parser.add_argument("wheels", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    build(args.python_zip, args.wheels, args.output)
