import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from gateway.app import create_app
from gateway.protocol import encode, register_device, signature, valid_signature


class GatewayTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.id = "test-device"
        self.key = bytes.fromhex(register_device(self.root, self.id, "hardware")["key"])
        self.client = TestClient(create_app(self.root), base_url="http://127.0.0.1",
                                 client=("127.0.0.1", 50000))
        self.addCleanup(self.client.close)
        self.clock = patch("gateway.app.time.time", return_value=1000)
        self.now = self.clock.start()
        self.addCleanup(self.clock.stop)

    def send(self, seq, *, mac=None, data=None, device=None, **changes):
        device = device or self.id
        message = {"seq": seq, "temp_c": 24.0, "humidity": 50.0, "light": 70, "motion": False,
                   "adc": 2867, "oled": 60, "led": "off", "ack": None, **changes}
        body = encode(message) if data is None else data
        return self.client.post("/api/device/telemetry", content=body, headers={
            "X-Trust-Device": device,
            "X-Trust-Signature": mac if mac is not None else signature(self.key, "telemetry", device, body),
        })

    def dashboard(self):
        return self.client.get(f"/api/dashboard?device={self.id}").json()

    def post(self, path, **changes):
        result = self.client.post(path, json={"device": self.id, **changes}, headers={"X-Trust-Dashboard": "1"})
        self.assertIn(result.status_code, (200, 202))
        return result.json()

    def test_signed_reply_and_valid_sample(self):
        response = self.send(1, oled=61, motion=None, humidity=None)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(valid_signature(self.key, "response", self.id, response.content,
                                        response.headers["X-Trust-Signature"]))
        self.assertFalse(valid_signature(self.key, "telemetry", self.id, response.content,
                                         response.headers["X-Trust-Signature"]))
        snapshot = self.dashboard()
        self.assertTrue(snapshot["devices"][0]["online"])
        self.assertEqual(snapshot["history"][0]["oled"], 61)
        self.assertIsNone(snapshot["history"][0]["humidity"])

    def test_integrity_rejections_and_heartbeat(self):
        self.assertEqual(self.send(3).status_code, 200)
        self.now.return_value = 1013
        self.assertEqual(self.send(3).status_code, 409)
        self.assertEqual(self.send(2).status_code, 409)
        self.assertEqual(self.send(4, mac="0" * 64).status_code, 401)
        self.assertEqual(self.send(4, light=150).status_code, 422)
        self.assertEqual(self.send(4, data=b"x" * 2049).status_code, 413)
        self.assertEqual(self.send(4, device="unknown").status_code, 401)
        snapshot = self.dashboard()
        self.assertEqual(len(snapshot["history"]), 1)
        self.assertFalse(snapshot["devices"][0]["online"])
        self.assertEqual(snapshot["devices"][0]["trust"], 35)
        self.assertEqual([event["reason"] for event in snapshot["events"]],
                         ["unknown_device", "body_too_large", "invalid_payload", "invalid_signature", "replay", "replay"])
        self.assertEqual([event["delta"] for event in snapshot["events"]], [0, 0, -10, -15, -20, -20])
        self.assertEqual(self.send(4).status_code, 200)
        self.assertTrue(self.dashboard()["devices"][0]["online"])

    def test_database_restart_preserves_history_and_high_water_mark(self):
        self.send(255)
        with TestClient(create_app(self.root), base_url="http://127.0.0.1", client=("127.0.0.1", 50001)) as renewed:
            self.client = renewed
            self.assertEqual(self.send(255).status_code, 409)
            self.assertEqual(self.send(513).status_code, 200)
            self.assertEqual([row["seq"] for row in self.dashboard()["history"]], [255, 513])

    def test_command_requires_matching_ack_and_sends_when_retried(self):
        cmd = self.post("/api/led", color="blue")["id"]
        self.assertEqual(self.dashboard()["commands"][0]["status"], "queued")
        self.assertEqual(self.send(1, led="blue", ack={"id": cmd, "color": "blue"}).json()["command"]["id"], cmd)
        self.assertEqual(self.dashboard()["commands"][0]["status"], "sent")
        self.send(2, led="red", ack={"id": cmd, "color": "red"})
        self.assertEqual(self.dashboard()["commands"][0]["status"], "sent")
        self.assertEqual(self.send(3, led="blue", ack={"id": cmd, "color": "blue"}, mac="0" * 64).status_code, 401)
        self.assertEqual(self.dashboard()["commands"][0]["status"], "sent")
        self.assertIsNone(self.send(3, led="blue", ack={"id": cmd, "color": "blue"}).json()["command"])
        self.assertEqual(self.dashboard()["commands"][0]["status"], "completed")
        self.send(4, led="blue", ack={"id": cmd, "color": "blue"})
        self.assertEqual(self.dashboard()["commands"][0]["ack_seq"], 3)

    def test_expiry_blocks_late_ack(self):
        cmd = self.post("/api/led", color="red")["id"]
        self.send(1)
        self.now.return_value = 1031
        self.assertEqual(self.dashboard()["commands"][0]["status"], "expired")
        self.send(2, led="red", ack={"id": cmd, "color": "red"})
        self.assertIsNone(self.dashboard()["commands"][0]["ack_seq"])

    def test_rules_fire_on_transitions_and_ack_like_manual_commands(self):
        self.post("/api/rules", kind="dark", threshold=30, enabled=True, color="amber")
        self.post("/api/rules", kind="motion", threshold=0, enabled=True, color="cyan")
        self.assertIsNone(self.send(1).json()["command"])
        dark = self.send(2, light=30, motion=True).json()["command"]
        self.assertEqual(dark["color"], "amber")
        motion = self.send(3, light=20, motion=True, led="amber", ack=dark).json()["command"]
        self.assertEqual(motion["color"], "cyan")
        self.assertIsNone(self.send(4, light=20, motion=None, led="cyan", ack=motion).json()["command"])
        self.assertIsNone(self.send(5, light=20, motion=True, led="cyan").json()["command"])
        self.assertIsNone(self.send(6, light=45, motion=False, led="cyan").json()["command"])
        self.assertEqual(self.send(7, light=30, led="cyan").json()["command"]["color"], "amber")
        self.assertEqual(len(self.dashboard()["commands"]), 3)

    def test_concurrent_duplicate_can_only_be_accepted_once(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = sorted(pool.map(lambda _: self.send(1).status_code, range(2)))
        self.assertEqual(outcomes, [200, 409])
        self.assertEqual(len(self.dashboard()["history"]), 1)

    def test_trust_quest_counts_only_verified_streak_and_reset_keeps_evidence(self):
        self.send(1)
        self.send(1)
        self.post("/api/trust/quest")
        self.send(2)
        self.post("/api/trust/quest")
        self.assertEqual(self.dashboard()["trust_progress"]["quest_count"], 1)
        self.assertEqual(self.send(2).status_code, 409)
        self.assertEqual(self.dashboard()["trust_progress"]["quest_count"], 0)
        for sequence in range(3, 8):
            self.send(sequence)
        snapshot = self.dashboard()
        self.assertEqual(snapshot["devices"][0]["trust"], 70)
        self.assertEqual(snapshot["trust_progress"]["last_reward"], 10)
        self.assertFalse(snapshot["trust_progress"]["quest_active"])
        self.assertEqual(snapshot["events"][0]["reason"], "trust_quest_completed")
        self.send(8)
        self.assertEqual(self.dashboard()["devices"][0]["trust"], 70)
        self.post("/api/trust/quest")
        self.post("/api/trust/reset")
        snapshot = self.dashboard()
        self.assertEqual(snapshot["devices"][0]["trust"], 100)
        self.assertEqual(len(snapshot["history"]), 8)
        self.assertFalse(snapshot["trust_progress"]["quest_active"])
        self.assertEqual([row["reason"] for row in snapshot["events"]],
                         ["trust_reset", "trust_quest_completed", "replay", "replay"])
        self.assertEqual(snapshot["events"][0]["delta"], 30)
        self.assertEqual(self.send(8).status_code, 409)

    def test_rgb_all_score_bands_and_signed_ack(self):
        self.post("/api/trust/rgb", enabled=True)
        sequence = 1
        previous_color = "off"
        for index, color in enumerate(("green", "green", "cyan", "magenta", "amber", "red")):
            if index:
                self.assertEqual(self.send(sequence - 1).status_code, 409)
            response = self.send(sequence, led=previous_color)
            command = response.json()["command"]
            self.assertEqual(self.dashboard()["devices"][0]["trust"], 100 - index * 20)
            if previous_color == color:
                self.assertIsNone(command)
            else:
                self.assertEqual(command["color"], color)
                self.assertEqual(self.dashboard()["commands"][0]["status"], "sent")
                sequence += 1
                self.assertIsNone(self.send(sequence, led=color, ack=command).json()["command"])
                head = self.dashboard()["commands"][0]
                self.assertEqual((head["source"], head["status"], head["ack_seq"]), ("trust", "completed", sequence))
            sequence += 1
            previous_color = color
        self.post("/api/trust/reset")
        self.assertEqual(self.send(sequence, led="red").json()["command"]["color"], "green")

    def test_manual_color_has_priority_then_trust_target_resumes(self):
        self.post("/api/trust/rgb", enabled=True)
        self.post("/api/led", color="blue")
        manual = self.send(1).json()["command"]
        self.assertEqual(manual["color"], "blue")
        trust = self.send(2, led="blue", ack=manual).json()["command"]
        self.assertEqual(trust["color"], "green")
        self.post("/api/trust/rgb", enabled=False)
        self.assertIsNone(self.send(3, led="green", ack=trust).json()["command"])
        self.assertIsNone(self.send(4, led="blue").json()["command"])

    def test_dashboard_access_controls(self):
        self.assertEqual(self.client.post("/api/led", json={"device": self.id, "color": "red"}).status_code, 403)
        self.assertEqual(self.client.get("/api/dashboard", headers={"Host": "other.example"}).status_code, 403)
        self.assertEqual(self.client.post("/api/trust/reset", json={"device": self.id}).status_code, 403)
        with TestClient(create_app(self.root), base_url="http://127.0.0.1", client=("192.168.1.40", 50001)) as lan:
            self.assertEqual(lan.get("/api/dashboard").status_code, 403)
            self.assertEqual(lan.get("/health").status_code, 200)


if __name__ == "__main__":
    unittest.main()
