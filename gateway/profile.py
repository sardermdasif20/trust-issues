"""Seed a new Signal profile from the earlier local USB profile once."""
import os
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from .protocol import DEVICE_PATTERN, default_state_dir, read_device, state_dir


def prepare_profile() -> Path:
    root = state_dir()
    if root.exists() or os.environ.get("TRUST_DATA_DIR"):
        return root
    previous = default_state_dir(signal=False).resolve()
    root.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="trust-signal-", dir=root.parent) as temp:
        stage = Path(temp) / "profile"
        stage.mkdir(mode=0o700)
        keys = stage / "devices"
        keys.mkdir(mode=0o700)
        for path in (previous / "devices").glob("*.json"):
            if not re.fullmatch(DEVICE_PATTERN, path.stem):
                continue
            try:
                read_device(path)
            except (KeyError, OSError, TypeError, ValueError):
                continue
            with os.fdopen(os.open(keys / path.name, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as copy:
                copy.write(path.read_bytes())
        existing_db = previous / "telemetry.sqlite3"
        if existing_db.is_file():
            with closing(sqlite3.connect(existing_db.as_uri() + "?mode=ro", uri=True)) as source:
                with closing(sqlite3.connect(stage / existing_db.name)) as destination:
                    source.backup(destination)
        try:
            stage.rename(root)
        except OSError:
            if not root.is_dir():
                raise
    return root
