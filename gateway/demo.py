"""Built-in demo device. Its traffic uses the same verifier as USB."""
import asyncio
import json
import math

from .protocol import COLORS, encode, register_device, signature, valid_signature

DEMO_ID = "demo-node"
DEMO_ACTIONS = {"dark", "motion", "replay", "tamper", "pause"}


class Demo:
    def __init__(self, root, ingest, initial_seq, interval=3):
        self.key = bytes.fromhex(register_device(root, DEMO_ID, "simulator")["key"])
        self.ingest = ingest
        self.seq = initial_seq
        self.interval = interval
        self.commands = asyncio.Queue(maxsize=32)
        self.dark = False
        self.motion = False
        self.paused = False
        self.color = "off"
        self.last = None
        self.ack = None

    def state(self):
        return {"dark": self.dark, "motion": self.motion, "paused": self.paused}

    def trigger(self, action):
        self.commands.put_nowait(action)

    async def send(self, body, mac=None):
        return await asyncio.to_thread(
            self.ingest, DEMO_ID, mac or signature(self.key, "telemetry", DEMO_ID, body), body
        )

    async def sample(self):
        self.seq += 1
        phase = self.seq
        light = round((15 if self.dark else 68) + math.sin(phase / 4) * 5)
        body = encode({
            "seq": self.seq, "temp_c": round(23.5 + math.sin(phase / 5) * 1.4, 1),
            "humidity": round(51 + math.cos(phase / 7) * 3, 1), "light": light,
            "motion": self.motion, "adc": round(light * 4095 / 100), "oled": None,
            "led": self.color, "ack": self.ack,
        })
        result = await self.send(body)
        if result.status_code != 200 or not valid_signature(
            self.key, "response", DEMO_ID, result.body, result.headers.get("X-Trust-Signature", "")
        ):
            return
        reply = json.loads(result.body)
        if reply.get("seq") != self.seq:
            return
        self.last = body
        self.ack = None
        if (command := reply.get("command")) and command["color"] in COLORS:
            self.color = command["color"]
            self.ack = {"id": command["id"], "color": self.color}

    async def run(self):
        await self.sample()
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self.interval
        while True:
            action = None
            try:
                action = await asyncio.wait_for(self.commands.get(), max(0, deadline - loop.time()))
            except TimeoutError:
                pass
            if action == "pause":
                self.paused = not self.paused
            elif action == "dark":
                self.dark = not self.dark
            elif action == "motion":
                self.motion = not self.motion
            elif action == "replay" and self.last is not None:
                await self.send(self.last)
            elif action == "tamper" and self.last is not None:
                await self.send(self.last + b" ", signature(self.key, "telemetry", DEMO_ID, self.last))
            if action is None or action in ("dark", "motion", "pause"):
                if not self.paused:
                    await self.sample()
                deadline = loop.time() + self.interval
