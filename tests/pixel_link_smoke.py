"""Browser smoke test using Linux pseudo-serial hardware frames."""
import argparse
import json
import os
import pty
import select
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

from gateway.protocol import encode, register_device, signature, valid_signature
from gateway.usb import Frames


def run(chromium):
    launcher = Path(__file__).resolve().parents[1] / "trust_issues_start.py"
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory() as state:
        root = Path(state)
        record = register_device(root, "usb-test", "hardware")
        register_device(root, "saved-board", "hardware")
        master, slave = pty.openpty()
        with os.fdopen(master, "rb", buffering=0) as writer, os.fdopen(slave, "rb", buffering=0) as port_file:
            env = {**os.environ, "TRUST_DATA_DIR": state}
            gateway = subprocess.Popen(
                [sys.executable, "-I", str(launcher), "demo", "--choose-mode", "--no-browser", "--http-port", str(port)],
                env=env, stdin=subprocess.PIPE, text=True,
            )
            try:
                gateway.stdin.write(f"2\n{os.ttyname(port_file.fileno())}\n")
                gateway.stdin.close()
                for _ in range(50):
                    try:
                        with urlopen(url + "/health", timeout=1):
                            break
                    except OSError:
                        time.sleep(.2)
                else:
                    raise RuntimeError("The gateway did not start")
                with sync_playwright() as pw:
                    browser = pw.chromium.launch(**({"executable_path": chromium} if chromium else {}))
                    page = browser.new_page(viewport={"width": 1280, "height": 900})
                    page.goto(url)
                    status = page.get_by_test_id("device-link-state")
                    identity = page.get_by_test_id("device-link-id")
                    expect(status).to_have_text("USB open · awaiting telemetry", timeout=7000)
                    expect(identity).to_have_text("Awaiting device identity")
                    key = bytes.fromhex(record["key"])
                    frames = Frames()

                    def exchange(sequence, color="off", ack=None):
                        body = encode({"seq": sequence, "temp_c": 24, "humidity": 50, "light": 31,
                                       "motion": False, "adc": 1200, "led": color, "ack": ack, "oled": 60})
                        mac = signature(key, "telemetry", "usb-test", body)
                        os.write(writer.fileno(), f"T1 usb-test {mac} ".encode() + body + b"\n")
                        deadline = time.monotonic() + 4
                        while time.monotonic() < deadline:
                            if select.select([writer], [], [], 0.1)[0]:
                                for line in frames.feed(os.read(writer.fileno(), 2048)):
                                    label, supplied, reply = line.split(b" ", 2)
                                    assert label == b"R1" and valid_signature(key, "response", "usb-test", reply, supplied.decode())
                                    result = json.loads(reply)
                                    assert result["seq"] == sequence
                                    return result["command"]
                        raise AssertionError("No signed USB response")

                    assert exchange(1) is None
                    expect(status).to_have_text("ESP32 connected", timeout=7000)
                    expect(identity).to_have_text("usb-test")
                    page.get_by_role("combobox", name="Device", exact=True).select_option("saved-board")
                    expect(page.get_by_text("Offline", exact=True)).to_be_visible(timeout=7000)
                    expect(identity).to_have_text("usb-test")
                    page.get_by_label("Show lab alerts on ESP32 RGB").check()
                    page.get_by_role("button", name="Sensor anomaly", exact=True).click()
                    expect(page.get_by_text("75/100 · cyan RGB target.", exact=False)).to_be_visible()
                    command = exchange(2)
                    assert command["color"] == "cyan"
                    page.get_by_role("link", name="Check the signed USB ACK").click()
                    expect(page.get_by_role("combobox", name="Device", exact=True)).to_have_value("usb-test")
                    row = page.locator(".command-log").get_by_role("row").filter(has_text="cyan")
                    expect(row.get_by_text("sent", exact=True)).to_be_visible()
                    assert exchange(3, "cyan", command) is None
                    expect(row.get_by_text("completed", exact=True)).to_be_visible()
                    expect(row.get_by_text("#3", exact=False)).to_be_visible()
                    writer.close()
                    expect(status).to_have_text("USB disconnected", timeout=7000)
                    expect(identity).to_have_text("Awaiting device identity")
                    browser.close()
            finally:
                gateway.terminate()
                gateway.wait(timeout=10)
    print("PASS: browser lab alarm → signed USB RGB command → device ACK, with saved-device selection and disconnect.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chromium")
    run(parser.parse_args().chromium)
