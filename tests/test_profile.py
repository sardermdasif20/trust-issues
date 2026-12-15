import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from gateway.app import Store
from gateway.profile import prepare_profile
from gateway.protocol import register_device


class ProfileTests(unittest.TestCase):
    def test_first_launch_copies_pairing_and_history_without_modifying_legacy(self):
        with tempfile.TemporaryDirectory() as temporary, patch.dict(os.environ, {"TRUST_DATA_DIR": ""}):
            parent = Path(temporary)
            previous = parent / "original"
            previous.mkdir()
            target = parent / "signal"
            key = register_device(previous, "board-one", "hardware")
            source = Store(previous / "telemetry.sqlite3")
            with source.write() as db:
                source.ensure_device(db, "board-one", "hardware")
                db.execute("UPDATE devices SET seq=200,trust=65 WHERE id='board-one'")
            with patch("gateway.profile.default_state_dir", return_value=previous), patch("gateway.profile.state_dir", return_value=target):
                self.assertEqual(prepare_profile(), target)
                self.assertEqual(register_device(target, "board-one", "hardware"), key)
                new = Store(target / "telemetry.sqlite3")
                with new.write() as db:
                    db.execute("UPDATE devices SET trust=100 WHERE id='board-one'")
                self.assertEqual(prepare_profile(), target)
                with closing(sqlite3.connect(target / "telemetry.sqlite3")) as db:
                    self.assertEqual(db.execute("SELECT seq,trust FROM devices").fetchone(), (200, 100))
                with closing(sqlite3.connect(previous / "telemetry.sqlite3")) as db:
                    self.assertEqual(db.execute("SELECT seq,trust FROM devices").fetchone(), (200, 65))
