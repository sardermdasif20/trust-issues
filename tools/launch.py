"""Launch a self-contained local dashboard and open it in a browser."""
import argparse
import socket
import time
import webbrowser
from threading import Thread
from urllib.error import URLError
from urllib.request import urlopen

import uvicorn

from gateway.app import create_app
from gateway.protocol import state_dir


def show_when_ready(url):
    for _ in range(40):
        try:
            with urlopen(url + "/health", timeout=0.75) as response:
                if b"trust-issues-usb" in response.read(500):
                    webbrowser.open(url)
                    return
        except (URLError, TimeoutError):
            time.sleep(0.25)
    print("Open the dashboard URL shown in this window.", flush=True)


def launch(mode="demo", port=None, no_browser=False, http_port=3000):
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", http_port))
        except OSError:
            if not http_port:
                raise
            sock.bind(("127.0.0.1", 0))
        dashboard_port = sock.getsockname()[1]
        url = f"http://127.0.0.1:{dashboard_port}"
        sock.listen(128)
        app = create_app(mode=mode, port=port, remote_dashboard=False)
        config = uvicorn.Config(app, host="127.0.0.1", port=dashboard_port, access_log=False,
                                log_level="warning", timeout_graceful_shutdown=3)
        print(f"Trust Issues\nMode: {mode.upper()}\nDashboard: {url}\nLocal data: {state_dir()}\nCtrl+C stops the session.", flush=True)
        if not no_browser:
            Thread(target=show_when_ready, args=(url,), daemon=True).start()
        uvicorn.Server(config).run(sockets=[sock])


def choose_demo_mode():
    while True:
        print("\nTrust Issues\n"
              "  1. Simulator (virtual sensors and LED)\n"
              "  2. Connected ESP32 (physical sensors and RGB LED)\n"
              "  Q. Exit")
        try:
            option = input("Choose an option [1]: ").strip().lower()
            if option in ("", "1"):
                return "demo", None
            if option == "2":
                from .board import choose_port
                return "usb", choose_port()
            if option == "q":
                return None
            print("Choose 1, 2 or Q.")
        except (EOFError, KeyboardInterrupt):
            return None
        except (OSError, ValueError) as error:
            print(f"Could not select the ESP32 port: {error}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--mode", choices=("demo", "usb"), default="demo")
    modes.add_argument("--choose-mode", action="store_true", help="Choose the simulator or a paired ESP32 interactively")
    parser.add_argument("--port", help="ESP32 USB port in hardware mode")
    parser.add_argument("--http-port", type=int, default=3000)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    if args.choose_mode:
        selected = choose_demo_mode()
        if selected is None:
            return
        args.mode, args.port = selected
    if args.mode == "usb" and not args.port:
        parser.error("--mode usb requires --port")
    launch(args.mode, args.port, args.no_browser, args.http_port)


if __name__ == "__main__":
    main()
