"""The release entry point must work with Python's isolated module search."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
START = ROOT / "trust_issues_start.py"


class IsolatedLauncherTests(unittest.TestCase):
    def run_start(self, folder, *args, input=None):
        return subprocess.run(
            [sys.executable, "-I", str(folder / START.name), *args],
            cwd=self.unrelated_folder.name, input=input,
            capture_output=True, text=True, timeout=10,
        )

    def setUp(self):
        self.unrelated_folder = tempfile.TemporaryDirectory(prefix="Trust Issues other folder ")
        self.addCleanup(self.unrelated_folder.cleanup)

    def test_isolated_launchers_find_their_modules(self):
        setup = self.run_start(ROOT, "setup", input="q\n")
        self.assertEqual(setup.returncode, 0, setup.stderr)
        self.assertIn("Upload standalone hardware test", setup.stdout)
        demo = self.run_start(ROOT, "demo", "--help")
        self.assertEqual(demo.returncode, 0, demo.stderr)
        self.assertIn("--no-browser", demo.stdout)
        picker = self.run_start(ROOT, "demo", "--choose-mode", input="q\n")
        self.assertEqual(picker.returncode, 0, picker.stderr)
        self.assertIn("Simulator (virtual sensors and LED)", picker.stdout)
        self.assertIn("Connected ESP32 (physical sensors and RGB LED)", picker.stdout)

    def test_partial_extraction_gives_an_actionable_message(self):
        folder = Path(self.unrelated_folder.name)
        (folder / START.name).write_bytes(START.read_bytes())
        setup = self.run_start(folder, "setup")
        self.assertNotEqual(setup.returncode, 0)
        self.assertIn("Extract the complete Trust Issues ZIP", setup.stderr)


if __name__ == "__main__":
    unittest.main()
