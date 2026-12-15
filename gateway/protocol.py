"""Shared message and local state conventions."""
import hashlib
import hmac
import json
import os
import re
import secrets
from pathlib import Path

DEVICE_PATTERN = r"[a-z0-9][a-z0-9-]{0,39}"
MAX_SEQ = 2**53 - 1
COLORS = ("off", "red", "green", "blue", "amber", "cyan", "magenta", "white")


def default_state_dir(*, signal: bool) -> Path:
    if os.name == "nt":
        return Path(os.environ["LOCALAPPDATA"]) / ("TrustIssuesSignal" if signal else "TrustIssuesUSB")
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / (
        "trust-issues-signal" if signal else "trust-issues-usb"
    )


def state_dir() -> Path:
    override = os.environ.get("TRUST_DATA_DIR")
    root = Path(override).expanduser().resolve() if override else default_state_dir(signal=True).resolve()
    if os.name == "nt":
        for name in ("OneDrive", "OneDriveCommercial", "OneDriveConsumer"):
            if (cloud := os.environ.get(name)) and root.is_relative_to(Path(cloud).resolve()):
                raise ValueError("Choose local application storage outside OneDrive.")
    return root


def encode(value: object) -> bytes:
    return json.dumps(value, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("ascii")


def signature(key: bytes, kind: str, device: str, body: bytes) -> str:
    prefix = f"trust-v1\n{kind}\n{device}\n".encode("ascii")
    return hmac.new(key, prefix + body, hashlib.sha256).hexdigest()


def valid_signature(key: bytes, kind: str, device: str, body: bytes, supplied: str) -> bool:
    return bool(re.fullmatch(r"[a-f0-9]{64}", supplied)) and hmac.compare_digest(
        signature(key, kind, device, body), supplied
    )


def device_file(root: Path, device: str) -> Path:
    if not re.fullmatch(DEVICE_PATTERN, device):
        raise ValueError("Use lowercase letters, digits and hyphens in the device ID.")
    return root / "devices" / (device + ".json")


def read_device(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not re.fullmatch(r"[a-f0-9]{64}", data["key"]) or data["source"] not in ("hardware", "simulator"):
        raise ValueError("Invalid local device record")
    return data


def register_device(root: Path, device: str, source: str) -> dict:
    path = device_file(root, device)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"key": secrets.token_hex(32), "source": source}
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        data = read_device(path)
        if data["source"] != source:
            raise ValueError("This device ID belongs to another device type.")
    else:
        with os.fdopen(fd, "wb") as stream:
            stream.write(encode(data))
    return data
