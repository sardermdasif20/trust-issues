"""Exercise the built-in simulator with two browser contexts."""
import argparse
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

from gateway.protocol import register_device


def smoke(chromium, screenshot):
    project = Path(__file__).resolve().parents[1]
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory() as state:
        register_device(Path(state), "saved-board", "hardware")
        env = {**os.environ, "TRUST_DATA_DIR": state}
        gateway = subprocess.Popen([sys.executable, "-I", str(project / "trust_issues_start.py"), "demo",
                                    "--choose-mode", "--no-browser", "--http-port", str(port)], cwd=project, env=env,
                                   stdin=subprocess.PIPE, text=True)
        try:
            gateway.stdin.write("1\n")
            gateway.stdin.close()
            for _ in range(50):
                try:
                    with urlopen(url + "/health", timeout=1):
                        break
                except (URLError, TimeoutError):
                    time.sleep(0.2)
            else:
                raise RuntimeError("Gateway failed to start.")
            with sync_playwright() as pw:
                options = {"executable_path": chromium} if chromium else {}
                browser = pw.chromium.launch(**options)
                desktop = browser.new_page(viewport={"width": 1280, "height": 1040})
                mobile = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
                errors = []
                desktop.on("pageerror", lambda error: errors.append(str(error)))
                mobile.on("pageerror", lambda error: errors.append(str(error)))
                for page in (desktop, mobile):
                    page.goto(url)
                    expect(page.get_by_text("Online", exact=True)).to_be_visible(timeout=12000)
                    expect(page.get_by_role("img", name=re.compile("Temperature history"))).to_be_visible()
                    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
                expect(desktop.get_by_test_id("device-link-state")).to_have_text("Simulator")
                expect(desktop.get_by_test_id("device-link-id")).to_have_text("demo-node")
                selector = desktop.get_by_role("combobox", name="Device", exact=True)
                selector.select_option("saved-board")
                desktop.get_by_role("button", name="View live simulator").click()
                expect(selector).to_have_value("demo-node")
                expect(desktop.get_by_test_id("reported-led")).to_contain_text("Virtual LED")
                desktop.locator(".display-settings summary").click()
                desktop.get_by_label("Theme").select_option("day")
                desktop.get_by_label("Typeface").select_option("crt")
                expect(desktop.locator("html")).to_have_attribute("data-theme", "day")
                desktop.reload()
                expect(desktop.locator("html")).to_have_attribute("data-theme", "day")
                expect(desktop.locator("html")).to_have_attribute("data-font", "crt")
                assert desktop.evaluate("document.fonts.load('20px Terminal').then(fonts => fonts.length > 0)")
                desktop.locator(".display-settings summary").click()
                desktop.get_by_label("Theme").select_option("neon")
                desktop.get_by_label("Typeface").select_option("pixel")
                desktop.locator(".display-settings summary").click()
                expect(desktop.locator("html")).to_have_attribute("data-theme", "neon")
                assert desktop.evaluate("document.fonts.load('20px Arcade').then(fonts => fonts.length > 0)")
                desktop.get_by_role("button", name="blue", exact=True).click()
                desktop.get_by_role("button", name="Send blue", exact=True).click()
                for page in (desktop, mobile):
                    expect(page.get_by_text(re.compile(r"ACK #\d+"))).to_be_visible(timeout=12000)
                    expect(page.get_by_text("completed", exact=True).first).to_be_visible()
                dark_rule = desktop.get_by_role("form", name="Low light rule")
                dark_rule.get_by_label("Enable low light rule").check()
                dark_rule.get_by_role("button", name="Save rule").click()
                expect(dark_rule.get_by_text("Armed", exact=True)).to_be_visible()
                light = desktop.get_by_test_id("relative-light").locator(".metric-value")
                expect(light).to_have_text(re.compile(r"(?:6[3-9]|7[0-3])%"))
                desktop.get_by_role("button", name="Cover light sensor").click()
                expect(light).to_have_text(re.compile(r"(?:1\d|20)%"))
                expect(mobile.get_by_text("Dark rule queued amber.", exact=True)).to_be_visible(timeout=12000)
                command_table = desktop.locator(".command-log")
                expect(command_table.get_by_role("row").filter(has_text="amber").get_by_text("completed")).to_be_visible(timeout=12000)
                expect(desktop.get_by_test_id("reported-led")).to_contain_text("amber")
                desktop.get_by_role("button", name="Uncover light sensor").click()
                expect(light).to_have_text(re.compile(r"(?:6[3-9]|7[0-3])%"))
                motion_rule = desktop.get_by_role("form", name="Motion rule")
                motion_rule.get_by_label("Enable motion rule").check()
                motion_rule.get_by_role("button", name="Save rule").click()
                expect(motion_rule.get_by_text("Armed", exact=True)).to_be_visible()
                mobile.get_by_role("button", name="Trigger motion").click()
                expect(mobile.get_by_text("Motion rule queued cyan.", exact=True)).to_be_visible(timeout=12000)
                expect(command_table.get_by_role("row").filter(has_text="cyan").get_by_text("completed")).to_be_visible(timeout=12000)
                desktop.get_by_role("button", name="Replay sample").click()
                expect(desktop.locator(".log").get_by_role("cell", name=re.compile("Replay rejected"))).to_be_visible(timeout=12000)
                mobile.get_by_role("button", name="Tamper with sample").click()
                expect(mobile.locator(".log").get_by_role("cell", name=re.compile("Invalid signature"))).to_be_visible(timeout=12000)
                expect(desktop.get_by_role("img", name="Integrity 65 out of 100")).to_be_visible()
                desktop.get_by_role("button", name="Rejected only").click()
                expect(desktop.get_by_text("Dark rule queued amber.", exact=True)).to_have_count(0)
                expect(desktop.get_by_text("2 rejected packets among", exact=False)).to_be_visible()
                with desktop.expect_download() as exported:
                    desktop.get_by_role("button", name="Export JSON").click()
                import json
                evidence = json.loads(exported.value.path().read_text())
                assert evidence["source"] == "simulator"
                assert {"replay", "invalid_signature"} <= {row["reason"] for row in evidence["events"]}
                assert evidence["accepted_sequence"] > 0
                desktop.get_by_role("button", name="Rejected only").click()
                expect(desktop.get_by_role("cell").get_by_text("PIR motion onset", exact=True)).to_be_visible()
                desktop.get_by_role("button", name="Replay sample").click()
                expect(desktop.get_by_role("heading", name="Rejection burst")).to_be_visible()
                desktop.get_by_role("button", name="Broker-rate fixture").click()
                expect(desktop.get_by_text("Observed rate exceeds 30 messages/s")).to_be_visible()
                desktop.get_by_role("button", name="Release lab-node-3").click()
                expect(desktop.get_by_text("Manual release")).to_be_visible()
                desktop.get_by_label("Lab policy").select_option("legacy")
                desktop.get_by_role("button", name="Signature mismatch").click()
                expect(desktop.get_by_role("cell", name="BYPASSED", exact=True)).to_be_visible()
                desktop.get_by_label("RGB follows trust score").click()
                expect(mobile.get_by_label("RGB follows trust score")).to_be_checked()
                magenta = command_table.get_by_role("row").filter(has_text="magenta")
                expect(magenta.get_by_text("completed")).to_be_visible(timeout=12000)
                expect(magenta.get_by_text(re.compile(r"^#\d+"))).to_be_visible()
                desktop.get_by_role("button", name="Start Signal Quest").click()
                expect(mobile.get_by_test_id("quest-progress")).to_have_text(re.compile(r"[0-4]/5 verified readings"))
                if screenshot:
                    desktop.locator("#trust-score").screenshot(path=screenshot)
                expect(desktop.get_by_test_id("quest-progress")).to_have_text("Quest complete · +10 trust", timeout=21000)
                expect(mobile.get_by_role("img", name="Integrity 55 out of 100")).to_be_visible()
                desktop.get_by_role("button", name="Reset trust score").click()
                desktop.get_by_role("button", name="Restore to 100").click()
                expect(mobile.get_by_role("img", name="Integrity 100 out of 100")).to_be_visible()
                expect(mobile.get_by_text("Trust score reset", exact=True)).to_be_visible()
                green = command_table.get_by_role("row").filter(has_text="green")
                expect(green.get_by_text("completed")).to_be_visible(timeout=12000)
                desktop.get_by_role("button", name="Pause device").click()
                for page in (desktop, mobile):
                    expect(page.get_by_text("Offline", exact=True)).to_be_visible(timeout=17000)
                assert not errors, errors
                browser.close()
            print("PASS: live history, multiple clients, LED ACK, rules, telemetry rejections, trust quest, reset, score RGB and offline status.")
        finally:
            if gateway.poll() is None:
                gateway.terminate()
                gateway.wait(timeout=10)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chromium", help="Path to installed Chromium. Omit for Playwright-managed Chromium.")
    parser.add_argument("--screenshot", help="Optional path for the Signal Quest screenshot.")
    args = parser.parse_args()
    smoke(args.chromium, args.screenshot)
