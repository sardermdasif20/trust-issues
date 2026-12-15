import tempfile
import unittest
from pathlib import Path
from fastapi.testclient import TestClient
from gateway.app import create_app


class SocTests(unittest.TestCase):
    def test_isolation_and_policy(self):
        with tempfile.TemporaryDirectory() as root:
            with TestClient(create_app(Path(root)), base_url="http://127.0.0.1",
                            client=("127.0.0.1", 50000)) as client:
                headers = {"X-Trust-Dashboard": "1"}
                before = client.get("/api/dashboard").json()
                self.assertEqual(client.post("/api/soc/scenario/burst").status_code, 403)

                def run(scenario):
                    return client.post("/api/soc/scenario/" + scenario, headers=headers).json()

                self.assertEqual(run("normal")["events"][0]["verification"], "VERIFIED")
                self.assertEqual(run("malformed")["events"][0]["action"], "dropped")
                for name in ("burst", "spoof", "unknown", "replay", "downgrade", "integrity"):
                    self.assertIn("dropped", run(name)["events"][0]["action"])
                self.assertEqual(client.get("/api/dashboard").json(), before)
                self.assertEqual(client.post("/api/soc/release/lab-node-3", headers=headers).json()["events"][0]["action"], "released")
                client.post("/api/soc/reset", headers=headers)
                client.post("/api/soc/mode/legacy", headers=headers)
                self.assertEqual(run("integrity")["events"][0]["action"], "accepted")
                self.assertIn("dropped", run("burst")["events"][0]["action"])
