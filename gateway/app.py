"""FastAPI gateway and SQLite-backed integrity monitor."""
import asyncio
import json
import os
import re
import sqlite3
import time
import uuid
from contextlib import asynccontextmanager, closing, contextmanager, suppress
from threading import Thread
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from .demo import DEMO_ACTIONS, DEMO_ID, Demo
from .profile import prepare_profile
from . import trust
from .usb import UsbLink
from .protocol import DEVICE_PATTERN, MAX_SEQ, encode, read_device, signature, valid_signature

OFFLINE_SECONDS = 12
COMMAND_SECONDS = 30
MAX_BODY = 2048
PENALTIES = {"invalid_signature": 15, "replay": 20, "invalid_payload": 10, "body_too_large": 0, "unknown_device": 0}
Color = Literal["off", "red", "green", "blue", "amber", "cyan", "magenta", "white"]
Device = Annotated[str, Field(pattern=f"^{DEVICE_PATTERN}$")]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Ack(StrictModel):
    id: Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]
    color: Color


class Sample(StrictModel):
    seq: Annotated[int, Field(ge=1, le=MAX_SEQ)]
    temp_c: Annotated[float, Field(ge=0, le=100)] | None
    humidity: Annotated[float, Field(ge=0, le=100)] | None
    light: Annotated[int, Field(ge=0, le=100)]
    motion: bool | None
    adc: Annotated[int, Field(ge=0, le=4095)]
    oled: Literal[60, 61] | None
    led: Color
    ack: Ack | None

    @model_validator(mode="after")
    def acknowledgment_matches_led(self):
        if self.ack and self.ack.color != self.led:
            raise ValueError("Acknowledgment must match reported LED state")
        return self


class LEDRequest(StrictModel):
    device: Device
    color: Color


class RuleRequest(LEDRequest):
    kind: Literal["dark", "motion"]
    enabled: bool
    threshold: Annotated[int, Field(ge=0, le=100)]


class TrustRequest(StrictModel):
    device: Device


class TrustRGBRequest(TrustRequest):
    enabled: bool


SCHEMA = """
CREATE TABLE IF NOT EXISTS devices (
    id TEXT PRIMARY KEY, source TEXT NOT NULL, seq INTEGER NOT NULL,
    last_seen REAL, trust INTEGER NOT NULL DEFAULT 100
);
CREATE TABLE IF NOT EXISTS samples (
    device TEXT NOT NULL, seq INTEGER NOT NULL, at REAL NOT NULL, sample TEXT NOT NULL,
    PRIMARY KEY (device, seq)
);
CREATE TABLE IF NOT EXISTS commands (
    id TEXT PRIMARY KEY, device TEXT NOT NULL, color TEXT NOT NULL, source TEXT NOT NULL,
    status TEXT NOT NULL, created REAL NOT NULL, sent REAL, ack_at REAL, ack_seq INTEGER
);
CREATE INDEX IF NOT EXISTS commands_device_created ON commands(device, created DESC);
CREATE TABLE IF NOT EXISTS rules (
    device TEXT NOT NULL, kind TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 0,
    threshold INTEGER NOT NULL, color TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (device, kind)
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY, device TEXT NOT NULL, at REAL NOT NULL,
    reason TEXT NOT NULL, detail TEXT NOT NULL, delta INTEGER NOT NULL, score INTEGER
);
CREATE INDEX IF NOT EXISTS events_device_id ON events(device, id DESC);
"""


class Store:
    def __init__(self, path: Path):
        self.path = path
        with closing(self.connect()) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA + trust.SCHEMA)

    def connect(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        return db

    @contextmanager
    def write(self):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            yield db

    def ensure_device(self, db, device, source):
        db.execute("INSERT OR IGNORE INTO devices(id,source,seq) VALUES (?,?,0)", (device, source))
        db.executemany(
            "INSERT OR IGNORE INTO rules(device,kind,threshold,color) VALUES (?,?,?,?)",
            [(device, "dark", 30, "amber"), (device, "motion", 0, "cyan")],
        )

    def event(self, db, device, at, reason, detail, change=0):
        row = db.execute("SELECT trust FROM devices WHERE id=?", (device,)).fetchone()
        score = max(0, min(100, row["trust"] + change)) if row else None
        delta = score - row["trust"] if row else 0
        if delta:
            db.execute("UPDATE devices SET trust=? WHERE id=?", (score, device))
        db.execute(
            "INSERT INTO events(device,at,reason,detail,delta,score) VALUES (?,?,?,?,?,?)",
            (device, at, reason, detail, delta, score),
        )
        return score

    def expire(self, db, now):
        db.execute(
            "UPDATE commands SET status='expired' WHERE status IN ('queued','sent') AND created<=?",
            (now - COMMAND_SECONDS,),
        )

    def queue(self, db, device, color, source, now):
        command_id = uuid.uuid4().hex
        db.execute(
            "INSERT INTO commands(id,device,color,source,status,created) VALUES (?,?,?,?,?,?)",
            (command_id, device, color, source, "queued", now),
        )
        return command_id

    def accept(self, db, device, sample: Sample, now):
        self.expire(db, now)
        if sample.motion is not None:
            previous_motion = db.execute(
                """SELECT json_extract(sample, '$.motion') AS motion FROM samples
                WHERE device=? AND json_extract(sample, '$.motion') IS NOT NULL
                ORDER BY seq DESC LIMIT 1""", (device,),
            ).fetchone()
            was_active = previous_motion is not None and bool(previous_motion["motion"])
            if sample.motion != was_active:
                reason = "pir_detected" if sample.motion else "pir_cleared"
                state = "PIR asserted" if sample.motion else "PIR cleared"
                self.event(db, device, now, reason,
                           f"{state} at verified sequence #{sample.seq}. Relative light: {sample.light}%.")
        db.execute("UPDATE devices SET seq=?,last_seen=? WHERE id=?", (sample.seq, now, device))
        db.execute(
            "INSERT INTO samples VALUES (?,?,?,?)", (device, sample.seq, now, encode(sample.model_dump()).decode())
        )
        if reward := trust.advance_quest(db, device):
            self.event(db, device, now, "trust_quest_completed",
                       f"{trust.QUEST_SIZE} consecutive verified samples. Quest finished at sequence #{sample.seq}.", reward)
        if sample.ack:
            ack = sample.ack
            result = db.execute(
                """UPDATE commands SET status='completed',ack_at=?,ack_seq=?
                WHERE id=? AND device=? AND color=? AND status='sent'""",
                (now, sample.seq, ack.id, device, ack.color),
            )
            previous = db.execute(
                "SELECT 1 FROM commands WHERE id=? AND device=? AND color=? AND status='completed'",
                (ack.id, device, ack.color),
            ).fetchone()
            if not result.rowcount and not previous:
                self.event(db, device, now, "ignored_ack", "No outstanding command matched this acknowledgment.")
        rules = db.execute("SELECT * FROM rules WHERE device=? AND enabled=1 ORDER BY kind", (device,)).fetchall()
        for rule in rules:
            condition = sample.light <= rule["threshold"] if rule["kind"] == "dark" else sample.motion
            if condition is None or condition == bool(rule["active"]):
                continue
            db.execute("UPDATE rules SET active=? WHERE device=? AND kind=?", (int(condition), device, rule["kind"]))
            if condition:
                self.queue(db, device, rule["color"], rule["kind"], now)
                self.event(db, device, now, "rule_triggered", f"{rule['kind'].title()} rule queued {rule['color']}.")
        command = db.execute(
            """SELECT id,color FROM commands WHERE device=? AND status IN ('sent','queued')
            ORDER BY CASE status WHEN 'sent' THEN 0 ELSE 1 END, created, rowid LIMIT 1""", (device,),
        ).fetchone()
        if command is None:
            target = trust.rgb_target(db, device)
            if target and target != sample.led:
                command = {"id": self.queue(db, device, target, "trust", now), "color": target}
        if command:
            db.execute("UPDATE commands SET status='sent',sent=COALESCE(sent,?) WHERE id=?", (now, command["id"]))
        return {"seq": sample.seq, "command": dict(command) if command else None}

    def snapshot(self, requested: str | None):
        now = time.time()
        with closing(self.connect()) as db, db:
            db.execute("BEGIN")
            devices = [dict(row) for row in db.execute("SELECT * FROM devices ORDER BY source,id")]
            for row in devices:
                seen = row["last_seen"]
                row["online"] = seen is not None and now - seen < OFFLINE_SECONDS
            device = requested if requested else (devices[0]["id"] if devices else None)
            history = [
                {"at": row["at"], **json.loads(row["sample"])}
                for row in db.execute(
                    "SELECT at,sample FROM samples WHERE device=? ORDER BY seq DESC LIMIT 120", (device,)
                )
            ][::-1]
            commands = [
                dict(row) for row in db.execute(
                    "SELECT * FROM commands WHERE device=? ORDER BY created DESC,rowid DESC LIMIT 15", (device,)
                )
            ]
            for command in commands:
                if command["status"] in ("sent", "queued") and now - command["created"] >= COMMAND_SECONDS:
                    command["status"] = "expired"
            rules = [dict(row) for row in db.execute("SELECT * FROM rules WHERE device=? ORDER BY kind", (device,))]
            recent_rejections = db.execute(
                """SELECT COUNT(*) FROM events WHERE device=? AND at>? AND at<=?
                AND reason IN ('invalid_signature','replay','invalid_payload','body_too_large')""",
                (device, now - 60, now),
            ).fetchone()[0]
            events = [dict(row) for row in db.execute(
                """SELECT * FROM events WHERE device=? OR reason='unknown_device'
                ORDER BY id DESC LIMIT 20""", (device,),
            )]
            progress = trust.get_progress(db, device)
        return {"devices": devices, "selected": device, "history": history, "commands": commands,
                "rules": rules, "events": events, "offline_seconds": OFFLINE_SECONDS,
                "recent_rejections": recent_rejections, "trust_progress": progress, "trust_bands": trust.BANDS}


def create_app(root: Path | None = None, remote_dashboard: bool | None = None, *,
               mode: str | None = None, port: str | None = None, demo_interval: float = 3) -> FastAPI:
    root = root if root is not None else prepare_profile()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    store = Store(root / "telemetry.sqlite3")
    remote = remote_dashboard if remote_dashboard is not None else os.environ.get("TRUST_DASHBOARD_REMOTE") == "1"
    mode = mode or os.environ.get("TRUST_MODE", "manual")
    port = port or os.environ.get("TRUST_USB_PORT")
    demo = None
    usb = None

    @asynccontextmanager
    async def lifespan(_app):
        nonlocal demo, usb
        task = worker = None
        if mode == "demo":
            with closing(store.connect()) as db:
                previous = db.execute("SELECT seq FROM devices WHERE id=?", (DEMO_ID,)).fetchone()
            demo = Demo(root, process, previous["seq"] if previous else 0, demo_interval)
            task = asyncio.create_task(demo.run())
        if mode == "usb" and port:
            usb = UsbLink(port, process)
            worker = Thread(target=usb.run, name="esp32-usb", daemon=True)
            worker.start()
        try:
            yield
        finally:
            if task:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
            if usb and worker:
                usb.stop.set()
                await asyncio.to_thread(worker.join, 4)

    def signal_board(device, observation):
        with store.write() as db:
            now = time.time()
            board = db.execute("SELECT source,last_seen,trust FROM devices WHERE id=?", (device,)).fetchone()
            if (usb is None or usb.status != "connected" or usb.device != device or board is None
                    or board["source"] != "hardware" or board["last_seen"] is None
                    or now - board["last_seen"] >= OFFLINE_SECONDS):
                raise HTTPException(409, "Wait for the connected ESP32 to send a verified reading, then try again.")
            trust.set_rgb(db, device, True)
            score = store.event(db, device, now, "lab_board_signal",
                                f"Simulated {observation['vector']} alert · {observation['detail']}",
                                -trust.LAB_SIGNAL_PENALTY)
        return {"device": device, "score": score, "delta": score - board["trust"],
                "color": trust.color_for_score(score)}

    app = FastAPI(title="Trust Issues Signal Edition", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    from .soc import router
    app.include_router(router(signal_board))

    def sync_devices():
        records = []
        for path in (root / "devices").glob("*.json"):
            if re.fullmatch(DEVICE_PATTERN, path.stem):
                try:
                    records.append((path.stem, read_device(path)["source"]))
                except (KeyError, OSError, TypeError, ValueError):
                    continue
        if records:
            with closing(store.connect()) as db:
                known = {row["id"] for row in db.execute("SELECT id FROM devices")}
            missing = [(device, source) for device, source in records if device not in known]
            if missing:
                with store.write() as db:
                    for device, source in missing:
                        store.ensure_device(db, device, source)

    @app.middleware("http")
    async def restrict_dashboard(request: Request, call_next):
        if request.url.path != "/health":
            if (not remote or request.url.path.startswith("/api/trust/")) and (
                not request.client or request.client.host not in ("127.0.0.1", "::1")
                or request.url.hostname not in ("localhost", "127.0.0.1", "::1")
            ):
                return Response("Dashboard access is local to the gateway computer.", status_code=403)
            if (request.method == "POST" and not request.url.path.startswith("/api/device/")
                    and request.headers.get("x-trust-dashboard") != "1"):
                return Response("Dashboard request header required.", status_code=403)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.get("/health")
    def health():
        return {"service": "trust-issues-usb", "ready": True}

    def reject(db, device, now, reason, detail, status):
        if reason != "unknown_device":
            trust.interrupt_quest(db, device)
        store.event(db, device, now, reason, detail, -PENALTIES[reason])
        return Response(encode({"detail": reason}), status_code=status, media_type="application/json")

    def process(device, supplied, body):
        now = time.time()
        device = device if device and re.fullmatch(DEVICE_PATTERN, device) else "(unidentified)"
        try:
            record = read_device(root / "devices" / (device + ".json"))
        except (KeyError, OSError, TypeError, ValueError):
            with store.write() as db:
                return reject(db, device, now, "unknown_device", "Device ID has no local key.", 401)
        key = bytes.fromhex(record["key"])
        with store.write() as db:
            store.ensure_device(db, device, record["source"])
            if body is None:
                return reject(db, device, now, "body_too_large", "Request exceeded the 2 KiB limit.", 413)
            if not valid_signature(key, "telemetry", device, body, supplied or ""):
                return reject(db, device, now, "invalid_signature", "HMAC check failed for the claimed ID.", 401)
            try:
                sample = Sample.model_validate_json(body)
            except ValidationError:
                return reject(db, device, now, "invalid_payload", "Signed sample failed schema validation.", 422)
            last_seq = db.execute("SELECT seq FROM devices WHERE id=?", (device,)).fetchone()["seq"]
            if sample.seq <= last_seq:
                return reject(db, device, now, "replay", f"Sequence {sample.seq} ≤ accepted {last_seq}.", 409)
            reply = encode(store.accept(db, device, sample, now))
        return Response(reply, media_type="application/json",
                        headers={"X-Trust-Signature": signature(key, "response", device, reply)})

    @app.post("/api/device/telemetry")
    async def telemetry(request: Request, x_trust_device: str | None = Header(None),
                        x_trust_signature: str | None = Header(None)):
        if mode != "manual":
            raise HTTPException(404)
        body = bytearray()
        async for part in request.stream():
            if len(body) + len(part) > MAX_BODY:
                return await asyncio.to_thread(process, x_trust_device, x_trust_signature, None)
            body.extend(part)
        return await asyncio.to_thread(process, x_trust_device, x_trust_signature, bytes(body))

    def snapshot_for(device):
        sync_devices()
        preferred = DEMO_ID if demo else usb.device if usb else None
        snapshot = store.snapshot(device or preferred)
        snapshot["session"] = {
            "mode": mode, "port": port, "usb": usb.status if usb else None,
            "usb_device": usb.device if usb and usb.status == "connected" else None,
            "demo": demo.state() if demo else None,
        }
        return snapshot

    @app.post("/api/demo/{action}", status_code=202)
    async def demo_action(action: str):
        if demo is None or action not in DEMO_ACTIONS:
            raise HTTPException(404, "Demo control is unavailable.")
        try:
            demo.trigger(action)
        except asyncio.QueueFull:
            raise HTTPException(429, "Wait for the pending actions to finish.") from None
        return {"queued": True}

    @app.get("/api/dashboard")
    def dashboard_state(device: str | None = Query(None, pattern=f"^{DEVICE_PATTERN}$")):
        return snapshot_for(device)

    @app.get("/api/events")
    async def events(request: Request, device: str | None = Query(None, pattern=f"^{DEVICE_PATTERN}$")):
        async def stream():
            last = None
            idle = 0
            while not await request.is_disconnected():
                current = await asyncio.to_thread(snapshot_for, device)
                if current != last:
                    yield b"data: " + encode(current) + b"\n\n"
                    last = current
                    idle = 0
                elif idle >= 10:
                    yield b": keepalive\n\n"
                    idle = 0
                idle += 1
                await asyncio.sleep(1)

        return StreamingResponse(stream(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"})

    def require_device(db, device):
        row = db.execute("SELECT trust FROM devices WHERE id=?", (device,)).fetchone()
        if row is None:
            raise HTTPException(404, "Device is unregistered.")
        return row["trust"]

    @app.post("/api/trust/reset")
    def reset_trust(payload: TrustRequest):
        sync_devices()
        with store.write() as db:
            score = require_device(db, payload.device)
            if score < 100:
                trust.reset_quest(db, payload.device)
                store.event(db, payload.device, time.time(), "trust_reset",
                            "Operator restored the integrity score from the local dashboard.", 100 - score)
        return {"score": 100}

    @app.post("/api/trust/quest")
    def recovery_quest(payload: TrustRequest):
        sync_devices()
        with store.write() as db:
            score = require_device(db, payload.device)
            if score >= 100:
                raise HTTPException(409, "This device already has full integrity.")
            trust.start_quest(db, payload.device)
        return {"started": True}

    @app.post("/api/trust/rgb")
    def trust_rgb(payload: TrustRGBRequest):
        sync_devices()
        with store.write() as db:
            require_device(db, payload.device)
            trust.set_rgb(db, payload.device, payload.enabled)
        return {"enabled": payload.enabled}

    @app.post("/api/led", status_code=202)
    def led(payload: LEDRequest):
        sync_devices()
        with store.write() as db:
            require_device(db, payload.device)
            return {"id": store.queue(db, payload.device, payload.color, "manual", time.time())}

    @app.post("/api/rules")
    def rules(payload: RuleRequest):
        sync_devices()
        with store.write() as db:
            require_device(db, payload.device)
            db.execute(
                "UPDATE rules SET enabled=?,threshold=?,color=?,active=0 WHERE device=? AND kind=?",
                (int(payload.enabled), payload.threshold, payload.color, payload.device, payload.kind),
            )
        return {"saved": True}

    project = Path(__file__).resolve().parents[1]
    dist = project / "dashboard/dist"
    if not (dist / "index.html").is_file():
        dist = project / "release/dashboard"
    if (dist / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/")
    def index():
        if (dist / "index.html").is_file():
            return FileResponse(dist / "index.html", headers={"Cache-Control": "no-cache"})
        return Response("Build dashboard with npm ci and npm run build.", status_code=503)

    return app
