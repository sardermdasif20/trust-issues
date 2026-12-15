"""Bounded defensive lab using fixed, in-process observations."""
import hashlib
import hmac
import json
import secrets
from collections import deque
from threading import Lock
from time import perf_counter, time
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Request

from .protocol import DEVICE_PATTERN

Scenario = Literal["normal", "spoof", "malformed", "burst", "unknown", "replay", "downgrade", "integrity"]
Mode = Literal["hardened", "legacy"]
FIXTURES = {
    # Node suffix, observed temperature, elapsed interval, packet-rate observation,
    # identity status, freshness status, transport status, integrity status.
    "normal": (1, 23, 1, 1, True, True, True, True),
    "spoof": (2, 85, 1, 1, True, True, True, True),
    "malformed": (2, None, 1, 1, True, True, True, True),
    "burst": (3, 23, 1, 120, True, True, True, True),
    "unknown": (4, 23, 1, 1, False, True, True, True),
    "replay": (5, 23, 1, 1, True, False, True, True),
    "downgrade": (6, 23, 1, 1, True, True, False, True),
    "integrity": (6, 23, 1, 1, True, True, True, False),
}


class Lab:
    def __init__(self):
        self.lock = Lock()
        self.key = secrets.token_bytes(32)
        self.reset()

    def reset(self):
        self.mode = "hardened"
        self.events = deque(maxlen=150)
        self.quarantined = {}
        self.blocked = 0

    def observe(self, scenario):
        start = perf_counter()
        suffix, temp, interval, rate, known, fresh, protected, intact = FIXTURES[scenario]
        node, ip = f"lab-node-{suffix}", f"192.0.2.{suffix}"
        body = json.dumps({"node": node, "temperature": temp}).encode()
        expected = hmac.digest(self.key, body, hashlib.sha256)
        signature = expected if intact else bytes(32)
        verified = known and hmac.compare_digest(expected, signature)
        reason, severity = None, "info"
        if node in self.quarantined:
            reason, severity = "Quarantine already active", "high"
        elif temp is None:
            reason, severity = "Malformed payload observation", "medium"
        elif not -20 <= temp <= 75 or abs(temp - 23) / interval > 10:
            reason, severity = "Temperature threshold or rate of change exceeded", "high"
        elif rate > 30:
            reason, severity = "Observed rate exceeds 30 messages/s", "high"
        elif self.mode == "hardened":
            checks = [(known, "Unknown or expired identity"), (fresh, "Stale sequence or session"),
                      (protected, "Transport downgrade observed"), (verified, "HMAC mismatch")]
            reason = next((message for passed, message in checks if not passed), None)
            severity = "high" if reason else "info"
        if reason:
            self.blocked += 1
            if severity == "high":
                self.quarantined[node] = ip
        row = dict(at=time(), node=node, ip=ip, vector=scenario, severity=severity,
                   verification="BYPASSED" if self.mode == "legacy" else "VERIFIED" if verified else "REJECTED",
                   action="quarantined / dropped" if reason and severity == "high" else "dropped" if reason else "accepted",
                   detail=reason or "Observation accepted", rate=rate,
                   latency_ms=round((perf_counter() - start) * 1000, 3))
        self.events.appendleft(row)
        return row

    def state(self):
        rows = list(self.events)
        return dict(mode=self.mode, blocked=self.blocked, events=rows,
                    quarantined=self.quarantined.copy(),
                    latency_ms=round(sum(row["latency_ms"] for row in rows) / len(rows), 3) if rows else None)


def router(signal_board):
    api = APIRouter(prefix="/api/soc")
    lab = Lab()

    @api.get("")
    def state(request: Request):
        local(request)
        with lab.lock:
            return lab.state()

    @api.post("/scenario/{scenario}")
    def scenario(request: Request, scenario: Scenario,
                 board: Annotated[str | None, Query(pattern=f"^{DEVICE_PATTERN}$")] = None):
        local(request)
        with lab.lock:
            observation = lab.observe(scenario)
            board_signal = signal_board(board, observation) if board and observation["action"].endswith("dropped") else None
            result = lab.state()
            if board_signal:
                result["board_signal"] = board_signal
            return result

    @api.post("/mode/{mode}")
    def mode(request: Request, mode: Mode):
        local(request)
        with lab.lock:
            lab.mode = mode
            return lab.state()

    @api.post("/release/{node}")
    def release(request: Request, node: str):
        local(request)
        with lab.lock:
            ip = lab.quarantined.pop(node, None)
            if ip is None:
                raise HTTPException(404, "Lab node is not quarantined")
            lab.events.appendleft(dict(at=time(), node=node, ip=ip, vector="operator", severity="info",
                                       verification="N/A", action="released", detail="Manual release", rate=0, latency_ms=0))
            return lab.state()

    @api.post("/reset")
    def reset(request: Request):
        local(request)
        with lab.lock:
            lab.reset()
            return lab.state()

    return api


def local(request):
    if (not request.client or request.client.host not in ("127.0.0.1", "::1")
            or request.url.hostname not in ("localhost", "127.0.0.1", "::1")):
        raise HTTPException(403, "The SOC lab is localhost only")
