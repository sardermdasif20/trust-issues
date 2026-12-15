import json
import os
import select
import tempfile
import time
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from gateway.app import create_app
from gateway.protocol import encode, register_device, signature, valid_signature
from gateway.usb import Frames, MAX_FRAME, response_frame, telemetry_frame

try:
    import pty
except ImportError:
    pty = None


class FramingTests(unittest.TestCase):
    def test_fragmented_frames_and_oversize_resync(self):
        frames = Frames()
        self.assertEqual(list(frames.feed(b"boot log\r\nT1 e")), [b"boot log"])
        lines = list(frames.feed(b"sp a {\"test\": 4}\n" + b"x" * (MAX_FRAME + 1) + b"\nhello\n"))
        self.assertEqual(telemetry_frame(lines[0]), ("esp", "a", b'{"test": 4}'))
        self.assertIsNone(telemetry_frame(lines[1]))
        self.assertEqual(response_frame("ab", b'{"seq":1}'), b'R1 ab {"seq":1}\n')


@unittest.skipIf(pty is None, "Linux/macOS pseudo-terminal required")
class UsbIntegrationTests(unittest.TestCase):
    def test_signed_usb_sample_ack_replay_and_bad_mac(self):
        master, slave = pty.openpty()
        master_file = os.fdopen(master, "rb", buffering=0)
        self.addCleanup(master_file.close)
        self.addCleanup(os.close, slave)
        with tempfile.TemporaryDirectory() as state:
            root = Path(state)
            device = "usb-test"
            key = bytes.fromhex(register_device(root, device, "hardware")["key"])
            app = create_app(root, mode="usb", port=os.ttyname(slave))
            with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
                self.assertEqual(client.post("/api/device/telemetry", content=b"").status_code, 404)
                deadline = time.monotonic() + 4
                while client.get("/api/dashboard").json()["session"]["usb"] != "connected":
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(0.05)
                frames = Frames()

                def state():
                    return client.get("/api/dashboard").json()

                def send(seq, color="off", ack=None):
                    payload = encode({"seq": seq, "temp_c": 24, "humidity": 52, "light": 40,
                                      "motion": False, "adc": 1638, "oled": 60, "led": color, "ack": ack})
                    mac = signature(key, "telemetry", device, payload)
                    packet = f"T1 {device} {mac} ".encode() + payload + b"\n"
                    os.write(master, packet[:19])
                    os.write(master, packet[19:])
                    deadline = time.monotonic() + 4
                    while time.monotonic() < deadline:
                        if select.select([master], [], [], 0.1)[0]:
                            for line in frames.feed(os.read(master, 2048)):
                                label, supplied, body = line.split(b" ", 2)
                                self.assertEqual(label, b"R1")
                                self.assertTrue(valid_signature(key, "response", device, body, supplied.decode()))
                                self.assertEqual(json.loads(body)["seq"], seq)
                                return json.loads(body), packet
                    self.fail("No USB response")

                self.assertIsNone(state()["session"]["usb_device"])
                self.assertIsNone(send(1)[0]["command"])
                self.assertEqual(state()["session"]["usb_device"], device)
                response = client.post("/api/led", json={"device": device, "color": "amber"},
                                       headers={"X-Trust-Dashboard": "1"})
                command = send(2)[0]["command"]
                self.assertEqual(command["id"], response.json()["id"])
                self.assertEqual(state()["commands"][0]["status"], "sent")
                reply, packet = send(3, "amber", command)
                self.assertIsNone(reply["command"])
                self.assertEqual(state()["commands"][0]["status"], "completed")
                os.write(master, packet)
                os.write(master, packet.removesuffix(b"\n") + b" \n")
                deadline = time.monotonic() + 4
                while len(state()["events"]) < 2:
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(0.05)
                snapshot = state()
                self.assertEqual([entry["reason"] for entry in snapshot["events"]], ["invalid_signature", "replay"])
                self.assertEqual(snapshot["devices"][0]["trust"], 65)
                self.assertEqual(snapshot["commands"][0]["ack_seq"], 3)
                self.assertEqual(len(snapshot["history"]), 3)
                headers = {"X-Trust-Dashboard": "1"}
                self.assertEqual(client.post("/api/trust/rgb", json={"device": device, "enabled": True},
                                             headers=headers).status_code, 200)
                command = send(4, "amber")[0]["command"]
                self.assertEqual(command["color"], "cyan")
                self.assertIsNone(send(5, "cyan", command)[0]["command"])
                self.assertEqual(state()["commands"][0]["ack_seq"], 5)
                self.assertEqual(client.post("/api/trust/reset", json={"device": device},
                                             headers=headers).json(), {"score": 100})
                command = send(6, "cyan")[0]["command"]
                self.assertEqual(command["color"], "green")
                self.assertIsNone(send(7, "green", command)[0]["command"])
                self.assertEqual(state()["commands"][0]["ack_seq"], 7)
                path = "/api/soc/scenario/"
                self.assertNotIn("board_signal", client.post(path + "burst", headers=headers).json())
                self.assertEqual(state()["devices"][0]["trust"], 100)
                self.assertEqual(client.post(path + "burst?board=other-device", headers=headers).status_code, 409)
                self.assertNotIn("board_signal", client.post(path + "normal?board=usb-test", headers=headers).json())
                self.assertEqual(state()["devices"][0]["trust"], 100)
                incident = client.post(path + "spoof?board=usb-test", headers=headers).json()
                self.assertEqual(incident["board_signal"], {"device": device, "score": 75, "delta": -25, "color": "cyan"})
                self.assertEqual(state()["events"][0]["reason"], "lab_board_signal")
                self.assertEqual(len(state()["history"]), 7)
                self.assertEqual(state()["recent_rejections"], 2)
                command = send(8, "green")[0]["command"]
                self.assertEqual(command["color"], "cyan")
                self.assertEqual(state()["commands"][0]["status"], "sent")
                self.assertIsNone(send(9, "cyan", command)[0]["command"])
                self.assertEqual(state()["commands"][0]["ack_seq"], 9)
                previous = "cyan"
                for sequence, fixture, score, color in ((10, "integrity", 50, "magenta"),
                                                         (12, "replay", 25, "amber"), (14, "burst", 0, "red")):
                    result = client.post(path + fixture + "?board=usb-test", headers=headers).json()["board_signal"]
                    self.assertEqual((result["score"], result["color"]), (score, color))
                    command = send(sequence, previous)[0]["command"]
                    self.assertEqual(command["color"], color)
                    self.assertIsNone(send(sequence + 1, color, command)[0]["command"])
                    self.assertEqual(state()["commands"][0]["ack_seq"], sequence + 1)
                    previous = color
                master_file.close()
                deadline = time.monotonic() + 4
                while state()["session"]["usb"] == "connected":
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(0.05)
                self.assertIsNone(state()["session"]["usb_device"])


if __name__ == "__main__":
    unittest.main()
